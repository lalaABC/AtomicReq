import { request } from './http'

export type GrowthRoi = {
  original_hours: number
  reuse_factor: number
  reuse_hours: number
  saved_hours: number
  saved_days: number
  efficiency_pct: number
}

export type GrowthDraft = {
  code: string
  name: string
  statement: string
  module_path: string
  domain?: string | null
  sanitized_text: string
  estimate: Record<string, number>
  acceptance: string[]
  confidence: number
  reply: string
  questions: string[]
  model: string
  promotion_type?: string
  roi?: GrowthRoi
}

export type CandidateReviewAction = 'accept' | 'reject'

export type CandidateAcceptance = Pick<
  GrowthDraft,
  | 'code'
  | 'name'
  | 'module_path'
  | 'domain'
  | 'statement'
  | 'estimate'
  | 'acceptance'
>

export interface CandidateReviewItem extends Record<string, unknown> {
  id: string
  project_id: string | null
  raw_text: string
  statement: string | null
  module_path: string | null
  review_status: string
  available_actions?: CandidateReviewAction[]
  confidence: number
  draft: GrowthDraft | Record<string, never>
  matched_atom_id: string | null
  created_at: string | null
  promotion_type?: string
  roi?: GrowthRoi | null
}

export function getQuestionSummary(): Promise<{
  by_project: Record<string, number>
  total_questions: number
  projects_with_questions: number
}> {
  return request('/agent/questions/summary')
}

export function listCandidateReviews(): Promise<{
  total: number
  items: CandidateReviewItem[]
}> {
  return request('/candidates?review_status=pending&limit=100')
}

/**
 * 候审队列的共享查询定义：首页、侧栏徽标与待审工作台共用同一个 queryKey，
 * 任何一处写入后其余位置都会同步刷新。
 */
export function pendingCandidateReviews(userId?: string) {
  return {
    queryKey: ['candidate-reviews', userId] as const,
    queryFn: listCandidateReviews,
  }
}

export function draftGrowthCandidate(
  rawText: string,
): Promise<CandidateReviewItem> {
  return request('/candidates/draft', {
    method: 'POST',
    body: JSON.stringify({ raw_text: rawText }),
  })
}

export type AssetCopilotSummaryStats = {
  solution_count: number
  variant_count: number
  atom_count: number
  rule_count: number
  process_count: number
  pending_candidate_count: number
}

export type AssetCopilotSummaryResponse = {
  summary: AssetCopilotSummaryStats
  recent_solutions: Array<{
    id: string
    code: string
    name: string
    status: string
  }>
  pending_candidates: Array<{
    id: string
    statement: string
    promotion_type: string
  }>
}

export type AssetCopilotReference = {
  type: 'solution' | 'module_variant' | 'atom' | 'rule' | 'process' | string
  id: string
  code: string
  name: string
}

export type AssetCopilotChatResponse = {
  ok: boolean
  model: string
  reply: string
  references: AssetCopilotReference[]
  draft_seed?: string | null
  summary: AssetCopilotSummaryStats
}

export function getAssetCopilotSummary(): Promise<AssetCopilotSummaryResponse> {
  return request('/asset-copilot/summary')
}

export function chatAssetCopilot(payload: {
  message: string
  history?: Array<{ role: 'user' | 'assistant'; text: string }>
  section?: string
  active_label?: string
}): Promise<AssetCopilotChatResponse> {
  return request('/asset-copilot/chat', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

function acceptanceBody(draft: CandidateAcceptance) {
  return {
    ...draft,
    acceptance: draft.acceptance.map((scenario) => ({
      scenario,
      category: 'main',
    })),
  }
}

export function acceptCandidate(
  candidateId: string,
  draft: CandidateAcceptance,
): Promise<CandidateReviewItem> {
  return request(`/candidates/${encodeURIComponent(candidateId)}/accept`, {
    method: 'POST',
    body: JSON.stringify(acceptanceBody(draft)),
  })
}

export type CorrectionAction = (
  | { target_status: 'rejected'; asset_effect: 'archive_draft' }
  | {
      target_status: 'accepted'
      asset_effect: 'restore_draft' | 'create_draft'
    }
) & { reason_required: true }

export type DecisionDetail = {
  candidate: CandidateReviewItem
  version: string | null
  recorded_note: string | null
  available_actions: CorrectionAction[]
  blockers: string[]
  asset: {
    id: string
    code: string
    name: string
    status: string
    version_id: string | null
  } | null
  history: Array<{
    id: string
    action: 'accepted' | 'rejected' | 'corrected'
    from_status: string | null
    to_status: string | null
    original_decision_id: string | null
    previous_decision_id: string | null
    actor_id: string
    role: string
    at: string
    reason: string | null
    atom_id: string | null
    actor_name: string | null
    asset_effect: CorrectionAction['asset_effect'] | null
    asset_version_id: string | null
  }>
}

export function listCandidateDecisions(
  offset: number,
  limit: number,
): Promise<{ total: number; items: CandidateReviewItem[] }> {
  return request(`/candidates/decisions?offset=${offset}&limit=${limit}`)
}

export function getCandidateDecision(id: string): Promise<DecisionDetail> {
  return request(`/candidates/${encodeURIComponent(id)}/decision`)
}

export function correctCandidateDecision(
  id: string,
  version: string,
  reason: string,
  action: CorrectionAction,
  draft?: CandidateAcceptance,
): Promise<DecisionDetail> {
  return request(`/candidates/${encodeURIComponent(id)}/corrections`, {
    method: 'POST',
    body: JSON.stringify({
      expected_version: version,
      reason,
      target_status: action.target_status,
      asset_effect: action.asset_effect,
      ...(draft && { draft: acceptanceBody(draft) }),
    }),
  })
}

export function rejectCandidate(
  candidateId: string,
  note = '人工复核驳回',
): Promise<CandidateReviewItem> {
  return request(`/candidates/${encodeURIComponent(candidateId)}/reject`, {
    method: 'POST',
    body: JSON.stringify({ note }),
  })
}

/**
 * 按自然语言指令就地微调待审候选（复用率 / 工时 / 改名 / 删条）。
 * 只改当前待审项的草案并由服务端重算 ROI，不新建草案。
 */
export function aiTweakCandidate(
  candidateId: string,
  instruction: string,
): Promise<CandidateReviewItem> {
  return request<CandidateReviewItem>(
    `/candidates/${encodeURIComponent(candidateId)}/ai-tweak`,
    { method: 'POST', body: JSON.stringify({ instruction }) },
  )
}
