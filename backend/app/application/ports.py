from datetime import date, datetime
from typing import Protocol


class SalesOrderRepository(Protocol):
    def list_orders(
        self,
        *,
        limit: int,
        cursor_created_at: datetime | None,
        cursor_id: str | None,
        company_code: str | None,
        status: str | None,
        customer_id: str | None,
        order_date_from: date | None,
        order_date_to: date | None,
        currency: str | None,
        search: str | None,
        allowed_company_codes: tuple[str, ...],
    ) -> tuple[list[object], str | None]:
        ...

    def get_order(self, order_id: str) -> object | None:
        ...
