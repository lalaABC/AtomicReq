# AGENTS.md

Project-specific guidance for AI coding agents.

<!-- ASTRYX:START -->
Astryx v0.7.16 · 90+ components
CLI: run every command as `npx @astryxdesign/cli@0.7.16 <cmd>` (shown below as `astryx ...`).

SETUP (once, in app entry e.g. main.tsx) — without these, components render unstyled:
  import "@astryxdesign/core/reset.css";
  import "@astryxdesign/core/astryx.css";

WORKFLOW — start every page from a template, never from scratch:
1. `astryx build "<idea>"` — names the template to scaffold from and the parts it lacks.
2. `astryx template <name> <path>` — scaffold it; keep its frame, gap and padding; replace the content.
3. `astryx template <Block>` for parts it lacks; `astryx component <Name>` to read props before using one.
Changing an existing page? Keep it: skip step 2 and add blocks/components inside its sections.

RULES:
- No <div> — components handle all layout and spacing.
- Read `astryx docs layout` before changing a template's frame.
- Dense data = rows (Table, List/Item), not Card-wrapped lists. Badge = counts only.
- Style with component props first, then tokens (var(--color-*|--spacing-*|--radius-*)). No raw hex/px. No StyleX/Tailwind compiler here — don't use xstyle/utility classes directly. Some templates use StyleX and need a compiler plugin; see `astryx docs styling-overview`.
- THEMES: palettes and custom colors go through the theme, never :root overrides. To make or change a theme (colors, fonts, corners, spacing, a look from a picture), prefer the experimental theme editor over hand-written theme files: `astryx experimental theme editor new <name> --like neutral`, then `editor set <name> <thing> <value>` or `editor how "<what you want>"`; wire it with `astryx theme add <name>`; after each change look at it with `astryx experimental theme editor show <name> --png` and open the PNGs it writes (changes nothing in the app); a theme change is not done until you have looked at the pictures. In code, extend an imported theme to customize it; `theme eject <slug>` only forks source. See `astryx docs theme`.
- SELF-CHECK: re-read the file; replace any raw <div>/<span>, imported .css/@apply, or hardcoded #hex/px with the component or a token.

`astryx help` lists every command. Key ones beyond the workflow:
  search "<query>"   find any component / hook / doc / template
  discover <words>   integrations you could add
  docs <topic>       getting-started, principles, tokens, theme … (`astryx docs` lists all)
  docs cli           commands and API reference
  docs authoring     build an integration package, and every field it holds
  upgrade --from <old version> --apply   run after a dependency bump
<!-- ASTRYX:END -->

## AtomicReq Product Decisions & Business Conventions (MANDATORY)

Before designing schemas, writing backend/frontend code, or modifying prototype flows, **read `GLOSSARY.md`, `docs/adr/`, and `docs/decisions/README.md` first**. All finalized domain terms, architectural boundaries, role boundaries, 3-level asset hierarchy, Copy-on-Write variant forking, rule/flow separation, asset growth review loop, UI conventions, and strict business redlines are documented in:

- `GLOSSARY.md` — Canonical domain vocabulary (strictly no implementation details)
- `docs/adr/` — High-impact architectural & domain boundary decisions
- `docs/decisions/README.md` — Master index & current system snapshot
- `docs/decisions/01-system-positioning-and-e2e-flow.md` — AI-first philosophy, 4 roles, 4-Tab project workspace flow
- `docs/decisions/02-asset-hierarchy-and-variant-model.md` — L1/L2/L3 asset model & in-module variant forking
- `docs/decisions/03-rules-flows-and-asset-growth.md` — Rule (RL) vs Flow (FL) separation & promotion ROI growth loop
- `docs/decisions/04-ui-conventions-and-redlines.md` — Mandatory UI patterns & zero-tolerance redlines
- `docs/decisions/05-communication-decisions-log.md` — Decision changelog & phased engineering roadmap

## 后端代码约定（Pyright）

- SQLModel 模型类级字段在查询表达式里用 `col()` 包一层：`col(Atom.code).like("REQ-V2-%")`、`col(RbacRole.is_system).desc()`、`.join(A, col(A.x) == col(B.y))`、`.order_by(col(Model.created_at))`。字段声明成普通 Python 类型（`code: str`），类型检查器把 `Atom.code` 当成 `str`；`col()` 是 SQLModel 自带函数，运行时原样返回，不改变行为。不用 `# pyright: ignore` 绕过。
- 模型的 `__tablename__` 写成 `__tablename__: Any = "..."`。
- 提示词的已发布正文在 `data/ai/prompts/<提示词 id>.md`，智能体只读这里；后台菜单保存只写草稿，点「发布」才生效并留版本。源码 `apps/agents/<智能体>/prompts/<id>.md` 只作出厂默认，已发布文件缺失时由后端启动时导入一次。装配 run 的 `prompt_version` 是已发布提示词内容的 8 位哈希：**在菜单里发布新版本即换版本**，不要手改版本号。

## 大白话自动沉淀规则（Semgrep）

当主人用大白话指出某个代码毛病并说"把这个记成规则"（或同类表述）时，按以下流程把它固化为自动检查：

1. **翻译**：把大白话翻译成技术反模式——什么错误写法、为什么错、正确写法是什么。
2. **立规**：在 `.semgrep/rules/` 新增 `<主题>-<反模式>.yaml`，用 `paths.include` 把生效范围限定到相关目录。
3. **自测**：新增同名 `.test.py`（用 `# ruleid:` 标注必须命中的行、`# ok` 标注不得误报的行），运行 `semgrep --test .semgrep/rules/` 直到通过。
4. **归档**：把规则摘要追加到下方"已沉淀规则清单"。
5. **汇报**：用大白话向主人汇报"立了什么规矩、以后什么错误会被拦下来"。

### 已沉淀规则清单

- `httpx-timeout`：发 HTTP 请求必须带超时（timeout=），不带的直接拦下，防止线上请求长时间挂死。
- `routes-no-direct-db`：路由文件里不许直接摸数据库（exec/add/commit 等），读写必须走 services 层。

