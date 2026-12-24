import type { CriterionCategory, ReuseScope, RoleKey } from './types'

export const ROLE_FIELDS: Array<{
  key: RoleKey
  alias: string
  label: string
}> = [
  { key: 'product', alias: 'pm', label: '产品 (h)' },
  { key: 'design', alias: 'ui', label: '设计 (h)' },
  { key: 'frontend', alias: 'fe', label: '前端 (h)' },
  { key: 'backend', alias: 'be', label: '后端 (h)' },
  { key: 'test', alias: 'qa', label: '测试 (h)' },
]

export const REUSE_SCOPE_OPTIONS: Array<{ value: ReuseScope; label: string }> =
  [
    { value: 'generic', label: '通用标准（跨行业复用）' },
    { value: 'industry', label: '行业专属（细分行业复用）' },
    { value: 'customer', label: '客户定制（单客场景沉淀）' },
  ]

export const CRITERION_CATEGORY_OPTIONS: Array<{
  value: CriterionCategory
  label: string
}> = [
  { value: 'main', label: '主流程' },
  { value: 'exception', label: '异常场景' },
  { value: 'boundary', label: '边界条件' },
  { value: 'permission', label: '权限校验' },
  { value: 'nfr', label: '非功能约束' },
]

export const TECH_STACK_GROUPS: Array<{ group: string; options: string[] }> = [
  {
    group: '后端',
    options: [
      'Java / Spring Boot',
      'Python / FastAPI',
      'Node.js / NestJS',
      'Go / Gin',
      'PostgreSQL',
      'Redis',
    ],
  },
  {
    group: '客户端',
    options: ['微信小程序', 'UniApp 多端', 'iOS / Android', 'H5 移动端'],
  },
  {
    group: '管理端',
    options: ['React / TypeScript', 'Vue 3 / TypeScript', 'Web 管理后台'],
  },
]

export const TERMINAL_OPTIONS = [
  'Web管理端',
  '微信小程序',
  'H5移动端',
  'App客户端',
  '开放API',
]

export const ROLE_OPTIONS = [
  '终端用户',
  '业务操作员',
  '运营管理员',
  '审核负责人',
  '系统管理员',
]

export const SEMVER_RE = /^(\d+)\.(\d+)\.(\d+)$/
export const CODE_RE = /^[A-Za-z0-9._-]{2,64}$/
