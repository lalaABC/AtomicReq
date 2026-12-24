import { request } from './http'

export interface BusinessRuleItem extends Record<string, unknown> {
  id: string
  code: string
  name: string
  rule_type: string
  scope: string
  status: string
  description: string | null
  owner_team: string | null
  current_version_id: string | null
  version: string | null
  statement: string | null
  parameter_schema: Record<string, unknown>
  default_params: Record<string, unknown>
  applies_to_type: string | null
  applies_to_id: string | null
  severity: string | null
  examples: unknown[]
  created_at: string | null
  updated_at: string | null
}

export type RuleCreateInput = {
  code: string
  name: string
  rule_type: string
  scope?: 'universal' | 'industry' | 'customer'
  description?: string | null
  statement: string
  default_params?: Record<string, unknown>
  parameter_schema?: Record<string, unknown>
  severity?: 'blocking' | 'warning' | 'info'
  status?: 'draft' | 'active' | 'archived'
  version?: string
}

export function listRules(params?: {
  q?: string
  ruleType?: string
  scope?: string
  status?: string
}): Promise<BusinessRuleItem[]> {
  const search = new URLSearchParams()
  if (params?.q) search.set('q', params.q)
  if (params?.ruleType) search.set('rule_type', params.ruleType)
  if (params?.scope) search.set('scope', params.scope)
  if (params?.status) search.set('status', params.status)
  const qs = search.toString()
  return request<BusinessRuleItem[]>(qs ? `/rules?${qs}` : '/rules')
}

export function createRule(
  payload: RuleCreateInput,
): Promise<BusinessRuleItem> {
  return request<BusinessRuleItem>('/rules', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export interface BusinessProcessStep extends Record<string, unknown> {
  id?: string
  seq: number
  step_key: string
  step_type: string
  role: string | null
  terminal: string | null
  condition: string | null
  reject_branch?: string | null
  optional: boolean
  next_step_key: string | null
}

export interface BusinessProcessItem extends Record<string, unknown> {
  id: string
  code: string
  name: string
  module_id: string | null
  scope: string
  status: string
  description: string | null
  owner_team: string | null
  current_version_id: string | null
  version: string | null
  sla_policy?: string | null
  step_count?: number
  steps?: BusinessProcessStep[]
  created_at: string | null
  updated_at: string | null
}

export type ProcessStepCreateInput = {
  seq: number
  step_key: string
  step_type:
    | 'requirement'
    | 'approval'
    | 'notification'
    | 'decision'
    | 'handoff'
  role?: string | null
  condition?: string | null
  reject_branch?: string | null
  optional?: boolean
}

export type ProcessCreateInput = {
  code: string
  name: string
  scope?: 'universal' | 'industry' | 'customer'
  description?: string | null
  sla_policy?: string | null
  status?: 'draft' | 'active' | 'archived'
  version?: string
  steps: ProcessStepCreateInput[]
}

export function listProcesses(params?: {
  q?: string
  status?: string
}): Promise<BusinessProcessItem[]> {
  const search = new URLSearchParams()
  if (params?.q) search.set('q', params.q)
  if (params?.status) search.set('status', params.status)
  const qs = search.toString()
  return request<BusinessProcessItem[]>(qs ? `/processes?${qs}` : '/processes')
}

export function getProcess(processId: string): Promise<BusinessProcessItem> {
  return request<BusinessProcessItem>(
    `/processes/${encodeURIComponent(processId)}`,
  )
}

export function createProcess(
  payload: ProcessCreateInput,
): Promise<BusinessProcessItem> {
  return request<BusinessProcessItem>('/processes', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export type RuleAiDraft = {
  code: string
  name: string
  rule_type: string
  scope: 'universal' | 'industry' | 'customer'
  statement: string
  parameter_schema: Record<string, unknown>
  default_params: Record<string, unknown>
  source: string
}

/**
 * 一句话起草通用业务规则草案：服务端确定性语义解析，零副作用、不落库。
 * 返回的草案已通过 RuleCreate 校验，可直接作为创建入参。
 */
export function aiDraftRule(prompt: string): Promise<RuleAiDraft> {
  return request<RuleAiDraft>('/rules/ai-draft', {
    method: 'POST',
    body: JSON.stringify({ prompt }),
  })
}

export type ProcessAiDraftStep = {
  seq: number
  step_key: string
  step_type:
    | 'requirement'
    | 'approval'
    | 'notification'
    | 'decision'
    | 'handoff'
  role: string | null
  condition: string | null
  inputs?: Record<string, unknown>
  reject_branch: string | null
}

export type ProcessAiDraft = {
  code: string
  name: string
  scope: 'universal' | 'industry' | 'customer'
  description: string | null
  sla_policy: string | null
  steps: ProcessAiDraftStep[]
  source: string
}

/**
 * 一句话起草通用业务流程草案：切步骤、判节点类型、识别角色、抽 SLA。
 * 返回的草案已通过 ProcessCreate 校验，可直接作为创建入参。
 */
export function aiDraftProcess(prompt: string): Promise<ProcessAiDraft> {
  return request<ProcessAiDraft>('/processes/ai-draft', {
    method: 'POST',
    body: JSON.stringify({ prompt }),
  })
}
