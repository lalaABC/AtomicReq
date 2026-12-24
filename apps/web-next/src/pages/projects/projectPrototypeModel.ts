import {
  ApiError,
  BASE,
  getToken,
  type ProjectDetail,
  type PrototypeAgentEvent,
} from '../../api/client'

export const PROTO_AGENT_SHORT_LABEL: Record<string, string> = {
  'prototype-agent': '规划',
  'prototype-mobile-agent': '移动',
  'prototype-admin-agent': '后台',
  'prototype-screen-agent': '大屏',
}

export type Props = {
  project: ProjectDetail
  /** 对客演示：只保留原型预览，隐藏生成/规划/提示词与内部评审入口。 */
  demoMode?: boolean
  /** 具备智能体中心管理权限时展示快捷跳转按钮。 */
  canConfigureAi?: boolean
}

export type PageBrief = {
  id: string
  name?: string
  title?: string
  module?: string
}
export type SharedComponentBrief = {
  id: string
  name: string
  kind?: string
  usedBy?: string[]
  description?: string
}

export type ChannelKind = 'mobile' | 'admin' | 'screen' | 'kiosk'

export type ProtoAgentSummaryItem = {
  id: string
  label: string
  model: string
  thinkingLevel: string
}

export type PageDirectoryItem = {
  id: string
  title: string
  module: string
  channel: ChannelKind
  channelLabel: string
  locked: boolean
}

export type PageGenStatus = 'queued' | 'generating' | 'ready' | 'failed'

export function extractEventPageId(event: PrototypeAgentEvent): string {
  const dataObj =
    event.data && typeof event.data === 'object'
      ? (event.data as Record<string, unknown>)
      : null
  const raw = event.id ?? event.pageId ?? dataObj?.id ?? dataObj?.pageId ?? ''
  return String(raw).trim()
}

export function pageGenStatusMeta(status: PageGenStatus): {
  label: string
  variant: 'neutral' | 'accent' | 'success' | 'error'
  textColor: 'primary' | 'secondary' | 'accent'
} {
  if (status === 'generating') {
    return { label: '生成中…', variant: 'accent', textColor: 'accent' }
  }
  if (status === 'ready') {
    return { label: '已就绪', variant: 'success', textColor: 'secondary' }
  }
  if (status === 'failed') {
    return { label: '失败', variant: 'error', textColor: 'primary' }
  }
  return { label: '排队中', variant: 'neutral', textColor: 'secondary' }
}

export type PendingGenerateAction = {
  kind: 'pageList' | 'plan' | 'single'
  pageIds: string[]
  endpoints: string[]
  prompt: string
  lockedIds: string[]
  noticePrefix: string
}

export type PendingReviseAction =
  | {
      kind: 'instruction'
      pageId: string
      pageTitle: string
      selector?: string
      instruction: string
      annotationId?: string
      isLocked: boolean
    }
  | {
      kind: 'field'
      pageId: string
      pageTitle: string
      requirementId: string
      requirementName: string
      fieldName: string
      fieldNote: string
      required: boolean
      isLocked: boolean
    }

export const CHANNEL_GROUPS: Array<{ channel: ChannelKind; title: string }> = [
  { channel: 'admin', title: 'PC 管理后台 (1440px)' },
  { channel: 'mobile', title: '移动端 (375px)' },
  { channel: 'screen', title: '数据大屏 (1920px)' },
  { channel: 'kiosk', title: '自助终端 (1080px)' },
]

// 预览会话过期自动续签：连续过期最多续签 2 次（间隔 30 秒内算连续），逐次退避 600ms
export const MAX_RENEW_RETRIES = 2
export const RENEW_RETRY_WINDOW_MS = 30_000
export const RENEW_RETRY_BACKOFF_MS = 600

function parseZipFilename(
  disposition: string | null,
  fallback: string,
): string {
  if (!disposition) return fallback
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;\n]+)/i)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim())
    } catch {
      return utf8Match[1].trim()
    }
  }
  const plainMatch = disposition.match(/filename="?([^";\n]+)"?/i)
  if (plainMatch?.[1]) return plainMatch[1].trim()
  return fallback
}

export async function fetchPrototypeZipBlob(
  prototypeId: string,
  fallbackFilename: string,
): Promise<string> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(
    `${BASE}/prototypes/${encodeURIComponent(prototypeId)}/download-zip`,
    { method: 'GET', headers },
  )
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { message?: string }
      detail?: { message?: string } | string
    } | null
    const detailMsg =
      typeof body?.detail === 'string'
        ? body.detail
        : body?.detail && typeof body.detail === 'object'
          ? body.detail.message
          : undefined
    throw new Error(
      body?.error?.message ||
        detailMsg ||
        `离线 ZIP 打包失败（HTTP ${response.status}）`,
    )
  }

  const blob = await response.blob()
  const filename = parseZipFilename(
    response.headers.get('Content-Disposition'),
    fallbackFilename,
  )
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
  return filename
}

export function detectChannel(
  id: string,
  rawChannel?: string,
): { channel: ChannelKind; label: string } {
  const ch = (rawChannel || '').toLowerCase()
  const upperId = (id || '').toUpperCase()
  if (
    ch.includes('mobile') ||
    ch.includes('mini') ||
    ch.includes('小程序') ||
    ch.includes('移动') ||
    upperId.startsWith('M')
  ) {
    return { channel: 'mobile', label: '移动端' }
  }
  if (
    ch.includes('screen') ||
    ch.includes('big') ||
    ch.includes('大屏') ||
    upperId.startsWith('C')
  ) {
    return { channel: 'screen', label: '数据大屏' }
  }
  // 与 viewer（prototype.html）判定对齐：T## 前缀 = 自助终端页
  if (ch.includes('kiosk') || upperId.startsWith('T')) {
    return { channel: 'kiosk', label: '自助终端' }
  }
  return { channel: 'admin', label: 'PC 后台' }
}

export function isPageLockedError(cause: unknown): boolean {
  if (cause instanceof ApiError) {
    return (
      cause.code === 'PROTOTYPE_PAGE_LOCKED' ||
      (cause.status === 409 && cause.message.includes('人工精修锁'))
    )
  }
  if (cause instanceof Error) {
    return (
      cause.message.includes('PROTOTYPE_PAGE_LOCKED') ||
      cause.message.includes('人工精修锁')
    )
  }
  return false
}

export function defaultPrompt(project: ProjectDetail): string {
  const included = project.requirements
    .filter((row) => row.status === 'included')
    .slice(0, 12)
    .map(
      (row) =>
        `- ${row.name}${row.module_path ? `（${row.module_path}）` : ''}`,
    )
  return [
    `为项目「${project.name}」生成可点击的产品原型。`,
    `已纳入需求 ${project.included_count} 项：`,
    ...included,
  ].join('\n')
}
