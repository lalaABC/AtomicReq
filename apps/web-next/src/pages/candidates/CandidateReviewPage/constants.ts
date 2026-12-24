import type { PromotionTypeKey, RoleKey } from './types'

export const REUSE_FACTORS = [
  { value: 0.25, label: '25%' },
  { value: 0.32, label: '32%' },
  { value: 0.5, label: '50%' },
] as const

export const ROLE_FIELDS: Array<{ key: RoleKey; label: string }> = [
  { key: 'product', label: '产品 (h)' },
  { key: 'design', label: 'UI (h)' },
  { key: 'frontend', label: '前端 (h)' },
  { key: 'backend', label: '后端 (h)' },
  { key: 'test', label: '测试 (h)' },
]

export const PROMOTION_TYPE_OPTIONS: Array<{
  value: PromotionTypeKey
  label: string
  description: string
}> = [
  {
    value: 'solution_package',
    label: '全新行业方案包',
    description: '整套沉淀为行业方案包',
  },
  {
    value: 'standard_feature',
    label: '新标准功能',
    description: '归入模块分组，独立复用',
  },
  {
    value: 'feature_variant',
    label: '功能变体',
    description: '派生并列变体，不影响母版',
  },
  {
    value: 'business_rule',
    label: '业务规则（RL）',
    description: '沉淀判定逻辑与可调参数',
  },
  {
    value: 'business_process',
    label: '业务流程（FL）',
    description: '沉淀跨角色审批与升级链路',
  },
  {
    value: 'customer_private',
    label: '客户私有建议忽略',
    description: '单客户私有，建议忽略归档',
  },
]
