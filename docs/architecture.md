# SAP Sales Orders POC: Architecture and Technical Design

**Document status:** As implemented  
**Project type:** Local proof of concept (POC)  
**Primary use case:** Browse synthetic SAP-style sales orders and ask read-only,
company-scoped questions about them.

## 1. Purpose and scope

This project demonstrates an AI-assisted sales-order application with:

- A searchable, filterable, paginated sales-order grid.
- OIDC sign-in and server-side authorization by role and company code.
- A FastAPI API backed by PostgreSQL.
- A read-only AI assistant that can search authorized orders through a constrained
  tool.
- A local Ollama deployment, including Windows-native NVIDIA GPU inference, and an
  optional Google Vertex AI provider.

The current data is **synthetic** and labeled `MOCK_SAP`. The application does not
connect to SAP, synchronize with an SAP tenant, or create/update SAP orders. It is
intended for learning and demonstration, not production use.

## Architecture deliverables

- [Editable PowerPoint presentation](SAP-Sales-Orders-POC-Architecture.pptx)
- [Standalone architecture diagram (SVG)](architecture-diagram.svg)

![Application architecture diagram](architecture-diagram.png)

## 2. System context

```mermaid
flowchart LR
    U[User] -->|HTTPS in a production design; HTTP locally| B[Browser]
    B -->|OIDC Authorization Code + PKCE| K[Keycloak]
    B -->|Bearer token: REST/JSON| API[FastAPI]
    API -->|JWT signing keys: JWKS| K
    API -->|SQLAlchemy queries| DB[(PostgreSQL)]
    API --> AS[Sales assistant]
    AS -->|Scoped search tool| DB
    AS -->|Selected provider| AI{AI provider}
    AI -->|Local HTTP API| OL[Windows Ollama + GPU]
    AI -. optional .-> VX[Google Vertex AI Gemini]
```

The local app is a browser-based React single-page application. Keycloak handles
interactive sign-in. The browser sends the access token to FastAPI; authorization
and data-scope enforcement happen in the backend, not just in the UI.

## 3. Architecture and components

The backend is a **modular monolith**: one FastAPI deployable, one relational database,
and in-process Python modules rather than independently deployed microservices.
Domain, application, and infrastructure modules provide initial separation of concerns.
The current API routes call the SQLAlchemy repository directly for sales-order reads;
the application-layer use case and repository protocol are present but are not the
route's active execution path.

```mermaid
flowchart TB
    subgraph Client["Client: browser"]
        UI[React + TypeScript UI]
        KCJS[Keycloak JS]
        UI --> KCJS
    end

    subgraph Backend["Backend: one FastAPI service"]
        ROUTES[REST routes and Pydantic schemas]
        AUTH[JWT validation and role/scope authorization]
        REPO[SQLAlchemy sales-order repository]
        ASSIST[Assistant provider and tool orchestration]
        ROUTES --> AUTH
        ROUTES --> REPO
        ROUTES --> ASSIST
        ASSIST --> REPO
    end

    IDP[Keycloak realm]
    DB[(PostgreSQL: sales_orders)]
    OLLAMA[Ollama on Windows / NVIDIA GPU]
    VERTEX[Vertex AI Gemini: optional]

    UI -->|HTTP JSON + bearer token| ROUTES
    AUTH -->|JWKS| IDP
    REPO --> DB
    ASSIST --> OLLAMA
    ASSIST -. optional provider .-> VERTEX
```

### Component responsibilities

| Component | Responsibility |
|---|---|
| React UI | Sign-in flow, filters, order grid, pagination, column reordering, theme toggle, and assistant chat. |
| Keycloak | OIDC identity provider; issues access tokens with role, audience, and company-code claims. |
| FastAPI | Validates requests, authenticates/authorizes users, serves order APIs, and invokes the assistant. |
| Assistant module | Validates tool arguments, applies user scope, calls the configured model, and returns an answer with source order IDs. |
| SQLAlchemy repository | Applies filters and company scope to database queries; provides deterministic cursor pagination. |
| PostgreSQL | Persists synthetic sales-order records in the `sales_orders` table. |
| Ollama | Runs a locally hosted language model; the current Windows-native profile uses the NVIDIA GPU. |
| Vertex AI | Optional cloud Gemini provider. It requires a Google Cloud project, API access, billing/credits, and backend credentials. |
| Docker Compose | Builds and runs the API, UI, database, and Keycloak; overlays select the assistant provider. |

### Code map

| Location | Role |
|---|---|
| `frontend/src/App.tsx` | Dashboard, filter state, data fetching, grid, pagination, assistant UI, and theme. |
| `frontend/src/auth.ts` | Keycloak initialization, login/logout, token refresh, and authenticated fetch helper. |
| `frontend/src/main.tsx` | React application bootstrap. |
| `backend/app/main.py` | FastAPI routes, request/response schemas, pagination cursor handling, CORS, and startup schema creation. |
| `backend/app/security.py` | JWT validation against Keycloak JWKS and sales role/company-code authorization. |
| `backend/app/assistant.py` | Read-only search tool, Ollama request/tool loop, and Vertex AI integration. |
| `backend/app/settings.py` | Environment-based provider, database, OIDC, model, and cloud settings. |
| `backend/app/domain/sales_order.py` | Sales-order domain data type. |
| `backend/app/application/ports.py` | Sales-order repository protocol. |
| `backend/app/application/sales.py` | Application-layer list-sales-orders use case. |
| `backend/app/infrastructure/models.py` | SQLAlchemy sales-order table mapping. |
| `backend/app/infrastructure/repositories.py` | SQLAlchemy filtering, ordering, and cursor-page implementation. |
| `backend/app/infrastructure/database.py` | SQLAlchemy engine, session factory, and declarative base. |
| `backend/app/seed.py` | Deterministic generation of synthetic sales orders. |
| `keycloak/sap-poc-realm.json` | Local realm, SPA client, roles, audience mapper, and company-code claim mapper. |
| `compose.yaml` | Base local stack. |
| `compose.ollama-native.yaml` | Backend connection to Windows-native Ollama through `host.docker.internal`. |
| `compose.ollama.yaml` | Optional Ollama-in-Docker profile (CPU-only unless separately configured for GPU). |
| `compose.gcp.yaml` | Optional read-only mount of Google Application Default Credentials. |

## 4. Technologies and protocols

| Area | Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite, CSS, Keycloak JS |
| Backend | Python 3.11+, FastAPI, Pydantic 2, Uvicorn |
| Persistence | PostgreSQL 16, SQLAlchemy 2, Psycopg 3 |
| Identity | Keycloak 26, OpenID Connect (OIDC), OAuth 2.0 Authorization Code flow with PKCE S256, JWT/JWKS |
| Local AI | Ollama HTTP API; default model `qwen2.5:3b`; Windows-native GPU support |
| Cloud AI option | Google Gen AI Python SDK, Vertex AI Gemini |
| Runtime | Docker, Docker Compose |
| Backend tests | Pytest, FastAPI TestClient, SQLite in-memory fixtures |
| Frontend checks | TypeScript compiler and Vite production build |

The current `App.tsx` uses a local React effect-based query hook for order fetching.
Although TanStack Query is listed as a frontend dependency, it is not the active
order-fetching implementation in that component.

## 5. Authentication and authorization

### Sign-in flow

1. The React app initializes Keycloak JS with `check-sso`.
2. An unauthenticated user selects **Sign in** and is redirected to Keycloak.
3. Keycloak authenticates the user and returns an authorization code.
4. Keycloak JS completes the PKCE S256 exchange and retains tokens in browser memory.
5. The frontend calls the API with `Authorization: Bearer <access-token>`.
6. FastAPI retrieves the signing key from the configured realm JWKS and validates the
   JWT signature, issuer, audience, and required time/subject claims.
7. Protected sales routes require a recognized sales-read role and a non-empty
   company-code scope.

### Roles and claims

- Realm: `sap-poc`
- SPA client: `sap-poc-ui`
- API audience: `sap-poc-api`
- Read-capable realm roles: `sales_reader`, `sales_analyst`, `administrator`
- Company scope: `company_codes` claim, mapped from the Keycloak user attribute.

The API accepts company-code claims represented as a comma-separated string or list,
normalizes them, and checks their shape. The database query always includes the
authorized company codes; a user-supplied company filter can narrow that set but cannot
expand it.

### Local security boundaries

This setup is for synthetic local data:

- Keycloak runs in development mode and uses HTTP locally.
- The SPA keeps the access token in memory; this is not a production BFF/session design.
- The Compose database credentials are demonstration credentials.
- The native Ollama HTTP API has no built-in authentication. Its network exposure must
  remain restricted to trusted/private access; do not expose it to public networks.
- Vertex AI, when selected, receives the authorized order details returned by the tool.
  Review organizational policy and provider data terms before sending anything other
  than synthetic data.

Use an enterprise identity provider, HTTPS, production secret management, a BFF with
server-held tokens and secure cookies, operational monitoring, and reviewed data
handling before any production adaptation.

## 6. Data model and sample data

The `sales_orders` table represents a sales order with:

| Field | Meaning |
|---|---|
| `id` | Internal UUID string used as the primary key. |
| `source_system` | Origin label; seeded rows use `MOCK_SAP`. |
| `sap_order_id` | SAP-style order identifier. |
| `company_code` | Four-character company code used for access scoping. |
| `customer_id` | Customer identifier. |
| `status` | `OPEN`, `IN_PROCESS`, `DELIVERED`, `DELAYED`, or `CANCELLED`. |
| `order_date`, `promised_date` | Business dates. |
| `amount`, `currency` | Decimal amount and three-character currency. |
| `created_at`, `updated_at`, `synced_at` | Record ordering, modification, and sync metadata. |

The seed script generates 10,000 repeatable synthetic records using Python's seeded
random generator and deterministic UUID5 identifiers. The sample company codes are
`1000`, `2000`, and `3000`; sample currencies are `INR`, `USD`, and `EUR`. Seeding
creates/reuses the schema and avoids reseeding when at least the requested count already
exists.

## 7. REST API

All API paths are under `/api/v1`. Except for the liveness endpoint, routes described
below require a bearer access token and sales-read authorization. Interactive OpenAPI
documentation is available at `http://localhost:8001/docs`.

| Method and path | Purpose | Important behavior |
|---|---|---|
| `GET /api/v1/health/live` | Liveness check. | Returns `{"status":"ok"}`; no user token required. |
| `GET /api/v1/auth/me` | Return the authenticated user's subject, username, roles, and company codes. | Requires valid JWT, sales-read role, and assigned company scope. |
| `GET /api/v1/sales-orders` | List a page of sales orders. | Filters and results are constrained to the user's authorized company codes. |
| `GET /api/v1/sales-orders/{order_id}` | Get one order by internal ID. | Returns 404 if missing or outside the user's company scope. |
| `POST /api/v1/assistant/ask` | Ask a read-only question about authorized orders. | Request and history are bounded; response includes answer and source SAP order IDs. |

### `GET /api/v1/sales-orders`

Supported query parameters:

| Parameter | Meaning and constraints |
|---|---|
| `limit` | Page size; default 50, maximum 200. |
| `cursor` | Opaque URL-safe Base64 JSON cursor containing `created_at` and `id`. |
| `company_code` | Optional four-character company filter; must be in the user's scope. |
| `status` | Optional supported order status. |
| `customer_id` | Optional exact customer ID. |
| `order_date_from`, `order_date_to` | Optional inclusive ISO dates (`YYYY-MM-DD`). |
| `currency` | Optional three-letter uppercase currency. |
| `search` | Optional text matched against SAP order ID or customer ID. |

Records are ordered by `created_at DESC, id DESC`. The composite cursor preserves stable
pagination when records share timestamps. The response includes `items`, `next_cursor`,
and `as_of` (the newest sync timestamp among returned rows).

Example:

```http
GET /api/v1/sales-orders?limit=50&status=DELAYED&company_code=1000&currency=INR
Authorization: Bearer <access-token>
```

### `POST /api/v1/assistant/ask`

Request shape:

```json
{
  "question": "Which orders are delayed?",
  "history": [
    { "role": "user", "content": "Show my delayed orders" },
    { "role": "assistant", "content": "Here are the matching orders." }
  ]
}
```

The question is limited to 500 characters. History is optional, accepts at most eight
messages, and each content value is limited to 1,000 characters. The response shape is:

```json
{
  "answer": "There are matching delayed orders in your authorized companies.",
  "sources": ["45000001", "45000002"]
}
```

The tool returns at most 20 orders per search and reports whether more results exist.
Source IDs are capped at 10 in the API response. Ollama mode allows at most one search
tool call per request; the final model answer is produced in a follow-up call. The
assistant is read-only and has no create/update/delete tool.

## 8. Assistant and AI request flow

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI
    participant Sec as JWT authorization
    participant DB as PostgreSQL
    participant Model as Ollama or Vertex AI

    User->>UI: Ask question
    UI->>API: POST /api/v1/assistant/ask + bearer token
    API->>Sec: Validate token, role, and company scope
    Sec-->>API: Authorized user context
    API->>Model: Question + bounded conversation history + search tool
    Model->>API: Request search_sales_orders(filters)
    API->>DB: Query filters AND authorized company codes, limit 20
    DB-->>API: Matching rows + has_more
    API->>Model: Tool result (authorized rows only)
    Model-->>API: Natural-language answer
    API-->>UI: Answer + source order IDs
    UI-->>User: Render answer and sources
```

The model does not query the database directly. The backend owns the tool implementation,
validates tool arguments, enforces company scope again in SQL, caps result size, and
returns selected order fields. In Ollama mode inference is local to the Windows machine
and the configured model. In Vertex AI mode the selected authorized tool results are
sent to the cloud provider.

## 9. Frontend behavior

- Search is debounced by 300 ms and matches order/customer IDs through the API.
- Filters include company code, status, customer ID, inclusive order dates, and currency.
- The order grid displays order/source, company, customer, status, dates, amount, and
  last-synced timestamp.
- Columns can be reordered by drag-and-drop or move-left/move-right controls.
- Pagination uses the backend's opaque cursor.
- The light/dark theme is saved in browser local storage.
- The assistant panel stores a bounded conversation in component memory; it is not
  persisted to a server-side chat database.

## 10. Runtime profiles and configuration

### Base services and local ports

| Service | Local URL / port | Notes |
|---|---|---|
| Frontend | `http://localhost:5174` | React/Vite container. |
| Backend | `http://localhost:8001` | FastAPI; interactive docs at `/docs`. |
| Keycloak | `http://localhost:8080` | Local development realm. |
| PostgreSQL | `localhost:55432` | Database `sap_poc`; host port is configurable. |
| Ollama, native profile | `http://localhost:11434` on Windows | Backend reaches it through `host.docker.internal`. |

The ports above follow `.env.example`; environment overrides can change the host ports.

### Windows-native Ollama GPU profile

This is the recommended profile for the current Windows/NVIDIA development environment.
Ollama runs on Windows; the backend remains in Docker and calls
`http://host.docker.internal:11434`. The default model is `qwen2.5:3b`, configurable
through `OLLAMA_MODEL`. With a supported NVIDIA driver, `ollama ps` reports whether a
model is using GPU, CPU, or a mix.

Start from the repository root after installing and starting native Ollama, downloading
the model, and restricting the unauthenticated Ollama API to trusted/private access:

```powershell
docker compose -f compose.yaml -f compose.ollama-native.yaml up --build -d
```

Do not also expose the native Ollama API to public networks. The backend container's
host-gateway route is the intended caller; the browser talks only to FastAPI.

### Ollama-in-Docker profile

An alternate profile runs Ollama in a container and stores downloaded models in the
`ollama_data` Docker volume:

```powershell
docker compose -f compose.yaml -f compose.ollama.yaml up --build -d
docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama pull qwen2.5:3b
```

This Compose overlay does not configure GPU passthrough. Without additional GPU
configuration it is a CPU inference profile.

### Vertex AI profile

The base Compose configuration defaults to `ASSISTANT_PROVIDER=vertex_ai`. Set a GCP
project, region/model, and backend Application Default Credentials, then mount the
credentials read-only with the optional overlay:

```powershell
docker compose -f compose.yaml -f compose.gcp.yaml up --build -d
```

Vertex AI can incur charges and requires appropriate project/API access and billing or
credits. No cloud project or credentials are bundled in this repository. Do not commit
credential files or place secrets in frontend variables.

### Main environment settings

| Setting | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy database connection string. |
| `CORS_ORIGINS` | Allowed browser origin(s). |
| `OIDC_ISSUER_URL`, `OIDC_JWKS_URL`, `OIDC_AUDIENCE` | Backend token verification configuration. |
| `ASSISTANT_PROVIDER` | `vertex_ai` or `ollama`; Compose overlays set the provider for a profile. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Ollama API address and model tag. |
| `VERTEX_AI_PROJECT`, `VERTEX_AI_LOCATION`, `VERTEX_AI_MODEL` | Vertex AI project, region, and model. |
| `GOOGLE_CLOUD_CONFIG_DIR` | Host gcloud ADC directory used by `compose.gcp.yaml`. |
| `API_HOST_PORT`, `FRONTEND_HOST_PORT`, `POSTGRES_HOST_PORT` | Configurable host port mappings. |

Local secrets belong in `.env`, which is ignored by Git. Use a unique local Keycloak
bootstrap password; never commit `.env` or credential JSON.

## 11. Run, sign in, and verify

1. From the repository root, copy `.env.example` to `.env` and set a unique
   `KEYCLOAK_ADMIN_PASSWORD`.
2. Install/start Windows Ollama, pull the model, and configure its private-only network
   access if using the native GPU profile.
3. Start the selected Compose profile with the commands above.
4. In Keycloak's `sap-poc` realm, create an application user, assign a read role such as
   `sales_reader`, and set the `company_codes` user attribute to the allowed codes (for
   example `1000,2000`).
5. Open `http://localhost:5174`, sign in, and verify the displayed company scope.
6. Browse/filter orders. Open the assistant panel to ask a read-only question.
7. Confirm native GPU use with `ollama ps` after a model request.

Useful checks:

```powershell
docker compose -f compose.yaml -f compose.ollama-native.yaml ps
Invoke-WebRequest http://localhost:8001/api/v1/health/live
ollama ps
```

The REST API can also be explored at `http://localhost:8001/docs`.

## 12. Testing and validation

- Backend tests use Pytest and an in-memory SQLite database. They cover authentication,
  role requirements, company-code isolation, order filters, cursor pagination, and the
  assistant's scoped search/tool flow.
- Frontend production build runs `tsc -b` followed by `vite build`.
- The frontend package defines a Vitest script, but there are currently no frontend test
  files.
- The Vertex AI live-call path requires real GCP configuration; offline test results do
  not constitute a live Vertex call.

## 13. Current limitations and next steps

- Replace synthetic seed data with an approved SAP integration and synchronization
  strategy; no SAP connector is implemented.
- Add database migrations and define an operational backup/restore strategy.
- Add production-grade identity/session handling, HTTPS, secret management, audit
  logging, monitoring, rate limits, and deployment controls before handling sensitive
  data.
- Evaluate assistant answer quality and exact-count/reporting needs. The current tool is
  deliberately bounded to 20 rows per search and does not provide an aggregate-count
  query.
- Add user-visible persistence only if conversation retention is required; chat history
  is currently browser component state.
- Measure performance at realistic order volumes and concurrency before choosing
  indexes, caching, or service decomposition.

## 14. Architecture decisions

The accepted decisions are recorded in:

- [ADR-001: Modular Monolith](adr/ADR-001-modular-monolith.md)
- [ADR-002: OIDC Authentication and Company-Code Authorization](adr/ADR-002-authentication.md)
