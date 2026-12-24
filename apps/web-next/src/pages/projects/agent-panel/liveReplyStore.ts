import type {
  AssistantQuestionItem,
  StreamToolCallEvent,
} from '../../../api/assembly'

/**
 * 流式回复与实时工具调用轨迹的模块级小 store。
 *
 * 实时回复正文与工具调用不放进上层 React state：只有订阅它的实时气泡会随
 * token / 工具进度重渲染，左侧消息树与右侧功能清单不被高频增量拖慢。
 */
type Listener = () => void

// 保持原有节奏：把 token 级增量合并成 ~80ms 一批
const FLUSH_INTERVAL_MS = 80

let snapshot = ''
let hasReply = false
let streamEnded = false
let buffer = ''
let flushTimer: number | null = null
let toolCallsSnapshot: StreamToolCallEvent[] = []
let thinkingCharsSnapshot: number | null = null
let earlyQuestionsSnapshot: AssistantQuestionItem[] = []
let earlyAnswersSnapshot: Record<number, string> = {}
const listeners = new Set<Listener>()

function notify() {
  for (const listener of listeners) listener()
}

function flush() {
  flushTimer = null
  snapshot = buffer
  hasReply = snapshot.length > 0
  if (hasReply) thinkingCharsSnapshot = null
  notify()
}

export function appendLiveDelta(chunk: string) {
  streamEnded = false
  buffer += chunk
  if (flushTimer !== null) return
  flushTimer = window.setTimeout(flush, FLUSH_INTERVAL_MS)
}

/** 立即将缓冲区里尚未到点的尾部增量刷入快照，避免流结束时丢失最后一段。 */
export function flushLiveReply() {
  if (flushTimer === null) return
  window.clearTimeout(flushTimer)
  flush()
}

/** 标记流已结束，允许实时气泡在本地渐显追平后再交接给落库消息。 */
export function finishLiveReply() {
  flushLiveReply()
  if (streamEnded) return
  streamEnded = true
  notify()
}

export function updateLiveThinking(chars: number) {
  if (hasReply) return
  const next = Math.max(0, Math.floor(chars))
  if (thinkingCharsSnapshot === next) return
  thinkingCharsSnapshot = next
  notify()
}

export function upsertLiveToolCall(call: StreamToolCallEvent) {
  const idx = toolCallsSnapshot.findIndex((item) => item.id === call.id)
  if (idx >= 0) {
    toolCallsSnapshot = toolCallsSnapshot.map((item, i) =>
      i === idx ? { ...item, ...call } : item,
    )
  } else {
    toolCallsSnapshot = [...toolCallsSnapshot, call]
  }
  notify()
}

export function setLiveQuestions(questions: AssistantQuestionItem[]) {
  earlyQuestionsSnapshot = questions
  notify()
}

export function setEarlyAnswer(index: number, answer: string) {
  earlyAnswersSnapshot = { ...earlyAnswersSnapshot, [index]: answer }
  notify()
}

export function consumeEarlyAnswers(): Record<number, string> {
  const current = earlyAnswersSnapshot
  earlyAnswersSnapshot = {}
  return current
}

export function resetLiveReply() {
  if (flushTimer !== null) {
    window.clearTimeout(flushTimer)
    flushTimer = null
  }
  buffer = ''
  if (
    snapshot === '' &&
    !hasReply &&
    !streamEnded &&
    toolCallsSnapshot.length === 0 &&
    thinkingCharsSnapshot === null &&
    earlyQuestionsSnapshot.length === 0 &&
    Object.keys(earlyAnswersSnapshot).length === 0
  ) {
    return
  }
  snapshot = ''
  hasReply = false
  streamEnded = false
  toolCallsSnapshot = []
  thinkingCharsSnapshot = null
  earlyQuestionsSnapshot = []
  earlyAnswersSnapshot = {}
  notify()
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function getSnapshot(): string {
  return snapshot
}

// 与正文同步翻转的布尔：一次 run 只在有实时文本 / 清空时各变一次
export function getHasReplySnapshot(): boolean {
  return hasReply
}

export function getStreamEndedSnapshot(): boolean {
  return streamEnded
}

export function getToolCallsSnapshot(): StreamToolCallEvent[] {
  return toolCallsSnapshot
}

export function getThinkingCharsSnapshot(): number | null {
  return thinkingCharsSnapshot
}

export function getEarlyQuestionsSnapshot(): AssistantQuestionItem[] {
  return earlyQuestionsSnapshot
}

export function getEarlyAnswersSnapshot(): Record<number, string> {
  return earlyAnswersSnapshot
}
