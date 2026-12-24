import {
  Divider,
  HStack,
  Switch,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { List, ListItem } from '@astryxdesign/core/List'
import { Spinner } from '@astryxdesign/core/Spinner'
import type { AiAgentConfigEntry, AiMcpServer } from '../../../api/governanceAi'
import type { useAgentModelConfig } from './useAgentModelConfig'

interface AgentToolsTabProps {
  activeAgent: AiAgentConfigEntry
  mcpServers: AiMcpServer[]
  mcpLoading: boolean
  saveSingleOverrideMutation: ReturnType<
    typeof useAgentModelConfig
  >['saveSingleOverrideMutation']
}

export function AgentToolsTab({
  activeAgent,
  mcpServers,
  mcpLoading,
  saveSingleOverrideMutation,
}: AgentToolsTabProps) {
  return (activeAgent.tools?.length ?? 0) === 0 &&
    !mcpLoading &&
    mcpServers.length === 0 ? (
    <EmptyState title="该智能体暂无独立注册工具" />
  ) : (
    <VStack gap={3}>
      {(activeAgent.tools?.length ?? 0) > 0 && (
        <List density="compact">
          {(activeAgent.tools ?? []).map((toolItem) => (
            <ListItem
              key={toolItem.name}
              label={`${toolItem.label} · ${toolItem.name}`}
              description={toolItem.description}
              endContent={
                toolItem.required ? (
                  <Token size="sm" label={`${toolItem.kind} · 核心必选`} />
                ) : (
                  <HStack gap={2} vAlign="center" wrap="nowrap">
                    <Token size="sm" label={toolItem.kind} />
                    <Switch
                      label={toolItem.enabled !== false ? '启用' : '停用'}
                      value={toolItem.enabled !== false}
                      isDisabled={saveSingleOverrideMutation.isPending}
                      onChange={(checked) =>
                        saveSingleOverrideMutation.mutate({
                          toolOverrides: {
                            [toolItem.name]: checked,
                          },
                        })
                      }
                    />
                  </HStack>
                )
              }
            />
          ))}
        </List>
      )}
      {(mcpLoading || mcpServers.length > 0) && (
        <>
          {(activeAgent.tools?.length ?? 0) > 0 && <Divider />}
          <Text type="supporting" weight="semibold">
            MCP 扩展服务
          </Text>
          {mcpLoading ? (
            <Spinner label="正在加载 MCP 服务…" />
          ) : (
            <List density="compact">
              {mcpServers.map((srv) => {
                const isPrototypeFamily =
                  activeAgent.id === 'prototype-agent' ||
                  activeAgent.parentId === 'prototype-agent'
                const bound =
                  activeAgent.mcpBindings?.[srv.name] ?? isPrototypeFamily
                const targetDesc =
                  srv.transport === 'stdio'
                    ? [srv.command, ...srv.args].filter(Boolean).join(' ')
                    : srv.url
                return (
                  <ListItem
                    key={srv.name}
                    label={srv.name}
                    description={targetDesc || undefined}
                    endContent={
                      <HStack gap={2} vAlign="center" wrap="nowrap">
                        <Token size="sm" label={srv.transport} />
                        <Switch
                          label={
                            srv.enabled
                              ? bound
                                ? '已挂载'
                                : '未挂载'
                              : '全局已停用'
                          }
                          value={srv.enabled ? bound : false}
                          isDisabled={
                            !srv.enabled || saveSingleOverrideMutation.isPending
                          }
                          onChange={(checked) =>
                            saveSingleOverrideMutation.mutate({
                              mcpBindings: {
                                [srv.name]: checked,
                              },
                            })
                          }
                        />
                      </HStack>
                    }
                  />
                )
              })}
            </List>
          )}
        </>
      )}
    </VStack>
  )
}
