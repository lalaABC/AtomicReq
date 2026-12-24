import {
  type ClosureReviewResult,
  type ClosureVerdict,
  normalizeClosureResult,
} from './closureReview.ts'
import { request } from './http.ts'

export type ScopeReadinessBlocker = {
  code: string
  title: string
  message: string
  target_tab: 'scope' | 'proto' | 'review'
}

export type PendingEstimateRequirement = {
  id: string
  code: string
  name: string
}

export type ScopeReadiness = {
  included_count: number
  has_included: boolean
  unresolved_question_count: number | null
  questions_cleared: boolean
  closure_status: string
  closure_verdict: ClosureVerdict | null
  closure_passed: boolean
  pending_estimate_count: number
  pending_estimate_requirements: PendingEstimateRequirement[]
  estimates_completed: boolean
  ready: boolean
  blockers: ScopeReadinessBlocker[]
}

export type BatchEstimateFailure = {
  id: string
  code: string
  name: string
  message: string
}

export type BatchEstimateResult = {
  total_pending: number
  estimated_count: number
  failed_count: number
  estimated: unknown[]
  failed: BatchEstimateFailure[]
  readiness: ScopeReadiness
}

export type ReviewAndEstimateResult = ClosureReviewResult & {
  readiness: ScopeReadiness
  estimation: BatchEstimateResult | null
}

function readinessPath(projectId: string): string {
  return `/projects/${encodeURIComponent(projectId)}/closure-review/readiness`
}

export function fetchScopeReadiness(
  projectId: string,
  signal?: AbortSignal,
): Promise<ScopeReadiness> {
  return request<ScopeReadiness>(readinessPath(projectId), { signal })
}

export async function runReviewAndEstimate(
  projectId: string,
  options?: { signal?: AbortSignal; extraInstruction?: string },
): Promise<ReviewAndEstimateResult> {
  const body: Record<string, string> = {}
  const extra = options?.extraInstruction?.trim()
  if (extra) body.extra_instruction = extra
  const payload = await request<Record<string, unknown>>(
    `/projects/${encodeURIComponent(projectId)}/closure-review/review-and-estimate`,
    {
      method: 'POST',
      body: JSON.stringify(body),
      signal: options?.signal,
    },
  )
  const normalized = normalizeClosureResult(payload)
  return {
    ...normalized,
    readiness: payload.readiness as ScopeReadiness,
    estimation: (payload.estimation as BatchEstimateResult | null) ?? null,
  }
}

export function estimatePendingGreenfield(
  projectId: string,
  signal?: AbortSignal,
): Promise<BatchEstimateResult> {
  return request<BatchEstimateResult>(
    `/projects/${encodeURIComponent(projectId)}/closure-review/estimate-pending`,
    {
      method: 'POST',
      body: JSON.stringify({}),
      signal,
    },
  )
}
