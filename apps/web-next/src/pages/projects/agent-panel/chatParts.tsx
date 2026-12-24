import { HStack, Icon, StackItem, Text, VStack } from '@astryxdesign/core'
import {
  type ChatComposerToken,
  type ChatToolCallItem,
  ChatToolCalls,
} from '@astryxdesign/core/Chat'
import { ClickableCard } from '@astryxdesign/core/ClickableCard'
import { Markdown } from '@astryxdesign/core/Markdown'
import { rtlStyles } from '@astryxdesign/core/utils'
import { ChevronRightIcon } from '@heroicons/react/24/outline'
import * as stylex from '@stylexjs/stylex'
import type { ComponentType, SVGProps } from 'react'
import { useEffect, useRef, useSyncExternalStore } from 'react'
import type { AssemblyRun } from '../../../api/client'
import {
  getSnapshot as getLiveReplySnapshot,
  getStreamEndedSnapshot as getLiveStreamEndedSnapshot,
  getThinkingCharsSnapshot as getLiveThinkingCharsSnapshot,
  getToolCallsSnapshot as getLiveToolCallsSnapshot,
  resetLiveReply,
  subscribe as subscribeLiveReply,
} from './liveReplyStore'

// 题卡早产预览组件在 ./LiveQuestionsPreview.tsx，这里保持原导出位置不变
export { LiveQuestionsPreview } from './LiveQuestionsPreview'

function MarkdownBody({
  text,
  isStreaming = false,
}: {
  text: string
  isStreaming?: boolean
}) {
  return (
    <Markdown
      density="compact"
      contentWidth="100%"
      isStreaming={isStreaming}
      // 页面大纲是 h2（项目名）→ 面板；回复里的 # 从 h3 起，避免生成 h1/h2
      headingLevelStart={3}
    >
      {text}
    </Markdown>
  )
}

/** 落库回复整段呈现，不再逐字重放。 */
export function AssistantMarkdown({ text }: { text: string }) {
  return <MarkdownBody text={text} />
}

const STREAM_FADE_SETTLE_MS = 180
const TRAILING_SYNTAX_TOLERANCE = 4
const TRAILING_SYNTAX_SETTLE_MS = 300

function normalizedText(el: HTMLElement): string {
  return (el.textContent ?? '').replace(/\s+/g, ' ').trim()
}

/**
 * 实时气泡：直接订阅 liveReplyStore，并交由 Markdown 原生 isStreaming 增量解析与渐显。
 * 流结束后通过隐藏静态参照节点核对已渲染文本是否真正追平，避免盲目超时或切后台误截断。
 */
export function LiveReplyBubble() {
  const text = useSyncExternalStore(subscribeLiveReply, getLiveReplySnapshot)
  const streamEnded = useSyncExternalStore(
    subscribeLiveReply,
    getLiveStreamEndedSnapshot,
  )
  const liveRef = useRef<HTMLDivElement | null>(null)
  const targetRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!streamEnded) return
    const liveEl = liveRef.current
    const targetEl = targetRef.current
    if (!liveEl || !targetEl) {
      resetLiveReply()
      return
    }

    let timer: number | null = null
    const clearTimer = () => {
      if (timer !== null) {
        window.clearTimeout(timer)
        timer = null
      }
    }

    const evaluate = () => {
      clearTimer()
      // 页面切到后台时 rAF 会暂停，绝不把暂停误判为排空完成。
      if (document.visibilityState !== 'visible') return

      const liveText = normalizedText(liveEl)
      const targetText = normalizedText(targetEl)
      if (liveText === targetText) {
        // 文本已完全对齐，仅等最后一帧 fade-in 完成即可无跳变交接。
        timer = window.setTimeout(resetLiveReply, STREAM_FADE_SETTLE_MS)
        return
      }
      // 仅当文本已接近末尾（可能因末尾孤立 * / [ 被流式裁剪）且前台静默时兜底交接。
      const remaining = targetText.length - liveText.length
      if (remaining >= 0 && remaining <= TRAILING_SYNTAX_TOLERANCE) {
        timer = window.setTimeout(() => {
          if (document.visibilityState === 'visible') {
            resetLiveReply()
          }
        }, TRAILING_SYNTAX_SETTLE_MS)
      }
    }

    const observer = new MutationObserver(evaluate)
    observer.observe(liveEl, {
      childList: true,
      subtree: true,
      characterData: true,
    })
    document.addEventListener('visibilitychange', evaluate)
    evaluate()

    return () => {
      observer.disconnect()
      document.removeEventListener('visibilitychange', evaluate)
      clearTimer()
    }
  }, [streamEnded])

  return (
    <VStack gap={0} style={{ position: 'relative' }}>
      <VStack ref={liveRef} gap={0}>
        <MarkdownBody text={text} isStreaming />
      </VStack>
      {streamEnded && (
        <VStack
          ref={targetRef}
          gap={0}
          aria-hidden="true"
          style={{
            position: 'absolute',
            insetInlineStart: 0,
            insetInlineEnd: 0,
            top: 0,
            height: 0,
            overflow: 'hidden',
            pointerEvents: 'none',
            opacity: 0,
          }}
        >
          <MarkdownBody text={text} isStreaming={false} />
        </VStack>
      )}
    </VStack>
  )
}

const shimmerMove = stylex.keyframes({
  '0%': { backgroundPosition: '200% 0' },
  '100%': { backgroundPosition: '-200% 0' },
})

const pendingStyles = stylex.create({
  row: {
    minHeight: 'var(--spacing-7)',
  },
  shimmerText: {
    fontSize: 'var(--font-size-sm, 0.875rem)',
    fontWeight: 500,
    lineHeight: 1.5,
    color: 'transparent',
    backgroundImage:
      'linear-gradient(90deg, var(--color-text-secondary) 0%, var(--color-text-secondary) 35%, var(--color-text-primary) 50%, var(--color-text-secondary) 65%, var(--color-text-secondary) 100%)',
    backgroundSize: '200% 100%',
    backgroundClip: 'text',
    WebkitBackgroundClip: 'text',
    animationName: shimmerMove,
    animationDuration: '1.8s',
    animationTimingFunction: 'linear',
    animationIterationCount: 'infinite',
    '@media (prefers-reduced-motion: reduce)': {
      animationName: 'none',
      backgroundImage: 'none',
      color: 'var(--color-text-secondary)',
    },
  },
})

/**
 * 实时等待态：单行流光扫动展示当前动作（正在查什么 / 思考中），不暴露内部推理字数。
 */
export function LivePendingStatus() {
  const calls = useSyncExternalStore(
    subscribeLiveReply,
    getLiveToolCallsSnapshot,
  )
  const thinkingChars = useSyncExternalStore(
    subscribeLiveReply,
    getLiveThinkingCharsSnapshot,
  )
  const runningCall = [...calls]
    .reverse()
    .find((item) => item.status === 'running')
  const label = runningCall
    ? `正在${runningCall.name}…`
    : thinkingChars !== null
      ? '思考中…'
      : '分析中…'
  return (
    <HStack gap={2} vAlign="center" xstyle={pendingStyles.row} role="status">
      <Text type="supporting" xstyle={pendingStyles.shimmerText}>
        {label}
      </Text>
    </HStack>
  )
}

/**
 * 实时工具调用轨迹：默认单行折叠，需要排障时再点开看明细。
 */
export function LiveToolCallsBlock() {
  const calls = useSyncExternalStore(
    subscribeLiveReply,
    getLiveToolCallsSnapshot,
  )
  if (calls.length === 0) return null
  const items: ChatToolCallItem[] = calls.map((item) => ({
    key: item.id,
    name: item.name,
    target: item.target,
    status: item.status,
    duration: item.duration,
  }))
  return <ChatToolCalls defaultIsExpanded={false} calls={items} />
}

/** 从已落库 run.intent.tool_calls 提取历史工具调用步骤，供 ChatToolCalls 折叠回看。 */
export function extractRunToolCalls(
  run: AssemblyRun | undefined,
): ChatToolCallItem[] {
  const intent = run?.intent
  if (!intent || typeof intent !== 'object') return []
  const raw = (intent as Record<string, unknown>).tool_calls
  if (!Array.isArray(raw)) return []
  const items: ChatToolCallItem[] = []
  for (let i = 0; i < raw.length; i += 1) {
    const entry = raw[i]
    if (!entry || typeof entry !== 'object') continue
    const row = entry as Record<string, unknown>
    const name = String(row.name ?? '').trim()
    if (!name) continue
    const statusRaw = String(row.status ?? 'complete')
    const status: ChatToolCallItem['status'] =
      statusRaw === 'error' ||
      statusRaw === 'running' ||
      statusRaw === 'pending'
        ? statusRaw
        : 'complete'
    items.push({
      key: String(row.id ?? `hist-${i}`),
      name,
      target: row.target ? String(row.target) : undefined,
      status,
      duration: row.duration ? String(row.duration) : undefined,
    })
  }
  return items
}

/** 提取消息里的 @引用（如 @标准功能名 / @REQ-xxx）供 ChatTokenizedText 高亮显示。 */
const MENTION_PATTERN = /@[\u4e00-\u9fa5A-Za-z0-9_.-]{1,32}/g

export function extractMentionTokens(text: string): ChatComposerToken[] {
  const matches = text.match(MENTION_PATTERN)
  if (!matches || matches.length === 0) return []
  const seen = new Set<string>()
  const tokens: ChatComposerToken[] = []
  for (const raw of matches) {
    if (seen.has(raw)) continue
    seen.add(raw)
    tokens.push({ value: raw, label: raw, variant: 'blue' })
  }
  return tokens
}

/** 计算消息所属日期分组文案（今天 / 昨天 / YYYY-MM-DD），供日期分割线使用。 */
export function dateDividerLabel(iso: string | null): string | null {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  const now = new Date()
  const sameDay = (a: Date, b: Date) =>
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  if (sameDay(date, now)) return '今天'
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1)
  if (sameDay(date, yesterday)) return '昨天'
  const mm = String(date.getMonth() + 1).padStart(2, '0')
  const dd = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${mm}-${dd}`
}

/** 消息内直达右侧工作台的产物卡片（对齐 Astryx 官方 ArtifactCard 交互范式）。 */
export function ArtifactJumpCard({
  icon,
  title,
  subtitle,
  onOpen,
}: {
  icon: ComponentType<SVGProps<SVGSVGElement>>
  title: string
  subtitle: string
  onOpen: () => void
}) {
  return (
    <ClickableCard
      label={`打开${title}`}
      onClick={onOpen}
      variant="muted"
      padding={3}
      maxWidth={360}
    >
      <HStack gap={3} vAlign="center" width="100%">
        <Icon icon={icon} size="md" color="secondary" />
        <StackItem size="fill">
          <VStack gap={0}>
            <Text type="label" weight="semibold">
              {title}
            </Text>
            <Text type="supporting" color="secondary">
              {subtitle}
            </Text>
          </VStack>
        </StackItem>
        <Icon
          icon={ChevronRightIcon}
          size="sm"
          color="secondary"
          xstyle={rtlStyles.mirror}
        />
      </HStack>
    </ClickableCard>
  )
}
