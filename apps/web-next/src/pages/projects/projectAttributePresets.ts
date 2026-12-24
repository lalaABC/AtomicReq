/** 新建与编辑项目共用的行业与技术栈预设及拆合辅助函数。 */

export const INDUSTRY_PRESETS = [
  '零售电商',
  '生鲜冷链与供应链',
  '连锁餐饮与门店管理',
  '企业协同与OA',
  '智慧物流与仓储',
  '医疗与健康管理',
  '教育培训',
  '制造业与MES',
  '政务与园区服务',
  '通用企业服务',
] as const

export const CUSTOM_INDUSTRY = '其他（自定义）'

export const BACKEND_STACKS = [
  'Java (Spring Boot)',
  'Go',
  'Node.js',
  'PHP',
  'Python (FastAPI)',
] as const

export const CLIENT_STACKS = [
  'Uni-app',
  '微信小程序原生',
  'Flutter',
  '原生双端',
  'H5',
] as const

export const ADMIN_STACKS = ['Vue 3', 'React'] as const

// 公司常规默认：后端 PHP / 客户端 Uni-app / 管理端 Vue 3
export const DEFAULT_BACKEND_STACK = 'PHP'
export const DEFAULT_CLIENT_STACK = 'Uni-app'
export const DEFAULT_ADMIN_STACK = 'Vue 3'

export type SplitTechStack = {
  backend: string
  client: string
  admin: string
  extra: string[]
}

/** 将落库的扁平 tech_stack 数组拆分回后端 / 客户端 / 管理端三段，并保留历史自定义项不丢失。 */
export function splitTechStack(
  techStack: readonly string[] = [],
): SplitTechStack {
  const backendSet = new Set<string>(BACKEND_STACKS)
  const clientSet = new Set<string>(CLIENT_STACKS)
  const adminSet = new Set<string>(ADMIN_STACKS)
  let backend = ''
  let client = ''
  let admin = ''
  const extra: string[] = []

  for (const raw of techStack) {
    const item = raw.trim()
    if (!item) continue
    if (!backend && backendSet.has(item)) {
      backend = item
    } else if (!client && clientSet.has(item)) {
      client = item
    } else if (!admin && adminSet.has(item)) {
      admin = item
    } else if (!extra.includes(item)) {
      extra.push(item)
    }
  }
  return { backend, client, admin, extra }
}

/** 将三段选择与保留的自定义技术栈合并为去重数组。 */
export function composeTechStack(parts: SplitTechStack): string[] {
  const result: string[] = []
  for (const item of [
    parts.backend,
    parts.client,
    parts.admin,
    ...parts.extra,
  ]) {
    const cleaned = item.trim()
    if (cleaned && !result.includes(cleaned)) result.push(cleaned)
  }
  return result
}
