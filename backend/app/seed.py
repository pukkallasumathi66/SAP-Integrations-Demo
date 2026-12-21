import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid5, UUID

from app.infrastructure.database import SessionLocal, engine
from app.infrastructure.database import Base
from app.infrastructure.models import SalesOrderModel


NAMESPACE = UUID("4c7f1a72-5ea1-4e09-9a5d-6b0f5a4f0d91")


def seed(count: int = 10_000) -> None:
    Base.metadata.create_all(engine)
    random.seed(2026)
    companies = ("1000", "2000", "3000")
    statuses = ("OPEN", "IN_PROCESS", "DELIVERED", "DELAYED", "CANCELLED")
    now = datetime(2026, 12, 21, 9, 54, tzinfo=timezone.utc)

    with SessionLocal() as session:
        if session.query(SalesOrderModel).count() >= count:
            return
        session.query(SalesOrderModel).delete()
        rows = []
        for index in range(count):
            order_date = date(2026, 1, 1) + timedelta(days=random.randrange(355))
            promised_date = order_date + timedelta(days=random.randrange(7, 90))
            status = random.choice(statuses)
            sap_id = f"{45000000 + index}"
            created_at = now - timedelta(minutes=random.randrange(1, count))
            row_id = str(uuid5(NAMESPACE, sap_id))
            rows.append(
                SalesOrderModel(
                    id=row_id,
                    source_system="MOCK_SAP",
                    sap_order_id=sap_id,
                    company_code=random.choice(companies),
                    customer_id=f"CUST-{random.randrange(1, 501):04d}",
                    status=status,
                    order_date=order_date,
                    promised_date=promised_date,
                    amount=Decimal(random.randrange(1000, 5000000)).quantize(Decimal("0.01")),
                    currency=random.choice(("INR", "USD", "EUR")),
                    created_at=created_at,
                    updated_at=now,
                    synced_at=now,
                )
            )
            if len(rows) == 1000:
                session.add_all(rows)
                session.commit()
                rows.clear()
        if rows:
            session.add_all(rows)
            session.commit()


if __name__ == "__main__":
    seed()
