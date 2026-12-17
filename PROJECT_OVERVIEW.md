# KAIRA — Enterprise AI Operations Copilot

KAIRA is a portfolio demonstration of an AI assistant for internal operations work. It brings conversational AI, company-document search, incident investigation, and approval-based support actions together in one workspace.

The name **KAIRA** represents Kai, inspired by Kaviya, and Ra, representing radiance, intelligence, and innovation. The idea behind the project is to make complex work easier to understand and act on.

## The problem KAIRA explores

In a typical support or operations workflow, useful information can be spread across runbooks, incident notes, project updates, and ticketing systems. A person may have to search each source, piece together what happened, and then prepare a follow-up action.

KAIRA demonstrates how an AI assistant can help by:

- Answering questions in a chat workspace.
- Finding relevant passages in uploaded internal documents.
- Bringing incident and runbook context together for an investigation.
- Preparing a support action and leaving the final decision to a human approver.

KAIRA is designed to assist people. Its agent workflow is bounded, records the tools it calls, and does not bypass the approval step for support-ticket creation.

## Who could use a system like this?

The workflows are relevant to:

- **IT operations teams** investigating service problems and checking runbooks.
- **Help-desk and support teams** looking for internal answers and preparing ticket details.
- **Knowledge managers** organizing policies, technical notes, and operational guides for search.
- **Operations leads** reviewing incidents, tasks, approvals, and audit history.
- **Developers learning AI application patterns** such as RAG, MCP tools, API design, and human approval.

These are potential users of this kind of system. The current KAIRA project is a demo and does not connect to a real company’s service monitoring, identity provider, or ticket platform.

## How a typical workflow works

### 1. Ask a question

A signed-in user asks KAIRA a question. The React client sends it to the FastAPI backend, which validates the request and uses Gemini to draft a response. Conversations are stored in PostgreSQL and associated with their owner.

### 2. Search internal documents

An administrator uploads a PDF, text, or Markdown document. KAIRA extracts its text, splits it into chunks, and creates vector embeddings. When a user asks a knowledge-base question, KAIRA searches for relevant chunks and returns excerpts with document citations to help the user review the source.

### 3. Investigate an incident

The incident workflow follows a fixed plan: check the synthetic service-health feed, read recent incidents, search internal runbooks, and prepare a support-ticket request. The agent records its plan and tool calls. The included operational records are fictional demonstration data.

### 4. Review before action

Preparing a ticket creates a pending approval. An administrator can approve or reject it. Approval actions and related events are recorded for audit. This keeps the demo’s action flow reviewable rather than letting the model silently perform the final action.

## Main capabilities

- Gemini-backed multi-turn chat and saved conversations.
- Document upload, text extraction, chunking, semantic retrieval, and source excerpts.
- Incident investigation using synthetic incident and service-health records.
- MCP tools for document search, incidents, tickets, projects, and tasks.
- Bounded agent runs with saved plans and tool-execution traces.
- Approval and rejection flow for prepared support tickets.
- Administrator and standard-user roles, user management, and conversation ownership.
- Operations overview, analytics, audit records, and a small retrieval-evaluation dataset.

## Technology and what each part does

| Technology | Role in KAIRA |
| --- | --- |
| **React + Vite** | Builds the interactive browser workspace and production frontend assets. |
| **Python + FastAPI** | Serves the application API, validates requests, and coordinates chat, retrieval, and operations workflows. |
| **Pydantic** | Defines and validates API request, response, and configuration data. |
| **Gemini API** | Generates assistant responses from user questions and available context. |
| **PostgreSQL** | Persists users, conversations, documents and chunks, incidents, agent runs, approvals, tickets, and audit records. |
| **SQLAlchemy + Alembic** | Maps Python objects to database tables and applies versioned schema migrations. |
| **Chroma** | Provides persistent local vector search for the Docker-based development setup. |
| **pgvector** | Stores and searches document embeddings inside PostgreSQL for the hosted demo setup. |
| **FastMCP** | Defines tools and resources that the bounded operations workflow can discover and call through MCP. |
| **Docker Compose** | Runs the local frontend, API, PostgreSQL database, and MCP service together. |
| **GitHub** | Stores the source code and deployment configuration. |

## Architecture at a glance

```mermaid
flowchart LR
    User[User in browser] --> UI[React + Vite]
    UI --> API[FastAPI]
    API --> Auth[JWT authentication and roles]
    API --> Chat[Chat and incident workflows]
    Chat --> Gemini[Gemini API]
    Chat --> RAG[Document retrieval]
    RAG --> Local[(Chroma for local setup)]
    RAG --> Hosted[(pgvector for hosted setup)]
    API --> DB[(PostgreSQL application data)]
    Chat --> Agent[Bounded operations agent]
    Agent --> MCP[FastMCP tools]
    Agent --> Approval[Human approval]
    Approval --> DB
```

For local development, Docker Compose runs PostgreSQL and Chroma. The free-demo hosting plan uses Firebase Hosting for the static React site, Render for FastAPI, and Supabase PostgreSQL with pgvector. The Gemini API is called by the backend; its key must never be placed in the browser bundle.

## Security and demo boundaries

- Authentication uses signed JWTs, password hashing, roles, and ownership checks for user conversations and agent runs.
- Secrets such as the Gemini key, database URL, and JWT signing secret belong in private environment settings, never in GitHub or frontend code.
- The included incident, service-health, project, and task data is synthetic. Use sample documents only; do not upload confidential company information to the public demo.
- The project demonstrates application patterns, but is not a hardened production service. A production rollout would need a real identity provider, stronger shared rate limiting, operational monitoring, and integrations with authorized company systems.

## Deployment status and free-tier notes

The React frontend is published at [enterprise-ai-assistant-e8b4f.web.app](https://enterprise-ai-assistant-e8b4f.web.app). The FastAPI service is hosted separately on Render and uses Supabase for PostgreSQL. The current public browser-to-API connection is still being finalized: the backend must return the correct CORS headers for Firebase Hosting before login and other API-backed UI features work from the public site.

The demo is configured around free-tier services, not a promise of unlimited or permanent zero-cost hosting. Free plans have quotas and availability limits: Render can sleep when idle, Supabase can pause after inactivity, Firebase Hosting has usage quotas, and Gemini access depends on free-tier eligibility and model quotas. Check each provider’s current plan and usage before sharing the demo widely.

## Repository and setup

- **Source:** [GitHub repository](https://github.com/kaviyabharathigb/Enterprise-ai-assistant)
- **Free demo deployment guide:** [FREE_DEMO_DEPLOYMENT.md](FREE_DEMO_DEPLOYMENT.md)
- **Local setup and API reference:** [README.md](README.md)

