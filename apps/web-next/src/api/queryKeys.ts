/**
 * 跨组件共用的查询键：一侧读取、另一侧失效时必须命中同一键，
 * 否则采纳/批准后界面不会同步。
 */
export const projectKey = (projectId: string) => ['project', projectId] as const
export const agentReviewQueueKey = (projectId: string) =>
  ['agent-review-queue', projectId] as const
export const reviewsKey = (projectId: string) => ['reviews', projectId] as const
