---
name: prototype-ui-screen
version: "1.0.0"
description: 生成数据大屏 / 指挥驾驶舱高保真原型页面（C##）。适用于运营中心、实时监控大屏、业务可视化总览、决策驾驶舱等深色全屏界面，按规范直接产出含真实 ECharts 可视化的 HTML/CSS/JS。
---

# 数据大屏 / 驾驶舱高保真原型规范 · v1

你直接编写高保真深色数据大屏 HTML/CSS/JS，通过 `write_theme` + `write_page` 交付。

## 必读规范

开始前必须用 `read` 工具读取：
- `_shared/project-rules.md` — 三端契约、`data-region` 锚点与离线安全红线

## 大屏画布与视觉体系

1. **全屏深色沉浸布局**：大屏页面（`C##`）会直接以全屏方式展示（不套后台浅色侧栏）。页面采用深空蓝/石墨青/暗金等契合行业的深色背景（如 `#061124` 到 `#0B1E3D` 渐变 + 细腻科技网格底纹）、半透明发光边框面板与高对比度数字。
2. **16:9 黄金三栏骨架**：
   - **顶部标题带（`data-region="screen-header"`）**：居中大字主标题（带渐变金属光泽）、左侧行业/区域/时间维度切换胶囊（可点击切换数据集！）、右侧实时时钟；
   - **核心指标带（`data-region="kpi-strip"`）**：4–6 张醒目 KPI 大数字卡（`tabular-nums` + 霓虹微光 + 同比/环比趋势）；
   - **主体三栏网格**（如 `1fr 1.45fr 1fr`）：
     - 左栏：`data-region="left-charts"`（趋势折线/面积图 + 分类占比环形图）；
     - 中栏：`data-region="center-stage"`（核心业务分布柱状/散点/拓扑或区域热力图 + 关键节点指标）；
     - 右栏：`data-region="right-ranking"`（排行进度条 + 实时异常/告警滚动播报列表）。
3. **ECharts 渲染铁律（绝不能出现空白图表！）**：
   - 显式引入或依赖服务端注入的本地 `/static/vendor/echarts.min.js`；
   - **每个图表容器必须写明确高度**（如 `height: 240px; min-height: 220px; width: 100%;`），避免 flex/grid 塌陷成 `0px`；
   - 在 `DOMContentLoaded` 中用 `try { ... } catch (e) {}` 初始化每个 `echarts.init(el)`，配置深色透明背景、柔和网格线、悬浮 Tooltip，并统一注册 `window.addEventListener('resize', ...)`；
   - 顶部时间维度按钮（今日 / 近 7 天 / 近 30 天）点击时动态调用 `chart.setOption(...)` 切换真实业务数据与 KPI 数值，让客户现场演示有惊艳的动态反馈！
4. **反套话红线**：严禁写死「业务总量 1,286」「华西业务组」等泛化占位数据；所有指标、区域、告警项必须 100% 源自当前项目的真实业务域。严禁 Emoji 与外链资源。
