from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class SalesOrder:
    id: str
    sap_order_id: str
    company_code: str
    customer_id: str
    status: str
    order_date: date
    promised_date: date
    amount: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime
    synced_at: datetime
