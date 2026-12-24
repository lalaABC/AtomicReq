export type ModuleDetailTab = 'features' | 'lineage'

export const TECH_STACK_OPTIONS = [
  'Java / Spring Boot',
  'Python / FastAPI',
  'Node.js / NestJS',
  'React / TypeScript',
  'Vue 3 / TypeScript',
  'UniApp / 微信小程序',
  'PostgreSQL',
]

export const STATUS_OPTIONS = [
  { value: 'all', label: '全部状态' },
  { value: 'active', label: '已启用' },
  { value: 'draft', label: '草稿' },
  { value: 'archived', label: '已归档' },
]

export const CREATE_STATUS_OPTIONS = [
  { value: 'draft', label: '草稿' },
  { value: 'active', label: '已启用' },
]

export const REQUIREMENT_MODE_OPTIONS = [
  { value: 'required', label: '必选' },
  { value: 'optional', label: '可选' },
]

export const ROLE_FIELDS: Array<{ key: string; label: string }> = [
  { key: 'pm', label: '产品 (h)' },
  { key: 'ui', label: '设计 (h)' },
  { key: 'fe', label: '前端 (h)' },
  { key: 'be', label: '后端 (h)' },
  { key: 'qa', label: '测试 (h)' },
]
