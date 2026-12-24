import { ApiError, clearToken, getToken } from './http.ts'

export type ClosureReviewStatus = 'unreviewed' | 'current' | 'stale'
export type ClosureVerdict = 'closed' | 'gaps' | 'insufficient'
export type ClosureSeverity = 'blocker' | 'clarify' | 'suggestion'

export type ClosureIssue = {
  title: string
  dimension: string
  severity: ClosureSeverity
  requirement_ids: string[]
  evidence: string
  suggestion: string
  suggested_answers?: string[]
  /** 服务端计算的稳定问题指纹；「豁免此项」据此写入 waiver 记忆。 */
  fingerprint?: string
}

export type ClosureReviewReport = {
  scope_hash: string
  verdict: ClosureVerdict
  summary: string
  issues: ClosureIssue[]
  model: string
  reviewed_at: string
  /** 2.0：第几轮审核（初审 1 / 复审 >=2）。 */
  round?: number | null
  /** 2.0：被已生效豁免过滤掉的问题数。 */
  waived_count?: number | null
}

export type ClosureReviewResponse = {
  status: ClosureReviewStatus
  scope_hash: string
  review: ClosureReviewReport | null
}

export type ClosureReviewResult = ClosureReviewResponse

export class ClosureReviewResponseError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ClosureReviewResponseError'
  }
}

const BASE = '/api/v1'

const SAFE_CLOSURE_REVIEW_MESSAGES: Record<string, string> = {
  CLOSURE_REVIEW_EMPTY_PROJECT:
    '项目暂无已纳入需求，请先补充方案清单后再发起闭环审核。',
  CLOSURE_REVIEW_SCOPE_TOO_LARGE:
    '当前方案超出单次闭环审核范围，请精简或拆分需求后重试。',
  CLOSURE_REVIEW_MODEL_FAILED: '模型审核失败，请稍后重试。',
  CLOSURE_REVIEW_OUTPUT_INVALID: '模型返回的审核结果不完整或自相矛盾，请重试。',
}

function stringValue(value: unknown): string {
  if (typeof value === 'string') return value
  if (value === null || value === undefined) return ''
  return String(value)
}

function responseError(message: string): ClosureReviewResponseError {
  return new ClosureReviewResponseError(message)
}

function normalizeIssue(value: unknown): ClosureIssue {
  if (!value || typeof value !== 'object') {
    throw responseError('审核结果校验失败：问题项格式不正确，请重试。')
  }
  const row = value as Record<string, unknown>
  if (
    row.severity !== 'blocker' &&
    row.severity !== 'clarify' &&
    row.severity !== 'suggestion'
  ) {
    throw responseError('审核结果校验失败：问题严重级别不正确，请重试。')
  }
  if (!Array.isArray(row.requirement_ids)) {
    throw responseError('审核结果校验失败：关联需求格式不正确，请重试。')
  }
  const suggestedAnswers = Array.isArray(row.suggested_answers)
    ? row.suggested_answers
        .filter((item): item is string => typeof item === 'string')
        .map((item) => item.trim())
        .filter(Boolean)
    : undefined
  const fingerprint = stringValue(row.fingerprint).trim()
  return {
    title: stringValue(row.title).trim(),
    dimension: stringValue(row.dimension).trim(),
    severity: row.severity,
    requirement_ids: row.requirement_ids.filter(
      (id): id is string => typeof id === 'string' && Boolean(id.trim()),
    ),
    evidence: stringValue(row.evidence).trim(),
    suggestion: stringValue(row.suggestion).trim(),
    ...(suggestedAnswers && suggestedAnswers.length > 0
      ? { suggested_answers: suggestedAnswers }
      : {}),
    ...(fingerprint ? { fingerprint } : {}),
  }
}

function normalizeReview(value: unknown): ClosureReviewReport | null {
  if (value === null || value === undefined) return null
  if (typeof value !== 'object') {
    throw responseError('审核结果校验失败：报告格式不正确，请重试。')
  }
  const row = value as Record<string, unknown>
  if (
    row.verdict !== 'closed' &&
    row.verdict !== 'gaps' &&
    row.verdict !== 'insufficient'
  ) {
    throw responseError('审核结果校验失败：结论不正确，请重试。')
  }
  if (!Array.isArray(row.issues)) {
    throw responseError('审核结果校验失败：问题清单格式不正确，请重试。')
  }
  const round =
    typeof row.round === 'number' && Number.isFinite(row.round)
      ? row.round
      : null
  const waivedCount =
    typeof row.waived_count === 'number' && Number.isFinite(row.waived_count)
      ? row.waived_count
      : null
  return {
    scope_hash: stringValue(row.scope_hash),
    verdict: row.verdict,
    summary: stringValue(row.summary).trim(),
    issues: row.issues.map((issue) => normalizeIssue(issue)),
    model: stringValue(row.model),
    reviewed_at: stringValue(row.reviewed_at),
    round,
    waived_count: waivedCount,
  }
}

function assertConsistentReview(result: ClosureReviewResult): void {
  const { status, scope_hash: scopeHash, review } = result
  if (!scopeHash) {
    throw responseError('审核结果校验失败：缺少范围指纹，请重试。')
  }
  if (status === 'unreviewed') {
    if (review) {
      throw responseError('审核结果校验失败：未审核状态不应携带报告，请重试。')
    }
    return
  }
  if (!review) {
    throw responseError('审核结果校验失败：当前状态缺少报告，请重试。')
  }
  if (!review.scope_hash) {
    throw responseError('审核结果校验失败：报告缺少范围指纹，请重试。')
  }
  if (status === 'current' && review.scope_hash !== scopeHash) {
    throw responseError('审核结果校验失败：报告与当前范围不一致，请重新审核。')
  }
  if (status === 'stale' && review.scope_hash === scopeHash) {
    throw responseError(
      '审核结果校验失败：过期报告与当前范围指纹相同，请重新审核。',
    )
  }
  if (!review.summary) {
    throw responseError('审核结果校验失败：报告缺少结论摘要，请重试。')
  }
  const blocking = review.issues.filter(
    (issue) => issue.severity === 'blocker' || issue.severity === 'clarify',
  )
  if (review.verdict === 'closed' && blocking.length > 0) {
    throw responseError(
      '审核结果校验失败：已闭环结论包含阻断问题，请重新审核。',
    )
  }
  if (review.verdict !== 'closed' && blocking.length === 0) {
    throw responseError(
      '审核结果校验失败：未闭环结论缺少阻断问题，请重新审核。',
    )
  }
}

export function normalizeClosureResult(payload: unknown): ClosureReviewResult {
  if (!payload || typeof payload !== 'object') {
    throw responseError('审核结果校验失败：接口返回格式不正确，请重试。')
  }
  const row = payload as Record<string, unknown>
  const status = row.status
  if (status !== 'unreviewed' && status !== 'current' && status !== 'stale') {
    throw responseError('审核结果校验失败：未知状态，请重试。')
  }
  const result: ClosureReviewResult = {
    status,
    scope_hash: stringValue(row.scope_hash),
    review: normalizeReview(row.review),
  }
  assertConsistentReview(result)
  return result
}

function parseErrorPayload(payload: unknown): {
  code: string
  message: string
} {
  if (!payload || typeof payload !== 'object') {
    return { code: '', message: '' }
  }
  const body = payload as {
    detail?: unknown
    error?: { code?: unknown; message?: unknown }
    message?: unknown
  }
  const detail = body.detail
  let code = ''
  let message = ''
  if (detail && typeof detail === 'object') {
    const row = detail as Record<string, unknown>
    code = stringValue(row.code)
    message = stringValue(row.message)
  } else if (typeof detail === 'string') {
    message = detail
  }
  if (!code) code = stringValue(body.error?.code)
  if (!message) message = stringValue(body.error?.message)
  if (!message) message = stringValue(body.message)
  return { code, message }
}

async function closureRequest(
  path: string,
  init?: RequestInit,
): Promise<unknown> {
  const headers = new Headers(init?.headers)
  if (!headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`${BASE}${path}`, { ...init, headers })
  const payload = (await response.json().catch(() => null)) as unknown
  if (!response.ok) {
    if (response.status === 401 && token && token === getToken()) {
      clearToken()
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event('atomicreq:logout'))
      }
    }
    const { code, message } = parseErrorPayload(payload)
    throw new ApiError(
      message || `请求失败（${response.status}）`,
      response.status,
      code || undefined,
    )
  }
  return payload
}

function closureReviewPath(projectId: string): string {
  return `/projects/${encodeURIComponent(projectId)}/closure-review`
}

export async function fetchClosureReview(
  projectId: string,
  signal?: AbortSignal,
): Promise<ClosureReviewResult> {
  const payload = await closureRequest(closureReviewPath(projectId), {
    signal,
  })
  return normalizeClosureResult(payload)
}

export async function runClosureReview(
  projectId: string,
  options?: AbortSignal | { signal?: AbortSignal; extraInstruction?: string },
): Promise<ClosureReviewResult> {
  const resolved =
    options && options instanceof AbortSignal
      ? { signal: options }
      : (options ?? {})
  const body: Record<string, string> = {}
  const extra = resolved.extraInstruction?.trim()
  if (extra) body.extra_instruction = extra
  const payload = await closureRequest(closureReviewPath(projectId), {
    method: 'POST',
    body: JSON.stringify(body),
    signal: resolved.signal,
  })
  return normalizeClosureResult(payload)
}

export async function draftClosureAcceptance(
  projectId: string,
  requirementIds: string[],
): Promise<Record<string, string>> {
  const payload = (await closureRequest(
    `${closureReviewPath(projectId)}/draft-acceptance`,
    {
      method: 'POST',
      body: JSON.stringify({ requirement_ids: requirementIds }),
    },
  )) as { drafts?: Record<string, string> }
  return payload?.drafts ?? {}
}

export function closureReviewErrorMessage(error: unknown): string {
  if (error instanceof ClosureReviewResponseError) {
    return error.message
  }
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return '登录状态已失效，请重新登录后重试。'
    }
    if (error.status === 403) {
      return '当前账号没有审核该项目的权限。'
    }
    if (error.code && SAFE_CLOSURE_REVIEW_MESSAGES[error.code]) {
      const fallback = SAFE_CLOSURE_REVIEW_MESSAGES[error.code]
      return error.message && error.message !== `请求失败（${error.status}）`
        ? error.message
        : fallback
    }
    return `审核服务不可用（HTTP ${error.status}），请稍后重试。`
  }
  return '审核服务不可用，请检查网络后重试。'
}
