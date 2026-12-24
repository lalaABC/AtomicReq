import {
  Button,
  Card,
  HStack,
  Switch,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import {
  Selector,
  type SelectorOptionData,
  type SelectorOptionType,
} from '@astryxdesign/core/Selector'
import { useMutation } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import {
  type AiDecisionModelConfig,
  type AiProviderEntry,
  testAiDecisionConnection,
} from '../../api/governanceAi'

const CUSTOM_SOURCE = '__custom__'
const MANUAL_MODEL_VALUE = '__manual_model__'

function buildModelSelectOptions(
  providerModels: Array<{ id: string; name?: string }>,
  currentModel: string,
): SelectorOptionType[] {
  const seen = new Set<string>()
  const preferred: SelectorOptionData[] = []
  const others: SelectorOptionData[] = []

  const trimmedCurrent = currentModel.trim()
  if (trimmedCurrent && !providerModels.some((m) => m.id === trimmedCurrent)) {
    seen.add(trimmedCurrent)
    preferred.push({ value: trimmedCurrent, label: trimmedCurrent })
  }

  for (const m of providerModels) {
    if (!m.id || seen.has(m.id)) continue
    seen.add(m.id)
    const opt: SelectorOptionData = { value: m.id, label: m.name || m.id }
    if (/decision|systemone/i.test(m.id)) {
      preferred.push(opt)
    } else {
      others.push(opt)
    }
  }

  const options: SelectorOptionType[] = []
  if (preferred.length > 0 && others.length > 0 && seen.size > 8) {
    options.push(
      { type: 'section', title: '决策模型', options: preferred },
      { type: 'section', title: '供应商全部模型', options: others },
    )
  } else {
    options.push(...preferred, ...others)
  }

  options.push(
    { type: 'divider' },
    { value: MANUAL_MODEL_VALUE, label: '手动输入其他模型 ID…' },
  )
  return options
}

export interface DecisionModelSavePayload {
  enabled: boolean
  providerId: string
  baseUrl: string
  model: string
  apiKey?: string
}

interface DecisionModelCardProps {
  decisionModel?: AiDecisionModelConfig
  providers: AiProviderEntry[]
  isSaving: boolean
  isClearingKey: boolean
  onSave: (payload: DecisionModelSavePayload) => void
  onClearKey: () => void
  onFeedback: (fb: {
    status: 'success' | 'error'
    title: string
    description?: string
  }) => void
}

/** 独立决策模型配置卡片（下拉选择模型，并自动匹配接口协议） */
export function DecisionModelCard({
  decisionModel,
  providers,
  isSaving,
  isClearingKey,
  onSave,
  onClearKey,
  onFeedback,
}: DecisionModelCardProps) {
  const [enabled, setEnabled] = useState(Boolean(decisionModel?.enabled))
  const [sourceId, setSourceId] = useState(
    decisionModel?.providerId || CUSTOM_SOURCE,
  )
  const [baseUrl, setBaseUrl] = useState(decisionModel?.baseUrl || '')
  const [model, setModel] = useState(decisionModel?.model || '')
  const [apiKey, setApiKey] = useState('')
  const [manualModelMode, setManualModelMode] = useState(false)

  useEffect(() => {
    setEnabled(Boolean(decisionModel?.enabled))
    setSourceId(decisionModel?.providerId || CUSTOM_SOURCE)
    setBaseUrl(decisionModel?.baseUrl || '')
    setModel(decisionModel?.model || '')
    setApiKey('')
    setManualModelMode(false)
  }, [decisionModel])

  const isCustom = sourceId === CUSTOM_SOURCE
  const selectedProvider = isCustom
    ? undefined
    : providers.find((p) => p.id === sourceId)
  const providerModels = selectedProvider?.models ?? []
  const effectiveBaseUrl = isCustom
    ? baseUrl.trim()
    : String(selectedProvider?.baseUrl || '')
  const hasProviderDropdown = !isCustom && providerModels.length > 0

  const testMutation = useMutation({
    mutationFn: () =>
      testAiDecisionConnection({
        enabled,
        providerId: isCustom ? '' : sourceId,
        baseUrl: isCustom ? baseUrl.trim() : '',
        model: model.trim(),
        apiKey: isCustom ? apiKey.trim() : '',
      }),
    onSuccess: (res) => {
      if (res.ok) {
        const probText =
          typeof res.sampleProbability === 'number'
            ? `，样本判定概率 ${(res.sampleProbability * 100).toFixed(1)}%`
            : ''
        onFeedback({
          status: 'success',
          title: `决策模型连通正常（${res.model || res.protocol}）`,
          description: `耗时 ${res.latencyMs}ms，接口 ${res.endpoint}${probText}`,
        })
      } else {
        onFeedback({
          status: 'error',
          title: `决策模型连通失败（${res.model || res.protocol}）`,
          description: res.error || '请检查接口地址、模型 ID 或 API Key',
        })
      }
    },
    onError: (err) => {
      onFeedback({
        status: 'error',
        title: '决策模型连通测试请求失败',
        description: err instanceof Error ? err.message : '请稍后重试',
      })
    },
  })

  const canTest = Boolean(
    effectiveBaseUrl &&
      (model.trim() || !effectiveBaseUrl.includes('googleapis.com')),
  )

  const handleSave = () => {
    const trimmedKey = apiKey.trim()
    onSave({
      enabled,
      providerId: isCustom ? '' : sourceId,
      baseUrl: isCustom ? baseUrl.trim() : '',
      model: model.trim(),
      ...(isCustom && trimmedKey ? { apiKey: trimmedKey } : {}),
    })
  }

  const modelOptions = hasProviderDropdown
    ? buildModelSelectOptions(providerModels, model)
    : []

  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="body" weight="semibold">
            决策模型
          </Text>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Switch
              label={enabled ? '已启用' : '未启用'}
              value={enabled}
              onChange={setEnabled}
            />
            {isCustom && decisionModel?.apiKey?.configured && (
              <Button
                label="清除密钥"
                size="sm"
                variant="ghost"
                isDisabled={isClearingKey || isSaving}
                onClick={onClearKey}
              />
            )}
            <Button
              label="测试连通"
              size="sm"
              variant="secondary"
              isDisabled={!canTest}
              isLoading={testMutation.isPending}
              onClick={() => testMutation.mutate()}
            />
            <Button
              label="保存决策配置"
              size="sm"
              variant="primary"
              isLoading={isSaving}
              onClick={handleSave}
            />
          </HStack>
        </HStack>

        <HStack gap={3} vAlign="end" wrap="wrap">
          <Selector
            label="来源"
            value={sourceId}
            onChange={(val) => {
              setSourceId(val)
              setManualModelMode(false)
              if (val !== CUSTOM_SOURCE) {
                const target = providers.find((p) => p.id === val)
                const models = target?.models ?? []
                if (!models.some((m) => m.id === model.trim())) {
                  const preferred =
                    models.find((m) => /decision|systemone/i.test(m.id)) ??
                    models[0]
                  if (preferred) setModel(preferred.id)
                }
              }
            }}
            options={[
              { value: CUSTOM_SOURCE, label: '独立配置（自定义地址）' },
              ...providers.map((p) => ({
                value: p.id,
                label: `${p.name || p.id} (${p.id})`,
              })),
            ]}
          />
          {isCustom ? (
            <>
              <TextInput
                label="Base URL"
                width={260}
                value={baseUrl}
                onChange={setBaseUrl}
                placeholder="https://generativelanguage.googleapis.com/v1beta"
              />
              <TextInput
                label="模型 ID"
                width={260}
                value={model}
                onChange={setModel}
                placeholder="gemini-decision-2"
              />
              <TextInput
                label="API Key（留空保留）"
                type="password"
                value={apiKey}
                onChange={setApiKey}
                placeholder={
                  decisionModel?.apiKey?.configured
                    ? '已保存（留空保留）'
                    : '选填或输入密钥'
                }
              />
            </>
          ) : hasProviderDropdown ? (
            <>
              <Selector
                label="模型"
                hasSearch
                searchPlaceholder="搜索模型 ID…"
                value={manualModelMode ? MANUAL_MODEL_VALUE : model}
                onChange={(val) => {
                  if (val === MANUAL_MODEL_VALUE) {
                    setManualModelMode(true)
                  } else {
                    setManualModelMode(false)
                    setModel(val)
                  }
                }}
                options={modelOptions}
              />
              {manualModelMode && (
                <TextInput
                  label="自定义模型 ID"
                  width={260}
                  value={model}
                  onChange={setModel}
                  placeholder="google/models/gemini-decision-2"
                />
              )}
            </>
          ) : (
            <TextInput
              label="模型 ID"
              width={260}
              value={model}
              onChange={setModel}
              placeholder="google/models/gemini-decision-2"
            />
          )}
        </HStack>

        {!isCustom && selectedProvider && (
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="supporting">复用供应商地址：</Text>
            <Text type="code">{selectedProvider.baseUrl || '未填写'}</Text>
            <Text type="supporting">
              · 密钥
              {selectedProvider.apiKey?.configured ? '已配置' : '未配置'}
            </Text>
          </HStack>
        )}
      </VStack>
    </Card>
  )
}
