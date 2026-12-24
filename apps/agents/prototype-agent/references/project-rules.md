# 原型项目结构与产出契约（所有业务端共用）

## 1. 产物目录结构

一次生成产出的是一个可独立预览、可离线打包的项目目录：

```
<tenant_id>/<prototype_id>/
├── config.js               # 服务端自动维护的路由与导航，不要手写
├── theme.json              # write_theme 生成的主题元信息
├── components.json         # write_components 生成的跨页共用组件目录清单
└── pages/
    ├── theme.css           # write_theme 生成的项目共享样式表（服务端预览时自动内联）
    ├── components.js       # write_components 生成的共享组件与演示数据源（服务端预览时自动内联）
    ├── admin/              # PC 管理后台页面（A##）
    ├── mobile/             # 移动端 / 小程序页面（M##）
    └── screen/             # 数据大屏 / 驾驶舱页面（C##）
```

## 2. 三端业务端与页面编号前缀

全系统可审批业务端严格统一为三端（前后端与工具一律使用标准英文 ID）：

| 端 ID | 中文名称 | 页面前缀 | 目录与通道 | 预览形态 |
| :--- | :--- | :--- | :--- | :--- |
| `admin` | 管理后台 | `A##`（如 `A01`） | `pages/admin/` · `channel: "admin"` | 嵌入 1440px 后台壳（自带侧栏与面包屑） |
| `mobile` | 移动端（小程序 / App） | `M##`（如 `M01`） | `pages/mobile/` · `channel: "mobile"` | 嵌入 375/430px 手机壳 |
| `screen` | 数据大屏 | `C##`（如 `C01`） | `pages/screen/` · `channel: "screen"` | 1920×1080 全屏深色驾驶舱（不套后台侧栏） |

- 旧 `client` 仅作输入别名映射到 `mobile`，产出统一使用 `mobile`。

## 3. 共享主题（`write_theme`）、共用组件包（`write_components`）与页面 HTML（`write_page`）分工

- **`write_theme`**：先于页面调用一次，定义项目级 `:root` CSS 变量（品牌主色、强调色、语义成功/警告/危险色、底色/卡片/边框/文字层级、**统一 4 档圆角 `--radius-card: 12px` / `--radius-control: 8px` / `--radius-pill: 999px` / `--radius-sheet: 16px`**、阴影）与通用组件基础类（`.card`、`.btn`、`.badge`、`.table`、`.form-field`、`.modal`、`.sheet`、分段 `.tabs` 等）；如含大屏页一并定义深色驾驶舱变量（`--scr-*`）。
- **`write_components`**：紧接 `write_theme` 调用一次，把跨页复用的 Light-DOM UI 模块（头卡、业务卡片、状态徽标、详情弹层、Toast/Sheet 工具等）与**项目唯一一份真实行业演示数据源**统一封装到 `window.ProtoKit`（含 `window.ProtoKit.DATA`、`ProtoKit.render(id, props)` 与 `DOMContentLoaded` 自动挂载 `[data-component]`）。严禁使用 Shadow DOM，确保复用 `theme.css`、Lucide 图标、`data-nav` 与 `data-region` 标注。
- **`write_page`**：每个页面只承担**单一清晰的核心任务**，直接复用 `theme.css` 与 `window.ProtoKit`；严禁把已分配给其他页面 ID 的能力在本页完整重画（仅保留 `data-nav="页面ID"` 或 `protoNav('页面ID')` 轻入口）。
- **服务端自动注入**（模型无需重复写）：
  - `<body data-page-id="A01">`
  - 若页面或共用组件含 `data-lucide=`，自动补齐 `<script src="/static/vendor/lucide.min.js"></script>`，由 `shell-bridge.js` 自动渲染全部图标
  - `<link rel="stylesheet" href="/static/vendor/fontawesome-all.min.css">`（存量兼容）
  - 若脚本出现 `echarts.init`，自动补齐 `<script src="/static/vendor/echarts.min.js"></script>`
  - `<style data-proto-theme>...</style>` 与 `<script data-proto-components>...</script>`（内联当前项目 `pages/theme.css` 与 `pages/components.js`，适配无同源沙箱与离线预览）
  - `<script src="/static/shell-bridge.js"></script>` 与 `<script src="/static/annotate.js"></script>`

## 4. `data-region` 语义锚点契约（强制）

为确保画布「打点批注」与「按此意见局部修改」能精确定位，**每页至少包含 2–5 个语义化 `data-region` 区块**，命名使用清晰的英文短横线风格，例如：
- 顶部汇总指标：`data-region="kpi-cards"`
- 筛选搜索栏：`data-region="filter-bar"`
- 主数据表格：`data-region="data-table"`
- 主业务表单：`data-region="main-form"`
- 详情信息与流转时间线：`data-region="detail-summary"`、`data-region="process-timeline"`
- 大屏/看板图表面板：`data-region="chart-trend"`、`data-region="chart-distribution"`、`data-region="alert-list"`
- 移动端宫格/列表/底部栏：`data-region="quick-entries"`、`data-region="card-list"`、`data-region="bottom-tabbar"`

## 5. 本地离线资源、Picsum 白名单与安全红线

- **允许的资源**：
  - 本地离线资源：`/static/vendor/lucide.min.js`、`/static/vendor/fontawesome-all.min.css`、`/static/vendor/tailwindcss.js`、`/static/vendor/echarts.min.js`、内联 SVG / `data:image/svg+xml`；
  - 占位摄影图白名单（仅限 `<img src>`）：`https://picsum.photos/seed/{seed}/{w}/{h}`（及重定向域 `https://fastly.picsum.photos/...`）。
- **绝对禁止**：
  - 除上述 Picsum 占位图外的任何 `http://`、`https://`、`//` 外链资源（含其他图床、外链脚本、外链字体、`@import`）；
  - `<iframe>`、`<object>`、`<embed>`、`<base>`、`<meta http-equiv="refresh">`；
  - `fetch`、`XMLHttpRequest`、`WebSocket`、`window.top`、`window.parent`、`document.cookie`、`localStorage`、`sessionStorage`、`eval`、`new Function`、`document.write`（跨页跳转必须通过受控接口 `data-nav="页面ID"` 或 `protoNav('页面ID')`）。

## 6. 审批与人工精修锁

- 所有写工具（`write_theme`、`write_page`、`revise_page`）均要求服务端批准标记 `planApproved=true`。
- 已被人工加锁的页面（`lockedPages`）严禁覆盖；服务端在写入期与 staging 提升期双重校验物理文件哈希。
