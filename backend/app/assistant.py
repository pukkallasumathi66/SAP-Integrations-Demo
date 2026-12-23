import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, cast

import httpx
from fastapi import HTTPException
import google.genai as genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.infrastructure.repositories import SqlAlchemySalesOrderRepository
from app.security import UserContext
from app.settings import settings

logger = logging.getLogger(__name__)
MAX_TOOL_ROWS = 20
MAX_OLLAMA_TOOL_CALLS = 1
SYSTEM_INSTRUCTION = """You are the read-only sales-order assistant for this SAP POC.
Use search_sales_orders for factual questions about orders. Never invent order data,
claim a result is exhaustive when has_more is true, or perform write actions. The tool
enforces the signed-in user's company-code scope. If a filter is outside that scope,
explain that the user is not authorized to view it. Be concise and state when the data
does not contain an answer."""


@dataclass(frozen=True)
class AssistantAnswer:
    answer: str
    sources: list[str]


class SalesOrderSearchArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: str = Field(default="", max_length=100)
    company_code: str = Field(default="", max_length=4)
    status: Literal["", "OPEN", "IN_PROCESS", "DELIVERED", "DELAYED", "CANCELLED"] = ""
    customer_id: str = Field(default="", max_length=36)
    order_date_from: str = Field(default="", max_length=10)
    order_date_to: str = Field(default="", max_length=10)
    currency: str = Field(default="", max_length=3)
    limit: int = Field(default=MAX_TOOL_ROWS, ge=1, le=100)


OLLAMA_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_sales_orders",
            "description": "Search sales orders using optional filters.",
            "parameters": {
                "type": "object",
                "properties": {
                    "search": {"type": "string", "description": "SAP order or customer ID text."},
                    "company_code": {"type": "string", "description": "Authorized company code."},
                    "status": {
                        "type": "string",
                        "enum": ["", "OPEN", "IN_PROCESS", "DELIVERED", "DELAYED", "CANCELLED"],
                    },
                    "customer_id": {"type": "string", "description": "Exact customer ID."},
                    "order_date_from": {
                        "type": "string",
                        "description": "Inclusive start date in YYYY-MM-DD format.",
                    },
                    "order_date_to": {
                        "type": "string",
                        "description": "Inclusive end date in YYYY-MM-DD format.",
                    },
                    "currency": {"type": "string", "description": "Three-letter currency code."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                },
                "additionalProperties": False,
            },
        },
    }
]


def make_sales_order_search_tool(
    session: Session,
    user: UserContext,
    source_order_ids: set[str],
):
    repository = SqlAlchemySalesOrderRepository(session)

    def search_sales_orders(
        search: str = "",
        company_code: str = "",
        status: str = "",
        customer_id: str = "",
        order_date_from: str = "",
        order_date_to: str = "",
        currency: str = "",
        limit: int = MAX_TOOL_ROWS,
    ) -> dict[str, object]:
        """Search sales orders using optional filters.

        Args:
            search: SAP order ID or customer ID text.
            company_code: One company code authorized for the current user.
            status: OPEN, IN_PROCESS, DELIVERED, DELAYED, or CANCELLED.
            customer_id: Exact customer ID.
            order_date_from: Inclusive date in YYYY-MM-DD format.
            order_date_to: Inclusive date in YYYY-MM-DD format.
            currency: Three-letter currency code.
            limit: Maximum rows to return, capped at 20.
        """
        search = search.strip()[:100]
        company_code = company_code.strip()
        customer_id = customer_id.strip()[:36]
        status = status.strip().upper()
        currency = currency.strip().upper()

        if company_code and company_code not in user.company_codes:
            return {"error": "The requested company code is outside your access scope."}
        if status and status not in {"OPEN", "IN_PROCESS", "DELIVERED", "DELAYED", "CANCELLED"}:
            return {"error": "Unsupported order status filter."}
        if currency and (len(currency) != 3 or not currency.isalpha()):
            return {"error": "Currency must be a three-letter code."}
        try:
            date_from = date.fromisoformat(order_date_from) if order_date_from else None
            date_to = date.fromisoformat(order_date_to) if order_date_to else None
        except ValueError:
            return {"error": "Dates must use YYYY-MM-DD format."}
        if date_from and date_to and date_from > date_to:
            return {"error": "The start date must be on or before the end date."}

        rows, next_cursor = repository.list_orders(
            limit=min(max(limit, 1), MAX_TOOL_ROWS),
            cursor_created_at=None,
            cursor_id=None,
            company_code=company_code or None,
            status=status or None,
            customer_id=customer_id or None,
            order_date_from=date_from,
            order_date_to=date_to,
            currency=currency or None,
            search=search or None,
            allowed_company_codes=tuple(user.company_codes),
        )
        orders = [
            {
                "sap_order_id": row.sap_order_id,
                "company_code": row.company_code,
                "customer_id": row.customer_id,
                "status": row.status,
                "order_date": row.order_date.isoformat(),
                "promised_date": row.promised_date.isoformat(),
                "amount": str(row.amount),
                "currency": row.currency,
            }
            for row in rows
        ]
        source_order_ids.update(order["sap_order_id"] for order in orders)
        return {
            "orders": orders,
            "returned": len(orders),
            "has_more": next_cursor is not None,
        }

    return search_sales_orders


def _answer_with_ollama(
    *,
    question: str,
    history: Sequence[tuple[str, str]],
    search_tool,
    source_order_ids: set[str],
) -> AssistantAnswer:
    base_url = settings.ollama_base_url.rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=503, detail="OLLAMA_BASE_URL must use HTTP or HTTPS.")

    messages = [{"role": "system", "content": SYSTEM_INSTRUCTION}]
    messages.extend({"role": role, "content": content} for role, content in history[-4:])
    messages.append({"role": "user", "content": question})
    tool_calls_used = 0

    for _ in range(MAX_OLLAMA_TOOL_CALLS + 1):
        try:
            response = httpx.post(
                f"{base_url}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "messages": messages,
                    "tools": OLLAMA_TOOLS,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 160},
                },
                timeout=120.0,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.ConnectError as error:
            logger.exception("Could not connect to Ollama")
            raise HTTPException(
                status_code=503,
                detail="Cannot reach Ollama. Start Ollama and check OLLAMA_BASE_URL.",
            ) from error
        except httpx.TimeoutException as error:
            logger.exception("Ollama request timed out")
            raise HTTPException(
                status_code=504,
                detail="Ollama did not respond in time. Try again or use a smaller model.",
            ) from error
        except httpx.HTTPStatusError as error:
            logger.exception("Ollama request failed")
            detail = "Ollama request failed. Check the model name and that the model is installed."
            raise HTTPException(status_code=502, detail=detail) from error
        except ValueError as error:
            logger.exception("Ollama returned invalid JSON")
            raise HTTPException(status_code=502, detail="Ollama returned an invalid response.") from error

        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, dict):
            raise HTTPException(status_code=502, detail="Ollama returned an invalid chat response.")
        content = message.get("content", "")
        tool_calls = message.get("tool_calls", [])
        if not isinstance(content, str) or not isinstance(tool_calls, list):
            raise HTTPException(status_code=502, detail="Ollama returned an invalid chat response.")
        if not tool_calls:
            if not content.strip():
                raise HTTPException(status_code=502, detail="Ollama returned an empty answer.")
            return AssistantAnswer(answer=content.strip(), sources=sorted(source_order_ids)[:10])

        messages.append(message)
        for tool_call in tool_calls:
            function = tool_call.get("function") if isinstance(tool_call, dict) else None
            name = function.get("name") if isinstance(function, dict) else None
            arguments = function.get("arguments", {}) if isinstance(function, dict) else None
            if tool_calls_used >= MAX_OLLAMA_TOOL_CALLS:
                result: dict[str, object] = {"error": "Maximum tool call limit reached."}
            elif name != "search_sales_orders" or not isinstance(arguments, dict):
                result = {"error": "Unsupported tool call or invalid tool arguments."}
            else:
                try:
                    validated = SalesOrderSearchArguments.model_validate(arguments)
                except ValidationError:
                    result = {"error": "Invalid search arguments."}
                else:
                    tool_calls_used += 1
                    result = search_tool(**validated.model_dump())

            messages.append(
                {
                    "role": "tool",
                    "tool_name": name if isinstance(name, str) else "unknown",
                    "content": json.dumps(result),
                }
            )

    raise HTTPException(
        status_code=502,
        detail="Ollama exceeded the assistant tool-call limit without returning an answer.",
    )


def answer_sales_question(
    *,
    question: str,
    history: Sequence[tuple[str, str]],
    session: Session,
    user: UserContext,
) -> AssistantAnswer:
    source_order_ids: set[str] = set()
    search_tool = make_sales_order_search_tool(session, user, source_order_ids)

    if settings.assistant_provider == "ollama":
        return _answer_with_ollama(
            question=question,
            history=history,
            search_tool=search_tool,
            source_order_ids=source_order_ids,
        )

    if not settings.vertex_ai_project:
        raise HTTPException(
            status_code=503,
            detail=(
                "The AI assistant is not configured. Create a Google Cloud project, "
                "enable Vertex AI, and set VERTEX_AI_PROJECT and backend credentials."
            ),
        )

    contents = [
        types.Content(
            role="model" if role == "assistant" else "user",
            parts=[types.Part.from_text(text=content)],
        )
        for role, content in history[-8:]
    ]
    contents.append(types.UserContent(parts=[types.Part.from_text(text=question)]))

    try:
        with genai.Client(
            enterprise=True,
            project=settings.vertex_ai_project,
            location=settings.vertex_ai_location,
            http_options=types.HttpOptions(api_version="v1"),
        ) as client:
            response = client.models.generate_content(
                model=settings.vertex_ai_model,
                contents=cast(Any, contents),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    tools=[search_tool],
                    temperature=0.1,
                    max_output_tokens=1024,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=3
                    ),
                ),
            )
    except APIError as error:
        logger.exception("Vertex AI request failed")
        raise HTTPException(
            status_code=502,
            detail="Vertex AI request failed. Check project, API access, region, and model.",
        ) from error
    except Exception as error:
        if (
            error.__class__.__name__ != "DefaultCredentialsError"
            or error.__class__.__module__ != "google.auth.exceptions"
        ):
            raise
        logger.exception("Vertex AI credentials are unavailable")
        raise HTTPException(
            status_code=503,
            detail="Vertex AI credentials are unavailable in the backend. Configure Google ADC.",
        ) from error

    answer = response.text
    if not answer or not answer.strip():
        raise HTTPException(status_code=502, detail="Vertex AI returned an empty answer.")
    return AssistantAnswer(answer=answer.strip(), sources=sorted(source_order_ids)[:10])
