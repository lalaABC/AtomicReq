import {
  Button,
  HStack,
  Icon,
  Spinner,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import {
  ChatComposer,
  ChatComposerDrawer,
  ChatComposerInput,
  type ChatComposerInputHandle,
  ChatLayout,
  ChatSendButton,
} from '@astryxdesign/core/Chat'
import { Divider } from '@astryxdesign/core/Divider'
import { Token } from '@astryxdesign/core/Token'
import { Toolbar } from '@astryxdesign/core/Toolbar'
import {
  AtSymbolIcon,
  ClipboardDocumentIcon,
  PaperClipIcon,
} from '@heroicons/react/24/outline'
import { type RefObject, useRef } from 'react'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import { ChatMessageStream } from './ChatMessageStream'
import {
  AtomPickerDialog,
  ManualEntryDialog,
  ScriptDialog,
} from './ManualQuickDialogs'
import { agentStyles } from './styles'
import { TurnHistoryRail } from './TurnHistoryRail'
import { useAnsweredBatch } from './useAnsweredBatch'
import type { AssemblyRuns } from './useAssemblyRuns'
import type { CandidateReview } from './useCandidateReview'
import type { ChatComposerState } from './useChatComposer'
import type { ConfirmationQuestions } from './useConfirmationQuestions'
import { useWechatScript } from './useWechatScript'

export function ChatPane({
  project,
  runs,
  composer,
  review,
  confirmation,
  includedRequirements,
  onOpenScope,
  onCollapse,
  contextNotice,
  setActionError,
  composerInputRef,
}: {
  project: ProjectDetail
  runs: AssemblyRuns
  composer: ChatComposerState
  review: CandidateReview
  confirmation: ConfirmationQuestions
  includedRequirements: ProjectRequirement[]
  onSelectRunInList?: (runId: string) => void
  onOpenScope: () => void
  onCollapse?: () => void
  contextNotice?: string
  setActionError: (message: string | null) => void
  composerInputRef: RefObject<ChatComposerInputHandle | null>
}) {
  const composing = useRef(false)
  const compositionEnded = useRef(-Infinity)
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const layoutRef = useRef<HTMLDivElement | null>(null)
  const {
    answeredBatch,
    setAnsweredBatch,
    readyToContinue,
    handleQuestionAnswer,
    handleContinueWithAnswers,
  } = useAnsweredBatch({ composer, project, confirmation, setActionError })
  const wechat = useWechatScript({
    project,
    includedRequirements,
    pendingCandidates: review.pendingCandidates,
    confirmationData: confirmation.data,
    setActionError,
  })
  return (
    <VStack style={{ flex: 1, minHeight: 0 }} gap={0}>
      <Toolbar
        label="AI 需求顾问"
        size="sm"
        gap={2}
        dividers={['bottom']}
        startContent={
          <HStack gap={2} vAlign="center" wrap="nowrap">
            <Text type="body" weight="semibold">
              AI 需求顾问
            </Text>
            <StatusDot variant="success" label="在线" />
          </HStack>
        }
        endContent={
          <HStack gap={1} vAlign="center" wrap="nowrap">
            <Button
              label="汇总话术"
              variant="ghost"
              size="sm"
              icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
              tooltip="汇总未确认问题，生成客户微信确认话术"
              onClick={wechat.openDialog}
            />
            {onCollapse && (
              <Button
                label="收起"
                variant="ghost"
                size="sm"
                onClick={onCollapse}
                tooltip="收起 AI 对话，画布全宽"
              />
            )}
          </HStack>
        }
      />
      {contextNotice && (
        <>
          <HStack gap={2} vAlign="center" paddingInline={3} paddingBlock={2}>
            <Text type="supporting">{contextNotice}</Text>
          </HStack>
          <Divider />
        </>
      )}

      {runs.runsQuery.isError && (
        <HStack paddingInline={3} paddingBlockEnd={2}>
          <Banner
            status="error"
            title="沟通记录读取失败"
            description={
              runs.runsQuery.error instanceof Error
                ? runs.runsQuery.error.message
                : '请稍后重试'
            }
            endContent={
              <Button
                label="重新加载"
                variant="secondary"
                size="sm"
                onClick={() => void runs.runsQuery.refetch()}
              />
            }
          />
        </HStack>
      )}

      <VStack
        height="100%"
        style={{ position: 'relative', flex: 1, minHeight: 0 }}
      >
        {!runs.runsQuery.isPending && (
          <TurnHistoryRail
            runs={runs.runs}
            activeRunId={runs.selectedRun?.id ?? null}
            hasMore={runs.hasMore}
            loadingOlder={runs.loadingOlder}
            onSelectRun={(runId) => runs.setSelectedRunId(runId)}
            onLoadOlder={() => void runs.loadOlder()}
          />
        )}
        {runs.runsQuery.isPending ? (
          <HStack hAlign="center" padding={8}>
            <Spinner label="正在恢复沟通记录…" />
          </HStack>
        ) : (
          <ChatLayout
            ref={layoutRef}
            density="compact"
            style={{ flex: 1, minHeight: 0 }}
            composer={
              <VStack gap={2}>
                {readyToContinue && (
                  <HStack
                    gap={2}
                    hAlign="between"
                    vAlign="center"
                    wrap="wrap"
                    paddingInline={3}
                    paddingBlock={2}
                    style={{
                      border: '1px solid var(--color-border)',
                      borderRadius: 'var(--radius-container)',
                      backgroundColor: 'var(--color-background-muted)',
                    }}
                  >
                    <Text type="supporting" weight="semibold">
                      已确认 {answeredBatch.length} 项口径，核对无误后继续
                    </Text>
                    <HStack gap={1} vAlign="center">
                      <Button
                        label="稍后"
                        size="sm"
                        variant="ghost"
                        onClick={() => setAnsweredBatch([])}
                      />
                      <Button
                        label="继续生成方案"
                        size="sm"
                        variant="primary"
                        onClick={handleContinueWithAnswers}
                      />
                    </HStack>
                  </HStack>
                )}
                <ChatComposer
                  density="compact"
                  elevation="none"
                  drawer={
                    composer.importedFiles.length > 0 ? (
                      <ChatComposerDrawer
                        count={composer.importedFiles.length}
                        label="已导入纪要"
                      >
                        <HStack gap={1} wrap="wrap">
                          {composer.importedFiles.map((file) => (
                            <Token
                              key={file.id}
                              label={file.name}
                              onRemove={() =>
                                composer.removeImportedFile(file.id)
                              }
                            />
                          ))}
                        </HStack>
                      </ChatComposerDrawer>
                    ) : undefined
                  }
                  input={
                    <ChatComposerInput
                      handleRef={composerInputRef}
                      label="消息输入框"
                      maxRows={5}
                      hasHistory={false}
                      pasteAsToken={false}
                      xstyle={agentStyles.composerInputMinHeight}
                      onCompositionStart={() => {
                        composing.current = true
                      }}
                      onCompositionEnd={() => {
                        composing.current = false
                        compositionEnded.current = performance.now()
                      }}
                      onKeyDown={(event) => {
                        if (
                          event.key === 'Enter' &&
                          (composing.current ||
                            event.nativeEvent.isComposing ||
                            event.keyCode === 229 ||
                            performance.now() - compositionEnded.current < 60)
                        ) {
                          event.preventDefault()
                          event.stopPropagation()
                        }
                      }}
                    />
                  }
                  value={composer.text}
                  onChange={(value) => {
                    composer.setText(value)
                    if (composer.sendError) {
                      composer.setSendError(null)
                      composer.setFailedText('')
                      composer.setPendingKey(null)
                    }
                  }}
                  onSubmit={(value) => void composer.submit(value)}
                  placeholder="粘贴客户微信原话、会议纪要，或直接补充需求…"
                  isDisabled={composer.sending || project.revision_locked}
                  headerActions={
                    <>
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept=".txt,.md,.csv,.json"
                        hidden
                        onChange={(event) =>
                          void composer.handleImportMinutes(event)
                        }
                      />
                      <Button
                        label="@ 搜标准功能"
                        variant="ghost"
                        size="sm"
                        isIconOnly
                        isDisabled={composer.sending || project.revision_locked}
                        icon={<Icon icon={AtSymbolIcon} size="sm" />}
                        tooltip="@ 检索标准功能库并引用到输入框"
                        onClick={composer.openAtomPicker}
                      />
                      <Button
                        label="导入文本纪要"
                        variant="ghost"
                        size="sm"
                        isIconOnly
                        isDisabled={composer.sending || project.revision_locked}
                        icon={<Icon icon={PaperClipIcon} size="sm" />}
                        tooltip="导入 .txt/.md/.csv/.json 客户纪要"
                        onClick={() => fileInputRef.current?.click()}
                      />
                    </>
                  }
                  footerActions={
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Text type="supporting" color="secondary">
                        Enter 发送 · Shift+Enter 换行
                      </Text>
                      {composer.importNotice && (
                        <Text type="supporting">{composer.importNotice}</Text>
                      )}
                    </HStack>
                  }
                  sendButton={
                    <ChatSendButton
                      xstyle={
                        !composer.text.trim()
                          ? agentStyles.emptySendButton
                          : undefined
                      }
                    />
                  }
                />
              </VStack>
            }
          >
            <ChatMessageStream
              project={project}
              runs={runs}
              composer={composer}
              questionStateMap={confirmation.questionStateMap}
              candidates={review.pendingCandidates}
              questionsBusy={confirmation.quickAnswerPending}
              onQuestionAnswer={(item, answer) => {
                void handleQuestionAnswer(item, answer)
              }}
              onOpenScope={onOpenScope}
            />
          </ChatLayout>
        )}
      </VStack>

      <ManualEntryDialog
        isOpen={composer.manualOpen}
        text={composer.manualText}
        action={composer.manualAction}
        object={composer.manualObject}
        fields={composer.manualFields}
        constraints={composer.manualConstraints}
        submitting={composer.sending}
        locked={project.revision_locked}
        onOpenChange={composer.setManualOpen}
        onActionChange={composer.setManualAction}
        onObjectChange={composer.setManualObject}
        onFieldsChange={composer.setManualFields}
        onConstraintsChange={composer.setManualConstraints}
        onSubmit={() => void composer.submitManual()}
      />

      <AtomPickerDialog
        isOpen={composer.atomPickerOpen}
        sending={composer.sending}
        locked={project.revision_locked}
        onOpenChange={composer.setAtomPickerOpen}
        onPick={composer.fillAtomIntoComposer}
      />

      <ScriptDialog
        isOpen={wechat.open}
        draft={wechat.draft}
        copied={wechat.copied}
        pendingConfirmCount={confirmation.pendingConfirmCount}
        greenfieldCount={wechat.greenfieldCount}
        onOpenChange={wechat.setOpen}
        onDraftChange={wechat.setDraft}
        onCopy={() => void wechat.copy()}
      />
    </VStack>
  )
}
