# PC 管理后台页面结构与交互细则

## 1. 常见页面形态与标准布局

| 形态 | 推荐 `data-region` 分区 | 必备内容与交互 |
| :--- | :--- | :--- |
| **运营工作台 / 看板（`A01`）** | `page-header`、`kpi-cards`、`chart-trend`、`chart-distribution`、`todo-table` | 简洁指标概览（扁平分栏或单行数字汇总，禁止冗余卡片套娃）+ 2 张核心 ECharts 图表（显式高度 ≥ 260px）+ 待办/异常预警快速处理列表 |
| **业务台账 / 列表页** | `page-header`、`kpi-summary`（可选）、`filter-bar`、`data-table` | 顶部主操作按钮（新增/导出）+ 紧凑单行筛选栏（关键词/状态/时间，支持实时筛选与重置）+ 完整数据表（6–8 行真实业务数据 + 分页 + 批量选择）+ 新增/详情抽屉弹窗 |
| **详情 / 审批页** | `page-header`、`detail-summary`、`business-items`、`process-timeline`、`approval-actions` | 状态徽标 + 多列信息描述列表 + 明细表 + 纵向审批流转时间线 + 通过/驳回操作弹窗（填写意见后状态实时变化） |
| **新建 / 配置表单页** | `page-header`、`main-form`、`form-rules-hint` | 按业务分组的清晰双栏或单栏表单（带必填红星 `*`、输入校验、下拉/单选/开关/数值范围提示）+ 保存/重置按钮与提交成功 Toast |
| **登录页（`navHidden: true`）** | `login-brand`、`login-form` | 左右分栏或居中布局，带品牌标识、账号密码/验证码切换与登录校验反馈（不加冗余 Slogan） |

## 2. 表格与状态规范

- 表格列数建议 5–8 列，最后一列固定放操作链接（如「查看」「审批」「编辑」），操作不超过 3 个。
- 状态语义色使用项目共享主题变量：
  - 完成 / 正常 / 通过 → 绿色浅底深字胶囊
  - 进行中 / 处理中 / 运输中 → 主色/蓝色胶囊
  - 待审核 / 待处理 / 临期 → 橙黄色胶囊
  - 异常 / 驳回 / 逾期 / 告警 → 红色胶囊
- **表头吸顶与悬停高亮**：`thead th` 保持浅底、`tbody tr:hover` 温和变色，长文本列做截断提示。

## 3. 共用组件复用、职责边界与交互脚本规范

- **复用 `window.ProtoKit` 与 `window.ProtoKit.DATA`**：跨页共用的状态徽标、汇总 KPI 卡、详情抽屉、筛选条、Toast 提示与演示数据优先从 `window.ProtoKit` 读取与渲染，确保多页之间数据口径和组件样式严格一致；严禁把已归属其他 `A##` 页面的完整表格或表单重复塞进当前页（只留 `data-nav="目标ID"` 入口）。
- 全部页面专属逻辑包在 `document.addEventListener('DOMContentLoaded', () => { ... })` 内，避免污染全局。
- 用共享或页面内存数组驱动表格渲染，支持关键字搜索、状态下拉筛选、点击新增弹窗追加记录、点击行查看详情抽屉、点击审批更改状态并刷新统计数字。
- 表单提交使用 `event.preventDefault()`，校验必填项并在页面右上角展示优雅的 Toast 提示条（严禁使用 `alert()` / `prompt()`）。
- 绝对不写 `fetch`、`XMLHttpRequest`、`localStorage`、`window.top`、`window.parent` 或外部 URL。
