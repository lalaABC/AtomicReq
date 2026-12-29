<div align="center">

# AtomicReq

**面向软件开发企业与研发团队的 AI 协作需求与交付平台**

将原始需求转化为结构化的原子功能清单、脑图与流程图、可交互原型、核定工时与标准 Word/Excel 交付文档，并将可复用成果持续沉淀为团队标准资产库。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.124+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)

[简体中文](README.md) · [English](README_EN.md)

</div>

---

## 产品预览

| 产品全景概览 | 智能需求装配与清单矩阵 |
| :---: | :---: |
| [![产品全景概览](assets/showcase/01-product-overview.png)](assets/showcase/01-product-overview.png)<br/>一体化项目工作台与多租户独立空间 | [![智能需求装配与清单矩阵](assets/showcase/02-ai-assembly-scope.png)](assets/showcase/02-ai-assembly-scope.png)<br/>AI 对话澄清起盘、类 Excel 清单与五岗位工时核算 |
| **实时结构导图与双版本需求文档** | **多端专职原型生成** |
| [![实时结构导图与双版本需求文档](assets/showcase/03-mindmap-and-doc.png)](assets/showcase/03-mindmap-and-doc.png)<br/>功能导图同源联动，双口径文档与流程图自动成文 | [![多端专职原型生成](assets/showcase/04-multi-end-prototypes.png)](assets/showcase/04-multi-end-prototypes.png)<br/>PC 管理后台、移动端宫格与数据大屏分端并行生成 |
| **三层标准资产体系与 ROI 闭环** | **智能体治理与企业级定稿审计** |
| [![三层标准资产体系与 ROI 闭环](assets/showcase/05-assets-and-roi-loop.png)](assets/showcase/05-assets-and-roi-loop.png)<br/>方案裁剪、规则流程分库与复用收益测算 | [![智能体治理与企业级定稿审计](assets/showcase/06-agent-hub-and-governance.png)](assets/showcase/06-agent-hub-and-governance.png)<br/>9 节点智能体可视化配置、锁版门禁与审计留痕 |

---

## 核心能力

- **原子化需求建模（Atom / Version / Variant）**：把软件能力拆解为可独立验收、可估算工时的最小业务单元，支持语义化版本、配置变体与基线快照。
- **一体化研发工作台**：在同一个项目中完成 **功能清单 → 结构脑图 → 流程图 → 需求文档 → 页面原型 → 定稿与管理** 全链路协作。
- **AI 专职智能体协作**：内置需求澄清、闭环质检、文档撰写（支持实时 SSE 进度）、原型生成与资产维护智能体，兼容 OpenAI 兼容协议的各类模型服务。
- **标准 Word 模板引擎与轻量预览**：基于 `docxtpl` 支持上传自定义 `.docx` 模板（需求规格说明书、确认书、合同等）、占位符语法校验、流程图 PNG 内嵌，以及前端 `docx-preview` 秒级只读预览。
- **团队级资产沉淀**：项目中的通用功能、规则与流程经审核脱敏后进入团队标准资产库，供后续项目直接复用，减少重复设计。
- **多租户与权限治理**：基于 PostgreSQL 17，支持 Argon2 + JWT 认证、RBAC 角色权限、审计日志及可选的数据库行级安全（RLS）。

---

## 系统架构

```mermaid
flowchart LR
  subgraph Client["前端工作台（apps/web-next）"]
    UI["React 19 + Vite + Astryx"]
    Vis["脑图 / Mermaid 流程图 / docx-preview"]
  end

  subgraph API["后端服务（apps/api）"]
    FastAPI["FastAPI + SQLModel"]
    DocTpl["docxtpl 模板渲染与导出"]
    Jobs["异步任务 / SSE 进度流"]
  end

  subgraph Agents["专职智能体（apps/agents）"]
    Clarify["需求澄清与闭环质检"]
    Writer["需求文档撰写智能体"]
    Proto["原型生成智能体"]
  end

  subgraph Infra["数据与存储"]
    PG[("PostgreSQL 17\n(pg_trgm / tsvector / RLS)")]
    FS[("本地数据卷\ndata/ & var/")]
  end

  UI --> FastAPI
  Vis --> UI
  FastAPI --> PG
  FastAPI --> FS
  FastAPI --> DocTpl
  FastAPI --> Jobs
  Jobs --> Agents
  Agents --> LLM["OpenAI 兼容模型服务"]
```

---

## 目录结构

```text
AtomicReq/
├── apps/
│   ├── api/                 # FastAPI 后端服务、SQLModel 模型、Alembic 迁移、pytest 测试
│   ├── web-next/            # React 19 + Vite + Astryx 前端工作台
│   └── agents/              # Node.js 专职 AI 智能体（澄清、质检、文档、原型、资产维护）
├── scripts/                 # 数据库启动、静态校验与仓库护栏脚本
├── .github/workflows/       # GitHub Actions CI（lint / typecheck / ui-guard / gitleaks / semgrep）
├── .semgrep/rules/          # 自定义代码安全与架构规则
├── GLOSSARY.md              # 领域术语词汇表
├── .env.example             # 环境变量配置模板
└── LICENSE                  # MIT 开源协议
```

---

## 技术栈

| 层级 | 技术选型 |
|---|---|
| 前端 | React 19、TypeScript、Vite、TanStack Query、Astryx Design、Mermaid、Markmap、`docx-preview` |
| 后端 | Python 3.12、FastAPI、SQLModel、Alembic、`psycopg3`、`docxtpl`、`openpyxl` |
| 智能体 | Node.js 22+、OpenAI 兼容网关 |
| 数据库 | PostgreSQL 17（支持 `pg_trgm` 全文检索与可选 RLS 多租户隔离） |
| 工程质量 | Ruff、Pyright、Biome、TypeScript、Semgrep、Gitleaks、Lefthook、GitHub Actions |

---

## 快速开始（本地开发）

### 环境要求

- **Python** `3.12`（推荐使用 [`uv`](https://docs.astral.sh/uv/)）
- **Node.js** `22+`
- **Docker**（用于一键启动 PostgreSQL 17，或使用你自己的 PostgreSQL 17 实例）

### 1. 克隆仓库并配置环境变量

```bash
git clone https://github.com/lalaABC/AtomicReq.git
cd AtomicReq
cp .env.example .env
```

按需修改 `.env` 中的关键字段：

```bash
# 必填：生产环境必须替换为随机强密钥
# python3 -c "import secrets; print(secrets.token_urlsafe(48))"
SECRET_KEY=change-me-in-env
FIRST_SUPERUSER=admin@example.com
FIRST_SUPERUSER_PASSWORD=change-me-in-env
CORPUS_ROOT=/path/to/your/corpus
```

### 2. 启动 PostgreSQL 17

```bash
sh scripts/pg_up.sh
```

该脚本会自动创建并启动 `atomicreq` 主库与 `atomicreq_test` 测试库（默认端口 `5434`）。

### 3. 安装依赖

```bash
uv sync
npm ci --ignore-scripts
npm ci --prefix apps/web-next
npm ci --prefix apps/agents
```

### 4. 启动前后端开发服务

打开两个终端分别运行：

```bash
# 终端 1：启动后端 API（默认 http://127.0.0.1:8000）
cd apps/api
uv run uvicorn app.main:app --reload --port 8000
```

```bash
# 终端 2：启动前端工作台（默认 http://127.0.0.1:5180）
cd apps/web-next
npm run dev
```

启动完成后打开浏览器访问 `http://127.0.0.1:5180/`，在系统左下角菜单进入 **智能体中心** 配置你的模型供应商与 API 密钥，即可开始使用全部 AI 能力。

---

## 生产部署建议

1. **构建前端静态资源**：
   ```bash
   cd apps/web-next && npm run build
   ```
   产物输出至 `apps/web-next/dist/`，可使用 Nginx / Caddy 托管静态文件，并将 `/api/` 反向代理至后端服务。
2. **启动后端服务**：
   ```bash
   cd apps/api
   uv run alembic upgrade head
   uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
   ```
3. **关键安全配置**（详见 [SECURITY.md](SECURITY.md)）：
   - 设置 `ENVIRONMENT=production`、`LOCAL_DEMO_ADMIN=false`；
   - 替换强随机 `SECRET_KEY`、`FIRST_SUPERUSER_PASSWORD` 与数据库密码；
   - 定期备份 PostgreSQL 数据库及 `data/`（模型配置、提示词版本、自定义 Word 模板）目录；
   - 多租户部署建议创建非超级用户数据库角色并开启 `RLS_ENABLED=true`。

---

## 质量检查与测试

```bash
# 后端检查与测试
uv run ruff check apps/api
uv run ruff format --check apps/api
uv run pyright
cd apps/api && uv run pytest

# 前端与智能体检查
npx biome check apps/web-next apps/agents
cd apps/web-next && npx tsc -p tsconfig.app.json --noEmit && npm run lint:ui
cd apps/agents && npx tsc --noEmit

# 仓库级安全与规则检查
gitleaks detect --source . --no-banner
semgrep scan --config .semgrep/rules --error
```

---

## 常用文档

- [领域词汇表（GLOSSARY.md）](GLOSSARY.md)
- [贡献指南（CONTRIBUTING.md）](CONTRIBUTING.md)
- [安全策略（SECURITY.md）](SECURITY.md)
- [更新日志（CHANGELOG.md）](CHANGELOG.md)

---

## 贡献者

感谢每一位为 AtomicReq 做出贡献的开发者。

<a href="https://github.com/lalaABC/AtomicReq/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=lalaABC/AtomicReq" alt="贡献者列表" />
</a>

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
