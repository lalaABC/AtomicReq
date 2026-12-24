import {
  type UseQueryResult,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'
import { useState } from 'react'
import {
  type AiConfigResponse,
  clearAiDecisionApiKey,
  saveAiConfig,
  testAiConnection,
} from '../../api/governanceAi'
import { type AgentHubSetFeedback, serializeProvider } from './agentHubShared'
import type { DecisionModelSavePayload } from './DecisionModelCard'

/** 模型接入 Tab 的默认模型选择、决策模型与连通性测试。 */
export function useAgentHubModels(
  configQuery: UseQueryResult<AiConfigResponse, Error>,
  setFeedback: AgentHubSetFeedback,
) {
  const queryClient = useQueryClient()

  // Defaults state
  const [selectedProvider, setSelectedProvider] = useState('')
  const [selectedModel, setSelectedModel] = useState('')
  const [selectedThinking, setSelectedThinking] = useState('')

  const providers = configQuery.data?.providers ?? []
  const effectiveProvider =
    selectedProvider || configQuery.data?.defaults.provider || ''
  const activeProviderObj =
    providers.find((p) => p.id === effectiveProvider) ?? providers[0]
  const effectiveModel =
    selectedModel ||
    (effectiveProvider === configQuery.data?.defaults.provider
      ? configQuery.data?.defaults.model
      : activeProviderObj?.models[0]?.id) ||
    ''
  const effectiveThinking =
    selectedThinking || configQuery.data?.defaults.thinkingLevel || 'medium'
  const apiOptions = configQuery.data?.options?.apis ?? [
    'openai-completions',
    'openai-responses',
    'anthropic-messages',
    'google-generative-ai',
  ]
  const thinkingOptions = configQuery.data?.options?.thinkingLevels ?? [
    'off',
    'minimal',
    'low',
    'medium',
    'high',
  ]

  // Mutations
  const saveDefaultsMutation = useMutation({
    mutationFn: async () => {
      if (!configQuery.data) throw new Error('尚未加载模型配置')
      return saveAiConfig({
        providers: configQuery.data.providers.map(serializeProvider),
        defaults: {
          provider: effectiveProvider,
          model: effectiveModel,
          thinkingLevel: effectiveThinking,
        },
      })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setFeedback({
        status: 'success',
        title: '默认模型路由与思考强度已保存',
        description: `当前默认：${effectiveProvider} / ${effectiveModel}（思考级别：${effectiveThinking}）`,
      })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '保存默认模型失败',
        description: err instanceof Error ? err.message : '请检查管理员权限',
      })
    },
  })

  const saveDecisionModelMutation = useMutation({
    mutationFn: async (decisionModel: DecisionModelSavePayload) => {
      if (!configQuery.data) throw new Error('尚未加载模型配置')
      return saveAiConfig({
        providers: configQuery.data.providers.map(serializeProvider),
        defaults: {
          provider: effectiveProvider,
          model: effectiveModel,
          thinkingLevel: effectiveThinking,
        },
        decisionModel,
      })
    },
    onSuccess: async (_data, payload) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setFeedback({
        status: 'success',
        title: payload.enabled
          ? `决策模型已保存（${payload.model || '未指定模型'}）`
          : '决策模型已停用并保存',
        description: payload.apiKey
          ? '配置与新密钥已安全写入（密钥只写不回显）。'
          : undefined,
      })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '保存决策模型配置失败',
        description: err instanceof Error ? err.message : '请检查配置项',
      })
    },
  })

  const clearDecisionKeyMutation = useMutation({
    mutationFn: () => clearAiDecisionApiKey(),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setFeedback({
        status: 'success',
        title: '已清除决策模型保存的 API Key',
      })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '清除决策模型密钥失败',
        description: err instanceof Error ? err.message : '请检查管理员权限',
      })
    },
  })

  const testConnectionMutation = useMutation({
    mutationFn: () =>
      testAiConnection({
        providerId: effectiveProvider,
        modelId: effectiveModel,
        thinkingLevel: effectiveThinking,
      }),
    onSuccess: (res) => {
      if (res.ok) {
        const thinkingTip =
          res.thinkingChars > 0
            ? `；本次思考 ${res.thinkingChars} 字（如觉得偏慢，可把思考强度调为 off）`
            : '；无多余思考开销'
        setFeedback({
          status: 'success',
          title: `模型连通正常（${res.model}）`,
          description: `首包 ${res.firstTokenMs ?? res.latencyMs}ms，总耗时 ${res.latencyMs}ms，回复「${res.replyPreview || 'OK'}」${thinkingTip}`,
        })
      } else {
        setFeedback({
          status: 'error',
          title: `模型连通失败（${res.model || effectiveModel}）`,
          description: res.error || '请检查供应商地址、密钥或思考强度设置',
        })
      }
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '模型连通测试请求失败',
        description: err instanceof Error ? err.message : '请稍后重试',
      })
    },
  })

  return {
    selectedProvider,
    setSelectedProvider,
    selectedModel,
    setSelectedModel,
    selectedThinking,
    setSelectedThinking,
    providers,
    activeProviderObj,
    effectiveProvider,
    effectiveModel,
    effectiveThinking,
    apiOptions,
    thinkingOptions,
    saveDefaultsMutation,
    saveDecisionModelMutation,
    clearDecisionKeyMutation,
    testConnectionMutation,
  }
}
