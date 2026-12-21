import base64
import json
from collections.abc import Iterator
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.infrastructure.models import SalesOrderModel
from app.security import UserContext, get_current_user


@pytest.fixture
def session_factory(monkeypatch: pytest.MonkeyPatch) -> Iterator[sessionmaker[Session]]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    main.Base.metadata.create_all(test_engine)
    test_session_factory = sessionmaker(bind=test_engine, expire_on_commit=False)

    def override_get_session() -> Iterator[Session]:
        with test_session_factory() as session:
            yield session

    monkeypatch.setattr(main, "engine", test_engine)
    main.app.dependency_overrides[main.get_session] = override_get_session
    main.app.dependency_overrides[get_current_user] = lambda: UserContext(
        subject="test-subject",
        username="test-user",
        roles=frozenset({"sales_reader"}),
        company_codes=frozenset({"1000"}),
    )
    yield test_session_factory
    main.app.dependency_overrides.clear()
    test_engine.dispose()


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    _ = session_factory
    with TestClient(main.app) as test_client:
        yield test_client


def make_order(
    order_id: str,
    *,
    company_code: str = "1000",
    customer_id: str = "CUST-0001",
    status: str = "DELAYED",
    order_date: date = date(2026, 2, 15),
    currency: str = "USD",
    created_at: datetime = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc),
) -> SalesOrderModel:
    now = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    return SalesOrderModel(
        id=order_id,
        source_system="MOCK_SAP",
        sap_order_id=f"4500{order_id}",
        company_code=company_code,
        customer_id=customer_id,
        status=status,
        order_date=order_date,
        promised_date=date(2026, 3, 15),
        amount=Decimal("1250.50"),
        currency=currency,
        created_at=created_at,
        updated_at=now,
        synced_at=now,
    )


def add_orders(session_factory: sessionmaker[Session], *orders: SalesOrderModel) -> None:
    with session_factory() as session:
        session.add_all(orders)
        session.commit()


def test_invalid_limit_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/sales-orders", params={"limit": 201})
    assert response.status_code == 422


def test_invalid_status_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/sales-orders", params={"status": "UNKNOWN"})
    assert response.status_code == 422


def test_sales_orders_requires_authentication(client: TestClient) -> None:
    main.app.dependency_overrides.pop(get_current_user)
    response = client.get("/api/v1/sales-orders")
    assert response.status_code == 401


def test_sales_read_role_is_required(
    client: TestClient,
) -> None:
    main.app.dependency_overrides[get_current_user] = lambda: UserContext(
        subject="test-subject",
        username="test-user",
        roles=frozenset(),
        company_codes=frozenset({"1000"}),
    )
    response = client.get("/api/v1/sales-orders")
    assert response.status_code == 403


def test_sales_orders_are_scoped_to_authorized_companies(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    add_orders(
        session_factory,
        make_order("allowed", company_code="1000"),
        make_order("hidden", company_code="2000"),
    )

    response = client.get("/api/v1/sales-orders")
    denied_filter = client.get("/api/v1/sales-orders", params={"company_code": "2000"})
    hidden_order = client.get("/api/v1/sales-orders/hidden")

    assert [item["id"] for item in response.json()["items"]] == ["allowed"]
    assert denied_filter.status_code == 403
    assert hidden_order.status_code == 404


def test_search_matches_order_or_customer_id(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    add_orders(session_factory, make_order("search-target"))

    order_match = client.get("/api/v1/sales-orders", params={"search": "search-target"})
    customer_match = client.get("/api/v1/sales-orders", params={"search": "cust-0001"})

    assert [item["id"] for item in order_match.json()["items"]] == ["search-target"]
    assert [item["id"] for item in customer_match.json()["items"]] == ["search-target"]


def test_sales_orders_filter_by_customer_date_and_currency(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    add_orders(
        session_factory,
        make_order("match"),
        make_order("other-customer", customer_id="CUST-0002"),
        make_order("other-currency", currency="EUR"),
        make_order("outside-date", order_date=date(2026, 4, 1)),
        make_order("other-company", company_code="2000"),
    )

    response = client.get(
        "/api/v1/sales-orders",
        params={
            "customer_id": "CUST-0001",
            "order_date_from": "2026-02-01",
            "order_date_to": "2026-03-01",
            "currency": "USD",
            "company_code": "1000",
            "status": "DELAYED",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == ["match"]
    assert body["as_of"] is not None
    assert body["items"][0]["synced_at"] is not None


def test_reversed_date_range_is_rejected(client: TestClient) -> None:
    response = client.get(
        "/api/v1/sales-orders",
        params={"order_date_from": "2026-04-01", "order_date_to": "2026-03-01"},
    )
    assert response.status_code == 400


def test_invalid_cursor_shape_is_rejected(client: TestClient) -> None:
    cursor = base64.urlsafe_b64encode(json.dumps([]).encode()).decode().rstrip("=")
    response = client.get("/api/v1/sales-orders", params={"cursor": cursor})
    assert response.status_code == 400


def test_cursor_pagination_is_stable(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    timestamp = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
    add_orders(
        session_factory,
        make_order("a", created_at=timestamp),
        make_order("b", created_at=timestamp),
        make_order("c", created_at=timestamp),
    )

    first_page = client.get("/api/v1/sales-orders", params={"limit": 2}).json()
    second_page = client.get(
        "/api/v1/sales-orders",
        params={"limit": 2, "cursor": first_page["next_cursor"]},
    ).json()

    assert [item["id"] for item in first_page["items"] + second_page["items"]] == ["c", "b", "a"]
