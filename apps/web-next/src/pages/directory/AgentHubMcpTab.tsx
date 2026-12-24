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
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { UseQueryResult } from '@tanstack/react-query'
import type { AiMcpResponse, AiMcpServer } from '../../api/governanceAi'
import type { useAgentHubMcp } from './useAgentHubMcp'

type McpAdmin = ReturnType<typeof useAgentHubMcp>

/** Tab 3：MCP 工具服务列表。 */
export function AgentHubMcpTab({
  mcpQuery,
  mcpAdmin,
  mcpServers,
}: {
  mcpQuery: UseQueryResult<AiMcpResponse, Error>
  mcpAdmin: McpAdmin
  mcpServers: AiMcpServer[]
}) {
  const { setMcpModalOpen, saveMcpMutation } = mcpAdmin

  const mcpColumns: TableColumn<AiMcpServer>[] = [
    {
      key: 'name',
      header: '服务名称',
      width: pixel(160),
      renderCell: (row) => (
        <Text type="body" weight="semibold">
          {row.name}
        </Text>
      ),
    },
    {
      key: 'transport',
      header: '协议',
      width: pixel(104),
      renderCell: (row) => <Token size="sm" label={row.transport || 'stdio'} />,
    },
    {
      key: 'endpoint',
      header: '命令 / URL',
      width: proportional(2, { minWidth: 220 }),
      renderCell: (row) => (
        <Text type="code" maxLines={1}>
          {row.url || [row.command, ...(row.args ?? [])].join(' ') || '—'}
        </Text>
      ),
    },
    {
      key: 'enabled',
      header: '状态',
      width: pixel(96),
      renderCell: (row) => (
        <HStack gap={1} vAlign="center">
          <StatusDot
            variant={row.enabled ? 'success' : 'neutral'}
            label={row.enabled ? '已启用' : '已停用'}
          />
          <Text type="supporting">{row.enabled ? '已启用' : '已停用'}</Text>
        </HStack>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(104),
      renderCell: (row) => (
        <Button
          label="移除"
          size="sm"
          variant="ghost"
          isDisabled={saveMcpMutation.isPending}
          onClick={() => {
            const next = mcpServers.filter((s) => s.name !== row.name)
            saveMcpMutation.mutate(next)
          }}
        />
      ),
    },
  ]

  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="body" weight="semibold">
            MCP 工具服务列表
          </Text>
          <Button
            label="+ 新增 MCP 服务"
            variant="primary"
            size="sm"
            onClick={() => setMcpModalOpen(true)}
          />
        </HStack>
        {mcpQuery.isLoading ? (
          <Spinner label="正在加载 MCP 配置…" />
        ) : mcpServers.length === 0 ? (
          <EmptyState
            title="尚未配置 MCP 工具服务"
            description="可点击右上角新增 stdio 或 HTTP/SSE 类型的 MCP 服务。"
          />
        ) : (
          <Table
            data={mcpServers}
            columns={mcpColumns}
            idKey="name"
            density="compact"
          />
        )}
      </VStack>
    </Card>
  )
}
