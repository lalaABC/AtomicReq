import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { type AiMcpServer, saveAiMcp } from '../../api/governanceAi'
import type { AgentHubSetFeedback } from './agentHubShared'

/** MCP 服务的新增弹窗与保存。 */
export function useAgentHubMcp(setFeedback: AgentHubSetFeedback) {
  const queryClient = useQueryClient()

  // MCP create modal state
  const [mcpModalOpen, setMcpModalOpen] = useState(false)
  const [mcpName, setMcpName] = useState('')
  const [mcpTransport, setMcpTransport] = useState('stdio')
  const [mcpCommand, setMcpCommand] = useState('')
  const [mcpArgsText, setMcpArgsText] = useState('')
  const [mcpUrl, setMcpUrl] = useState('')

  const saveMcpMutation = useMutation({
    mutationFn: (servers: AiMcpServer[]) => saveAiMcp({ servers }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ai-mcp'] })
      setMcpModalOpen(false)
      setMcpName('')
      setMcpCommand('')
      setMcpArgsText('')
      setMcpUrl('')
      setFeedback({ status: 'success', title: 'MCP 服务配置已保存' })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        title: '保存 MCP 配置失败',
        description: err instanceof Error ? err.message : '请检查管理员权限',
      })
    },
  })

  return {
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
  }
}
