import {
  type UseQueryResult,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'
import { useState } from 'react'
import {
  type AiConfigResponse,
  type AiProviderEntry,
  clearAiApiKey,
  probeAiModels,
  saveAiConfig,
} from '../../api/governanceAi'
import { GovernanceApiError } from '../../api/governanceClient'
import { type AgentHubSetFeedback, serializeProvider } from './agentHubShared'

/** 模型供应商的编辑弹窗、密钥清除与远端模型拉取。 */
export function useAgentHubProviders(
  configQuery: UseQueryResult<AiConfigResponse, Error>,
  effectiveThinking: string,
  setFeedback: AgentHubSetFeedback,
) {
  const queryClient = useQueryClient()

  // Provider edit modal state（使用 Dialog 替代抽屉）
  const [providerModalOpen, setProviderModalOpen] = useState(false)
  const [editingProviderId, setEditingProviderId] = useState<string | null>(
    null,
  )
  const [pId, setPId] = useState('')
  const [pName, setPName] = useState('')
  const [pBaseUrl, setPBaseUrl] = useState('')
  const [pApi, setPApi] = useState('openai-completions')
  const [pApiKey, setPApiKey] = useState('')
  const [pModelsText, setPModelsText] = useState('')
  const [probeMessage, setProbeMessage] = useState<string | null>(null)
  const [refreshingProviderId, setRefreshingProviderId] = useState<
    string | null
  >(null)

  const saveProviderMutation = useMutation({
    mutationFn: async () => {
      const id = pId.trim()
      const baseUrl = pBaseUrl.trim()
      if (!id || !baseUrl) {
        throw new Error('请填写 Provider ID 与 Base URL')
      }
      const modelIds = pModelsText
        .split(/[\n,]+/)
        .map((s) => s.trim())
        .filter(Boolean)
      if (!modelIds.length) {
        throw new Error('请至少填写一个模型 ID，或点击「拉取远端模型」自动填充')
      }
      const nextEntry: Record<string, unknown> = {
        id,
        name: pName.trim() || id,
        baseUrl,
        api: pApi,
        models: modelIds.map((mid) => ({
          id: mid,
          name: mid,
          contextWindow: 128000,
          maxTokens: 16384,
        })),
      }
      if (pApiKey.trim()) {
        nextEntry.apiKey = pApiKey.trim()
      }
      const existing = (configQuery.data?.providers ?? []).map(
        serializeProvider,
      )
      const replaced = editingProviderId
        ? existing.map((item) =>
            item.id === editingProviderId ? nextEntry : item,
          )
        : [...existing.filter((item) => item.id !== id), nextEntry]

      const nextDefaults = configQuery.data?.defaults.provider
        ? configQuery.data.defaults
        : {
            provider: id,
            model: modelIds[0],
            thinkingLevel: effectiveThinking,
          }

      return saveAiConfig({
        providers: replaced,
        defaults: nextDefaults,
      })
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setProviderModalOpen(false)
      setPApiKey('')
      setProbeMessage(null)
      setFeedback({
        status: 'success',
        title: `模型供应商「${pId.trim()}」配置已保存`,
        description: pApiKey.trim()
          ? 'Base URL 与新密钥已安全写入（密钥只写不回显）。'
          : 'Base URL 与模型清单已更新。',
      })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '保存模型供应商失败',
        description: err instanceof Error ? err.message : '请检查配置格式',
      })
    },
  })

  const clearKeyMutation = useMutation({
    mutationFn: (providerId: string) => clearAiApiKey(providerId),
    onSuccess: async (_, providerId) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setFeedback({
        status: 'success',
        title: `已清除「${providerId}」保存的 API Key`,
      })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '清除密钥失败',
        description: err instanceof Error ? err.message : '请检查管理员权限',
      })
    },
  })

  const probeMutation = useMutation({
    mutationFn: () =>
      probeAiModels({
        providerId: pId.trim() || 'custom',
        baseUrl: pBaseUrl.trim(),
        apiKey: pApiKey.trim() || undefined,
      }),
    onSuccess: (res) => {
      const ids = (res.models ?? []).map((m) => m.id).filter(Boolean)
      if (ids.length) {
        setPModelsText(ids.join('\n'))
        setProbeMessage(
          `连接成功：已拉取 ${ids.length} 个远端模型并填入下方列表。`,
        )
      } else {
        setProbeMessage('连接成功，但远端未返回模型列表，请手动填写模型 ID。')
      }
    },
    onError: (err) => {
      setProbeMessage(
        `探测失败：${err instanceof GovernanceApiError ? err.message : err instanceof Error ? err.message : '无法连接 Base URL'}`,
      )
    },
  })

  const refreshProviderModelsMutation = useMutation({
    mutationFn: async (provider: AiProviderEntry) => {
      if (!configQuery.data) throw new Error('尚未加载模型配置')
      setRefreshingProviderId(provider.id)
      const res = await probeAiModels({
        providerId: provider.id,
        baseUrl: provider.baseUrl || '',
      })
      const ids = (res.models ?? []).map((m) => m.id).filter(Boolean)
      if (!ids.length) {
        throw new Error('远端未返回可用模型列表')
      }
      const nextProviders = configQuery.data.providers.map((item) => {
        const serialized = serializeProvider(item)
        if (item.id !== provider.id) return serialized
        return {
          ...serialized,
          models: ids.map((mid) => ({
            id: mid,
            name: mid,
            contextWindow: 128000,
            maxTokens: 16384,
          })),
        }
      })
      await saveAiConfig({
        providers: nextProviders,
        defaults: configQuery.data.defaults,
      })
      return { providerId: provider.id, count: ids.length }
    },
    onSuccess: async ({ providerId, count }) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-config'] })
      setFeedback({
        status: 'success',
        title: `已刷新「${providerId}」模型清单（共 ${count} 个）`,
      })
    },
    onError: (err, provider) => {
      setFeedback({
        status: 'error',
        title: `刷新「${provider.id}」模型失败`,
        description:
          err instanceof Error ? err.message : '请检查网络与接口地址',
      })
    },
    onSettled: () => setRefreshingProviderId(null),
  })

  const openEditProvider = (provider: AiProviderEntry) => {
    setEditingProviderId(provider.id)
    setPId(provider.id)
    setPName(provider.name || provider.id)
    setPBaseUrl(provider.baseUrl || '')
    setPApi(provider.api || 'openai-completions')
    setPApiKey('')
    setPModelsText(provider.models.map((m) => m.id).join('\n'))
    setProbeMessage(null)
    setProviderModalOpen(true)
  }

  const openCreateProvider = () => {
    setEditingProviderId(null)
    setPId('')
    setPName('')
    setPBaseUrl('https://api.openai.com/v1')
    setPApi('openai-completions')
    setPApiKey('')
    setPModelsText('')
    setProbeMessage(null)
    setProviderModalOpen(true)
  }

  return {
    providerModalOpen,
    setProviderModalOpen,
    editingProviderId,
    pId,
    setPId,
    pName,
    setPName,
    pBaseUrl,
    setPBaseUrl,
    pApi,
    setPApi,
    pApiKey,
    setPApiKey,
    pModelsText,
    setPModelsText,
    probeMessage,
    refreshingProviderId,
    saveProviderMutation,
    clearKeyMutation,
    probeMutation,
    refreshProviderModelsMutation,
    openEditProvider,
    openCreateProvider,
  }
}
