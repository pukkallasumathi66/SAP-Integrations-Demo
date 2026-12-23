# AI-Native SAP POC

Local implementation of the first sprint: synthetic sales orders, a FastAPI/PostgreSQL API,
and a React/TypeScript table.

See the [architecture and technical design](docs/architecture.md) for the system diagrams,
APIs, authentication, data model, technology stack, AI provider profiles, and current
limitations.

Architecture deliverables:

- [PowerPoint presentation](docs/SAP-Sales-Orders-POC-Architecture.pptx)
- [Architecture diagram (SVG)](docs/architecture-diagram.svg)

## Start

```powershell
Copy-Item .env.example .env
# Replace KEYCLOAK_ADMIN_PASSWORD in .env with a unique local password.
docker compose up --build
```

- UI: http://localhost:5174
- API docs: http://localhost:8001/docs
- Keycloak admin: http://localhost:8080
- Database: `localhost:55432`, database `sap_poc`, user `sap`, password `sap`

For local sign-in, open the Keycloak admin console, select the `sap-poc` realm, create a
user, assign the `sales_reader` realm role, and set the user's `company_codes` attribute
to a comma-separated scope such as `1000,2000`. The React app uses OIDC Authorization Code
with PKCE; FastAPI validates access-token signatures and enforces role and company-code scope.
Tokens stay in the Keycloak JS runtime memory. For sensitive production data, prefer a BFF
with server-held tokens and secure HttpOnly cookies; do not expose this POC's SPA/API flow or
reuse its local Keycloak configuration in production.

## AI sales assistant

The app includes a read-only assistant for natural-language sales-order questions. It uses
Google Vertex AI Gemini and a server-side `search_sales_orders` tool. The tool always filters
against the signed-in user's company-code scope and returns at most 20 rows per call. The
assistant cannot create or change orders. Only the matching authorized order data is sent to
Vertex AI; do not connect production or confidential SAP data without your organization's
approval. Vertex AI usage may incur charges.

The assistant remains unavailable until Vertex AI is configured; the rest of the app works
without GCP credentials. To enable it:

1. Create a Google Cloud project, attach billing, and enable the Vertex AI API
   (`aiplatform.googleapis.com`).
2. Grant the account used by Application Default Credentials the
   `roles/aiplatform.user` role and `roles/serviceusage.serviceUsageConsumer`.
3. Install the Google Cloud CLI and run `gcloud auth application-default login`.
4. In `.env`, set `VERTEX_AI_PROJECT` to the project ID, `VERTEX_AI_LOCATION` to a supported
   region such as `us-central1`, and `GOOGLE_CLOUD_CONFIG_DIR` to the host `gcloud` config
   directory containing `application_default_credentials.json` (on Windows, commonly
   `C:\Users\<you>\AppData\Roaming\gcloud`).
5. Start with the GCP credentials overlay:

   ```powershell
   docker compose -f compose.yaml -f compose.gcp.yaml up --build -d
   ```

The model defaults to `gemini-2.5-flash`; override `VERTEX_AI_MODEL` in `.env` if needed.
Set a GCP budget and review Vertex AI data handling before using non-synthetic records.

### Run the assistant locally with Ollama

For a local model without GCP credentials, Docker Compose can run Ollama alongside the
backend. The Ollama API is available only on the Compose network, and downloaded models
persist in the `ollama_data` volume.

1. Start the stack with the Ollama overlay:

   ```powershell
   docker compose -f compose.yaml -f compose.ollama.yaml up --build -d
   ```

2. Download the default model (this may take a few minutes and several GB of disk space):

   ```powershell
   docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama pull qwen2.5:3b
   ```

   To choose another Ollama model, set `OLLAMA_MODEL` in `.env` before starting the stack
   and use the same name in the pull command.

3. Sign in to the app and ask a sales-order question. The assistant still uses the
   authenticated, read-only order-search tool and company-code scope. Model performance
   depends on available CPU/RAM; use only synthetic data unless local-model data handling
   has been reviewed for your use case.

The Ollama overlay does not publish its API port to the host. The default Compose stack
continues to use Vertex AI configuration.

### Use Windows Ollama with an NVIDIA GPU

Ollama's Windows application supports NVIDIA GPUs. This option runs the model on the
Windows host and lets the Dockerized backend call its API; it avoids Docker GPU passthrough.

1. Install Ollama for Windows from [ollama.com/download/windows](https://ollama.com/download/windows).
2. In PowerShell, download the configured model and verify it runs locally:

   ```powershell
   ollama pull qwen2.5:3b
   ollama run qwen2.5:3b "Reply with one short sentence."
   ollama ps
   ```

   After a run, `ollama ps` should show GPU usage in its `PROCESSOR` column.
3. The backend container must reach the host Ollama API. In Windows user environment
   variables, set `OLLAMA_HOST` to `0.0.0.0:11434`, then quit and relaunch Ollama from
   the system tray. Ollama's API has no authentication; this bind address listens on
   network interfaces. Do not allow access on public networks. If you cannot restrict
   access with Windows Firewall, use the Docker/WSL GPU route instead.
4. From the repository root, stop the old container-based Ollama service:

   ```powershell
   docker compose -f compose.yaml -f compose.ollama.yaml stop ollama
   ```

5. Start the app using the native-host overlay:

   ```powershell
   docker compose -f compose.yaml -f compose.ollama-native.yaml up --build -d
   ```

The backend connects to `http://host.docker.internal:11434`; model data is stored by
Windows Ollama rather than the Compose volume. The browser never connects directly to
Ollama.

The host ports default to `55432` (PostgreSQL), `8001` (API), and `5174` (UI) to avoid
colliding with common local development ports. Override `POSTGRES_HOST_PORT`,
`API_HOST_PORT`, or `FRONTEND_HOST_PORT` in `.env` if needed.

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

The seed script creates 10,000 repeatable synthetic orders. SAP synchronization, exports,
and 1M-order performance testing remain pending.
