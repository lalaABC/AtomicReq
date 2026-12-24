import {
  Button,
  Card,
  HStack,
  Icon,
  Switch,
  Text,
  TextInput,
  Token,
  VStack,
} from '@astryxdesign/core'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { List, ListItem } from '@astryxdesign/core/List'
import { Spinner } from '@astryxdesign/core/Spinner'
import { PlusIcon, TrashIcon } from '@heroicons/react/24/outline'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import { MarkdownEditor } from '../../../shared/ui'
import { SHARED_AGENT_ID } from '../agentHubSkills'
import { AgentSkillEditorCard } from './AgentSkillEditorCard'
import { styles } from './styles'
import type { useAgentSkillWorkspace } from './useAgentSkillWorkspace'

interface AgentSkillWorkspaceProps {
  targetAgentId: string
  emptyHint: string
  activeAgent: AiAgentConfigEntry | null
  orderedAgents: AiAgentConfigEntry[]
  skillsLoading: boolean
  workspace: ReturnType<typeof useAgentSkillWorkspace>
}

export function AgentSkillWorkspace({
  targetAgentId,
  emptyHint,
  activeAgent,
  orderedAgents,
  skillsLoading,
  workspace,
}: AgentSkillWorkspaceProps) {
  const {
    agentAttributedSkills,
    newSkillOpen,
    setNewSkillOpen,
    newSkillId,
    setNewSkillId,
    newSkillFile,
    setNewSkillFile,
    newSkillContent,
    setNewSkillContent,
    saveSkillMutation,
    deleteSkillMutation,
    activeSkill,
    setSelectedSkillKey,
    setSelectedSkillFile,
    setSkillError,
    setViewingSkillVersion,
    setSkillHistoryOpen,
  } = workspace

  const targetOwnerName =
    targetAgentId === SHARED_AGENT_ID
      ? '全局共用能力'
      : activeAgent?.name || targetAgentId

  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <Text type="supporting">共 {agentAttributedSkills.length} 项</Text>
        <Button
          label={newSkillOpen ? '收起新建' : '+ 新建专属 Skill'}
          size="sm"
          variant="primary"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={() => {
            setNewSkillOpen((open) => !open)
            if (!newSkillOpen && !newSkillContent) {
              setNewSkillContent(
                `# 新建业务规范\n\n- 适用场景：\n- 执行要求：\n`,
              )
            }
          }}
        />
      </HStack>

      {newSkillOpen && (
        <Card variant="muted" padding={3}>
          <VStack gap={3}>
            <Text type="body" weight="semibold">
              为「{targetOwnerName}」新建专属 Skill
            </Text>
            <HStack gap={2} wrap="wrap">
              <TextInput
                label="Skill 标识（英文/数字/连字符）"
                value={newSkillId}
                onChange={setNewSkillId}
                placeholder="例如：finance-approval-rules"
              />
              <TextInput
                label="规范文件名（.md）"
                value={newSkillFile}
                onChange={setNewSkillFile}
                placeholder="SKILL.md"
              />
            </HStack>
            <MarkdownEditor
              label="Skill 正文（Markdown）"
              value={newSkillContent}
              onChange={setNewSkillContent}
              resetKey={`new-skill:${targetAgentId}`}
              rows={10}
              minHeight="13rem"
            />
            <HStack hAlign="end" gap={2}>
              <Button
                label="取消"
                size="sm"
                variant="secondary"
                onClick={() => setNewSkillOpen(false)}
              />
              <Button
                label="创建并自动挂载"
                size="sm"
                variant="primary"
                isLoading={saveSkillMutation.isPending}
                isDisabled={!newSkillId.trim() || !newSkillContent.trim()}
                onClick={() =>
                  saveSkillMutation.mutate({
                    skillId: newSkillId.trim(),
                    agentId: targetAgentId,
                    filename: newSkillFile.trim() || 'SKILL.md',
                    content: newSkillContent,
                    enabled: true,
                    isNew: true,
                  })
                }
              />
            </HStack>
          </VStack>
        </Card>
      )}

      {skillsLoading ? (
        <Spinner label="正在加载 Skill 列表…" />
      ) : agentAttributedSkills.length === 0 ? (
        <EmptyState title="暂无可挂载的 Skill" description={emptyHint} />
      ) : (
        <VStack gap={3}>
          <Card padding={3}>
            <List density="compact">
              {agentAttributedSkills.map(({ skill, attributionLabel }) => {
                const rowKey = `${skill.agentId}::${skill.id}`
                const isRowSelected =
                  activeSkill &&
                  `${activeSkill.agentId}::${activeSkill.id}` === rowKey
                const filesSummary =
                  skill.files.length > 0
                    ? skill.files.map((f) => f.filename).join('、')
                    : '暂无文件'
                return (
                  <ListItem
                    key={rowKey}
                    label={skill.name || skill.id}
                    description={`${skill.id} · ${filesSummary}`}
                    isSelected={Boolean(isRowSelected)}
                    xstyle={[isRowSelected && styles.skillRowSelected]}
                    endContent={
                      <HStack
                        gap={2}
                        vAlign="center"
                        style={{ flexWrap: 'nowrap' }}
                      >
                        <Token size="sm" label={attributionLabel} />
                        <Switch
                          label={skill.enabled ? '启用' : '停用'}
                          value={skill.enabled}
                          isDisabled={saveSkillMutation.isPending}
                          onChange={(checked) =>
                            saveSkillMutation.mutate({
                              skillId: skill.id,
                              agentId: skill.agentId,
                              enabled: checked,
                            })
                          }
                        />
                        <Button
                          label={isRowSelected ? '正在编辑' : '编辑规范'}
                          size="sm"
                          variant={isRowSelected ? 'primary' : 'secondary'}
                          onClick={() => {
                            setSelectedSkillKey(rowKey)
                            setSelectedSkillFile(
                              skill.files[0]?.filename || 'SKILL.md',
                            )
                            setSkillError(null)
                            setViewingSkillVersion(null)
                            setSkillHistoryOpen(false)
                          }}
                        />
                        {!skill.isSystem && (
                          <Button
                            label="删除"
                            size="sm"
                            variant="ghost"
                            icon={<Icon icon={TrashIcon} size="sm" />}
                            isDisabled={deleteSkillMutation.isPending}
                            onClick={() =>
                              deleteSkillMutation.mutate({
                                skillId: skill.id,
                                agentId: skill.agentId,
                              })
                            }
                          />
                        )}
                      </HStack>
                    }
                  />
                )
              })}
            </List>
          </Card>

          {activeSkill && (
            <AgentSkillEditorCard
              activeSkill={activeSkill}
              orderedAgents={orderedAgents}
              workspace={workspace}
            />
          )}
        </VStack>
      )}
    </VStack>
  )
}
