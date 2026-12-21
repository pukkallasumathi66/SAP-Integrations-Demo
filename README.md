# AI-Native SAP POC

Local implementation of the first sprint: synthetic sales orders, a FastAPI/PostgreSQL API,
and a React/TypeScript table.

## Start

```powershell
docker compose up --build
```

- UI: http://localhost:5173
- API docs: http://localhost:8000/docs
- Database: `localhost:5432`, database `sap_poc`, user `sap`, password `sap`

This POC is local-only until Sprint 3 authentication and authorization are implemented.
Do not expose it publicly.

## Verify locally

```powershell
docker compose build
docker compose up
```

## API

`GET /api/v1/sales-orders?limit=50&company_code=1000&status=DELAYED&customer_id=CUST-0001&order_date_from=2026-01-01&order_date_to=2026-12-31&currency=INR&cursor=...`

Filters include company code, status, exact customer ID, inclusive order-date bounds and
currency. The composite keyset cursor uses `(created_at DESC, id DESC)`; responses include
the records' sync timestamps and the latest sync timestamp on the current page.

The seed script creates 10,000 repeatable synthetic orders. Authentication and company-code
authorization, SAP synchronization, exports, AI, and 1M-order performance testing are not
implemented yet; keep this synthetic-data POC local and do not expose it publicly.
