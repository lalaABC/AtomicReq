import * as stylex from '@stylexjs/stylex'

export type ActiveTab = 'rules' | 'flows'
export type ScopeValue = 'universal' | 'industry' | 'customer'
export type SeverityValue = 'blocking' | 'warning' | 'info'
export type AssetStatusValue = 'draft' | 'active' | 'archived'
export type StepTypeValue =
  | 'requirement'
  | 'approval'
  | 'notification'
  | 'decision'
  | 'handoff'

export type ParamDraftRow = {
  id: string
  key: string
  value: string
  unit: string
}

export type StepDraftRow = {
  id: string
  stepKey: string
  stepType: StepTypeValue
  role: string
  condition: string
  rejectBranch: string
}

export type AiTurnNote = {
  id: string
  prompt: string
  summary: string
}

export const rulesStyles = stylex.create({
  workbenchGrid: {
    gridTemplateColumns: {
      default: 'minmax(17rem, 21rem) minmax(0, 1fr)',
      '@media (max-width: 60rem)': '1fr',
    },
    alignItems: 'start',
  },
  listScroll: {
    maxHeight: 'min(74dvh, 46rem)',
    overflowY: 'auto',
  },
  listRowActive: {
    backgroundColor: 'var(--color-background-muted)',
  },
})

export const RULE_TYPE_OPTIONS = [
  { value: 'scheduling', label: '调度算法' },
  { value: 'validation', label: '拆单与校验' },
  { value: 'time_window', label: '时窗校验' },
  { value: 'calculation', label: '核算与计费逻辑' },
  { value: 'masking', label: '数据脱敏' },
  { value: 'risk_control', label: '安全风控' },
  { value: 'permission', label: '权限校验' },
  { value: 'audit', label: '操作审计' },
  { value: 'data_scope', label: '数据权限' },
  { value: 'state_machine', label: '状态流转校验' },
  { value: 'amount_limit', label: '金额上限校验' },
  { value: 'approval_threshold', label: '审批阈值' },
  { value: 'notification', label: '消息通知' },
  { value: 'idempotency', label: '幂等校验' },
  { value: 'concurrency', label: '并发校验' },
]

export const SCOPE_OPTIONS = [
  { value: 'universal', label: '通用' },
  { value: 'industry', label: '行业级' },
  { value: 'customer', label: '项目级' },
]

export const SEVERITY_OPTIONS = [
  { value: 'blocking', label: '强校验' },
  { value: 'warning', label: '预警提示' },
  { value: 'info', label: '参考说明' },
]

export const STATUS_OPTIONS = [
  { value: 'active', label: '已启用' },
  { value: 'draft', label: '草稿' },
  { value: 'archived', label: '已归档' },
]

export const STEP_TYPE_OPTIONS = [
  { value: 'requirement', label: '发起 / 业务执行' },
  { value: 'decision', label: '条件分支' },
  { value: 'approval', label: '人工审批' },
  { value: 'handoff', label: '人工指派 / 交接' },
  { value: 'notification', label: '消息触达' },
]

export function scopeLabel(scope: string): string {
  return SCOPE_OPTIONS.find((item) => item.value === scope)?.label ?? scope
}

export function ruleTypeLabel(ruleType: string): string {
  return (
    RULE_TYPE_OPTIONS.find((item) => item.value === ruleType)?.label ?? ruleType
  )
}

export function severityMeta(severity: string | null): {
  label: string
  variant: 'error' | 'warning' | 'info' | 'neutral'
} {
  if (severity === 'blocking') return { label: '强校验', variant: 'error' }
  if (severity === 'warning') return { label: '预警', variant: 'warning' }
  if (severity === 'info') return { label: '参考', variant: 'info' }
  return { label: severity || '未设置', variant: 'neutral' }
}

export function statusMeta(status: string): {
  label: string
  variant: 'success' | 'warning' | 'neutral'
} {
  if (status === 'active') return { label: '已启用', variant: 'success' }
  if (status === 'draft') return { label: '草稿', variant: 'warning' }
  return { label: '已归档', variant: 'neutral' }
}

export function stepTypeLabel(stepType: string): string {
  return (
    STEP_TYPE_OPTIONS.find((item) => item.value === stepType)?.label ?? stepType
  )
}

// 服务端语义分类与页面规则类型表不是同一套取值，这里显式映射，
// 避免下拉框落到表外值导致显示空白。
const DRAFT_RULE_TYPE_MAP: Record<string, string> = {
  approval: 'approval_threshold',
  permission: 'permission',
  calculation: 'calculation',
  notification: 'notification',
  sla: 'time_window',
  state_transition: 'state_machine',
  validation: 'validation',
}

const DRAFT_STEP_TYPES: StepTypeValue[] = [
  'requirement',
  'approval',
  'notification',
  'decision',
  'handoff',
]

export function draftRuleType(ruleType: string): string {
  const mapped = DRAFT_RULE_TYPE_MAP[ruleType]
  if (mapped && RULE_TYPE_OPTIONS.some((item) => item.value === mapped)) {
    return mapped
  }
  return 'validation'
}

export function draftStepType(stepType: string): StepTypeValue {
  return DRAFT_STEP_TYPES.includes(stepType as StepTypeValue)
    ? (stepType as StepTypeValue)
    : 'requirement'
}
