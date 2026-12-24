import type { ParsedBrief } from './createProjectModel'

export type ParsedProjectBrief = ParsedBrief & {
  name?: string
  customer?: string
  industry?: string
  techStack: string[]
  noBackend: boolean
}

export function defaultProjectCode(): string {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  const rand = String(Math.floor(100 + Math.random() * 900))
  return `PRJ-${y}${m}${d}-${rand}`
}

function parseTechStack(text: string): string[] {
  const result: string[] = []
  if (/java|spring\s*boot/i.test(text)) result.push('Java (Spring Boot)')
  else if (/golang/i.test(text) || /\bgo\b/i.test(text)) result.push('Go')
  else if (/node\.?js|nestjs|express/i.test(text)) result.push('Node.js')
  else if (/php|laravel|thinkphp/i.test(text)) result.push('PHP')
  else if (/python|fastapi|django/i.test(text)) result.push('Python (FastAPI)')

  if (/uni-?app/i.test(text)) result.push('Uni-app')
  else if (/小程序原生|原生小程序/.test(text)) result.push('微信小程序原生')
  else if (/flutter/i.test(text)) result.push('Flutter')
  else if (/原生双端|原生\s*app|android.*ios|ios.*android/i.test(text))
    result.push('原生双端')
  else if (/\bh5\b/i.test(text)) result.push('H5')

  if (/react/i.test(text)) result.push('React')
  else if (/vue/i.test(text)) result.push('Vue 3')
  return result
}

/** 前端本地启发式识别客户原话（不是 AI）：抽出名称、行业、业务端、终端与技术栈线索。 */
export function parseBriefLocally(raw: string): ParsedProjectBrief {
  const text = raw.trim()
  if (!text) {
    return {
      portals: [],
      endpoints: [],
      userGroups: [],
      techStack: [],
      noBackend: false,
    }
  }

  const custMatch = text.match(
    /([\u4e00-\u9fa5A-Za-z0-9]{2,18}(?:集团|公司|科技|企业|医院|学校|平台|中心))/,
  )
  const customer = custMatch?.[1]

  const sysMatch = text.match(
    /(?:搭建|建设|开发|做|需要)([^，。；\n]{3,24}(?:系统|平台|小程序|商城|应用|后台|工具))/,
  )
  const name = sysMatch?.[1]?.replace(/^一个|^一套/, '').trim()

  let industry = '通用企业服务'
  if (/电商|商城|零售|会员|门店|订货/.test(text)) industry = '零售电商'
  else if (/冷链|生鲜|供应链|配送/.test(text)) industry = '生鲜冷链与供应链'
  else if (/餐饮|茶饮|火锅|点餐/.test(text)) industry = '连锁餐饮与门店管理'
  else if (/审批|OA|协同|报销|考勤/.test(text)) industry = '企业协同与OA'
  else if (/物流|仓储|WMS|运单/.test(text)) industry = '智慧物流与仓储'
  else if (/医院|医疗|健康|问诊/.test(text)) industry = '医疗与健康管理'
  else if (/教育|课程|培训|学员/.test(text)) industry = '教育培训'

  const noBackend =
    /不要后台|无需后台|无后台|纯静态|不需要后台|什么都不需要/.test(text)
  const portals = new Set<string>(noBackend ? [] : ['平台管理端'])
  if (/商户|商家|门店|经销商|供应商/.test(text)) portals.add('商户端')
  if (/用户|会员|客户|C端|商城|消费者|h5|单页|展示/i.test(text))
    portals.add('用户端')
  if (/员工|运维|司机|业务员|巡检|内部/.test(text)) portals.add('员工端')
  if (/大屏|看板|监控|驾驶舱/.test(text)) portals.add('数据大屏')
  if (/ERP|第三方|开放|接口|对接/i.test(text)) portals.add('开放平台·第三方')
  if (portals.size === 0) portals.add('用户端')

  const endpoints = new Set<string>(noBackend ? [] : ['PC Web 管理后台'])
  if (/小程序|微信/.test(text) && !/不做小程序|非小程序/.test(text))
    endpoints.add('微信小程序')
  if (/员工|移动|司机|业务员/.test(text)) endpoints.add('员工端小程序')
  if (/h5|网页|移动端|单页/i.test(text)) endpoints.add('客户 H5')
  if (/app|原生|安卓|ios/i.test(text)) endpoints.add('原生 App')
  if (/大屏|看板|驾驶舱/.test(text)) endpoints.add('数据大屏')

  const userGroups = new Set<string>(['平台运营'])
  if (/商户|商家|门店/.test(text)) userGroups.add('商户·商家')
  if (/一线|业务员|巡检|司机/.test(text)) userGroups.add('一线业务人员')
  if (/员工|内部/.test(text)) userGroups.add('内部员工·服务人员')
  if (/会员|用户|客户|消费者/.test(text)) userGroups.add('终端用户·会员')
  if (/财务|对账|结算|报销/.test(text)) userGroups.add('财务')
  if (/管理层|老板|总部|大屏/.test(text)) userGroups.add('管理层')

  return {
    name,
    customer,
    industry,
    portals: [...portals],
    endpoints: [...endpoints],
    userGroups: [...userGroups],
    techStack: parseTechStack(text),
    noBackend,
  }
}

/** 首轮上下文：把新建时确认的结构化信息拼到客户原话前，随 initial_brief 落库。 */
export function composeIntakeBrief(params: {
  customerName: string
  industry: string
  endpoints: string[]
  techStack: string[]
  rawBrief: string
}): string {
  const meta: string[] = []
  if (params.customerName.trim())
    meta.push(`客户名称：${params.customerName.trim()}`)
  if (params.industry.trim()) meta.push(`所属行业：${params.industry.trim()}`)
  if (params.endpoints.length > 0)
    meta.push(`适用终端：${params.endpoints.join(' / ')}`)
  if (params.techStack.length > 0)
    meta.push(`技术栈偏好：${params.techStack.join(' + ')}`)

  const parts: string[] = []
  if (meta.length > 0) parts.push(`【项目上下文】${meta.join('；')}`)
  if (params.rawBrief.trim()) parts.push(params.rawBrief.trim())
  return parts.join('\n')
}
