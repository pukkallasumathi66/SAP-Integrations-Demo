# AI-Native SAP POC

Local implementation of the first sprint: synthetic sales orders, a FastAPI/PostgreSQL API,
and a React/TypeScript table.

## Start

```powershell
Copy-Item .env.example .env
# Replace KEYCLOAK_ADMIN_PASSWORD in .env with a unique local password.
docker compose up --build
```

- UI: http://localhost:5173
- API docs: http://localhost:8000/docs
- Keycloak admin: http://localhost:8080
- Database: `localhost:5432`, database `sap_poc`, user `sap`, password `sap`

For local sign-in, open the Keycloak admin console, select the `sap-poc` realm, create a
user, assign the `sales_reader` realm role, and set the user's `company_codes` attribute
to a comma-separated scope such as `1000,2000`. The React app uses OIDC Authorization Code
with PKCE; FastAPI validates access-token signatures and enforces role and company-code scope.
Tokens stay in the Keycloak JS runtime memory. For sensitive production data, prefer a BFF
with server-held tokens and secure HttpOnly cookies; do not expose this POC's SPA/API flow or
reuse its local Keycloak configuration in production.

If local port `5432` is already occupied, set `POSTGRES_HOST_PORT=55432` in `.env` before
starting Compose.

## Verify locally

```powershell
docker compose build
docker compose up
```

## API

`GET /api/v1/sales-orders?limit=50&search=45000123&company_code=1000&status=DELAYED&customer_id=CUST-0001&order_date_from=2026-01-01&order_date_to=2026-12-31&currency=INR&cursor=...`

Search matches SAP order IDs or customer IDs. Filters include the user's authorized company
codes, status, exact customer ID, inclusive order-date bounds and currency. The grid supports
drag-and-drop and keyboard column reordering. The composite keyset cursor uses
`(created_at DESC, id DESC)`; responses include sync timestamps.

The seed script creates 10,000 repeatable synthetic orders. SAP synchronization, exports, AI,
and 1M-order performance testing remain pending.
