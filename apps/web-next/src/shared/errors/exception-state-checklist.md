# AtomicReq 异常态检查清单

## 根因与边界

正式前端此前在页面内重复书写 `Spinner`、`Banner + 重试`、`EmptyState + 操作` 和权限提示，异常恢复因此没有统一的焦点、诊断信息与安全入口协议。`main` 基线更没有任何 React 错误边界：页面渲染期抛错会整页白屏，定位不到出错的功能区。

本清单记录两件事：**共享层落地了什么**、**页面还剩什么没迁移**。

`FeedbackState` 只负责渲染反馈和恢复动作，`ErrorBoundary` 只负责捕获渲染错误；二者都不触网、不读跨域状态、不持有业务请求函数、租户信息或跨页面状态。

## 本次落地的共享层

| 文件 | 作用 |
| --- | --- |
| `src/shared/errors/feedback-model.ts` | 八类异常态的文案、诊断信息拼装、复位键比较、并发重试去重、每类状态的渲染形态登记 |
| `src/shared/errors/ErrorBoundary.tsx` | 捕获渲染错误，产出统一异常态；支持 `resetKeys` 自动复位与自定义 fallback |
| `src/shared/errors/index.ts` | 错误层统一出口 |
| `src/shared/ui/FeedbackState.tsx` | 唯一异常态渲染器：八类状态、焦点回位、诊断折叠区、旧内容保留 |
| `src/shared/ui/index.ts` | UI 层统一出口 |
| `src/shared/errors/exception-state-checklist.md` | 本清单 |

## 八类异常态与渲染形态

| 异常态 | 渲染形态 | 说明 |
| --- | --- | --- |
| `loading` | 加载指示 | `role=status` + `aria-live=polite`，Spinner 带可读标签 |
| `empty` | 空态 | 首次没有内容 |
| `filtered-empty` | 空态 | 筛选后没有结果，与「首次空」区分开 |
| `forbidden` | 警告横幅 | 账号无权访问，`role=status` |
| `not-found` | 空态 | 内容不存在或无权访问 |
| `request-error` | 错误横幅 | 读取失败，`role=alert` |
| `write-error` | 错误横幅 | 写入未完成，旧值区域继续可读 |
| `stream-disconnected` | 错误横幅 | 流式连接中断，已生成内容保留 |

渲染形态登记在 `FEEDBACK_VARIANTS`，键集合与 `FEEDBACK_STATUSES` 严格一致：新增异常态忘记登记渲染形态时，`tsc` 直接报错，`tests/errorBoundaryContract.test.ts` 也会失败。

## 确定性检查

| 异常态或契约 | 检查方式 | 通过条件 |
| --- | --- | --- |
| 八类异常态齐全 | `tests/errorBoundaryContract.test.ts` | `FEEDBACK_STATUSES` 与 `FEEDBACK_VARIANTS` 键集合一致，每类有标题与说明 |
| 唯一异常态渲染器 | 同上 | 共享层内只有 `FeedbackState.tsx` 渲染异常态区域；`ErrorBoundary` 只复用它 |
| 应用级边界接线 | 同上 | `src/main.tsx` 用 `scope="app"` 包住 `<App />` |
| 功能级边界接线 | 同上 | `src/App.tsx` 用 `scope="feature"` 包住页面内容，并按账号与路由上下文复位 |
| 诊断信息 | 同上 | 异常态提供 `<details>` 折叠区，含消息、HTTP 状态、堆栈与组件堆栈 |
| 无障碍属性 | 同上 | `tabIndex=-1`、`aria-live`、`role`、`aria-label`、旧内容区可读名称 |
| 重试幂等 | 同上 | `createSingleFlight` 并发调用只执行一次，完成后才允许下一次 |
| 复位键比较 | 同上 | `hasResetKeyChanged` 只认值变化，长度变化也判为变化 |

## 接入点

- 应用级边界：`src/main.tsx`，包住 `<App />`，捕获应用壳与登录树错误，安全入口指向项目首页。
- 功能级边界：`src/App.tsx`，包住 `AppShellLayout` 的内容区，覆盖项目工作台在内的全部业务页面；复位键为「租户 + 账号 + 路由 + 项目 + 工作台标签 + 目录分区」，切换上下文即自动复位。

## 尚未迁移（不在本次范围内）

`src/pages/**` 不在本次改动范围内，以下位置仍各自手写异常态，需要按业务改动单独迁移：

- 错误横幅：`App.tsx` 的无权访问提示、`HomePage` 的操作提示与行业方案读取失败、`AtomEditorDrawer` 的保存未完成、`ReviewQuestionRow` 的保存失败、`CandidateDecisions` 的裁决记录读取失败。
- 空态：`ProjectsPage`、`AtomLibraryPage`、`ModulesPage`、`SolutionsPage`、`RulesFlowsPage`、`CandidateReviewPage`、`ProjectWorkspacePage`、`ProjectScopeViews`、`ScopeTreePanel`、`ScopeMindmapCanvas`、`ProjectPrototypePanel`、`AgentHubPanel`、`RbacRolesPanel` 等。
- 「首次空」与「筛选后空」目前未区分，需要逐页判断后才迁移到 `empty` 与 `filtered-empty`。

## 执行命令

```bash
npx tsc -b --pretty false
npm run lint
node --test tests/*.test.ts
```
