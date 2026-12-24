import { ApiError, request } from './http'

export interface ProjectListItem extends Record<string, unknown> {
  id: string
  code: string
  name: string
  customer_id: string | null
  customer_name: string | null
  industry: string | null
  endpoints?: string[]
  tech_stack?: string[]
  region: string | null
  stage: string
  department: string | null
  created_by: string | null
  status: string
  owner_id: string | null
  owner_name: string | null
  latest_review_id?: string | null
  latest_review_status?: string | null
  latest_review_version?: number | null
  submitted_by?: string | null
  submitted_by_name?: string | null
  submitted_at?: string | null
  submit_comment?: string | null
  prototype_page_count?: number
  document_version_count?: number
  requirement_count: number
  included_count: number
  standard_count: number
  variant_count: number
  total_hours: number
  updated_at: string | null
}

export type ProjectListResponse = {
  total: number
  items: ProjectListItem[]
  counts: Record<string, number>
  limit: number
  offset: number
}

export interface RequirementEffectiveScope {
  description: string | null
  roles: string[]
  terminals: string[]
}

export interface ProjectRequirement extends Record<string, unknown> {
  id: string
  code: string
  name: string
  atom_id: string | null
  atom_code: string | null
  atom_name: string | null
  module_path: string | null
  atom_version_id: string | null
  semver: string | null
  origin?: string
  custom_module_path?: string | null
  description?: string | null
  effective_scope?: RequirementEffectiveScope
  derived_variant_id: string | null
  variant_config: Record<string, unknown>
  status: string
  priority: string
  role: string | null
  terminal: string | null
  project_rules: unknown[]
  customer_scope: string[]
  /** 客户可见名称：内部信息被脱敏后用于客户文档投影。 */
  customer_name: string
  exclusions: unknown[]
  estimate: Record<string, number>
  estimate_total: number
  auto_added: boolean
  source: string
  /** AI 产出的实现层：frontend / backend / both；模型没给时为空，由规则兜底。 */
  layer?: 'frontend' | 'backend' | 'both' | null
  /** AI 产出的所属页面名；页面清单优先按它归组，缺失才回退模块路径第二段。 */
  page_name?: string | null
  /** 该功能依赖的后端能力名称，用于把页面与后端功能串成闭环。 */
  backend_dependencies?: string[] | null
  acceptance_overrides?: unknown[]
}

export type ProjectFlowStep = {
  label: string
  role?: string | null
  sla?: string | null
  stepType?: 'process' | 'decision' | 'approval' | 'notification' | 'handoff'
  decisionLabel?: string | null
  passLabel?: string | null
  exceptionLabel?: string | null
  exceptionAction?: string | null
  exceptionLoopBack?: boolean
  exceptionLoopTargetIndex?: number | null
}

export type ProjectFlowItem = {
  id: string
  project_id: string
  title: string
  steps: ProjectFlowStep[]
  related_requirement_codes: string[]
  source: 'agent' | 'manual'
  status: 'draft' | 'confirmed' | 'archived'
  assembly_run_id: string | null
  note: string | null
  created_at: string | null
  updated_at: string | null
}

export function listProjectFlows(
  projectId: string,
): Promise<ProjectFlowItem[]> {
  return request<ProjectFlowItem[]>(
    `/projects/${encodeURIComponent(projectId)}/flows`,
  )
}

export function createProjectFlow(
  projectId: string,
  payload: {
    title: string
    steps: ProjectFlowStep[]
    related_requirement_codes?: string[]
    note?: string | null
  },
): Promise<ProjectFlowItem> {
  return request<ProjectFlowItem>(
    `/projects/${encodeURIComponent(projectId)}/flows`,
    { method: 'POST', body: JSON.stringify(payload) },
  )
}

export function updateProjectFlow(
  projectId: string,
  flowId: string,
  payload: {
    title?: string
    steps?: ProjectFlowStep[]
    related_requirement_codes?: string[]
    note?: string | null
  },
): Promise<ProjectFlowItem> {
  return request<ProjectFlowItem>(
    `/projects/${encodeURIComponent(projectId)}/flows/${encodeURIComponent(flowId)}`,
    { method: 'PATCH', body: JSON.stringify(payload) },
  )
}

export function confirmProjectFlow(
  projectId: string,
  flowId: string,
): Promise<ProjectFlowItem> {
  return request<ProjectFlowItem>(
    `/projects/${encodeURIComponent(projectId)}/flows/${encodeURIComponent(flowId)}/confirm`,
    { method: 'POST' },
  )
}

export function deleteProjectFlow(
  projectId: string,
  flowId: string,
): Promise<{ id: string; deleted: boolean }> {
  return request<{ id: string; deleted: boolean }>(
    `/projects/${encodeURIComponent(projectId)}/flows/${encodeURIComponent(flowId)}`,
    { method: 'DELETE' },
  )
}

export type ProjectDetail = {
  id: string
  initial_brief: string | null
  revision: number
  revision_locked: boolean
  approved_hash: string | null
  approved_review_id: string | null
  can_confirm_questions: boolean
  code: string
  name: string
  customer_id: string | null
  customer_name: string | null
  industry: string | null
  endpoints?: string[]
  tech_stack?: string[]
  region: string | null
  stage: string
  department: string | null
  created_by: string | null
  created_by_name?: string | null
  owner_id: string | null
  owner_name: string | null
  business_date: string | null
  source_dir: string | null
  status: string
  updated_at: string | null
  requirements: ProjectRequirement[]
  requirement_count: number
  included_count: number
  prototype_page_count?: number
  document_version_count?: number
  totals: Record<string, number>
  total_hours: number
}

export function listProjects(params: {
  q?: string
  stage?: string
  limit: number
  offset: number
  includeArchived?: boolean
}): Promise<ProjectListResponse> {
  const search = new URLSearchParams()
  if (params.q) search.set('q', params.q)
  if (params.stage) search.set('stage', params.stage)
  search.set('limit', String(params.limit))
  search.set('offset', String(params.offset))
  search.set('include_archived', String(params.includeArchived ?? false))
  return request<ProjectListResponse>(`/projects?${search.toString()}`)
}

export function createProject(payload: {
  code: string
  initial_brief?: string
  name: string
  stage?: string
  customer_id?: string | null
  industry?: string | null
  endpoints?: string[]
  tech_stack?: string[]
}): Promise<{ id: string; code: string; name: string; stage: string }> {
  return request('/projects', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateProject(
  projectId: string,
  payload: {
    name?: string
    industry?: string | null
    endpoints?: string[]
    tech_stack?: string[]
    initial_brief?: string | null
    sync_requirement_terminals?: boolean
    stage?: string
    status?: string
  },
): Promise<ProjectDetail> {
  return request<ProjectDetail>(`/projects/${encodeURIComponent(projectId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export async function getProject(projectId: string): Promise<ProjectDetail> {
  if (/^prj_[a-f0-9]{24}$/.test(projectId)) {
    return request(`/projects/${encodeURIComponent(projectId)}`)
  }
  let offset = 0
  for (;;) {
    const result = await listProjects({
      q: projectId,
      limit: 200,
      offset,
      includeArchived: true,
    })
    const match = result.items.find(
      (row) => row.code === projectId || row.id === projectId,
    )
    if (match) return request(`/projects/${encodeURIComponent(match.id)}`)
    offset += result.items.length
    if (!result.items.length || offset >= result.total)
      throw new ApiError('项目不存在或无权访问', 404)
  }
}

export type GreenfieldRequirementInput = {
  code: string
  name: string
  custom_module_path?: string
  description?: string
  /** 工时由 AI 生成：新增时不传，入库后由 ai-estimate 回填。 */
  estimate?: Record<string, number>
  priority?: string
  terminal?: string
  layer?: 'frontend' | 'backend' | 'both'
  page_name?: string
}

export type AiEstimateResult = {
  id: string
  code: string
  name: string
  estimate: Record<string, number>
  estimate_total: number
  model: string
  reason: string
}

/** 让 AI 为一条库外共创功能生成五岗位工时；已有工时再生成需要 estimate.edit。 */
export function aiEstimateRequirement(
  projectId: string,
  requirementId: string,
): Promise<AiEstimateResult> {
  return request(
    `/projects/${encodeURIComponent(projectId)}/requirements/${encodeURIComponent(requirementId)}/ai-estimate`,
    { method: 'POST' },
  )
}

export function createGreenfieldRequirement(
  projectId: string,
  payload: GreenfieldRequirementInput,
): Promise<ProjectRequirement> {
  return request(`/projects/${encodeURIComponent(projectId)}/requirements`, {
    method: 'POST',
    body: JSON.stringify({
      code: payload.code,
      name: payload.name,
      origin: 'greenfield',
      custom_module_path: payload.custom_module_path || null,
      description: payload.description || null,
      estimate: payload.estimate ?? null,
      priority: payload.priority ?? 'P1',
      terminal: payload.terminal || null,
      layer: payload.layer ?? null,
      page_name: payload.page_name || null,
      source: 'manual',
    }),
  })
}

export interface ProjectMemoryItem extends Record<string, unknown> {
  id: string
  category: 'fact' | 'decision' | 'exclusion' | 'waiver' | 'preference'
  title: string
  content: string
  scope_key: string | null
  status: 'pending' | 'active' | 'rejected' | 'superseded' | 'withdrawn'
  source:
    | 'system'
    | 'human'
    | 'ai'
    | 'question'
    | 'candidate_reject'
    | 'closure_review'
  source_ref: Record<string, unknown>
  supersedes_id: string | null
  proposed_by: string | null
  confirmed_at: string | null
  created_at: string
  updated_at: string
}

export type ProjectMemoryStats = {
  total_active: number
  total_pending: number
  pending_count: number
  by_category: Record<string, number>
}

export type ProjectMemoryListResponse = {
  items: ProjectMemoryItem[]
  stats: ProjectMemoryStats
}

export type ProjectMemoryCategory =
  | 'fact'
  | 'decision'
  | 'exclusion'
  | 'waiver'
  | 'preference'

export async function listProjectMemory(
  projectId: string,
  params: { status?: 'active' | 'pending' | 'all'; category?: string } = {},
): Promise<ProjectMemoryListResponse> {
  const search = new URLSearchParams()
  if (params.status) search.set('status', params.status)
  if (params.category) search.set('category', params.category)
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return request<ProjectMemoryListResponse>(
    `/projects/${encodeURIComponent(projectId)}/memory${suffix}`,
  )
}

/** 人工新增记忆（含质检「豁免此项」写入 waiver）；同主题自动取代旧条。 */
export function createProjectMemory(
  projectId: string,
  payload: {
    category: ProjectMemoryCategory
    title?: string
    content: string
    scope_key?: string | null
    source?: 'human' | 'closure_review'
    source_ref?: Record<string, unknown>
  },
): Promise<ProjectMemoryItem> {
  return request<ProjectMemoryItem>(
    `/projects/${encodeURIComponent(projectId)}/memory`,
    { method: 'POST', body: JSON.stringify(payload) },
  )
}

/** 编辑记忆：服务端新建生效版本并取代旧条，不原地覆写。 */
export function updateProjectMemory(
  projectId: string,
  memoryId: string,
  payload: {
    title?: string
    content?: string
    category?: ProjectMemoryCategory
    scope_key?: string | null
  },
): Promise<ProjectMemoryItem> {
  return request<ProjectMemoryItem>(
    `/projects/${encodeURIComponent(projectId)}/memory/${encodeURIComponent(memoryId)}`,
    { method: 'PATCH', body: JSON.stringify(payload) },
  )
}

/** 确认待确认的 AI 提议为生效（可选带上修改后的字段）。 */
export function confirmProjectMemory(
  projectId: string,
  memoryId: string,
  payload: {
    title?: string
    content?: string
    category?: ProjectMemoryCategory
  } = {},
): Promise<ProjectMemoryItem> {
  return request<ProjectMemoryItem>(
    `/projects/${encodeURIComponent(projectId)}/memory/${encodeURIComponent(memoryId)}/confirm`,
    { method: 'POST', body: JSON.stringify(payload) },
  )
}

export function rejectProjectMemory(
  projectId: string,
  memoryId: string,
): Promise<ProjectMemoryItem> {
  return request<ProjectMemoryItem>(
    `/projects/${encodeURIComponent(projectId)}/memory/${encodeURIComponent(memoryId)}/reject`,
    { method: 'POST' },
  )
}

export function withdrawProjectMemory(
  projectId: string,
  memoryId: string,
): Promise<ProjectMemoryItem> {
  return request<ProjectMemoryItem>(
    `/projects/${encodeURIComponent(projectId)}/memory/${encodeURIComponent(memoryId)}/withdraw`,
    { method: 'POST' },
  )
}
