import {
  Button,
  Card,
  Divider,
  HStack,
  Icon,
  Text,
  TextInput,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Selector } from '@astryxdesign/core/Selector'
import { Spinner } from '@astryxdesign/core/Spinner'
import { CheckIcon, ClockIcon } from '@heroicons/react/24/outline'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import type { AiSkillItem } from '../../../api/governanceAiAssets'
import { MarkdownEditor } from '../../../shared/ui'
import { SHARED_AGENT_ID, skillAgentName } from '../agentHubSkills'
import { formatUpdatedAt } from './helpers'
import type { useAgentSkillWorkspace } from './useAgentSkillWorkspace'

interface AgentSkillEditorCardProps {
  activeSkill: AiSkillItem
  orderedAgents: AiAgentConfigEntry[]
  workspace: ReturnType<typeof useAgentSkillWorkspace>
}

export function AgentSkillEditorCard({
  activeSkill,
  orderedAgents,
  workspace,
}: AgentSkillEditorCardProps) {
  const {
    activeAttributedSkill,
    skillError,
    setSkillError,
    resolvedSkillFilename,
    setSelectedSkillFile,
    setViewingSkillVersion,
    currentSkillContent,
    skillEditorKey,
    setSkillDrafts,
    skillHistoryOpen,
    setSkillHistoryOpen,
    saveSkillMutation,
    skillHistoryQuery,
    viewSkillVersionMutation,
    restoreSkillVersionMutation,
    viewingSkillVersion,
  } = workspace

  return (
    <Card variant="muted" padding={3}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="body" weight="semibold">
              正在编辑：{activeSkill.name || activeSkill.id}
            </Text>
            <Token
              size="sm"
              label={activeAttributedSkill?.attributionLabel || 'Skill'}
            />
          </HStack>
          <Text type="supporting">
            物理归属：
            {skillAgentName(activeSkill.agentId, [
              { id: SHARED_AGENT_ID, name: '全局共用' },
              ...orderedAgents.map((a) => ({
                id: a.id,
                name: a.name,
              })),
            ])}
          </Text>
        </HStack>

        {skillError && (
          <Banner
            status="error"
            title="Skill 未保存"
            description={skillError}
            onDismiss={() => setSkillError(null)}
          />
        )}

        <HStack gap={2} wrap="wrap">
          {activeSkill.files.length > 0 && (
            <Selector
              label="选择规范文件"
              value={resolvedSkillFilename}
              onChange={(fname) => {
                setSelectedSkillFile(fname)
                setViewingSkillVersion(null)
              }}
              options={activeSkill.files.map((file) => ({
                value: file.filename,
                label: `${file.filename}（${file.charCount} 字）`,
              }))}
            />
          )}
          <TextInput
            label={
              activeSkill.isBuiltin
                ? '文件名（内置技能固定文件名）'
                : '文件名（.md）'
            }
            value={resolvedSkillFilename}
            onChange={setSelectedSkillFile}
            isReadOnly={activeSkill.isBuiltin}
          />
        </HStack>

        <MarkdownEditor
          label="Skill 规范正文（Markdown）"
          value={currentSkillContent}
          onChange={(nextMd) => {
            if (!skillEditorKey) return
            setSkillDrafts((prev) => ({
              ...prev,
              [skillEditorKey]: nextMd,
            }))
          }}
          resetKey={skillEditorKey}
          rows={14}
          minHeight="18rem"
        />

        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Button
            label={skillHistoryOpen ? '收起历史版本' : '历史版本'}
            size="sm"
            variant="ghost"
            icon={<Icon icon={ClockIcon} size="sm" />}
            onClick={() => setSkillHistoryOpen((open) => !open)}
          />
          <Button
            label="保存 Skill 规范"
            size="sm"
            variant="primary"
            icon={<Icon icon={CheckIcon} size="sm" />}
            isLoading={saveSkillMutation.isPending}
            isDisabled={!currentSkillContent.trim()}
            onClick={() =>
              saveSkillMutation.mutate({
                skillId: activeSkill.id,
                agentId: activeSkill.agentId,
                filename: resolvedSkillFilename.trim() || 'SKILL.md',
                content: currentSkillContent,
              })
            }
          />
        </HStack>

        {skillHistoryOpen && (
          <>
            <Divider />
            {skillHistoryQuery.isLoading ? (
              <Spinner label="正在加载历史版本…" />
            ) : skillHistoryQuery.isError ? (
              <Banner
                status="error"
                title="读取 Skill 历史失败"
                description={
                  skillHistoryQuery.error instanceof Error
                    ? skillHistoryQuery.error.message
                    : '请稍后重试'
                }
              />
            ) : skillHistoryQuery.data?.length ? (
              <VStack gap={2}>
                {skillHistoryQuery.data.map((ver) => (
                  <HStack
                    key={ver.versionId}
                    hAlign="between"
                    vAlign="center"
                    wrap="wrap"
                    gap={2}
                  >
                    <Text type="supporting">
                      {formatUpdatedAt(ver.savedAt)} · {ver.sha8}
                    </Text>
                    <HStack gap={1}>
                      <Button
                        label="查看"
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          viewSkillVersionMutation.mutate(ver.versionId)
                        }
                      />
                      <Button
                        label="恢复到此版本"
                        size="sm"
                        variant="secondary"
                        isLoading={restoreSkillVersionMutation.isPending}
                        onClick={() =>
                          restoreSkillVersionMutation.mutate(ver.versionId)
                        }
                      />
                    </HStack>
                  </HStack>
                ))}
              </VStack>
            ) : (
              <Text type="supporting">
                暂无历史备份；每次覆盖或删除前会自动存档最近 50 份。
              </Text>
            )}

            {viewingSkillVersion && (
              <VStack gap={2}>
                {viewingSkillVersion.files.map((file) => (
                  <MarkdownEditor
                    key={file.filename}
                    label={`历史快照 · ${formatUpdatedAt(viewingSkillVersion.savedAt)} · ${file.filename}`}
                    value={file.content}
                    isReadOnly
                    resetKey={`skill-ver:${viewingSkillVersion.versionId}:${file.filename}`}
                    rows={10}
                  />
                ))}
                <HStack hAlign="end">
                  <Button
                    label="关闭预览"
                    size="sm"
                    variant="secondary"
                    onClick={() => setViewingSkillVersion(null)}
                  />
                </HStack>
              </VStack>
            )}
          </>
        )}
      </VStack>
    </Card>
  )
}
