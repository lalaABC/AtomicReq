import { ApiError, getToken, request } from './http'

export type ProjectPrototype = {
  id: string
  projectId: string | null
  name: string
  status: string
  pageCount: number
  channels: Record<string, unknown>
  lockedPages?: string[]
  locked_pages?: string[]
  viewerUrl?: string
  adminUrl?: string
  createdAt?: string | null
  updatedAt?: string | null
}

export type PrototypeStagingPage = {
  id: string
  title?: string
  module?: string
  channel?: string
}

export type PrototypeSharedComponent = {
  id: string
  name: string
  kind?: string
  usedBy?: string[]
  description?: string
}

export type PrototypeAgentEventType =
  | 'staging_ready'
  | 'page_started'
  | 'page_written'
  | 'page_failed'
  | 'partial_failed'
  | 'heartbeat'
  | 'start'
  | 'log'
  | 'error'
  | 'done'
  | 'pages'
  | 'shared_components'
  | 'skills_loaded'
  | 'plan'
  | (string & {})

export type PrototypeAgentEvent = {
  type: PrototypeAgentEventType
  data?: unknown
  text?: string
  error?: string
  code?: number
  mode?: string
  runId?: string
  pages?: PrototypeStagingPage[]
  id?: string
  pageId?: string
  title?: string
  module?: string
  channel?: string
}

export type ProjectPrototypeRoute = {
  id: string
  title: string
  module?: string
  channel?: string
  url: string
}

export type ProjectPrototypeDetail = ProjectPrototype & {
  routes: ProjectPrototypeRoute[]
}

export type PrototypeExecutionTrace = {
  model?: string
  modelsByAgent?: Record<string, string>
  thinkingByAgent?: Record<string, string>
  skillsAvailable?: string[]
  customSkillsInjected?: string[]
  skillsRead?: string[]
  pagesWritten?: string[]
  sharedComponents?: PrototypeSharedComponent[]
  durationMs?: number
  toolCalls?: Array<{
    tool: string
    ok?: boolean
    durationMs?: number
    skillPath?: string
    pageId?: string
    error?: string
  }>
}

export type ProjectPrototypeRun = {
  id: string
  prototypeId: string
  mode: 'plan' | 'generate' | 'spec'
  status: string
  plan: Record<string, unknown>
  planHash: string | null
  executionTrace?: PrototypeExecutionTrace | null
  error: string | null
  createdAt?: string | null
}

export function listProjectPrototypes(projectId: string): Promise<{
  total: number
  items: ProjectPrototype[]
}> {
  const params = new URLSearchParams({
    project_id: projectId,
    limit: '50',
    offset: '0',
  })
  return request(`/prototypes?${params.toString()}`)
}

export function getProjectPrototype(
  prototypeId: string,
): Promise<ProjectPrototypeDetail> {
  return request(`/prototypes/${encodeURIComponent(prototypeId)}`)
}

export function createProjectPrototype(
  projectId: string,
  name: string,
): Promise<ProjectPrototype> {
  // 新建原型必填项目：没选项目就不发请求，直接告诉用户
  if (!String(projectId || '').trim()) {
    return Promise.reject(new Error('请先选择项目后再新建原型'))
  }
  return request('/prototypes', {
    method: 'POST',
    body: JSON.stringify({ project_id: projectId, name }),
  })
}

export function listPrototypeRuns(
  prototypeId: string,
  limit = 10,
): Promise<{ items: ProjectPrototypeRun[] }> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/runs?limit=${limit}`,
  )
}

export function cancelPrototypeRun(
  prototypeId: string,
  runId = 'active',
): Promise<{
  cancelled: boolean
  cancelledRunIds: string[]
  prototypeStatus: string
}> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/runs/${encodeURIComponent(runId)}/cancel`,
    {
      method: 'POST',
    },
  )
}

export function createPrototypeRun(
  prototypeId: string,
  mode: 'plan' | 'generate',
  prompt: string,
): Promise<ProjectPrototypeRun> {
  return request(`/prototypes/${encodeURIComponent(prototypeId)}/runs`, {
    method: 'POST',
    body: JSON.stringify({ mode, prompt }),
  })
}

export function approvePrototypeRun(
  prototypeId: string,
  runId: string,
  pages: string[],
  endpoints: string[] = [],
): Promise<ProjectPrototypeRun> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/runs/${encodeURIComponent(runId)}/approve`,
    {
      method: 'POST',
      body: JSON.stringify({ pages, endpoints }),
    },
  )
}

async function consumePrototypeSseStream(
  response: Response,
  onEvent: (event: PrototypeAgentEvent) => void,
): Promise<void> {
  if (!response.body) throw new ApiError('原型执行没有返回流', 502)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let failure = ''
  let completed = false
  const consume = (chunk: string) => {
    for (const block of chunk.split('\n\n')) {
      const lines = block
        .split('\n')
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trim())
      for (const line of lines) {
        if (!line) continue
        let event: PrototypeAgentEvent
        try {
          event = JSON.parse(line) as PrototypeAgentEvent
        } catch {
          onEvent({ type: 'log', text: line })
          continue
        }
        if (event.type === 'done') completed = event.code === 0
        if (event.type === 'error' || (event.type === 'done' && !completed)) {
          failure = event.error || failure || '原型执行失败'
        }
        onEvent(event)
      }
    }
  }
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''
    consume(blocks.join('\n\n'))
  }
  buffer += decoder.decode()
  consume(buffer)
  if (failure || !completed) {
    throw new Error(failure || '原型执行连接中断，请重新尝试。')
  }
}

export async function executePrototypeRun(
  prototypeId: string,
  runId: string,
  onEvent: (event: PrototypeAgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken()
  const response = await fetch(
    `/api/v1/prototypes/${encodeURIComponent(prototypeId)}/runs/${encodeURIComponent(runId)}/execute`,
    {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      signal,
    },
  )
  if (!response.ok) {
    let message = `原型执行失败（HTTP ${response.status}）`
    let errorCode: string | undefined
    try {
      const body = await response.json()
      message = body?.error?.message || message
      errorCode = body?.error?.code
    } catch {
      // Keep the HTTP status message.
    }
    throw new ApiError(message, response.status, errorCode)
  }
  await consumePrototypeSseStream(response, onEvent)
}

export async function subscribePrototypeRunEvents(
  prototypeId: string,
  runId: string,
  onEvent: (event: PrototypeAgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken()
  const response = await fetch(
    `/api/v1/prototypes/${encodeURIComponent(prototypeId)}/runs/${encodeURIComponent(runId)}/events`,
    {
      method: 'GET',
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      signal,
    },
  )
  if (!response.ok) {
    throw new ApiError(
      `原型进度重连失败（HTTP ${response.status}）`,
      response.status,
    )
  }
  await consumePrototypeSseStream(response, onEvent)
}

export function openPrototypePreview(
  prototypeId: string,
): Promise<{ viewerUrl: string; adminUrl: string; expiresIn: number }> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/preview-session`,
    {
      method: 'POST',
    },
  )
}

export function lockPrototypePage(
  prototypeId: string,
  pageId: string,
): Promise<ProjectPrototypeDetail> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/pages/${encodeURIComponent(pageId)}/lock`,
    {
      method: 'POST',
    },
  )
}

export function unlockPrototypePage(
  prototypeId: string,
  pageId: string,
): Promise<ProjectPrototypeDetail> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/pages/${encodeURIComponent(pageId)}/lock`,
    {
      method: 'DELETE',
    },
  )
}

export function updatePrototypeLockedPages(
  prototypeId: string,
  lockedPages: string[],
): Promise<ProjectPrototypeDetail> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/locked-pages`,
    {
      method: 'PUT',
      body: JSON.stringify({ locked_pages: lockedPages }),
    },
  )
}

export type PrototypeAnnotation = {
  id: string
  pageId: string
  selector: string
  rect: Record<string, number>
  note: string
  status: 'open' | 'resolved'
  authorId?: string | null
  createdAt?: string | null
}

export function listPrototypeAnnotations(
  prototypeId: string,
): Promise<{ annotations: PrototypeAnnotation[] }> {
  return request(`/prototypes/${encodeURIComponent(prototypeId)}/annotations`)
}

export function createPrototypeAnnotation(
  prototypeId: string,
  payload: {
    page_id: string
    selector: string
    rect?: Record<string, number>
    note: string
  },
): Promise<{ id: string; pageId: string; selector: string; note: string }> {
  return request(`/prototypes/${encodeURIComponent(prototypeId)}/annotations`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updatePrototypeAnnotation(
  prototypeId: string,
  annotationId: string,
  payload: { note?: string; status?: 'open' | 'resolved' },
): Promise<{ id: string; note: string; status: 'open' | 'resolved' }> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/annotations/${encodeURIComponent(annotationId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  )
}

export function deletePrototypeAnnotation(
  prototypeId: string,
  annotationId: string,
): Promise<{ deleted: string }> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/annotations/${encodeURIComponent(annotationId)}`,
    {
      method: 'DELETE',
    },
  )
}

export function revisePrototypePage(
  prototypeId: string,
  payload: {
    pageId: string
    scope?: 'page' | 'region'
    selector?: string
    instruction: string
    annotationIds?: string[]
  },
): Promise<Record<string, unknown>> {
  return request(`/prototypes/${encodeURIComponent(prototypeId)}/revise`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

/** 页面字段反写：把原型页上的字段改动同步回方案清单，返回新版本号。 */
export function writePrototypePageField(
  prototypeId: string,
  pageId: string,
  payload: {
    requirementId: string
    name: string
    description: string
    required: boolean
  },
): Promise<{ revision: number }> {
  return request(
    `/prototypes/${encodeURIComponent(prototypeId)}/pages/${encodeURIComponent(pageId)}/fields`,
    {
      method: 'POST',
      body: JSON.stringify({
        requirement_id: payload.requirementId,
        name: payload.name,
        description: payload.description,
        required: payload.required,
      }),
    },
  )
}
