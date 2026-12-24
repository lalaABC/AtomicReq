import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  Card,
  HStack,
  StatusDot,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Icon } from '@astryxdesign/core/Icon'
import { IconButton } from '@astryxdesign/core/IconButton'
import { MoreMenu } from '@astryxdesign/core/MoreMenu'
import { Selector } from '@astryxdesign/core/Selector'
import { Spinner } from '@astryxdesign/core/Spinner'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { ArrowPathIcon } from '@heroicons/react/24/outline'
import type { UseQueryResult } from '@tanstack/react-query'
import { useMemo } from 'react'
import type { AiConfigResponse, AiProviderEntry } from '../../api/governanceAi'
import { useTableResize } from '../../shared/ui'
import type { AgentHubSetFeedback } from './agentHubShared'
import { formatThinkingOption } from './agentHubSkills'
import { DecisionModelCard } from './DecisionModelCard'
import type { useAgentHubModels } from './useAgentHubModels'
import type { useAgentHubProviders } from './useAgentHubProviders'

type ModelsState = ReturnType<typeof useAgentHubModels>
type ProviderEditor = ReturnType<typeof useAgentHubProviders>

/** Tab 2：模型接入（纯模型供应商 + 全局默认模型 + 决策模型）。 */
export function AgentHubModelsTab({
  configQuery,
  models,
  providerEditor,
  setFeedback,
}: {
  configQuery: UseQueryResult<AiConfigResponse, Error>
  models: ModelsState
  providerEditor: ProviderEditor
  setFeedback: AgentHubSetFeedback
}) {
  const {
    providers,
    activeProviderObj,
    effectiveProvider,
    effectiveModel,
    effectiveThinking,
    thinkingOptions,
    setSelectedProvider,
    setSelectedModel,
    setSelectedThinking,
    saveDefaultsMutation,
    saveDecisionModelMutation,
    clearDecisionKeyMutation,
    testConnectionMutation,
  } = models
  const {
    refreshingProviderId,
    clearKeyMutation,
    refreshProviderModelsMutation,
    openEditProvider,
    openCreateProvider,
  } = providerEditor

  const providerColumns: TableColumn<AiProviderEntry>[] = useMemo(
    () => [
      {
        key: 'id',
        header: '供应商',
        width: pixel(160),
        renderCell: (row) => (
          <VStack gap={0}>
            <Text type="body" weight="semibold">
              {row.name || row.id}
            </Text>
            <Text type="code">{row.id}</Text>
          </VStack>
        ),
      },
      {
        key: 'baseUrl',
        header: 'Base URL',
        width: proportional(2, { minWidth: 220 }),
        renderCell: (row) => (
          <Text type="code" maxLines={1}>
            {row.baseUrl || '未填写'}
          </Text>
        ),
      },
      {
        key: 'api',
        header: '协议',
        width: pixel(156),
        renderCell: (row) => (
          <Token size="sm" label={row.api || 'openai-completions'} />
        ),
      },
      {
        key: 'apiKey',
        header: 'API 密钥',
        width: pixel(128),
        renderCell: (row) =>
          row.apiKey?.configured ? (
            <HStack gap={1} vAlign="center">
              <StatusDot variant="success" label="已配置" />
              <Text type="supporting">已配置</Text>
            </HStack>
          ) : (
            <HStack gap={1} vAlign="center">
              <StatusDot variant="warning" label="未配置" />
              <Text type="supporting">未配置</Text>
            </HStack>
          ),
      },
      {
        key: 'models',
        header: '模型数',
        width: pixel(84),
        renderCell: (row) => (
          <Text type="supporting" hasTabularNumbers>
            {row.models.length} 个
          </Text>
        ),
      },
      {
        key: 'actions',
        header: '操作',
        width: pixel(180),
        align: 'end',
        resizable: false,
        renderCell: (row) => {
          const menuItems = []
          if (row.apiKey?.configured) {
            menuItems.push({
              id: 'clear-key',
              label: '清除密钥',
              isDisabled: clearKeyMutation.isPending,
              onClick: () => clearKeyMutation.mutate(row.id),
            })
          }
          return (
            <HStack
              gap={1}
              hAlign="end"
              vAlign="center"
              style={{ flexWrap: 'nowrap' }}
            >
              <Button
                label="编辑 URL / 密钥"
                size="sm"
                variant="secondary"
                style={{ flexShrink: 0 }}
                onClick={() => openEditProvider(row)}
              />
              <IconButton
                label="刷新模型"
                tooltip="重新拉取该供应商的模型列表"
                variant="ghost"
                size="sm"
                icon={<Icon icon={ArrowPathIcon} size="sm" />}
                isDisabled={!row.baseUrl}
                isLoading={refreshingProviderId === row.id}
                onClick={() => refreshProviderModelsMutation.mutate(row)}
              />
              {menuItems.length > 0 && (
                <MoreMenu
                  label="供应商操作"
                  size="sm"
                  placement="below"
                  alignment="end"
                  items={menuItems}
                />
              )}
            </HStack>
          )
        },
      },
    ],
    [
      clearKeyMutation,
      openEditProvider,
      refreshProviderModelsMutation,
      refreshingProviderId,
    ],
  )
  const { columnResize } = useTableResize(
    'agent_hub_providers',
    providerColumns,
  )

  return (
    <VStack gap={4}>
      {configQuery.isLoading ? (
        <Spinner label="正在加载模型配置…" />
      ) : configQuery.isError ? (
        <Banner
          status="error"
          title="模型配置加载失败"
          description={
            configQuery.error instanceof Error
              ? configQuery.error.message
              : '请稍后重试'
          }
        />
      ) : (
        <>
          <Card padding={4}>
            <VStack gap={3}>
              <Text type="body" weight="semibold">
                全局默认模型
              </Text>
              <HStack gap={3} vAlign="end" wrap="wrap">
                <Selector
                  label="默认供应商"
                  value={effectiveProvider}
                  onChange={(val) => {
                    setSelectedProvider(val)
                    const p = providers.find((item) => item.id === val)
                    setSelectedModel(p?.models[0]?.id ?? '')
                  }}
                  options={providers.map((p) => ({
                    value: p.id,
                    label: `${p.name || p.id} (${p.id})`,
                  }))}
                />
                <Selector
                  label="默认模型"
                  value={effectiveModel}
                  onChange={setSelectedModel}
                  options={(activeProviderObj?.models ?? []).map((m) => ({
                    value: m.id,
                    label: m.name || m.id,
                  }))}
                />
                <Selector
                  label="思考强度"
                  value={effectiveThinking}
                  onChange={setSelectedThinking}
                  options={thinkingOptions.map((lvl) => ({
                    value: lvl,
                    label: formatThinkingOption(lvl),
                  }))}
                />
                <Button
                  label="保存默认路由"
                  variant="primary"
                  size="sm"
                  isLoading={saveDefaultsMutation.isPending}
                  onClick={() => saveDefaultsMutation.mutate()}
                />
                <Button
                  label="测试连通"
                  variant="secondary"
                  size="sm"
                  isDisabled={!effectiveProvider || !effectiveModel}
                  isLoading={testConnectionMutation.isPending}
                  onClick={() => testConnectionMutation.mutate()}
                />
              </HStack>
            </VStack>
          </Card>

          <DecisionModelCard
            decisionModel={configQuery.data?.decisionModel}
            providers={providers}
            isSaving={saveDecisionModelMutation.isPending}
            isClearingKey={clearDecisionKeyMutation.isPending}
            onSave={(payload) => saveDecisionModelMutation.mutate(payload)}
            onClearKey={() => clearDecisionKeyMutation.mutate()}
            onFeedback={setFeedback}
          />

          <Card padding={4}>
            <VStack gap={3}>
              <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
                <Text type="body" weight="semibold">
                  模型供应商
                </Text>
                <Button
                  label="+ 新增供应商"
                  variant="primary"
                  size="sm"
                  onClick={openCreateProvider}
                />
              </HStack>
              <Table
                data={providers}
                columns={providerColumns}
                idKey="id"
                density="compact"
                plugins={{ columnResize }}
              />
            </VStack>
          </Card>
        </>
      )}
    </VStack>
  )
}
