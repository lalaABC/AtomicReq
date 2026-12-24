import { HStack, Icon, Text, VStack } from '@astryxdesign/core'
import {
  ChatMessage,
  ChatMessageBubble,
  ChatMessageMetadata,
  ChatTokenizedText,
  ChatToolCalls,
} from '@astryxdesign/core/Chat'
import { IconButton } from '@astryxdesign/core/IconButton'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import {
  CheckIcon,
  ClipboardDocumentIcon,
  DocumentTextIcon,
} from '@heroicons/react/24/outline'
import { memo, useMemo } from 'react'
import type { AssemblyCandidate } from '../../../api/assembly'
import { FlowchartCanvas } from '../FlowchartCanvas'
import type { ExtractedFlow } from '../flowchartParser'
import type { ChatMessageItem as ChatMessageData } from './chatBuilders'
import {
  ArtifactJumpCard,
  AssistantMarkdown,
  extractMentionTokens,
  extractRunToolCalls,
} from './chatParts'
import type { ConfirmationQuestionState } from './constants'
import { RunFeatureCard } from './RunFeatureCard'
import { RunQuestionCards } from './RunQuestionCards'
import { RunSummaryCard } from './RunSummaryCard'
import { agentStyles } from './styles'

type ChatMessageItemProps = {
  message: ChatMessageData
  flows: ExtractedFlow[]
  questions: ConfirmationQuestionState[]
  candidates: AssemblyCandidate[]
  editable: boolean
  questionsBusy: boolean
  projectEndpoints: string[]
  projectTechStack: string[]
  copied: boolean
  onCopyMessage: (id: string, text: string) => void
  onQuestionAnswer: (item: ConfirmationQuestionState, answer: string) => void
  onOpenScope: () => void
}

/**
 * 单条消息。props 全部是稳定引用或原始值，
 * 上游无关状态（输入框文字、流式 token）变化时直接跳过重渲染。
 */
export const ChatMessageItem = memo(function ChatMessageItem({
  message,
  flows,
  questions,
  candidates,
  editable,
  questionsBusy,
  projectEndpoints,
  projectTechStack,
  copied,
  onCopyMessage,
  onQuestionAnswer,
  onOpenScope,
}: ChatMessageItemProps) {
  const run = message.run
  const toolCalls = useMemo(() => extractRunToolCalls(run), [run])
  const mentionTokens = useMemo(
    () => (message.role === 'user' ? extractMentionTokens(message.text) : []),
    [message.role, message.text],
  )
  const runPhase =
    run?.intent && typeof run.intent === 'object'
      ? String((run.intent as Record<string, unknown>).phase ?? '')
      : ''
  const showFeatureCard =
    message.role === 'assistant' &&
    Boolean(run) &&
    runPhase !== 'clarify' &&
    candidates.length > 0
  const showScopeCard =
    message.role === 'assistant' &&
    Boolean(run) &&
    runPhase !== 'clarify' &&
    candidates.length === 0
  const showQuestionCard =
    message.role === 'assistant' && Boolean(run) && questions.length > 0

  const timeNode = message.at ? (
    <Timestamp value={message.at} format="time" />
  ) : undefined

  const metadataNode = (
    <ChatMessageMetadata
      timestamp={timeNode}
      status={message.role === 'user' ? 'delivered' : undefined}
      footer={
        message.role === 'assistant' && message.text.trim() ? (
          <HStack gap={1} vAlign="center">
            <IconButton
              label={copied ? '已复制' : '复制回复'}
              size="sm"
              variant="ghost"
              tooltip={copied ? '已复制' : '复制回复'}
              icon={
                <Icon
                  icon={copied ? CheckIcon : ClipboardDocumentIcon}
                  size="sm"
                />
              }
              onClick={() => onCopyMessage(message.id, message.text)}
            />
          </HStack>
        ) : undefined
      }
    />
  )

  return (
    <ChatMessage
      id={message.id}
      sender={message.role}
      name={message.role === 'user' ? '你' : undefined}
    >
      {message.role === 'assistant' && toolCalls.length > 0 && (
        <ChatToolCalls calls={toolCalls} />
      )}
      <ChatMessageBubble
        variant={message.role === 'assistant' ? 'ghost' : 'filled'}
        // AI 回复铺满消息列（官方：width 会替换默认 80%/280px 的封顶）
        width={message.role === 'assistant' ? '100%' : undefined}
        metadata={
          message.role === 'user' || (!showScopeCard && !showQuestionCard)
            ? metadataNode
            : undefined
        }
      >
        {message.role === 'assistant' ? (
          <VStack gap={3}>
            {message.text.trim() && <AssistantMarkdown text={message.text} />}
            {flows.length > 0 && (
              <VStack gap={2}>
                {flows.map((flow) => (
                  <FlowchartCanvas
                    key={flow.id}
                    title={flow.title}
                    steps={flow.steps}
                    mermaidCode={flow.mermaidCode}
                    badgeLabel="业务流程图"
                    compact
                  />
                ))}
              </VStack>
            )}
          </VStack>
        ) : mentionTokens.length > 0 ? (
          <Text type="body" xstyle={agentStyles.preserveUserText}>
            <ChatTokenizedText tokens={mentionTokens}>
              {message.text}
            </ChatTokenizedText>
          </Text>
        ) : (
          <Text type="body" xstyle={agentStyles.preserveUserText}>
            {message.text}
          </Text>
        )}
      </ChatMessageBubble>
      {(showScopeCard || showQuestionCard) && (
        <ChatMessageBubble variant="ghost" width="100%" metadata={metadataNode}>
          <VStack gap={2}>
            {showFeatureCard && (
              <>
                <RunSummaryCard candidates={candidates} />
                <RunFeatureCard
                  candidates={candidates}
                  onOpenScope={onOpenScope}
                />
              </>
            )}
            {showScopeCard && (
              <ArtifactJumpCard
                icon={DocumentTextIcon}
                title="本轮需求与方案清单"
                subtitle={
                  flows.length > 0
                    ? `含 ${flows.length} 条业务流程 · 点此查看右侧功能与工时`
                    : '点此查看右侧功能清单、页面归组与工时明细'
                }
                onOpen={onOpenScope}
              />
            )}
            {showQuestionCard && (
              <RunQuestionCards
                questions={questions}
                editable={editable}
                busy={questionsBusy}
                projectEndpoints={projectEndpoints}
                projectTechStack={projectTechStack}
                onAnswer={onQuestionAnswer}
              />
            )}
          </VStack>
        </ChatMessageBubble>
      )}
    </ChatMessage>
  )
})
