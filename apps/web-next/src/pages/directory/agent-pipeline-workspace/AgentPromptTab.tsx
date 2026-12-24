import {
  Button,
  Divider,
  HStack,
  Icon,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { Spinner } from '@astryxdesign/core/Spinner'
import { TextArea } from '@astryxdesign/core/TextArea'
import { CheckIcon, ClockIcon } from '@heroicons/react/24/outline'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import type { AiPromptItem } from '../../../api/governanceAiAssets'
import { MarkdownEditor } from '../../../shared/ui'
import { formatUpdatedAt } from './helpers'
import type { useAgentPromptWorkspace } from './useAgentPromptWorkspace'

interface AgentPromptTabProps {
  activeAgent: AiAgentConfigEntry
  prompts: AiPromptItem[]
  promptsLoading: boolean
  workspace: ReturnType<typeof useAgentPromptWorkspace>
}

export function AgentPromptTab({
  activeAgent,
  prompts,
  promptsLoading,
  workspace,
}: AgentPromptTabProps) {
  const {
    activePromptIds,
    resolvedPromptId,
    setSelectedPromptId,
    matchedPrompt,
    setPromptDrafts,
    promptHistoryOpen,
    setPromptHistoryOpen,
    promptError,
    setPromptError,
    promptPreview,
    setPromptPreview,
    currentPromptText,
    promptHistoryQuery,
    savePromptDraftMutation,
    discardPromptDraftMutation,
    publishPromptMutation,
    viewPromptVersionMutation,
    diffPromptVersionMutation,
    restorePromptVersionMutation,
  } = workspace

  return (
    <VStack gap={3}>
      {activePromptIds.length > 1 && (
        <SegmentedControl
          label="选择提示词"
          size="sm"
          value={resolvedPromptId}
          onChange={setSelectedPromptId}
        >
          {activePromptIds.map((pid) => {
            const p = prompts.find((item) => item.id === pid)
            return (
              <SegmentedControlItem
                key={pid}
                value={pid}
                label={p?.agentName || pid}
              />
            )
          })}
        </SegmentedControl>
      )}
      {promptsLoading ? (
        <Spinner label="正在加载系统提示词…" />
      ) : !matchedPrompt ? (
        <EmptyState title="该智能体暂无独立提示词文件" />
      ) : (
        <>
          {promptError && (
            <Banner
              status="error"
              title="提示词操作未执行，已发布版本不受影响"
              description={promptError}
              onDismiss={() => setPromptError(null)}
            />
          )}

          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Text type="supporting">
                已发布 {formatUpdatedAt(matchedPrompt.publishedAt)} ·{' '}
                {matchedPrompt.charCount} 字
              </Text>
              {matchedPrompt.draft && <Token size="sm" label="有未发布草稿" />}
            </HStack>
            {matchedPrompt.draft && (
              <Button
                label="放弃草稿"
                size="sm"
                variant="ghost"
                isLoading={discardPromptDraftMutation.isPending}
                onClick={() => discardPromptDraftMutation.mutate()}
              />
            )}
          </HStack>

          <MarkdownEditor
            label="系统提示词规范（Markdown）"
            value={currentPromptText}
            onChange={(nextMd) =>
              setPromptDrafts((prev) => ({
                ...prev,
                [matchedPrompt.id]: nextMd,
              }))
            }
            resetKey={`${activeAgent.id}:${matchedPrompt.id}`}
            rows={16}
            minHeight="22rem"
          />

          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
            <Button
              label={promptHistoryOpen ? '收起发布历史' : '发布历史'}
              size="sm"
              variant="ghost"
              icon={<Icon icon={ClockIcon} size="sm" />}
              onClick={() => setPromptHistoryOpen((open) => !open)}
            />
            <HStack gap={2}>
              <Button
                label="存为草稿"
                size="sm"
                variant="secondary"
                isLoading={savePromptDraftMutation.isPending}
                isDisabled={!currentPromptText.trim()}
                onClick={() => savePromptDraftMutation.mutate()}
              />
              <Button
                label="保存并生效"
                size="sm"
                variant="primary"
                icon={<Icon icon={CheckIcon} size="sm" />}
                isLoading={publishPromptMutation.isPending}
                isDisabled={
                  !currentPromptText.trim() ||
                  (currentPromptText.trim() === matchedPrompt.content.trim() &&
                    !matchedPrompt.draft)
                }
                onClick={() => publishPromptMutation.mutate()}
              />
            </HStack>
          </HStack>

          {promptHistoryOpen && (
            <>
              <Divider />
              {promptHistoryQuery.isLoading ? (
                <Spinner label="正在加载发布版本…" />
              ) : promptHistoryQuery.data?.length ? (
                <VStack gap={2}>
                  {promptHistoryQuery.data.map((version, index) => (
                    <HStack
                      key={version.versionId}
                      hAlign="between"
                      vAlign="center"
                      wrap="wrap"
                      gap={2}
                    >
                      <Text type="supporting">
                        {formatUpdatedAt(version.savedAt)} · {version.sha8}
                      </Text>
                      <HStack gap={1}>
                        <Button
                          label="查看"
                          size="sm"
                          variant="secondary"
                          onClick={() =>
                            viewPromptVersionMutation.mutate(version.versionId)
                          }
                        />
                        {index === 0 ? (
                          <Token size="sm" label="当前" />
                        ) : (
                          <>
                            <Button
                              label="与当前对比"
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                diffPromptVersionMutation.mutate(
                                  version.versionId,
                                )
                              }
                            />
                            <Button
                              label="恢复到此版本"
                              size="sm"
                              variant="secondary"
                              isLoading={restorePromptVersionMutation.isPending}
                              onClick={() =>
                                restorePromptVersionMutation.mutate(
                                  version.versionId,
                                )
                              }
                            />
                          </>
                        )}
                      </HStack>
                    </HStack>
                  ))}
                </VStack>
              ) : (
                <Text type="supporting">
                  每次发布都会留存历史快照，最多保留 50 份。
                </Text>
              )}

              {promptPreview && (
                <VStack gap={2}>
                  {promptPreview.mode === 'diff' ? (
                    <TextArea
                      label={promptPreview.label}
                      value={promptPreview.text}
                      onChange={() => {}}
                      isReadOnly
                      rows={12}
                    />
                  ) : (
                    <MarkdownEditor
                      label={promptPreview.label}
                      value={promptPreview.text}
                      isReadOnly
                      resetKey={promptPreview.key}
                      rows={12}
                    />
                  )}
                  <HStack hAlign="end">
                    <Button
                      label="关闭预览"
                      size="sm"
                      variant="secondary"
                      onClick={() => setPromptPreview(null)}
                    />
                  </HStack>
                </VStack>
              )}
            </>
          )}
        </>
      )}
    </VStack>
  )
}
