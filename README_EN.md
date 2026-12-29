<div align="center">

# AtomicReq

**An AI-Assisted Engineering Workspace for Software Development Teams**

Turn raw software requirements into structured atomic specifications, mind maps, flowcharts, interactive prototypes, reviewed effort estimates, and standard Word/Excel deliverables — while continuously building a reusable team asset library.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.124+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)

[简体中文](README.md) · [English](README_EN.md)

</div>

---

## Product Showcase

| Product Overview | AI Requirement Assembly & Scope Matrix |
| :---: | :---: |
| [![Product Overview](assets/showcase/01-product-overview.png)](assets/showcase/01-product-overview.png)<br/>Unified project workspace with multi-tenant isolation | [![AI Requirement Assembly & Scope Matrix](assets/showcase/02-ai-assembly-scope.png)](assets/showcase/02-ai-assembly-scope.png)<br/>Guided AI clarification, spreadsheet-style scope editing & 5-role effort estimation |
| **Live Mind Map & Dual-Audience Specs** | **Multi-End Interactive Prototypes** |
| [![Live Mind Map & Dual-Audience Specs](assets/showcase/03-mindmap-and-doc.png)](assets/showcase/03-mindmap-and-doc.png)<br/>Synced structural mind maps with auto-generated client & review Word specs | [![Multi-End Interactive Prototypes](assets/showcase/04-multi-end-prototypes.png)](assets/showcase/04-multi-end-prototypes.png)<br/>Specialized agents for PC admin, mobile grid & dashboard prototypes |
| **Three-Tier Asset Library & ROI Loop** | **Agent Hub & Sign-Off Governance** |
| [![Three-Tier Asset Library & ROI Loop](assets/showcase/05-assets-and-roi-loop.png)](assets/showcase/05-assets-and-roi-loop.png)<br/>Solution tailoring, separated rules/workflows & reuse ROI tracking | [![Agent Hub & Sign-Off Governance](assets/showcase/06-agent-hub-and-governance.png)](assets/showcase/06-agent-hub-and-governance.png)<br/>9-agent pipeline configuration, snapshot lock gates & full audit trails |

---

## Key Features

- **Atomic Requirement Modeling (Atom / Version / Variant)**: Break software capabilities down into verifiable, estimable units with semantic versioning, configurable variants, and frozen baselines.
- **Unified Engineering Workspace**: Move seamlessly from **scope list → mind map → flowchart → requirement docs → interactive prototype → review & sign-off** inside one workspace.
- **Specialized AI Agents**: Built-in Node.js agents for requirement clarification, closure quality checks, specification writing (with live SSE progress), prototype generation, and asset maintenance — compatible with any OpenAI-compatible model endpoint.
- **Custom Word Template Engine & Instant Preview**: Built on `docxtpl` to upload custom `.docx` templates (SRS, confirmation sheets, contracts, etc.), validate Jinja2 placeholders, embed Mermaid flowchart PNGs, and preview documents in-browser with lightweight `docx-preview`.
- **Reusable Asset Library**: Promote sanitized, approved project features, rules, and workflows into a shared library to accelerate future software projects.
- **Multi-Tenant Security**: Powered by PostgreSQL 17 with Argon2 + JWT authentication, RBAC, audit logs, and optional Row-Level Security (RLS).

---

## Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend Workspace (apps/web-next)"]
    UI["React 19 + Vite + Astryx"]
    Vis["Mind Map / Mermaid / docx-preview"]
  end

  subgraph API["Backend API (apps/api)"]
    FastAPI["FastAPI + SQLModel"]
    DocTpl["docxtpl Rendering & Export"]
    Jobs["Background Jobs / SSE Stream"]
  end

  subgraph Agents["AI Agents (apps/agents)"]
    Clarify["Clarification & Closure Review"]
    Writer["Document Writer Agent"]
    Proto["Prototype Generator Agent"]
  end

  subgraph Infra["Data & Storage"]
    PG[("PostgreSQL 17\n(pg_trgm / tsvector / RLS)")]
    FS[("Local Storage\ndata/ & var/")]
  end

  UI --> FastAPI
  Vis --> UI
  FastAPI --> PG
  FastAPI --> FS
  FastAPI --> DocTpl
  FastAPI --> Jobs
  Jobs --> Agents
  Agents --> LLM["OpenAI-Compatible LLM"]
```

---

## Repository Layout

```text
AtomicReq/
├── apps/
│   ├── api/                 # FastAPI backend, SQLModel schemas, Alembic migrations, pytest
│   ├── web-next/            # React 19 + Vite + Astryx frontend workspace
│   └── agents/              # Specialized Node.js AI agents
├── scripts/                 # Database bootstrap, validation, and repo guard scripts
├── .github/workflows/       # GitHub Actions CI (lint / typecheck / ui-guard / gitleaks / semgrep)
├── .semgrep/rules/          # Custom security and architecture rules
├── GLOSSARY.md              # Canonical domain vocabulary
├── .env.example             # Environment variable template
└── LICENSE                  # MIT License
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite, TanStack Query, Astryx Design, Mermaid, Markmap, `docx-preview` |
| Backend | Python 3.12, FastAPI, SQLModel, Alembic, `psycopg3`, `docxtpl`, `openpyxl` |
| AI Agents | Node.js 22+, OpenAI-compatible API gateways |
| Database | PostgreSQL 17 (`pg_trgm`, `tsvector`, optional RLS) |
| Quality & CI | Ruff, Pyright, Biome, TypeScript, Semgrep, Gitleaks, Lefthook, GitHub Actions |

---

## Quick Start (Local Development)

### Prerequisites

- **Python** `3.12` ([`uv`](https://docs.astral.sh/uv/) recommended)
- **Node.js** `22+`
- **Docker** (to start PostgreSQL 17 quickly, or bring your own PostgreSQL 17 instance)

### 1. Clone & configure environment

```bash
git clone https://github.com/lalaABC/AtomicReq.git
cd AtomicReq
cp .env.example .env
```

Update the required values in `.env`:

```bash
# Generate a strong secret:
# python3 -c "import secrets; print(secrets.token_urlsafe(48))"
SECRET_KEY=change-me-in-env
FIRST_SUPERUSER=admin@example.com
FIRST_SUPERUSER_PASSWORD=change-me-in-env
CORPUS_ROOT=/path/to/your/corpus
```

### 2. Start PostgreSQL 17

```bash
sh scripts/pg_up.sh
```

This creates and starts both the `atomicreq` database and the `atomicreq_test` database (default port `5434`).

### 3. Install dependencies

```bash
uv sync
npm ci --ignore-scripts
npm ci --prefix apps/web-next
npm ci --prefix apps/agents
```

### 4. Start backend & frontend

Run each server in its own terminal:

```bash
# Terminal 1: Backend API (http://127.0.0.1:8000)
cd apps/api
uv run uvicorn app.main:app --reload --port 8000
```

```bash
# Terminal 2: Frontend Workspace (http://127.0.0.1:5180)
cd apps/web-next
npm run dev
```

Open `http://127.0.0.1:5180/`, then configure your LLM provider and API key in **Agent Hub** (via the bottom-left account menu) to enable AI workflows.

---

## Production Deployment

1. **Build the frontend**:
   ```bash
   cd apps/web-next && npm run build
   ```
   Serve `apps/web-next/dist/` with Nginx or Caddy and reverse-proxy `/api/` to the backend service.
2. **Run database migrations & backend API**:
   ```bash
   cd apps/api
   uv run alembic upgrade head
   uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
   ```
3. **Production security checklist** (see [SECURITY.md](SECURITY.md)):
   - Set `ENVIRONMENT=production` and `LOCAL_DEMO_ADMIN=false`.
   - Use strong random values for `SECRET_KEY`, `FIRST_SUPERUSER_PASSWORD`, and database credentials.
   - Back up PostgreSQL and the `data/` directory (model configs, prompt versions, custom `.docx` templates).
   - For multi-tenant deployments, use a non-superuser PostgreSQL role with `RLS_ENABLED=true`.

---

## Testing & Quality Checks

```bash
# Backend
uv run ruff check apps/api
uv run ruff format --check apps/api
uv run pyright
cd apps/api && uv run pytest

# Frontend & Agents
npx biome check apps/web-next apps/agents
cd apps/web-next && npx tsc -p tsconfig.app.json --noEmit && npm run lint:ui
cd apps/agents && npx tsc --noEmit

# Security & repo guards
gitleaks detect --source . --no-banner
semgrep scan --config .semgrep/rules --error
```

---

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) before submitting a pull request.

## Contributors

Thanks to everyone who has contributed to AtomicReq.

<a href="https://github.com/lalaABC/AtomicReq/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=lalaABC/AtomicReq" alt="Contributors" />
</a>

## License

Released under the [MIT License](LICENSE).
