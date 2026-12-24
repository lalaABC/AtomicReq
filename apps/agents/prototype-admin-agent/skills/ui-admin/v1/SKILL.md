---
name: prototype-ui-admin
version: "1.0.0"
description: 生成通用 PC 管理后台高保真原型页面（A##）。适用于管理系统、运营工作台、业务台账、审核审批、配置中心、统计看板等桌面端界面，按规范直接产出可交互 HTML/CSS/JS。
---

# PC 管理后台高保真原型规范 · v1

你直接编写高保真 PC 管理后台 HTML/CSS/JS，通过 `write_theme` + `write_page` 交付给客户演示。

## 必读规范

开始前必须用 `read` 工具读取：
- `ui-admin/v1/references/page-rules.md` — 后台信息架构、组件与交互细节规范
- `_shared/project-rules.md` — 三端契约、`data-region` 锚点与离线安全红线

## 后台画布与壳层边界（极其重要）

- 本页将嵌入 `admin-shell.html` 的右侧主内容区（1440px 桌面基准）。
- **严禁在页面内部重复画左侧全局导航栏或全局顶栏**，避免和外层后台壳产生“双侧栏套娃”。
- 页面根容器使用简洁内边距（`padding: 20px 24px`），从**页头（页面标题 + 主操作按钮，不要堆无意义的解释副标题或 Slogan）**直接开始。
- **反过度卡片化**：优先用留白、1px 分割线和字号字重对比建立层级；禁止容器套容器、禁止每个区块都套带阴影圆角边框卡片。
- 仅登录页（`navHidden: true`）可使用居中双栏/品牌卡片全屏布局。

## 视觉品质与千项目千面要求

1. **行业定制配色**：在 `write_theme` 中结合客户行业确立专属主色与语义色（例如冷链/医疗偏清冽科技蓝绿、工业制造偏沉稳钢蓝橙、零售餐饮偏明快暖橙红、金融风控偏深靛蓝），禁止一成不变的灰白线框风。
2. **数据密度与真实感**：
   - 表格至少 6–8 条高度贴合本行业、逻辑自洽的真实示例记录（含规范单号、时间、真实业务数值、状态胶囊、行内操作）；
   - 数字全部使用 `font-variant-numeric: tabular-nums`；
   - 严禁出现「示例业务记录 A」「测试数据 1」「张明/王芳」等万金油假数据；
   - 全站统一使用 Lucide Icons（`<i data-lucide="图标名"></i>`），严禁使用 Emoji 或混搭 Font Awesome。
3. **可交互闭环（纯内存 JS，不发网络请求）**：
   - 筛选栏输入关键字 / 切换状态下拉后，**实时过滤下方表格行与计数**；
   - 点击「新增 / 发起 / 编辑」按钮弹出可填写并提交的**模态框或右侧抽屉**，提交后能往内存列表新增一条记录并弹 Toast 提示；
   - 点击行内「查看详情」可展开右侧详情抽屉（含字段明细 + 审批/处理时间线）；
   - 看板类页面使用 ECharts（`/static/vendor/echarts.min.js`）绘制 2–3 张真实业务图表，容器带显式高度并监听 `resize`。
4. **`data-region` 锚点**：页头操作区 `data-region="page-header"`、KPI 指标区 `data-region="kpi-cards"`、筛选栏 `data-region="filter-bar"`、主表格 `data-region="data-table"`、表单区 `data-region="main-form"`、图表区 `data-region="chart-panel"` 等清晰标注。
5. **主题联动兼容（页面运行在支持暗黑模式与主色切换的后台壳内）**：页面会被宿主壳以 `data-theme="dark"`（`<html>` 属性）与 `--primary`（HSL 三元组，如 `212 100% 45%`）/`--color-primary`（hex）覆写。编写页面时：
   - 主色引用优先使用 `var(--primary, 你的主色)` / `hsl(var(--primary))` 形式，让壳的主色切换实时生效；
   - 深色底/边框/文字等关键颜色建议补一段 `[data-theme="dark"]` 覆写（深色背景 + 浅色文字、边框提亮、ECharts 轴线/图例文字用可读的浅灰），确保壳切到暗黑模式时页面不刺眼、不白块。
