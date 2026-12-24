import { Button, HStack, TextArea, TextInput, VStack } from '@astryxdesign/core'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import type { AiGuardRuleItem } from '../../../api/governanceAiAssets'
import type { useAgentGuardRules } from './useAgentGuardRules'

interface AgentGuardRulesSectionProps {
  guardRulesLoading: boolean
  nodeGuardRules: AiGuardRuleItem[]
  rulesDraft: Record<string, string>
  setRulesDraft: ReturnType<typeof useAgentGuardRules>['setRulesDraft']
  saveGuardRulesMutation: ReturnType<
    typeof useAgentGuardRules
  >['saveGuardRulesMutation']
}

export function AgentGuardRulesSection({
  guardRulesLoading,
  nodeGuardRules,
  rulesDraft,
  setRulesDraft,
  saveGuardRulesMutation,
}: AgentGuardRulesSectionProps) {
  const renderRuleField = (item: AiGuardRuleItem) => {
    const set = (key: string, value: string) =>
      setRulesDraft((prev) => ({ ...prev, [key]: value }))
    if (item.type === 'range') {
      const range = item.value as { min: number; max: number }
      return (
        <HStack key={item.key} gap={2} vAlign="end" wrap="wrap">
          <TextInput
            label={`${item.label} · 最小值`}
            description={item.description}
            value={rulesDraft[`${item.key}.min`] ?? String(range.min)}
            onChange={(val) => set(`${item.key}.min`, val)}
          />
          <TextInput
            label={`${item.label} · 最大值`}
            value={rulesDraft[`${item.key}.max`] ?? String(range.max)}
            onChange={(val) => set(`${item.key}.max`, val)}
          />
        </HStack>
      )
    }
    if (item.type === 'list') {
      return (
        <TextArea
          key={item.key}
          label={`${item.label}（每行一个）`}
          description={item.description}
          value={rulesDraft[item.key] ?? (item.value as string[]).join('\n')}
          onChange={(val) => set(item.key, val)}
          rows={5}
        />
      )
    }
    return (
      <TextInput
        key={item.key}
        label={item.label}
        description={item.description}
        value={rulesDraft[item.key] ?? String(item.value)}
        onChange={(val) => set(item.key, val)}
      />
    )
  }

  return (
    <VStack gap={3}>
      <HStack hAlign="end" vAlign="center" gap={2}>
        <Button
          label="保存关联硬规则"
          size="sm"
          variant="primary"
          isLoading={saveGuardRulesMutation.isPending}
          isDisabled={nodeGuardRules.length === 0}
          onClick={() => saveGuardRulesMutation.mutate()}
        />
      </HStack>
      {guardRulesLoading ? (
        <Spinner label="正在加载硬规则…" />
      ) : nodeGuardRules.length === 0 ? (
        <EmptyState title="该节点暂无专属硬规则" />
      ) : (
        <VStack gap={3}>{nodeGuardRules.map(renderRuleField)}</VStack>
      )}
    </VStack>
  )
}
