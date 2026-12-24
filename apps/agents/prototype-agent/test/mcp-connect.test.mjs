#!/usr/bin/env node
/**
 * MCP 连通验证：起真实会话，确认 mcp.json 里的 stdio 服务器被连上、
 * 其工具出现在会话的激活工具列表里。
 *
 * 运行：node agent/test/mcp-connect.test.mjs
 *
 * 会用临时目录覆盖 PI_CODING_AGENT_DIR，写入只含探针服务器的 mcp.json，
 * 不污染项目内的真实配置。
 */

import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const AGENT_DIR = path.resolve(HERE, '..', '..')

test('MCP stdio 服务器可连，且工具进入会话', async (t) => {
  // 独立配置目录：只放探针服务器，避免影响项目内 mcp.json
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'pi-mcp-probe-'))
  fs.writeFileSync(
    path.join(dir, 'mcp.json'),
    JSON.stringify(
      {
        mcpServers: {
          probe: {
            command: process.execPath,
            args: [path.join(HERE, 'fixtures', 'mini-mcp-server.mjs')],
            // 默认 exposure 是 codemode（工具不声明给模型，只能从 codemode 脚本调），
            // 这正是「白名单、不默认放开」的形态；验证连通性需要它直接暴露。
            exposure: 'direct',
          },
        },
      },
      null,
      2,
    ),
  )

  process.env.PI_CODING_AGENT_DIR = dir
  // 复用项目的 models/settings 才能建会话；只替换 mcp 配置位置
  for (const name of ['models.json', 'settings.json']) {
    const runtime = path.join(AGENT_DIR, '.pi', 'agent', name)
    const example = path.join(
      AGENT_DIR,
      '.pi',
      'agent',
      name.replace('.json', '.example.json'),
    )
    const src = fs.existsSync(runtime) ? runtime : example
    if (fs.existsSync(src)) fs.copyFileSync(src, path.join(dir, name))
  }

  const {
    createAgentSession,
    DefaultResourceLoader,
    SessionManager,
    createMcpExtension,
  } = await import('@earendil-works/pi-coding-agent')

  const loader = new DefaultResourceLoader({
    cwd: AGENT_DIR,
    agentDir: dir,
    noContextFiles: true,
    noExtensions: true,
    extensionFactories: [createMcpExtension({ startupWaitMs: 8000 })],
    noThemes: true,
    noSkills: true,
    systemPrompt: 'probe',
  })
  await loader.reload()

  const { session } = await createAgentSession({
    cwd: AGENT_DIR,
    resourceLoader: loader,
    sessionManager: SessionManager.inMemory(AGENT_DIR),
    noTools: false,
  })

  try {
    await session.bindExtensions({})
    // 服务器连接发生在 session_start 之后，等工具注册
    const deadline = Date.now() + 10000
    let names = []
    while (Date.now() < deadline) {
      names = session.getActiveToolNames?.() ?? []
      if (names.some((n) => /echo/i.test(n))) break
      await new Promise((r) => setTimeout(r, 250))
    }
    t.diagnostic(`active tools: ${names.join(', ') || '(empty)'}`)
    assert.ok(
      names.some((n) => /echo/i.test(n)),
      `probe 服务器的 echo 工具应出现在激活工具里，实际：${names.join(', ') || '(empty)'}`,
    )
  } finally {
    session.dispose()
    fs.rmSync(dir, { recursive: true, force: true })
  }
})
