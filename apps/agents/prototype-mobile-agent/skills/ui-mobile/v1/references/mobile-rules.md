# 移动端 / 小程序页面设计细则

## 0. 外壳边界（`mobile-shell` 托管）

- 移动端非隐藏页面均运行在 `mobile-shell` 内，外层壳已自动提供：
  - 顶部手机状态栏（`9:41`、信号 / Wi-Fi / 电量图标）
  - 顶部导航栏（居中页面标题、非 TabBar 子页左上角返回按钮、微信小程序胶囊 `••• | ⊙` 或 H5 刷新按钮）
  - 底部固定 TabBar（自动取前 5 个非隐藏页面渲染，进入子页自动隐藏）与 iOS Home Indicator 安全区
- **严禁在 `M##` 页面 HTML 中重复手写手机状态栏、微信胶囊、外层返回导航栏或底部 TabBar**。
- 调用 `write_page` 时务必传语义化 Lucide `icon`（如 `home`、`shopping-bag`、`clipboard-list`、`credit-card`、`rotate-ccw`、`user-round`）。

## 1. 滚动与视觉硬约束（强制）

1. **禁止页面内滚动条外露，保持完整滚动**：
   - `html, body` 及页内所有横向/纵向可滚动区域（如分类横滑条、Bottom Sheet 内容区）必须声明：
     ```css
     html, body, .tabs-scroll, .sheet-bd {
       scrollbar-width: none;
       -ms-overflow-style: none;
     }
     html::-webkit-scrollbar, body::-webkit-scrollbar,
     .tabs-scroll::-webkit-scrollbar, .sheet-bd::-webkit-scrollbar {
       display: none;
     }
     ```
   - 保持 `overflow-y: auto` 与 `overflow-x: hidden`，绝不用 `overflow: hidden` 锁死整页导致划不动。
2. **严格统一 4 档圆角规范（所有移动页必须一致）**：
   - **主卡片 / 活动头卡 / 信息区块**：一律 `border-radius: var(--radius-card)`（`12px`）；
   - **商品缩略图 / 输入框 / 普通按钮 / 提示条 / 图标方盒**：一律 `border-radius: var(--radius-control)`（`8px`）；
   - **搜索栏 / 状态胶囊 / 徽标 / 主 CTA 按钮**：一律 `border-radius: var(--radius-pill)`（`999px`）；
   - **底部弹层（Bottom Sheet）顶部两角**：一律 `border-radius: var(--radius-sheet) var(--radius-sheet) 0 0`（`16px`）；
   - **严禁**同一项目里 A 页用 `16px`、B 页用 `10px`、C 页用 `14px` 的裸像素圆角。
3. **隐藏底部弹层严禁漏影**：
   - `.sheet` 未展开时**必须**写 `visibility: hidden; pointer-events: none; box-shadow: none; transform: translateY(100%);`；
   - 仅在 `.sheet.show` 时写 `visibility: visible; pointer-events: auto; box-shadow: 0 -12px 32px rgba(15, 23, 42, .16); transform: translateY(0);`，防止隐藏弹层的阴影向上漏出，在底部 TabBar 上方形成黑灰渐变遮挡。

## 2. 基准尺寸、信息密度与职责边界

- 内容宽度：`100%`（可用宽约 375–430px），左右边距 `14px–16px`，顶部起始边距 `12px–16px`（无需预留刘海安全区）；**优先用留白、1px 分割线和字号字重对比建立层级，严禁过度卡片化与容器套容器**。
- **一屏聚焦与信息分层**：
  - 首屏内（812px）必须直接露出本页最核心的业务主体（如列表/查询结果/表单核心项），顶部直接进入核心内容，禁止堆砌品牌头卡、Slogan 或无意义解释小字，禁止把多个独立子模块无节制竖排堆满 3 屏以上；
  - 同一页面若同时存在多种交互模式或子视图（如「预览卡片」与「配置/生成视图」、「概览」与「记录」），必须使用页内分段 Tab 切换展示，而不是上下拼接成超长页；
  - **跨页零重复**：全站页面清单里已经拆成独立页面 ID 的模块，在本页只保留一个轻入口按钮并绑定 `data-nav="目标页面ID"`，绝不把另一页的完整区块再画一遍；
  - 优先复用 `window.ProtoKit` 封装的共用组件与 `window.ProtoKit.DATA` 共享数据，避免各页样式和演示数据漂移。
- **底部操作栏规范（杜绝双底栏）**：
  - 一级 TabBar 主页外层已有 `mobile-shell` 底部导航栏，页内禁止再加全宽 `position: fixed; bottom: 0` 吸底条，底部留自然留白即可；
  - 仅在强提交/结算/确认类流程页使用底部吸底操作栏，并给主滚动容器预留 `padding-bottom: 76px` 防遮挡。

## 3. 真实跨页跳转规范（严禁假 Toast 敷衍）

- 页面清单里已经规划好的其他页面（例如全站清单有 `M01 退款进度`、`M02 我的订单`、`M03 下单与支付`、`M04 商品与购物车`），所有相关入口必须做**真实页面跳转**：
  - 声明式写法（推荐）：`<button class="btn-primary" data-nav="M03">去结算</button>`
  - JS 写法（例如表单校验通过后跳转）：`protoNav('M02')`
- **绝对禁止**点击「去结算」「查看订单」「去退款」「去支付」后只弹一个 `toast('已为您跳转至 XX 页')` 却停在原地！
- Toast 仅用于原地生效的操作反馈（如「已加入购物车」「退款申请已撤回」「订单号已复制」）；无对应独立页的轻量详情/选规格/选优惠券使用页面内 Bottom Sheet。

## 4. 图标与配图规范

- 全站图标统一使用 `<i data-lucide="图标名"></i>`（对照 `ui-media/v1/references/lucide-icons.md` 取合法名称），严禁混用 Emoji。
- 商品缩略图、活动 Banner、门店实拍、用户头像优先使用带固定 `seed` 的 `https://picsum.photos/seed/{seed}/{w}/{h}`（详见 `ui-media/v1/references/picsum-usage.md`），统一配合 `object-fit: cover`、`loading="lazy"` 和圆角 Token。

## 5. 常见页面形态与 `data-region`

| 形态 | 建议 `data-region` | 核心组件 |
| :--- | :--- | :--- |
| **首页 / 商城（`M01`/`M04`）** | `search-bar`、`hero-banner`、`status-tabs`、`card-list` | 搜索框 + 简洁轮播/主推位 + 可横滑分类胶囊 + 清晰整齐的商品列表或双列网格 |
| **订单 / 列表查询页** | `status-banner`、`search-bar`、`status-tabs`、`card-list` | 紧凑筛选搜索 + 状态分段 Tab + 分割线或轻容器业务列表（主操作真跳转 `data-nav`，详情看 Bottom Sheet） |
| **下单 / 填报表单页** | `status-banner`、`main-form`、`amount-panel`、`action-bar` | 紧凑地址/主体区 + 清晰分组表单 + 费用汇总 + 吸底提交栏（提交后真跳转结果/订单页） |
| **个人中心（我的）** | `user-profile`、`stats-row`、`menu-list` | 简洁头像与账号行 + 关键数据汇总 + 带 `data-nav` 真跳转的分割线菜单列表 |
