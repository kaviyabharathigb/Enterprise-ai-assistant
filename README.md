# KAIRA — Intelligent Technology

KAIRA represents Kai (inspired by Kaviya) and Ra (radiance, intelligence, and innovation): intelligent technology that simplifies complex work. This operations assistant combines a FastAPI service, Gemini chat, PostgreSQL persistence, Chroma retrieval, a React dashboard, a real FastMCP server/client, incident investigation, and approval-gated support ticket creation. All included company records are synthetic.

For a clear explanation of the project’s purpose, users, workflows, architecture, technologies, and demo limitations, see [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).

## Architecture

```mermaid
flowchart LR
    Browser[React dashboard] -->|same-origin API| API[FastAPI]
    API --> Auth[JWT authentication and roles]
    API --> Chat[Chat and incident services]
    Chat --> Gemini[Gemini API]
    Chat --> RAG[Retrieval service]
    RAG --> Chroma[(Persistent Chroma index)]
    RAG --> Postgres[(PostgreSQL metadata and records)]
    API --> Agent[Bounded agent workflow]
    Agent --> MCP[FastMCP client]
    MCP --> MCPServer[FastMCP operations server]
    MCPServer --> Postgres
    MCPServer --> RAG
    Agent --> Approval[Human approval queue]
    Approval --> Audit[Audit log and support tickets]
```

The incident agent uses a fixed four-step plan: check the synthetic health feed, read recent incidents, search internal runbooks, then prepare a ticket request. The ticket remains pending until an administrator approves it. The agent records each MCP tool call and does not claim that a service recovered without verification.

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI agent route
    participant Client as FastMCP client
    participant MCP as FastMCP server
    participant DB as PostgreSQL / Chroma
    User->>API: Investigate payment failures
    API->>Client: Start fixed bounded plan
    Client->>MCP: check_api_health
    MCP->>DB: Read synthetic incident feed
    Client->>MCP: get_recent_incidents
    MCP->>DB: Read recent incidents
    Client->>MCP: search_internal_documents
    MCP->>DB: Retrieve indexed passages
    Client->>MCP: prepare_support_ticket
    MCP->>DB: Store pending approval and audit event
    API-->>User: Findings, tool trace, pending approval ID
    User->>API: Administrator approves
    API->>DB: Create ticket and record audit event
    API-->>User: Ticket ID and executed status
```

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : contains
    INCIDENTS ||--o{ SUPPORT_TICKETS : informs
    AGENT_RUNS ||--o{ TOOL_EXECUTIONS : records
    AGENT_RUNS ||--o{ APPROVALS : proposes
    USERS ||--o{ AGENT_RUNS : owns
    APPROVALS ||--o{ AUDIT_LOGS : records
    USERS { uuid id PK; string email; string role }
    CONVERSATIONS { uuid id PK; uuid owner_id FK; string title }
    MESSAGES { uuid id PK; uuid conversation_id FK; string role; text content }
    DOCUMENTS { uuid id PK; string filename; string status }
    DOCUMENT_CHUNKS { uuid id PK; uuid document_id FK; int chunk_index; text content }
    INCIDENTS { uuid id PK; string severity; string status; json hypotheses }
    AGENT_RUNS { uuid id PK; uuid owner_id FK; string status; json plan }
    TOOL_EXECUTIONS { uuid id PK; uuid agent_run_id FK; string tool_name; string status }
    APPROVALS { uuid id PK; uuid agent_run_id FK; string action; string status }
    SUPPORT_TICKETS { uuid id PK; uuid incident_id FK; string priority; string status }
    AUDIT_LOGS { uuid id PK; string actor; string action; json details }
```

## Current capabilities

- Gemini multi-turn chat with saved PostgreSQL conversations and document citations.
- PDF, TXT, and Markdown ingestion, local embeddings, semantic search, and source excerpts.
- Incident investigation that separates reported facts from possible causes and includes retrieved runbook excerpts.
- FastMCP tools for health, incidents, document search, tickets, projects, tasks, and incident reports; the server also provides an operations catalog resource and an investigation prompt.
- Actual MCP client/server communication over FastMCP’s in-memory transport inside agent runs and Streamable HTTP for standalone clients.
- Bounded agent runs with persisted plans and tool traces. Support ticket creation waits for human approval.
- PostgreSQL approvals, support tickets, audit events, AI request outcomes, and synthetic project data.
- JWT authentication, scrypt password hashes, administrator and standard-user roles, per-user conversation/agent-run ownership, admin account management, and an optional local-development bypass.
- Admin dashboard for overview, incident investigation, agent runs, MCP tools, approvals, analytics, knowledge base, and account settings; includes a light/dark toggle.
- PostgreSQL and Chroma readiness check, API request limits, security headers, CI checks, and Docker Compose files.
- A small synthetic retrieval evaluation dataset and an API/UI action for precision@k and recall@k.

## Local development

For a no-cost portfolio deployment, see [FREE_DEMO_DEPLOYMENT.md](FREE_DEMO_DEPLOYMENT.md).

Use Python 3.11+, Node.js 22+, and PostgreSQL. Keep the existing private `.env` file; create it from `.env.example` only if it does not exist. Set `GEMINI_API_KEY` and `DATABASE_URL` privately, and URL-encode special characters in the database password embedded in the URL.

From the project root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --env-file .env
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal. The Vite proxy forwards `/api` requests to FastAPI on port 8000. API documentation is at `http://127.0.0.1:8000/docs`, liveness is `/api/v1/health`, and dependency readiness is `/api/v1/health/ready`.

Local development defaults to `AUTH_REQUIRED=false` to preserve the single-developer workflow. The local bypass has administrator privileges and must not be used on a network-facing deployment.

## Authentication and users

Production requires `APP_ENV=production`, `AUTH_REQUIRED=true`, and a random `JWT_SECRET_KEY` of at least 32 characters. Generate one privately, for example with `python -c "import secrets; print(secrets.token_urlsafe(48))"`, then put it in `.env`. Access tokens expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 60).

Create the first administrator only after database migrations have run. Set `BOOTSTRAP_ADMIN_EMAIL` and a private `BOOTSTRAP_ADMIN_PASSWORD` with at least 12 characters, then run:

```powershell
python -m app.services.bootstrap_admin
```

Administrators can create and deactivate accounts and change roles in **Settings**. A user cannot change their own administrator role, and the final active administrator cannot be removed. Passwords are one-way scrypt hashes; the API does not return passwords.

## Docker Compose

Docker Compose uses its own PostgreSQL service. It does not use the local `DATABASE_URL` that points at `127.0.0.1`. Before starting Compose, configure these private `.env` values:

- `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` for the container database.
- `DATABASE_URL_DOCKER` with host `db` and the URL-encoded form of that same database password.
- A real random `JWT_SECRET_KEY`, `GEMINI_API_KEY`, `BOOTSTRAP_ADMIN_EMAIL`, and `BOOTSTRAP_ADMIN_PASSWORD`.

Then run:

```powershell
docker compose up --build -d
docker compose run --rm api python -m app.services.bootstrap_admin
```

Open `http://127.0.0.1:8080`. The frontend is bound to localhost; PostgreSQL is not published to the host. The optional MCP endpoint is bound to `http://127.0.0.1:8001/mcp`. Its standalone local HTTP mode does not enable OAuth, so keep that loopback-only and put an authenticated gateway in front of it before remote access. The MCP server and API share a local Chroma volume; run one API and one MCP process for this demo deployment. For horizontal scaling, move Chroma to a deployment architecture designed for concurrent replicas.

The first document ingestion downloads Chroma's embedding model into the persistent `embedding_cache` volume. The first download needs network access. Document vectors are kept in the `chroma_data` volume; relational metadata and records are in `postgres_data`.

Stop the stack with `docker compose down`. `docker compose down -v` also deletes the PostgreSQL and vector data volumes.

## HTTP API

### Workspace

- `POST /api/v1/chat`
- `GET|POST /api/v1/conversations`
- `GET|DELETE /api/v1/conversations/{id}`
- `POST /api/v1/documents/upload`, `GET /api/v1/documents`, `POST /api/v1/documents/search`, `DELETE /api/v1/documents/{id}`
- `POST /api/v1/incidents/investigate`, `GET /api/v1/incidents`, `GET /api/v1/incidents/{id}/report`

### MCP, agents, and approvals

- `GET /api/v1/mcp/tools`, `POST /api/v1/mcp/call`
- `POST /api/v1/agents/run`, `GET /api/v1/agents/{id}`
- `GET /api/v1/approvals`, `POST /api/v1/approvals/{id}/approve`, `POST /api/v1/approvals/{id}/reject`
- `GET /api/v1/tickets`, `GET /api/v1/audit`

### Authentication and monitoring

- `GET /api/v1/auth/status`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- `GET|POST /api/v1/auth/users`, `PATCH /api/v1/auth/users/{id}` (administrator only)
- `GET /api/v1/analytics/overview`, `POST /api/v1/analytics/evaluate`
- `GET /api/v1/health`, `GET /api/v1/health/ready`

Swagger UI lists request and response schemas at `/docs`.

## MCP standalone usage

Run a local stdio server for an MCP host:

```powershell
python -m app.integrations.mcp.server
```

Or run Streamable HTTP on loopback for the MCP Inspector or a local client:

```powershell
python -m app.integrations.mcp.server --http
```

The server URL is `http://127.0.0.1:8001/mcp`. The tool `prepare_support_ticket` only creates a pending approval; the server has no tool that bypasses the approval API.

## Checks

```powershell
python -m pytest -q
cd frontend
npm run build
```

The backend suite covers Gemini request construction, API behavior, RAG chunking and ingestion, FastMCP client/server calls, agent bounds and tool records, approval execution/rejection, password hashing, JWT validation, roles, and ownership filtering.

## Evaluation and limitations

`data/evaluation_dataset/retrieval_cases.json` is a small synthetic retrieval set. The evaluation endpoint reports document-level precision@k and recall@k. These scores do not evaluate answer groundedness, model cost, or quality; review generated answers manually. The current Gemini adapter does not report token counts, so cost is not estimated. Analytics currently show persisted request outcomes, tool duration/success, and operations counts.

The health and incident tools read synthetic demo records rather than probing a real company API. The agent's plan is bounded and explicit; it does not let Gemini invent tool names or run arbitrary code. Only support-ticket creation currently has an implemented approval action. The document library is organization-wide, with upload and delete restricted to administrators; conversations and agent runs are private to their owner.

Remaining production work includes connecting a real identity provider/OAuth for remote MCP, shared/distributed rate limiting, background ingestion and task queues, chat streaming, user feedback and quality review, richer time-series charts and retention policies, per-user/tenant document collections, external incident/ticket integrations, TLS termination/secrets management for a chosen host, and deployment-specific monitoring/evaluation thresholds. The included Compose files are a reproducible single-host demonstration setup, not a hardened multi-tenant SaaS deployment.
