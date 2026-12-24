import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  type AiAgentConfigEntry,
  type AiConfigResponse,
  saveAgentOverride,
  saveAiConfig,
  testAiConnection,
} from '../../../api/governanceAi'
import {
  buildRecommendedThinkingDrafts,
  decodeModelKey,
  encodeModelKey,
  FOLLOW_DEFAULT,
  formatThinkingOption,
  resolveEffectiveDraft,
} from '../agentHubSkills'
import type { PipelineFeedback } from './types'

interface UseAgentModelConfigParams {
  config?: AiConfigResponse
  agentConfigs: AiAgentConfigEntry[]
  providers: AiConfigResponse['providers']
  activeAgent: AiAgentConfigEntry | null
  defaultProvider: string
  defaultModel: string
  defaultThinking: string
  thinkingOptions: string[]
  onFeedback: (feedback: PipelineFeedback) => void
}

export function useAgentModelConfig({
  config,
  agentConfigs,
  providers,
  activeAgent,
  defaultProvider,
  defaultModel,
  defaultThinking,
  thinkingOptions,
  onFeedback,
}: UseAgentModelConfigParams) {
  const queryClient = useQueryClient()

  // 模型与思考强度本地草稿（未保存覆盖服务端）
  const [modelKeyDraft, setModelKeyDraft] = useState<string | null>(null)
  const [thinkingDraft, setThinkingDraft] = useState<string | null>(null)

  const serverDraftMap = useMemo(() => {
    const map: Record<string, { modelKey: string; thinkingLevel: string }> = {}
    for (const item of agentConfigs) {
      map[item.id] = {
        modelKey: encodeModelKey(item.provider, item.model),
        thinkingLevel: item.thinkingLevel || FOLLOW_DEFAULT,
      }
    }
    return map
  }, [agentConfigs])

  const effectiveDraftMap = useMemo(() => {
    if (!activeAgent) return serverDraftMap
    const base = serverDraftMap[activeAgent.id] ?? {
      modelKey: FOLLOW_DEFAULT,
      thinkingLevel: FOLLOW_DEFAULT,
    }
    return {
      ...serverDraftMap,
      [activeAgent.id]: {
        modelKey: modelKeyDraft ?? base.modelKey,
        thinkingLevel: thinkingDraft ?? base.thinkingLevel,
      },
    }
  }, [activeAgent, modelKeyDraft, serverDraftMap, thinkingDraft])

  const activeServerDraft = activeAgent
    ? (serverDraftMap[activeAgent.id] ?? {
        modelKey: FOLLOW_DEFAULT,
        thinkingLevel: FOLLOW_DEFAULT,
      })
    : { modelKey: FOLLOW_DEFAULT, thinkingLevel: FOLLOW_DEFAULT }

  const activeModelDraft = activeAgent
    ? (modelKeyDraft ?? activeServerDraft.modelKey)
    : FOLLOW_DEFAULT
  const activeThinkingDraft = activeAgent
    ? (thinkingDraft ?? activeServerDraft.thinkingLevel)
    : FOLLOW_DEFAULT

  const isModelDirty =
    Boolean(activeAgent) &&
    (activeModelDraft !== activeServerDraft.modelKey ||
      activeThinkingDraft !== activeServerDraft.thinkingLevel)

  const resolvedModelChain = useMemo(() => {
    if (!activeAgent) return null
    return resolveEffectiveDraft(
      activeAgent,
      effectiveDraftMap,
      defaultProvider,
      defaultModel,
      defaultThinking,
    )
  }, [
    activeAgent,
    defaultModel,
    defaultProvider,
    defaultThinking,
    effectiveDraftMap,
  ])

  const modelSelectOptions = useMemo(() => {
    const items: Array<{ value: string; label: string }> = [
      {
        value: FOLLOW_DEFAULT,
        label: activeAgent?.parentId
          ? `跟随${activeAgent.parentName || '原型规划'}（${resolvedModelChain?.parentModel || '未设'}）`
          : `跟随全局默认（${defaultModel || '未设'}）`,
      },
    ]
    for (const p of providers) {
      for (const m of p.models) {
        items.push({
          value: encodeModelKey(p.id, m.id),
          label: `${p.name || p.id} / ${m.name || m.id}`,
        })
      }
    }
    return items
  }, [
    activeAgent?.parentId,
    activeAgent?.parentName,
    defaultModel,
    providers,
    resolvedModelChain?.parentModel,
  ])

  const thinkingSelectOptions = useMemo(
    () => [
      {
        value: FOLLOW_DEFAULT,
        label: activeAgent?.parentId
          ? `跟随${activeAgent.parentName || '原型规划'}（${resolvedModelChain?.parentThinking || defaultThinking}）`
          : `跟随全局默认（${defaultThinking}）`,
      },
      ...thinkingOptions.map((lvl) => ({
        value: lvl,
        label: formatThinkingOption(lvl),
      })),
    ],
    [
      activeAgent?.parentId,
      activeAgent?.parentName,
      defaultThinking,
      resolvedModelChain?.parentThinking,
      thinkingOptions,
    ],
  )

  // Mutations
  const saveSingleOverrideMutation = useMutation({
    mutationFn: async (override?: {
      provider?: string
      model?: string
      thinkingLevel?: string
      toolOverrides?: Record<string, boolean>
      mcpBindings?: Record<string, boolean>
    }) => {
      if (!activeAgent) throw new Error('未选择智能体')
      const decoded = decodeModelKey(activeModelDraft)
      const payload = override ?? {
        provider: decoded.provider,
        model: decoded.model,
        thinkingLevel:
          activeThinkingDraft === FOLLOW_DEFAULT ? '' : activeThinkingDraft,
      }
      return saveAgentOverride(activeAgent.id, payload)
    },
    onSuccess: async (_data, override) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      if (
        !override ||
        'provider' in override ||
        'model' in override ||
        'thinkingLevel' in override
      ) {
        setModelKeyDraft(null)
        setThinkingDraft(null)
      }
      if (override?.toolOverrides || override?.mcpBindings) {
        onFeedback({
          status: 'success',
          title: `已更新「${activeAgent?.name}」工具与扩展配置`,
          description: '下一轮执行即按新启停状态装配工具。',
        })
        return
      }
      onFeedback({
        status: 'success',
        title: `已保存「${activeAgent?.name}」模型与思考强度`,
        description: '下一轮执行即按新路由生效。',
      })
    },
    onError: (err) => {
      onFeedback({
        status: 'error',
        title: '保存智能体模型配置失败',
        description: err instanceof Error ? err.message : '请检查管理员权限',
      })
    },
  })

  const applyRecommendedThinkingMutation = useMutation({
    mutationFn: async () => {
      if (!config) throw new Error('尚未加载模型配置')
      const nextDrafts = buildRecommendedThinkingDrafts(
        agentConfigs,
        serverDraftMap,
        defaultThinking,
      )
      const overrides: Record<
        string,
        { provider?: string; model?: string; thinkingLevel?: string }
      > = {}
      for (const item of agentConfigs) {
        const d = nextDrafts[item.id]
        if (!d) continue
        const decoded = decodeModelKey(d.modelKey)
        const level = d.thinkingLevel === FOLLOW_DEFAULT ? '' : d.thinkingLevel
        if (decoded.model || level) {
          overrides[item.id] = {
            ...(decoded.provider ? { provider: decoded.provider } : {}),
            ...(decoded.model ? { model: decoded.model } : {}),
            ...(level ? { thinkingLevel: level } : {}),
          }
        }
      }
      return saveAiConfig({
        providers: config.providers.map((p) => ({
          id: p.id,
          name: p.name || p.id,
          baseUrl: p.baseUrl || '',
          api: p.api || 'openai-completions',
          models: p.models.map((m) => ({
            id: m.id,
            name: m.name || m.id,
            contextWindow: m.contextWindow ?? 128000,
            maxTokens: m.maxTokens ?? 16384,
          })),
        })),
        defaults: config.defaults,
        agentOverrides: overrides,
      })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setModelKeyDraft(null)
      setThinkingDraft(null)
      onFeedback({
        status: 'success',
        title: '已全部切换为推荐省时思考强度',
        description:
          '各分端写页智能体已设为 low，规划与审核智能体保持均衡推理。',
      })
    },
    onError: (err) => {
      onFeedback({
        status: 'error',
        title: '批量调整推荐配置失败',
        description: err instanceof Error ? err.message : '请检查管理员权限',
      })
    },
  })

  const testNodeConnectionMutation = useMutation({
    mutationFn: () => {
      const providerId = resolvedModelChain?.provider || defaultProvider
      const modelId = resolvedModelChain?.model || defaultModel
      const thinkingLevel = resolvedModelChain?.thinkingLevel || defaultThinking
      return testAiConnection({ providerId, modelId, thinkingLevel })
    },
    onSuccess: (res) => {
      if (res.ok) {
        const thinkingTip =
          res.thinkingChars > 0
            ? `；思考 ${res.thinkingChars} 字`
            : '；无多余思考开销'
        onFeedback({
          status: 'success',
          title: `「${activeAgent?.name}」模型连通正常（${res.model}）`,
          description: `首包 ${res.firstTokenMs ?? res.latencyMs}ms，总耗时 ${res.latencyMs}ms，回复「${res.replyPreview || 'OK'}」${thinkingTip}`,
        })
      } else {
        onFeedback({
          status: 'error',
          title: `「${activeAgent?.name}」连通失败（${res.model}）`,
          description: res.error || '请检查供应商配置或思考强度',
        })
      }
    },
    onError: (err) => {
      onFeedback({
        status: 'error',
        title: '连通测试请求失败',
        description: err instanceof Error ? err.message : '请稍后重试',
      })
    },
  })

  return {
    setModelKeyDraft,
    setThinkingDraft,
    activeModelDraft,
    activeThinkingDraft,
    isModelDirty,
    resolvedModelChain,
    modelSelectOptions,
    thinkingSelectOptions,
    saveSingleOverrideMutation,
    applyRecommendedThinkingMutation,
    testNodeConnectionMutation,
  }
}
