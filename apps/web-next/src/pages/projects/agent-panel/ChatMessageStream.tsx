import { Button, HStack, Text, VStack } from '@astryxdesign/core'
import {
  ChatMessage,
  ChatMessageBubble,
  ChatMessageList,
  ChatMessageMetadata,
  ChatSystemMessage,
} from '@astryxdesign/core/Chat'
import { Link } from '@astryxdesign/core/Link'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import {
  type ReactNode,
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
} from 'react'
import type { AssemblyCandidate } from '../../../api/assembly'
import type { ProjectDetail } from '../../../api/client'
import { atomsHref } from '../../../shell/router'
import type { ExtractedFlow } from '../flowchartParser'
import { ChatMessageItem } from './ChatMessageItem'
import { ChatWelcome } from './ChatWelcome'
import {
  buildChatMessages,
  buildFlowsByRunId,
  hasAssistantContent,
} from './chatBuilders'
import {
  dateDividerLabel,
  extractRunToolCalls,
  LivePendingStatus,
  LiveQuestionsPreview,
  LiveReplyBubble,
  LiveToolCallsBlock,
} from './chatParts'
import type { ConfirmationQuestionState } from './constants'
import { QUICK_REWRITES } from './constants'
import { groupQuestionsByRun } from './questionCards'
import { agentStyles } from './styles'
import type { AssemblyRuns } from './useAssemblyRuns'
import type { ChatComposerState } from './useChatComposer'

const EMPTY_FLOWS: ExtractedFlow[] = []
const EMPTY_QUESTIONS: ConfirmationQuestionState[] = []
const EMPTY_STRINGS: string[] = []
const EMPTY_CANDIDATES: AssemblyCandidate[] = []

type LiveHandlers = {
  composer: ChatComposerState
  projectId: string
  onOpenScope: () => void
}

export function ChatMessageStream({
  project,
  runs,
  composer,
  questionStateMap,
  candidates,
  questionsBusy,
  onQuestionAnswer,
  onOpenScope,
}: {
  project: ProjectDetail
  runs: AssemblyRuns
  composer: ChatComposerState
  questionStateMap: Map<string, ConfirmationQuestionState>
  candidates: AssemblyCandidate[]
  questionsBusy: boolean
  onQuestionAnswer: (item: ConfirmationQuestionState, answer: string) => void
  onOpenScope: () => void
}) {
  const messages = useMemo(() => buildChatMessages(runs.runs), [runs.runs])
  const flowsByRunId = useMemo(() => buildFlowsByRunId(runs.runs), [runs.runs])
  const questionsByRunId = useMemo(
    () => groupQuestionsByRun(Array.from(questionStateMap.values())),
    [questionStateMap],
  )
  const editable = !project.revision_locked && project.can_confirm_questions
  const candidatesByRunId = useMemo(() => {
    const grouped = new Map<string, AssemblyCandidate[]>()
    for (const item of candidates) {
      if (!item.run_id) continue
      const list = grouped.get(item.run_id)
      if (list) list.push(item)
      else grouped.set(item.run_id, [item])
    }
    return grouped
  }, [candidates])

  // composer 每次渲染都是新的对象字面量；
  // 用 ref 持有最新实现，下面包出来的回调身份恒定，memo 子组件才挡得住重渲染
  const handlersRef = useRef<LiveHandlers>({
    composer,
    projectId: project.id,
    onOpenScope,
  })
  // 每次提交后同步最新实现（layout 阶段，早于任何用户交互）
  useLayoutEffect(() => {
    handlersRef.current = {
      composer,
      projectId: project.id,
      onOpenScope,
    }
  })

  const onCopyMessage = useCallback((id: string, text: string) => {
    void handlersRef.current.composer.copyAssistantMessage(id, text)
  }, [])
  const handleOpenScope = useCallback(() => {
    handlersRef.current.onOpenScope()
  }, [])

  const latestLiveRunId = composer.latestLiveRunId
  const hasLiveReply = composer.hasLiveReply
  // 同一幂等键的 run 落库后，乐观气泡让位给真实消息
  const liveRunPersisted =
    composer.sentMessage !== null &&
    runs.runs.some(
      (run) => run.idempotency_key === composer.sentMessage?.idempotencyKey,
    )
  const showOptimisticUser = composer.sentMessage !== null && !liveRunPersisted

  const renderedHistory: ReactNode[] = []
  let lastDateLabel: string | null = null
  for (const message of messages) {
    const messageRun = message.run
    // 流结束的交接期：同一轮的落库消息与实时气泡只保留一个，避免高度突变
    if (
      hasLiveReply &&
      message.role === 'assistant' &&
      message.run?.id &&
      message.run.id === latestLiveRunId
    ) {
      continue
    }
    const dayLabel = dateDividerLabel(message.at)
    if (dayLabel && dayLabel !== lastDateLabel) {
      lastDateLabel = dayLabel
      renderedHistory.push(
        <ChatSystemMessage key={`day-${message.id}`} variant="divider">
          {dayLabel}
        </ChatSystemMessage>,
      )
    }
    if (message.role === 'user' && !message.text.trim()) {
      renderedHistory.push(
        <ChatSystemMessage key={message.id} variant="divider">
          系统装配动作
        </ChatSystemMessage>,
      )
      continue
    }
    const messageFlows = messageRun
      ? (flowsByRunId.get(messageRun.id) ?? EMPTY_FLOWS)
      : EMPTY_FLOWS
    const messageQuestions = messageRun
      ? (questionsByRunId.get(messageRun.id) ?? EMPTY_QUESTIONS)
      : EMPTY_QUESTIONS
    const hasTools = extractRunToolCalls(messageRun).length > 0
    // 没有任何可展示内容的助手消息不留空气泡
    const hasContent =
      hasAssistantContent(message, messageFlows, false) ||
      hasTools ||
      messageQuestions.length > 0 ||
      (messageRun != null &&
        (candidatesByRunId.get(messageRun.id) ?? []).length > 0)
    if (message.role !== 'assistant' || hasContent) {
      renderedHistory.push(
        <ChatMessageItem
          key={message.id}
          message={message}
          flows={messageFlows}
          questions={messageQuestions}
          candidates={
            messageRun
              ? (candidatesByRunId.get(messageRun.id) ?? EMPTY_CANDIDATES)
              : EMPTY_CANDIDATES
          }
          editable={editable}
          questionsBusy={questionsBusy}
          projectEndpoints={project.endpoints ?? EMPTY_STRINGS}
          projectTechStack={project.tech_stack ?? EMPTY_STRINGS}
          copied={composer.copiedMessageId === message.id}
          onCopyMessage={onCopyMessage}
          onQuestionAnswer={onQuestionAnswer}
          onOpenScope={handleOpenScope}
        />,
      )
    }
    if (messageRun?.status === 'approved') {
      renderedHistory.push(
        <ChatSystemMessage key={`sys-${message.id}`} variant="default">
          本轮建议功能已由人工确认并同步至项目清单
        </ChatSystemMessage>,
      )
    }
  }

  return (
    <ChatMessageList
      align="top"
      density="compact"
      isStreaming={composer.sending || hasLiveReply}
    >
      {messages.length === 0 && !composer.sendError && !composer.sending ? (
        <ChatWelcome
          sending={composer.sending}
          locked={project.revision_locked}
          onFillComposer={composer.setText}
        />
      ) : (
        [
          ...renderedHistory,
          ...(showOptimisticUser
            ? [
                <ChatMessage key="optimistic-user" sender="user" name="你">
                  <ChatMessageBubble
                    variant="filled"
                    metadata={
                      <ChatMessageMetadata
                        timestamp={
                          composer.sentMessage?.at ? (
                            <Timestamp
                              value={composer.sentMessage.at}
                              format="time"
                            />
                          ) : undefined
                        }
                        status="sending"
                      />
                    }
                  >
                    <Text type="body" xstyle={agentStyles.preserveUserText}>
                      {composer.sentMessage?.text}
                    </Text>
                  </ChatMessageBubble>
                </ChatMessage>,
              ]
            : []),
          ...(composer.pendingChats.length > 0 && !composer.sending
            ? [
                <ChatMessage key="pending-chats" sender="assistant">
                  <ChatMessageBubble variant="ghost" width="100%">
                    <VStack gap={2} width="100%">
                      <Text type="supporting">
                        以下续聊请求尚未确认送达，可原样重试（幂等键保持不变）。
                      </Text>
                      <HStack gap={1} wrap="wrap">
                        {composer.pendingChats.map((body) => (
                          <Button
                            key={body.idempotency_key}
                            label={`重试：${body.message}`}
                            size="sm"
                            variant="secondary"
                            onClick={() => void composer.retryPendingChat(body)}
                          />
                        ))}
                      </HStack>
                    </VStack>
                  </ChatMessageBubble>
                </ChatMessage>,
              ]
            : []),
          ...(composer.sending || hasLiveReply
            ? [
                <ChatMessage key="live-thinking" sender="assistant">
                  <LiveToolCallsBlock />
                  <ChatMessageBubble variant="ghost" width="100%">
                    {hasLiveReply ? <LiveReplyBubble /> : <LivePendingStatus />}
                    <LiveQuestionsPreview
                      projectEndpoints={project.endpoints ?? EMPTY_STRINGS}
                      projectTechStack={project.tech_stack ?? EMPTY_STRINGS}
                    />
                  </ChatMessageBubble>
                </ChatMessage>,
              ]
            : []),
          ...(composer.sendError
            ? [
                <ChatMessage key="send-error" sender="assistant">
                  <ChatMessageBubble variant="ghost">
                    <VStack gap={2}>
                      <VStack gap={1}>
                        <Text type="body" weight="semibold">
                          装配请求失败
                        </Text>
                        <Text type="supporting">{composer.sendError}</Text>
                      </VStack>
                      {composer.sendErrorCode === 'INTENT_NOT_RECOGNIZED' && (
                        <VStack gap={1}>
                          <Text type="supporting">
                            可以改成「动作 + 业务对象 + 补充信息」再试：
                          </Text>
                          <HStack gap={1} wrap="wrap">
                            {QUICK_REWRITES.map((item) => (
                              <Button
                                key={item.label}
                                label={item.label}
                                variant="secondary"
                                size="sm"
                                onClick={() => {
                                  composer.setText(item.text)
                                  composer.setSendError(null)
                                  composer.setSendErrorCode(null)
                                  composer.setPendingKey(null)
                                }}
                              />
                            ))}
                          </HStack>
                        </VStack>
                      )}
                      <HStack gap={1} wrap="wrap">
                        <Button
                          label="重试"
                          variant="secondary"
                          size="sm"
                          onClick={() =>
                            void composer.submit(
                              composer.failedText || composer.text,
                            )
                          }
                        />
                        <Button
                          label="手工指定"
                          variant="secondary"
                          size="sm"
                          onClick={() =>
                            composer.openManual(
                              composer.failedText || composer.text,
                            )
                          }
                        />
                        <Link href={atomsHref()} isStandalone>
                          去标准功能库
                        </Link>
                      </HStack>
                    </VStack>
                  </ChatMessageBubble>
                </ChatMessage>,
              ]
            : []),
        ]
      )}
    </ChatMessageList>
  )
}
