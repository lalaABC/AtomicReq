#!/usr/bin/env node
/**
 * 模型链路最小连通性探测 CLI（复用全部 Agent 同一套 Pi 运行时与配置解析）。
 *
 * 输入 stdin（JSON）：
 *   { model?, thinkingLevel?, timeoutMs? }
 * 输出 stdout（单行 JSON）：
 *   { ok: true, model, thinkingLevel, latencyMs, firstTokenMs, thinkingChars, replyPreview }
 *   { ok: false, model, thinkingLevel, latencyMs, error }
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { modelFailure, readStdin, writeJson } from './cli-common.js'
import {
  AGENT_DIR,
  applyProjectConfig,
  checkProjectConfig,
  defaultModelRef,
  defaultThinkingLevel,
  loadEnvFiles,
  PI_AGENT_DIR,
  resolveSessionModel,
} from './config.js'

loadEnvFiles()
applyProjectConfig()

const DEFAULT_TIMEOUT_MS = 20_000

function resolveTimeoutMs(raw) {
  const n = Number(raw)
  if (Number.isFinite(n) && n >= 1000) return Math.min(Math.floor(n), 60_000)
  return DEFAULT_TIMEOUT_MS
}

function extractText(messages) {
  for (let i = (messages || []).length - 1; i >= 0; i -= 1) {
    const msg = messages[i]
    if (msg?.role !== 'assistant') continue
    const parts = Array.isArray(msg.content) ? msg.content : []
    const text = parts
      .filter((item) => item?.type === 'text' && typeof item.text === 'string')
      .map((item) => item.text)
      .join('')
      .trim()
    return text.slice(0, 120)
  }
  return ''
}

export async function runProbe(payload = {}) {
  const startedAt = Date.now()
  const config = checkProjectConfig()
  const requestedModel = String(payload.model || '').trim()
  const modelRef = requestedModel || defaultModelRef()
  const thinkingLevel =
    String(payload.thinkingLevel || '').trim() || defaultThinkingLevel('medium')

  if (!config.ok) {
    return {
      ok: false,
      model: modelRef,
      thinkingLevel,
      latencyMs: Date.now() - startedAt,
      error: `缺少共享 AI 配置：${config.missing.map((f) => path.basename(f)).join('、')}`,
    }
  }

  let sdk
  try {
    sdk = await import('@earendil-works/pi-coding-agent')
  } catch {
    return {
      ok: false,
      model: modelRef,
      thinkingLevel,
      latencyMs: Date.now() - startedAt,
      error: '无法加载 Pi 运行时，请检查 Node 依赖',
    }
  }

  let resolved
  let session
  try {
    resolved = await resolveSessionModel(sdk, modelRef)
    const resourceLoader = new sdk.DefaultResourceLoader({
      cwd: AGENT_DIR,
      agentDir: PI_AGENT_DIR,
      noContextFiles: true,
      noExtensions: true,
      noThemes: true,
      noSkills: true,
      systemPrompt: '你是连通性探测助手，请仅回复 OK，不要解释。',
    })
    await resourceLoader.reload()

    ;({ session } = await sdk.createAgentSession({
      cwd: AGENT_DIR,
      agentDir: PI_AGENT_DIR,
      modelRuntime: resolved.runtime,
      model: resolved.model,
      resourceLoader,
      sessionManager: sdk.SessionManager.inMemory(AGENT_DIR),
      noTools: true,
      thinkingLevel,
    }))
  } catch (error) {
    return {
      ok: false,
      model: resolved?.ref || modelRef,
      thinkingLevel,
      latencyMs: Date.now() - startedAt,
      error: String(error?.message || error),
    }
  }

  let firstTokenMs = null
  let thinkingChars = 0
  let timedOut = false
  let promptError = null
  const promptStartedAt = Date.now()

  const unsubscribe = session.subscribe((event) => {
    if (event?.type !== 'message_update') return
    const update = event.assistantMessageEvent
    if (
      firstTokenMs === null &&
      (update?.type === 'thinking_delta' || update?.type === 'text_delta')
    ) {
      firstTokenMs = Date.now() - promptStartedAt
    }
    if (update?.type === 'thinking_delta') {
      thinkingChars += String(update.delta || '').length
    }
  })

  const timer = setTimeout(() => {
    timedOut = true
    void Promise.resolve(session?.abort?.()).catch(() => {})
  }, resolveTimeoutMs(payload.timeoutMs))

  try {
    await session.prompt('请回复 OK', { expandPromptTemplates: false })
  } catch (error) {
    promptError = error
  } finally {
    clearTimeout(timer)
    unsubscribe?.()
  }

  const latencyMs = Date.now() - promptStartedAt
  const failure = modelFailure(session)
  const replyPreview = extractText(session.messages)
  try {
    session.dispose()
  } catch {
    // 清理异常不影响探测结果
  }

  if (timedOut) {
    return {
      ok: false,
      model: resolved.ref,
      thinkingLevel,
      latencyMs,
      firstTokenMs,
      thinkingChars,
      error:
        thinkingChars > 0
          ? `模型已连通但深度思考耗时过长（已思考 ${thinkingChars} 字），建议将思考强度调低或设为 off`
          : '模型响应超时，请检查网关状态或更换模型',
    }
  }
  if (promptError) {
    return {
      ok: false,
      model: resolved.ref,
      thinkingLevel,
      latencyMs,
      firstTokenMs,
      thinkingChars,
      error: String(promptError?.message || promptError),
    }
  }
  if (failure) {
    return {
      ok: false,
      model: resolved.ref,
      thinkingLevel,
      latencyMs,
      firstTokenMs,
      thinkingChars,
      error: failure,
    }
  }
  return {
    ok: true,
    model: resolved.ref,
    thinkingLevel,
    latencyMs,
    firstTokenMs: firstTokenMs ?? latencyMs,
    thinkingChars,
    replyPreview: replyPreview || 'OK',
  }
}

async function main() {
  let payload = {}
  try {
    const raw = (await readStdin()).trim()
    if (raw) payload = JSON.parse(raw)
  } catch (error) {
    writeJson({
      ok: false,
      model: '',
      thinkingLevel: '',
      latencyMs: 0,
      error: `输入 JSON 无效：${error.message}`,
    })
    return
  }
  const result = await runProbe(payload)
  writeJson(result)
}

function isDirectRun() {
  if (!process.argv[1]) return false
  const self = fileURLToPath(import.meta.url)
  try {
    return fs.realpathSync(process.argv[1]) === fs.realpathSync(self)
  } catch {
    return path.resolve(process.argv[1]) === self
  }
}

if (isDirectRun()) {
  main().catch((error) => {
    writeJson({
      ok: false,
      model: '',
      thinkingLevel: '',
      latencyMs: 0,
      error: String(error?.message || error),
    })
  })
}
