import { Button, HStack, TextInput, VStack } from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Selector } from '@astryxdesign/core/Selector'
import type { AiMcpServer } from '../../api/governanceAi'
import type { useAgentHubMcp } from './useAgentHubMcp'

type McpAdmin = ReturnType<typeof useAgentHubMcp>

/** 新增 MCP 服务弹窗。 */
export function McpCreateDialog({
  mcpAdmin,
  mcpServers,
}: {
  mcpAdmin: McpAdmin
  mcpServers: AiMcpServer[]
}) {
  const {
    mcpModalOpen,
    setMcpModalOpen,
    mcpName,
    setMcpName,
    mcpTransport,
    setMcpTransport,
    mcpCommand,
    setMcpCommand,
    mcpArgsText,
    setMcpArgsText,
    mcpUrl,
    setMcpUrl,
    saveMcpMutation,
  } = mcpAdmin

  return (
    <Dialog
      isOpen={mcpModalOpen}
      onOpenChange={setMcpModalOpen}
      purpose="form"
      width="min(34rem, 94vw)"
    >
      <VStack gap={3}>
        <DialogHeader
          title="新增 MCP 工具服务"
          subtitle="支持本地 stdio 命令或远程 HTTP/SSE 服务地址。"
          onOpenChange={setMcpModalOpen}
        />
        <TextInput
          label="服务名称"
          value={mcpName}
          onChange={setMcpName}
          placeholder="例如：company-docs"
        />
        <Selector
          label="传输方式"
          value={mcpTransport}
          onChange={setMcpTransport}
          options={[
            { value: 'stdio', label: 'stdio（本地命令）' },
            { value: 'http', label: 'http / sse（远程地址）' },
          ]}
        />
        {mcpTransport === 'stdio' ? (
          <>
            <TextInput
              label="启动命令"
              value={mcpCommand}
              onChange={setMcpCommand}
              placeholder="例如：npx"
            />
            <TextInput
              label="命令参数（空格分隔）"
              value={mcpArgsText}
              onChange={setMcpArgsText}
              placeholder="例如：-y @modelcontextprotocol/server-filesystem /path"
            />
          </>
        ) : (
          <TextInput
            label="服务 URL"
            value={mcpUrl}
            onChange={setMcpUrl}
            placeholder="https://mcp.example.com/sse"
          />
        )}
        <HStack hAlign="end" gap={2}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setMcpModalOpen(false)}
          />
          <Button
            label="保存 MCP 服务"
            variant="primary"
            isLoading={saveMcpMutation.isPending}
            isDisabled={
              !mcpName.trim() ||
              (mcpTransport === 'stdio' ? !mcpCommand.trim() : !mcpUrl.trim())
            }
            onClick={() => {
              const nextServer: AiMcpServer = {
                name: mcpName.trim(),
                transport: mcpTransport,
                command: mcpTransport === 'stdio' ? mcpCommand.trim() : '',
                args:
                  mcpTransport === 'stdio'
                    ? mcpArgsText.trim().split(/\s+/).filter(Boolean)
                    : [],
                url: mcpTransport === 'http' ? mcpUrl.trim() : '',
                headers: {},
                exposure: 'all',
                enabled: true,
              }
              const existing = mcpServers.filter(
                (s) => s.name !== nextServer.name,
              )
              saveMcpMutation.mutate([...existing, nextServer])
            }}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
