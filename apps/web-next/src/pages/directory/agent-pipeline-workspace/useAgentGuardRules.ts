import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  type AiGuardRuleItem,
  saveAiGuardRules,
} from '../../../api/governanceAiAssets'
import {
  buildGuardRulesPayload,
  filterGuardRulesForNode,
} from '../agentHubSkills'
import type { PipelineFeedback } from './types'

interface UseAgentGuardRulesParams {
  resolvedNodeId: string
  guardRules: AiGuardRuleItem[]
  onFeedback: (feedback: PipelineFeedback) => void
}

export function useAgentGuardRules({
  resolvedNodeId,
  guardRules,
  onFeedback,
}: UseAgentGuardRulesParams) {
  const queryClient = useQueryClient()

  // 硬规则草稿
  const [rulesDraft, setRulesDraft] = useState<Record<string, string>>({})
  const nodeGuardRules = useMemo(
    () => filterGuardRulesForNode(resolvedNodeId, guardRules),
    [guardRules, resolvedNodeId],
  )

  const saveGuardRulesMutation = useMutation({
    mutationFn: () => {
      const payload = buildGuardRulesPayload(guardRules, rulesDraft)
      return saveAiGuardRules(payload)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ai-guard-rules'] })
      setRulesDraft({})
      onFeedback({
        status: 'success',
        title: '关联硬规则已保存',
        description: '下一轮执行即按新阈值与词表校验。',
      })
    },
    onError: (err) => {
      onFeedback({
        status: 'error',
        title: '保存硬规则失败',
        description: err instanceof Error ? err.message : '请检查输入格式',
      })
    },
  })

  return {
    rulesDraft,
    setRulesDraft,
    nodeGuardRules,
    saveGuardRulesMutation,
  }
}
