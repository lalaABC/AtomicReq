---
name: prototype-ui-mobile
version: "1.0.0"
description: 生成移动端 / 小程序 / App 高保真原型页面（M##）。适用于 C 端用户端、外勤作业端、门店/巡检小程序、移动审批等手机端界面，按规范直接产出可交互 HTML/CSS/JS。
---

# 移动端 / 小程序高保真原型规范 · v1

你直接编写高保真移动端（375–430px 视口）HTML/CSS/JS，通过 `write_theme` + `write_page` 交付。

## 必读规范

开始前必须用 `read` 工具读取：
- `ui-mobile/v1/references/mobile-rules.md` — 移动端布局、圆角体系、滚动与真实跳转规范
- `ui-media/v1/SKILL.md` — Lucide 图标统一规范与 Picsum 占位图用法
- `_shared/project-rules.md` — 三端契约、`data-region` 锚点与安全红线

## 移动端画布与体验要求

1. **外壳边界与视口规范（`mobile-shell` 托管）**：
   - 非隐藏移动端页面统一运行在公共外壳 `mobile-shell` 的内容区 `iframe` 内。外层壳已自动提供**顶部状态栏（`9:41` / 信号 / Wi-Fi / 电量）、微信小程序胶囊（或 H5/App 导航栏）、子页返回按钮、底部固定 TabBar 及 iOS Home Indicator 安全区**。
   - **严禁在 `M##` 页面 HTML 中重复手写手机状态栏、微信胶囊、外层返回导航栏或底部 TabBar**，也无需为刘海预留 `padding-top: 28px`；只专注于中间可滚动业务内容区。
   - 调用 `write_page` 时必须为每个移动页传入贴合业务的 Lucide `icon` 名称（如 `shopping-bag`、`clipboard-list`、`credit-card`、`rotate-ccw`、`user-round`），供外层 `mobile-shell` 渲染清晰的底部 TabBar 图标。
2. **严禁露出页面内滚动条，但必须可流畅滚动**：
   - 页面主体与所有页内横向/纵向滚动容器（分类条、弹层内容区）都必须保持正常滚动，同时隐藏所有可见滚动条（`scrollbar-width: none; -ms-overflow-style: none;` 与 `::-webkit-scrollbar { display: none; }`），确保手机屏幕右侧绝不出现桌面粗滚动条。
3. **严格遵守项目统一圆角规范（禁止各页混写裸圆角）**：
   - 全项目所有移动端页面必须严格复用 `theme.css` 定义的 4 档圆角 Token：`--radius-card: 12px`、`--radius-control: 8px`、`--radius-pill: 999px`、`--radius-sheet: 16px`；严禁随手乱写 `6px / 10px / 14px / 18px` 等不统一圆角。
   - 隐藏态底部弹层（`.sheet`）必须设置 `visibility: hidden; pointer-events: none; box-shadow: none;`，仅在展开态（`.sheet.show`）开启阴影与可见性，严禁让隐藏弹层的向上阴影泄漏到屏幕底缘。
4. **真实跨页跳转（严禁假 Toast 提示弹窗代替跳转）**：
   - 凡按钮/卡片/入口的目标属于本次已规划页面清单中的页面（如「去结算 → `M03`」「查看退款进度 → `M01`」「我的订单 → `M02`」「继续逛逛 → `M04`」），**必须使用 `data-nav="目标页面ID"` 或 `protoNav('目标页面ID')` 执行真实页面跳转**，**严禁弹一个「已跳转到 XX 页」的假 Toast 敷衍**。
   - 无对应独立页的轻量操作（选规格、选优惠券、查看物流轨迹）才用页面内 Bottom Sheet；Toast 仅用于原地操作反馈（如「已加入购物车」「单号已复制」）。
5. **高保真视觉、共用组件复用与一屏聚焦（严禁多页功能硬拼长卷）**：
   - 跨页出现的品牌/主体头卡、核心业务列表项、状态标签、分享/详情卡片、通用弹层与 Toast 必须优先复用 `window.ProtoKit` 与 `window.ProtoKit.DATA`，严禁各页重复手抄或造出互相矛盾的演示数据；
   - 全站图标统一使用内置 Lucide Icons（`<i data-lucide="..."></i>`），配图按 `ui-media/v1/SKILL.md` 使用固定 `seed` 的 `https://picsum.photos/seed/{seed}/{w}/{h}`，严禁 Emoji；
   - **一屏一核心任务与克制排版**：首屏（812px 内）必须露出本页核心主内容（如主列表/主表单/核心结果），顶部直接进入核心内容，禁止堆放无意义的解释小字、Slogan 或装饰性头卡；优先用留白和 1px 分割线组织层级，禁止过度卡片化与容器套容器；辅助说明、长规则或次要详情收进折叠条或点击触发的 Bottom Sheet；若一页包含 2 种以上独立模式/子视图，用页内分段 Tab 切换而不是全部竖排平铺；
   - 已分配给清单中其他页面的功能块严禁在本页重复展开（只放紧凑 `data-nav` 跳转入口）；一级 TabBar 主页（外层 `mobile-shell` 已自带底部 TabBar）原则上不再叠加全宽 `position: fixed; bottom: 0` 吸底栏避免双底栏（仅结算/提交类流程页使用）。
6. **`data-region` 锚点**：如 `data-region="hero-banner"`、`data-region="search-bar"`、`data-region="quick-entries"`、`data-region="status-tabs"`、`data-region="card-list"`、`data-region="main-form"`、`data-region="action-bar"`。
