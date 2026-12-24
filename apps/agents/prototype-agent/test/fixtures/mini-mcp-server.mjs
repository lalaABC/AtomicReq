#!/usr/bin/env node
/**
 * 最小 MCP 服务器（stdio + JSON-RPC 2.0），仅用于验证「MCP 服务器可连」。
 *
 * 不依赖任何 SDK：按行读 stdin，回一行 JSON 到 stdout。只提供一个工具
 * `echo`——它的价值不在功能，而在能被 pi 的 MCP 扩展发现并调用。
 *
 * 用法（由 mcp.json 拉起）：
 *   { "mcpServers": { "probe": { "command": "node", "args": ["test/fixtures/mini-mcp-server.mjs"] } } }
 */

import readline from 'node:readline'

const SERVER_INFO = { name: 'prototype-mini-mcp', version: '1.0.0' }
const TOOLS = [
  {
    name: 'echo',
    description: '回显输入文本，用于验证 MCP 连通',
    inputSchema: {
      type: 'object',
      properties: { text: { type: 'string' } },
      required: ['text'],
    },
  },
]

function reply(id, result) {
  process.stdout.write(`${JSON.stringify({ jsonrpc: '2.0', id, result })}\n`)
}

function replyError(id, code, message) {
  process.stdout.write(
    `${JSON.stringify({ jsonrpc: '2.0', id, error: { code, message } })}\n`,
  )
}

const rl = readline.createInterface({ input: process.stdin })

rl.on('line', (line) => {
  const raw = line.trim()
  if (!raw) return
  let msg
  try {
    msg = JSON.parse(raw)
  } catch {
    return // 非法 JSON 直接忽略，不污染 stdout
  }
  const { id, method, params } = msg || {}
  if (method === undefined) return // 通知类消息无需回复

  switch (method) {
    case 'initialize':
      reply(id, {
        protocolVersion: params?.protocolVersion ?? '2024-11-05',
        capabilities: { tools: {} },
        serverInfo: SERVER_INFO,
      })
      break
    case 'notifications/initialized':
    case 'initialized':
      break // 通知，无回复
    case 'tools/list':
      reply(id, { tools: TOOLS })
      break
    case 'tools/call': {
      const name = params?.name
      if (name !== 'echo') {
        replyError(id, -32602, `未知工具：${name}`)
        break
      }
      const text = String(params?.arguments?.text ?? '')
      reply(id, { content: [{ type: 'text', text: `echo: ${text}` }] })
      break
    }
    case 'ping':
      reply(id, {})
      break
    default:
      replyError(id, -32601, `未实现的方法：${method}`)
  }
})

rl.on('close', () => process.exit(0))
