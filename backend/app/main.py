import base64
import binascii
import json
from datetime import date, datetime
from decimal import Decimal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from app.infrastructure.database import Base, engine, get_session
from app.infrastructure.repositories import SqlAlchemySalesOrderRepository
from app.settings import settings

app = FastAPI(title="AI-Native SAP POC", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


class SalesOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sap_order_id: str
    company_code: str
    customer_id: str
    status: str
    order_date: date
    promised_date: date
    amount: Decimal
    currency: str
    source_system: str
    synced_at: datetime


class PageResponse(BaseModel):
    items: list[SalesOrderResponse]
    next_cursor: str | None
    as_of: datetime | None


class CursorPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    created_at: datetime
    id: str


def encode_cursor(created_at: datetime, order_id: str) -> str:
    payload = json.dumps({"created_at": created_at.isoformat(), "id": order_id})
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padding = "=" * (-len(cursor) % 4)
        decoded = base64.b64decode(cursor + padding, altchars=b"-_", validate=True)
        payload = CursorPayload.model_validate(json.loads(decoded.decode()))
        if not payload.id:
            raise ValueError("Cursor ID cannot be empty")
        return payload.created_at, payload.id
    except (binascii.Error, UnicodeDecodeError, ValidationError, TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid cursor")


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(engine)


@app.get("/api/v1/health/live")
def health_live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/sales-orders", response_model=PageResponse)
def list_sales_orders(
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = None,
    company_code: str | None = Query(default=None, min_length=4, max_length=4),
    status: str | None = Query(default=None, pattern="^(OPEN|IN_PROCESS|DELIVERED|DELAYED|CANCELLED)$"),
    customer_id: str | None = Query(default=None, min_length=1, max_length=36),
    order_date_from: date | None = None,
    order_date_to: date | None = None,
    currency: str | None = Query(default=None, pattern="^[A-Z]{3}$"),
    session: Session = Depends(get_session),
) -> PageResponse:
    if order_date_from and order_date_to and order_date_from > order_date_to:
        raise HTTPException(status_code=400, detail="order_date_from must be on or before order_date_to")

    cursor_created_at = None
    cursor_id = None
    if cursor:
        cursor_created_at, cursor_id = decode_cursor(cursor)
    repository = SqlAlchemySalesOrderRepository(session)
    rows, next_cursor = repository.list_orders(
        limit=limit,
        cursor_created_at=cursor_created_at,
        cursor_id=cursor_id,
        company_code=company_code,
        status=status,
        customer_id=customer_id,
        order_date_from=order_date_from,
        order_date_to=order_date_to,
        currency=currency,
    )
    encoded_cursor = None
    if next_cursor:
        created_at, order_id = next_cursor.split("|", 1)
        encoded_cursor = encode_cursor(datetime.fromisoformat(created_at), order_id)
    return PageResponse(
        items=[SalesOrderResponse.model_validate(row) for row in rows],
        next_cursor=encoded_cursor,
        as_of=max((row.synced_at for row in rows), default=None),
    )


@app.get("/api/v1/sales-orders/{order_id}", response_model=SalesOrderResponse)
def get_sales_order(order_id: str, session: Session = Depends(get_session)) -> SalesOrderResponse:
    row = SqlAlchemySalesOrderRepository(session).get_order(order_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Sales order not found")
    return SalesOrderResponse.model_validate(row)
