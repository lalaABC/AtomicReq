/**
 * 闭环审核 CLI 的本机 OpenAI 兼容 stub。
 *
 * 只监听 127.0.0.1 的随机端口，测试里不产生任何对外请求。stub 不实现真实推理，
 * 它的职责是返回可复现的 SSE 工具调用/文本/错误，让 CLI 走完真实的
 * Node → Pi SDK → OpenAI 兼容 HTTP → 本机 loopback 服务 → 工具回传链路。
 */

import { spawn } from 'node:child_process'
import fs from 'node:fs'
import http from 'node:http'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))

/** 闭环审核智能体目录（apps/agents/closure-review-agent） */
export const AGENT_DIR = path.resolve(HERE, '..', '..')
export const CLI_PATH = path.join(AGENT_DIR, 'src', 'closure-review-cli.js')

/**
 * 写入一份与生产同构的共享 AI 配置。
 *
 * 密钥走 .env 的 AI_API_KEY_STUB，和 apps/api 的 ai_config_service 播种方式一致；
 * CLI 必须自己加载它并按 provider/model 解析，才能通过本 stub 的请求。
 */
export function writeAiConfig({
  baseUrl,
  providerId = 'stub',
  modelId = 'stub-model',
} = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'closure-review-test-'))
  const keyVar = 'AI_API_KEY_STUB'
  fs.writeFileSync(
    path.join(dir, 'models.json'),
    JSON.stringify({
      providers: {
        [providerId]: {
          name: '闭环审核本机 stub',
          baseUrl,
          api: 'openai-completions',
          apiKey: `$${keyVar}`,
          authHeader: true,
          compat: {
            supportsDeveloperRole: false,
            supportsReasoningEffort: false,
            supportsUsageInStreaming: true,
            supportsStore: false,
            maxTokensField: 'max_tokens',
          },
          models: [
            {
              id: modelId,
              name: 'Stub Review Model',
              input: ['text'],
              contextWindow: 128000,
              maxTokens: 8192,
              cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
            },
          ],
        },
      },
    }),
  )
  fs.writeFileSync(
    path.join(dir, 'settings.json'),
    JSON.stringify({
      defaultProvider: providerId,
      defaultModel: modelId,
      defaultThinkingLevel: 'medium',
      // 故意把内置工具写进共享配置，验证 CLI 的 allowlist 仍然只放行审核工具。
      defaultTools: ['read', 'bash', 'edit', 'write'],
      cacheWarming: 'off',
      // 测试里不要因为 401 触发 Pi 的指数退避重试，避免拖慢用例。
      retry: { enabled: false, maxRetries: 0, provider: { maxRetries: 0 } },
    }),
  )
  fs.writeFileSync(path.join(dir, '.env'), `${keyVar}=test-key\n`)
  // 后端启动时会把出厂提示词播种到 AI_CONFIG_DIR/prompts，CLI 只读这里的已发布文件；
  // 测试配置目录照做，从源码里的出厂默认复制一份。
  const promptSrc = fileURLToPath(
    new URL('../../prompts/closure-review.md', import.meta.url),
  )
  fs.mkdirSync(path.join(dir, 'prompts'), { recursive: true })
  fs.copyFileSync(promptSrc, path.join(dir, 'prompts', 'closure-review.md'))
  return { dir, keyVar }
}

function sseChunk(delta, finishReason = null) {
  return {
    id: 'chatcmpl-closure-stub',
    object: 'chat.completion.chunk',
    created: 1,
    model: 'stub-model',
    choices: [{ index: 0, delta, finish_reason: finishReason }],
  }
}

/** 返回一次完整的工具调用 SSE。 */
export function toolCallChunks(name, args) {
  return [
    sseChunk({ role: 'assistant', content: null }),
    sseChunk({
      tool_calls: [
        {
          index: 0,
          id: 'call_closure_stub',
          type: 'function',
          function: { name, arguments: JSON.stringify(args) },
        },
      ],
    }),
    sseChunk({}, 'tool_calls'),
  ]
}

/** 返回一次普通文本 SSE（不调用工具）。 */
export function textChunks(text) {
  return [sseChunk({ role: 'assistant', content: text }), sseChunk({}, 'stop')]
}

/** Pi 会把工具结果作为 role=tool 的消息回传；stub 据此决定下一轮停止。 */
export function hasToolResult(body) {
  return (
    Array.isArray(body?.messages) &&
    body.messages.some((message) => message?.role === 'tool')
  )
}

/**
 * 启动 loopback stub。
 *
 * handler(request, index) 返回：
 * - { chunks }：写 SSE 后结束；
 * - { httpError: { status, body } }：返回 provider 错误；
 * - { hang: true }：不响应，用于测试超时；
 * - 其它：视为空 SSE。
 */
export async function startStub(handler) {
  const requests = []
  const server = http.createServer((request, response) => {
    const chunks = []
    request.on('data', (chunk) => chunks.push(chunk))
    request.on('end', () => {
      let body
      try {
        body = JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')
      } catch {
        response.writeHead(400, { 'content-type': 'application/json' })
        response.end(
          JSON.stringify({ error: { message: 'invalid request json' } }),
        )
        return
      }
      requests.push({ url: request.url, headers: request.headers, body })

      let reply
      try {
        reply = handler(
          { url: request.url, headers: request.headers, body },
          requests.length,
        )
      } catch {
        response.writeHead(500, { 'content-type': 'application/json' })
        response.end(
          JSON.stringify({ error: { message: 'stub handler failed' } }),
        )
        return
      }

      if (reply?.hang) return
      if (reply?.httpError) {
        response.writeHead(reply.httpError.status, {
          'content-type': 'application/json',
        })
        response.end(JSON.stringify(reply.httpError.body ?? {}))
        return
      }

      response.writeHead(200, {
        'content-type': 'text/event-stream',
        'cache-control': 'no-cache',
        connection: 'keep-alive',
      })
      try {
        for (const chunk of reply?.chunks || []) {
          response.write(`data: ${JSON.stringify(chunk)}\n\n`)
        }
        response.write('data: [DONE]\n\n')
        response.end()
      } catch {
        response.destroy()
      }
    })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  return {
    baseUrl: `http://127.0.0.1:${server.address().port}/v1`,
    requests,
    close: async () => {
      server.closeAllConnections?.()
      await new Promise((resolve) => server.close(resolve))
    },
  }
}

/**
 * 启动 CLI 并解析 stdout。
 *
 * 子进程环境模拟 apps/api 的 agent_env()：只给 AI_CONFIG_DIR 与必要的系统变量，
 * 不把父进程里的 AI_API_KEY_* 带进去，确保 .env 真的被 CLI 读取。
 */
export function runCli({ input, configDir, env = {}, timeoutMs = 30000 }) {
  const baseEnv = {
    PATH: process.env.PATH,
    HOME: process.env.HOME,
    TMPDIR: process.env.TMPDIR,
    LANG: process.env.LANG,
    LC_ALL: process.env.LC_ALL,
    SHELL: process.env.SHELL,
    AI_CONFIG_DIR: configDir,
    PI_CODING_AGENT_DIR: configDir,
    PI_CODING_AGENT_SESSION_DIR: path.join(configDir, 'sessions'),
    PI_SKIP_VERSION_CHECK: '1',
    PI_OFFLINE: '1',
    PI_TELEMETRY: '0',
    ...env,
  }
  for (const key of Object.keys(baseEnv)) {
    if (baseEnv[key] === undefined) delete baseEnv[key]
  }

  return new Promise((resolve) => {
    const child = spawn(process.execPath, [CLI_PATH], {
      cwd: AGENT_DIR,
      env: baseEnv,
      stdio: ['pipe', 'pipe', 'pipe'],
    })
    let stdout = ''
    let stderr = ''
    child.stdout.setEncoding('utf8')
    child.stderr.setEncoding('utf8')
    child.stdout.on('data', (chunk) => {
      stdout += chunk
    })
    child.stderr.on('data', (chunk) => {
      stderr += chunk
    })
    const timer = setTimeout(() => child.kill('SIGKILL'), timeoutMs)
    child.on('close', (code, signal) => {
      clearTimeout(timer)
      let json = null
      try {
        json = JSON.parse(stdout.trim())
      } catch {
        json = null
      }
      resolve({ code, signal, stdout, stderr, json })
    })
    child.stdin.end(typeof input === 'string' ? input : JSON.stringify(input))
  })
}
