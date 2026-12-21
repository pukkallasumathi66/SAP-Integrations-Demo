from datetime import date, datetime

from app.application.ports import SalesOrderRepository


class ListSalesOrders:
    def __init__(self, repository: SalesOrderRepository) -> None:
        self.repository = repository

    def execute(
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
        return self.repository.list_orders(
            limit=limit,
            cursor_created_at=cursor_created_at,
            cursor_id=cursor_id,
            company_code=company_code,
            status=status,
            customer_id=customer_id,
            order_date_from=order_date_from,
            order_date_to=order_date_to,
            currency=currency,
            search=search,
            allowed_company_codes=allowed_company_codes,
        )
