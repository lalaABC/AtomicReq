---
name: prototype-ui-media
version: "1.0.0"
description: 原型视觉媒体资源规范：统一使用内置离线 Lucide Icons 图标库与 Picsum 占位摄影图，保障全站图标线条统一、配图比例规整且零破图。
---

# 原型图标与占位图规范 · `ui-media` v1

本技能为原型生成智能体提供统一的 **Lucide Icons**（离线内置）与 **Picsum 占位图**（白名单放行）用法规范，替代杂乱的 Emoji、手写不齐的 SVG 以及低质感纯色方块占位。

## 必读参考文档

按需使用 `read` 工具查阅：
- `ui-media/v1/references/lucide-icons.md` — 按业务域分类的 120+ 合法 Lucide 图标名速查表（**只用已验证存在的图标名，严禁凭空编造**）
- `ui-media/v1/references/picsum-usage.md` — `https://picsum.photos/` 的精确 URL 语法、固定 `seed` 规则、尺寸阶梯与防破图写法

## 一、Lucide Icons 统一规范（离线自动注入）

1. **写法**：在页面中一律使用 `<i data-lucide="图标名"></i>`（小写短横线 kebab-case，如 `<i data-lucide="shopping-bag"></i>`）。
2. **自动注入与动态渲染**：
   - 服务端在 `write_page` 时检测到 `data-lucide=` 会**自动注入本地离线 `/static/vendor/lucide.min.js`**；
   - 运行期 `shell-bridge.js` 会自动执行 `lucide.createIcons({ attrs: { 'stroke-width': 1.75 } })`，并通过 `MutationObserver` 自动渲染 JS 动态插入的列表/弹窗图标——**页面里无需手写 `<script src="...lucide...">`**。
3. **统一尺寸与线条阶梯**（在 `theme.css` 或局部样式中遵守）：
   - 徽标/小辅助图标：`width: 14px; height: 14px;`
   - 按钮/输入框/表格行图标：`width: 16px; height: 16px;`
   - 卡片标题/菜单项图标：`width: 18px; height: 18px;`
   - 底部 TabBar / 快捷宫格图标：`width: 20px–22px; height: 20px–22px;`
   - 空状态/结果页主图标：`width: 28px–32px; height: 28px–32px;`
   - 颜色通过 `color: var(--...)` 控制（Lucide 默认 `stroke="currentColor"`）。
4. **严禁混用**：全项目统一使用 Lucide Icons，严禁在同一页内混用 Emoji 或将 Font Awesome 与 Lucide 混搭导致线条粗细割裂。
5. **移动端 TabBar 图标**：调用 `write_page` 时把本页对应的 Lucide 图标名填入 `icon` 参数（如 `shopping-bag`、`clipboard-list`、`credit-card`、`rotate-ccw`、`user-round`），外层 `mobile-shell` 会自动渲染统一线性 Tab 图标。

## 二、Picsum 占位图规范（`https://picsum.photos/`）

1. **必须带语义化固定 `seed`**（保证刷新页面图片稳定不变、同页不同卡片不撞图）：
   ```html
   <img
     src="https://picsum.photos/seed/headphones-pro/300/300"
     alt="无线降噪耳机"
     loading="lazy"
     style="width:76px;height:76px;object-fit:cover;border-radius:var(--radius-control);flex-shrink:0;background:var(--surface-2)"
   />
   ```
2. **必须同时满足 4 项要求**：
   - 使用 `https://picsum.photos/seed/<英文语义短词>/<宽>/<高>`（禁止用无 seed 的随机地址 `https://picsum.photos/300/300`）；
   - 必须写 `object-fit: cover` 和明确的宽高或 `aspect-ratio`，防止图片拉伸变形或加载时页面跳动（CLS）；
   - 圆角严格遵守 `theme.css` 的圆角 Token（商品缩略图/卡片图用 `var(--radius-control)` 或 `var(--radius-card)`，头像用 `50%`）；
   - 仅限商品图、文章封面、Banner 配图、门店/场地实拍、用户头像等需要真实摄影感的场景；统计 KPI、快捷功能宫格、状态提示继续用清爽的 Lucide 图标 + 柔和底色，避免画面杂乱。
3. **安全边界**：除 `https://picsum.photos/...` 与 `https://fastly.picsum.photos/...` 允许写在 `<img src>` 外，**仍然严禁其他任何外部网络链接**。
