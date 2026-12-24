export const FEEDBACK_STATUSES = [
  'loading',
  'empty',
  'filtered-empty',
  'forbidden',
  'not-found',
  'request-error',
  'write-error',
  'stream-disconnected',
] as const

export type FeedbackStatus = (typeof FEEDBACK_STATUSES)[number]

export type FeedbackCopy = {
  title: string
  description: string
}

/**
 * 每类异常态对应的渲染形态。键集合与 FEEDBACK_STATUSES 完全一致，
 * 因此新增异常态时若忘记补渲染形态，TypeScript 会在 Record 上直接报错。
 */
export type FeedbackVariant = 'loading' | 'empty' | 'banner'

export const FEEDBACK_VARIANTS: Record<FeedbackStatus, FeedbackVariant> = {
  loading: 'loading',
  empty: 'empty',
  'filtered-empty': 'empty',
  forbidden: 'banner',
  'not-found': 'empty',
  'request-error': 'banner',
  'write-error': 'banner',
  'stream-disconnected': 'banner',
}

const FEEDBACK_COPY: Record<FeedbackStatus, FeedbackCopy> = {
  loading: {
    title: '正在加载',
    description: '请稍候。',
  },
  empty: {
    title: '暂无数据',
    description: '当前还没有可显示的内容。',
  },
  'filtered-empty': {
    title: '没有匹配结果',
    description: '调整筛选条件后再试。',
  },
  forbidden: {
    title: '当前账号无权访问此页面',
    description: '请返回安全入口，或联系管理员确认权限。',
  },
  'not-found': {
    title: '内容不存在或无权访问',
    description: '请返回安全入口选择可访问的内容。',
  },
  'request-error': {
    title: '读取失败',
    description: '请稍后重试。',
  },
  'write-error': {
    title: '保存失败',
    description: '本次写入没有完成，当前内容仍可继续编辑。',
  },
  'stream-disconnected': {
    title: '流式响应中断',
    description: '连接提前断开，已保留已生成内容，可以重新尝试。',
  },
}

export function feedbackCopy(status: FeedbackStatus): FeedbackCopy {
  return FEEDBACK_COPY[status]
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message.trim()) return error.message
  if (typeof error === 'string' && error.trim()) return error
  if (error && typeof error === 'object') {
    const message = (error as { message?: unknown }).message
    if (typeof message === 'string' && message.trim()) return message
  }
  return ''
}

export function errorStatus(error: unknown): number | undefined {
  if (!error || typeof error !== 'object') return undefined
  const status = (error as { status?: unknown }).status
  return typeof status === 'number' ? status : undefined
}

export function diagnosticText(
  error: unknown,
  componentStack?: string,
): string {
  const lines: string[] = []
  const message = errorMessage(error)
  const status = errorStatus(error)
  if (message) lines.push(`消息：${message}`)
  if (status !== undefined) lines.push(`HTTP 状态：${status}`)
  if (error instanceof Error && error.stack && error.stack !== message)
    lines.push(`堆栈：\n${error.stack}`)
  if (componentStack?.trim()) lines.push(`组件堆栈：\n${componentStack.trim()}`)
  return lines.join('\n')
}

export function isStreamDisconnected(error: unknown): boolean {
  return /流式响应中断|连接中断|stream[\s_-]*disconnect|incomplete/i.test(
    errorMessage(error),
  )
}

export function hasResetKeyChanged(
  previous: readonly unknown[] | undefined,
  next: readonly unknown[] | undefined,
): boolean {
  if (previous === next) return false
  if (!previous || !next || previous.length !== next.length) return true
  return previous.some((value, index) => !Object.is(value, next[index]))
}

export function createSingleFlight<T>(
  action: () => Promise<T> | T,
): () => Promise<T> {
  let inFlight: Promise<T> | null = null
  return () => {
    if (!inFlight) {
      inFlight = Promise.resolve()
        .then(action)
        .finally(() => {
          inFlight = null
        })
    }
    return inFlight
  }
}
