from datetime import date, datetime

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.infrastructure.models import SalesOrderModel


class SqlAlchemySalesOrderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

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
    ) -> tuple[list[SalesOrderModel], str | None]:
        stmt = select(SalesOrderModel).where(SalesOrderModel.company_code.in_(allowed_company_codes))
        if company_code:
            stmt = stmt.where(SalesOrderModel.company_code == company_code)
        if status:
            stmt = stmt.where(SalesOrderModel.status == status)
        if customer_id:
            stmt = stmt.where(SalesOrderModel.customer_id == customer_id)
        if order_date_from:
            stmt = stmt.where(SalesOrderModel.order_date >= order_date_from)
        if order_date_to:
            stmt = stmt.where(SalesOrderModel.order_date <= order_date_to)
        if currency:
            stmt = stmt.where(SalesOrderModel.currency == currency)
        if search:
            stmt = stmt.where(
                or_(
                    SalesOrderModel.sap_order_id.icontains(search, autoescape=True),
                    SalesOrderModel.customer_id.icontains(search, autoescape=True),
                )
            )
        if cursor_created_at and cursor_id:
            stmt = stmt.where(
                or_(
                    SalesOrderModel.created_at < cursor_created_at,
                    (SalesOrderModel.created_at == cursor_created_at)
                    & (SalesOrderModel.id < cursor_id),
                )
            )

        stmt = stmt.order_by(
            desc(SalesOrderModel.created_at),
            desc(SalesOrderModel.id),
        ).limit(limit + 1)
        rows = list(self.session.execute(stmt).scalars().all())
        next_cursor = None
        if len(rows) > limit:
            rows = rows[:limit]
            last = rows[-1]
            next_cursor = f"{last.created_at.isoformat()}|{last.id}"
        return rows, next_cursor

    def get_order(self, order_id: str) -> SalesOrderModel | None:
        return self.session.get(SalesOrderModel, order_id)
