import type { ConfirmationQuestionOption } from './confirmation'
import { ApiError, getToken, request } from './http'

export type AssistantQuestionItem =
  | string
  | {
      question: string
      why?: string | null
      options?: ConfirmationQuestionOption[]
      required?: boolean
    }

export interface AssemblyRun extends Record<string, unknown> {
  id: string
  project_id: string | null
  idempotency_key: string | null
  input_text: string
  intent: Record<string, unknown>
  assistant_text: string | null
  assistant_questions: AssistantQuestionItem[]
  model: string | null
  status: string
  error: string | null
  created_at: string | null
}

export interface AssemblyCandidate extends Record<string, unknown> {
  id: string
  run_id: string
  template_id: string | null
  template_code: string | null
  template_name: string | null
  atom_id: string | null
  atom_code: string | null
  atom_name: string | null
  atom_version_id: string | null
  semver: string | null
  module_id: string | null
  module_path?: string | null
  module_l1?: string | null
  module_l2?: string | null
  origin?: string | null
  priority?: string | null
  description?: string | null
  estimate_total?: number | null
  object_type: string | null
  object_label: string | null
  proposed_config: Record<string, unknown>
  missing_slots: string[]
  reasons: string[]
  confidence: number
  score: number
  status: string
  review_note: string | null
  created_at: string | null
}

export type AssemblyRunDetail = {
  run: AssemblyRun
  candidates: AssemblyCandidate[]
}

/**
 * 项目级待审池：跨全部轮次的未采纳候选。
 * 清单不再随选中轮次切换，上一轮没采纳的候选不会因为又聊了一轮而消失。
 */
export function listProjectPendingCandidates(
  projectId: string,
): Promise<AssemblyCandidate[]> {
  const search = new URLSearchParams({
    project_id: projectId,
    limit: '200',
  })
  return request<AssemblyCandidate[]>(
    `/agent/review-queue?${search.toString()}`,
  )
}

export type AssemblyIntentInput = {
  action: string
  object: string
  config?: Record<string, unknown>
  permissions?: string[]
  rules?: string[]
}

export type CompositionTemplateSummary = {
  id: string
  code: string
  name: string
  description: string | null
  version: string
  status: string
  item_count: number
  updated_at: string | null
}

export function listCompositionTemplates(): Promise<
  CompositionTemplateSummary[]
> {
  return request<CompositionTemplateSummary[]>('/composition-templates')
}

export function instantiateCompositionTemplate(
  templateId: string,
  payload: { project_id: string; include_optional?: boolean },
): Promise<{ created_count?: number; items?: unknown[] }> {
  return request(
    `/composition-templates/${encodeURIComponent(templateId)}/instantiate`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}

export type StreamToolCallEvent = {
  id: string
  name: string
  target?: string
  status: 'pending' | 'running' | 'complete' | 'error'
  duration?: string
}

export type RequirementChatStreamHandlers = {
  onDelta: (text: string) => void
  onThinking?: (chars: number) => void
  onToolCall?: (call: StreamToolCallEvent) => void
  onQuestionsReady?: (questions: AssistantQuestionItem[]) => void
  /**
   * 流开始事件：后端在第一个 delta 之前下发本轮预生成的 run id。
   * 仅用于流式期间的去重提示；若幂等键命中已有 run，done 事件里的
   * run.id 才是权威值，onRun 会以它覆盖这里拿到的 id。
   */
  onRunStart?: (runId: string) => void
  onRun: (run: AssemblyRunDetail) => void | Promise<void>
}

export async function streamRequirementChat(
  projectId: string,
  message: string,
  idempotencyKey: string,
  handlers: RequirementChatStreamHandlers,
): Promise<void> {
  const headers = new Headers({ 'Content-Type': 'application/json' })
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch('/api/v1/agent/chat/stream', {
    method: 'POST',
    headers,
    body: JSON.stringify({
      project_id: projectId,
      message,
      idempotency_key: idempotencyKey,
    }),
  })
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as {
      error?: { code?: string; message?: string }
      detail?: unknown
    } | null
    const detailMessage =
      payload?.error?.message ||
      (typeof payload?.detail === 'string' ? payload.detail : null)
    throw new ApiError(
      detailMessage || `装配请求失败（HTTP ${response.status}）`,
      response.status,
      payload?.error?.code,
    )
  }
  if (!response.body) {
    throw new ApiError('当前浏览器不支持流式响应', 0)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let boundary = buffer.indexOf('\n\n')
    while (boundary >= 0) {
      const chunk = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      boundary = buffer.indexOf('\n\n')
      const dataLine = chunk
        .split('\n')
        .find((line) => line.startsWith('data:'))
      if (!dataLine) continue
      let event: Record<string, unknown>
      try {
        event = JSON.parse(dataLine.slice(5).trim()) as Record<string, unknown>
      } catch {
        continue
      }
      if (event.type === 'delta') {
        handlers.onDelta(String(event.text ?? ''))
      } else if (event.type === 'thinking') {
        const chars = Number(event.chars ?? 0)
        handlers.onThinking?.(Number.isFinite(chars) ? Math.max(0, chars) : 0)
      } else if (event.type === 'tool_call') {
        const statusRaw = String(event.status ?? 'complete')
        const status: StreamToolCallEvent['status'] =
          statusRaw === 'running' ||
          statusRaw === 'error' ||
          statusRaw === 'pending'
            ? statusRaw
            : 'complete'
        handlers.onToolCall?.({
          id: String(event.id ?? ''),
          name: String(event.name ?? '工具调用'),
          target: event.target ? String(event.target) : undefined,
          status,
          duration: event.duration ? String(event.duration) : undefined,
        })
      } else if (event.type === 'questions_ready') {
        if (Array.isArray(event.questions)) {
          handlers.onQuestionsReady?.(
            event.questions as AssistantQuestionItem[],
          )
        }
      } else if (event.type === 'run') {
        // 流开始提示：id 仅用于流式期间去重，最终以 done 事件的 run.id 为准
        const runId = String(event.run_id ?? '')
        if (runId) handlers.onRunStart?.(runId)
      } else if (event.type === 'error') {
        throw new ApiError(String(event.error || '模型调用失败'), 500)
      } else if (event.type === 'done') {
        await handlers.onRun(event.run as AssemblyRunDetail)
        return
      }
    }
  }
  // 流结束但始终没收到 done：按失败处理，走调用方的 catch 路径
  throw new ApiError('装配流意外结束，未收到完整回复', 0, 'STREAM_INTERRUPTED')
}

export type ChatRequest = {
  project_id: string
  message: string
  idempotency_key: string
}

export function createRequirementChat(
  body: ChatRequest,
): Promise<AssemblyRunDetail> {
  return request<AssemblyRunDetail>('/agent/chat', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function createAssemblyRun(
  projectId: string,
  text: string,
  idempotencyKey: string,
  intent?: AssemblyIntentInput,
): Promise<AssemblyRunDetail> {
  return request<AssemblyRunDetail>('/agent/runs', {
    method: 'POST',
    body: JSON.stringify({
      project_id: projectId,
      text,
      idempotency_key: idempotencyKey,
      ...(intent ? { intent } : {}),
    }),
  })
}

export function listAssemblyRuns(
  projectId: string,
  limit = 50,
  offset = 0,
): Promise<AssemblyRun[]> {
  const params = new URLSearchParams({
    project_id: projectId,
    limit: String(limit),
    offset: String(offset),
  })
  return request<AssemblyRun[]>(`/agent/runs?${params.toString()}`)
}

export function getAssemblyRun(runId: string): Promise<AssemblyRunDetail> {
  return request<AssemblyRunDetail>(`/agent/runs/${encodeURIComponent(runId)}`)
}

export function reviewAssemblyCandidate(params: {
  candidateId: string
  decision: 'approve' | 'reject'
  note?: string
  force?: boolean
  slotValues?: Record<string, string>
  /** 驳回时勾选「本期明确不做」：服务端同步沉淀范围红线记忆。 */
  excludeFromScope?: boolean
}): Promise<{
  candidate: AssemblyCandidate
  requirement: Record<string, unknown> | null
}> {
  return request(
    `/agent/candidates/${encodeURIComponent(params.candidateId)}/review`,
    {
      method: 'POST',
      body: JSON.stringify({
        decision: params.decision,
        note: params.note,
        force: params.force ?? false,
        slot_values: params.slotValues ?? {},
        exclude_from_scope: params.excludeFromScope ?? false,
      }),
    },
  )
}
