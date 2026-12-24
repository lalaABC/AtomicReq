/**
 * 用 pi core 装配原型生成会话，并提供结构化流式追踪（Skill/工具/逐页进度）。
 */

import fs from 'node:fs'
import path from 'node:path'
import * as piSdk from '@earendil-works/pi-coding-agent'
import {
  createAgentSession,
  DefaultResourceLoader,
  SessionManager,
} from '@earendil-works/pi-coding-agent'
import {
  AGENT_DIR,
  AI_CONFIG_DIR,
  agentModelRef,
  agentThinkingLevel,
  filterEnabledAgentTools,
  loadAgentMcpExtensions,
  PI_AGENT_DIR,
  resolveSessionModel,
} from '../../shared/src/config.js'
import { buildGuardRulesContext } from '../../shared/src/guard-rules.js'
import {
  buildActiveSkillContext,
  collectActiveSkillEntries,
  readPrototypeEngineReferences,
} from '../../shared/src/skills-loader.js'

export {
  agentSkillsDir,
  listSkills,
  resolveSkillDirs,
} from './skill-catalog.js'

const PAGE_WRITER_AGENT_IDS = new Set([
  'prototype-mobile-agent',
  'prototype-admin-agent',
  'prototype-screen-agent',
])

/**
 * 从已完成前置阶段的会话中提取完整内存快照，供后续并发页面会话无盘 Fork 复用上下文。
 *
 * @param {any} session
 * @returns {any[] | null}
 */
export function captureSessionSnapshot(session) {
  const mgr = session?.sessionManager
  if (!mgr || typeof mgr.getBranch !== 'function') return null
  const branch = mgr.getBranch()
  if (!Array.isArray(branch) || branch.length === 0) return null
  const header = typeof mgr.getHeader === 'function' ? mgr.getHeader() : null
  return structuredClone(header ? [header, ...branch] : branch)
}

const PROMPT_ID_BY_AGENT = {
  'prototype-agent': 'system',
  'prototype-mobile-agent': 'prototype-mobile',
  'prototype-admin-agent': 'prototype-admin',
  'prototype-screen-agent': 'prototype-screen',
}

function readAgentBasePrompt(agentId) {
  const promptId = PROMPT_ID_BY_AGENT[agentId] || 'system'
  const candidate = path.join(AI_CONFIG_DIR, 'prompts', `${promptId}.md`)
  if (fs.existsSync(candidate)) return fs.readFileSync(candidate, 'utf8')
  return fs.readFileSync(
    path.join(AI_CONFIG_DIR, 'prompts', 'system.md'),
    'utf8',
  )
}

/**
 * @param {{
 *   tools: unknown[],
 *   agentId?: string,
 *   cwd?: string,
 *   model?: string,
 *   thinkingLevel?: string,
 *   defaultThinkingFallback?: string,
 *   inlineSkills?: boolean,
 *   systemPromptOverride?: string,
 *   sessionSnapshot?: unknown[] | null,
 * }} options
 */
export async function createPrototypeSession(options) {
  const cwd = options.cwd || AGENT_DIR
  const agentId = options.agentId || 'prototype-agent'
  const basePrompt =
    options.systemPromptOverride || readAgentBasePrompt(agentId)

  const activeEntries = collectActiveSkillEntries(agentId, PI_AGENT_DIR)
  const availableOwn = activeEntries
    .filter((entry) => entry.ownerId === agentId)
    .map((entry) => entry.skillId)
  const customKeys = activeEntries.map((entry) => entry.key)

  const skillSection = options.inlineSkills
    ? ''
    : buildActiveSkillContext(agentId, PI_AGENT_DIR, AGENT_DIR, {
        stripFrontmatter: true,
        truncate: false,
      })
  const engineRefs =
    !options.inlineSkills && PAGE_WRITER_AGENT_IDS.has(agentId)
      ? `\n\n## 原型工程基础参考\n\n${readPrototypeEngineReferences()}`
      : ''
  const mergedSystemPrompt = `${basePrompt}${skillSection}${engineRefs}${buildGuardRulesContext(agentId)}`

  const mcpExtensions = loadAgentMcpExtensions(piSdk, agentId, PI_AGENT_DIR)
  const resourceLoader = new DefaultResourceLoader({
    cwd,
    agentDir: PI_AGENT_DIR,
    noContextFiles: true,
    noExtensions: true,
    extensionFactories: mcpExtensions,
    noThemes: true,
    noSkills: true,
    systemPrompt: mergedSystemPrompt,
  })
  await resourceLoader.reload()

  const resolved = await resolveSessionModel(
    piSdk,
    agentModelRef(agentId, options.model),
  )
  const sessionManager =
    Array.isArray(options.sessionSnapshot) && options.sessionSnapshot.length > 0
      ? SessionManager.inMemory(
          cwd,
          undefined,
          structuredClone(options.sessionSnapshot),
        )
      : SessionManager.inMemory(cwd)
  const resolvedThinking = agentThinkingLevel(
    agentId,
    options.thinkingLevel,
    options.defaultThinkingFallback ||
      (agentId === 'prototype-agent' ? 'medium' : 'low'),
  )
  const enabledTools = filterEnabledAgentTools(agentId, options.tools, {
    requiredNames: ['plan_check', 'write_page', 'revise_page'],
  })
  const sessionOptions = {
    cwd,
    agentDir: PI_AGENT_DIR,
    modelRuntime: resolved.runtime,
    model: resolved.model,
    resourceLoader,
    sessionManager,
    customTools: enabledTools,
    noTools: true,
    thinkingLevel: resolvedThinking,
  }

  const { session } = await createAgentSession(sessionOptions)
  if (
    mcpExtensions.length > 0 &&
    typeof session.bindExtensions === 'function'
  ) {
    await session.bindExtensions({})
  }
  // 挂在会话实例上供追踪器上报本次加载的 Skill 清单与实际命中的模型/思考强度
  Object.defineProperty(session, '__loadedSkills', {
    value: { available: availableOwn, custom: customKeys },
    enumerable: false,
  })
  Object.defineProperty(session, '__resolvedAgentMeta', {
    value: {
      agentId,
      model: resolved.ref,
      thinkingLevel: resolvedThinking,
    },
    enumerable: false,
  })
  return session
}

function summarizeToolArgs(toolName, args) {
  if (!args || typeof args !== 'object') return ''
  if (toolName === 'write_page') {
    return `${args.id || ''} ${args.title || ''} (${String(args.html || '').length} 字符)`
  }
  if (toolName === 'revise_page') {
    return `${args.pageId || ''} (${String(args.html || '').length} 字符)`
  }
  if (toolName === 'write_theme') {
    return `${args.themeName || '默认主题'} (${String(args.css || '').length} 字符)`
  }
  if (toolName === 'write_components') {
    const count = Array.isArray(args.components) ? args.components.length : 0
    return `${count} 个共用组件 (${String(args.js || '').length} 字符)`
  }
  if (toolName === 'read') {
    return String(args.path || '')
  }
  return JSON.stringify(args).slice(0, 240)
}

/**
 * 订阅会话流式事件，输出人类可读日志 + 结构化协议行（供后端解析进度与落库轨迹）。
 *
 * @param {any} session
 * @param {(chunk: string) => void} [write]
 * @param {{
 *   emitLoadedSkills?: boolean,
 *   emitPageWritten?: boolean,
 *   onToolResult?: (name: string, details: any) => void,
 *   quietText?: boolean,
 * }} [opts]
 */
export function attachConsoleTrace(
  session,
  write = (chunk) => process.stdout.write(chunk),
  opts = {},
) {
  let lineOpen = false
  let lastHeartbeatAt = 0
  let streamChars = 0
  const startedAt = new Map()
  const activeArgs = new Map()
  const structured = () => process.env.PROTOTYPE_AGENT_STRUCTURED === '1'

  const writeRaw = (chunk) => {
    if (!chunk) return
    write(chunk)
    lineOpen = !chunk.endsWith('\n')
  }
  const ensureNewline = () => {
    if (lineOpen) writeRaw('\n')
  }
  const writeLine = (line) => {
    ensureNewline()
    writeRaw(`${line}\n`)
  }
  const maybeEmitHeartbeat = (stageLabel) => {
    if (!structured()) return
    const now = Date.now()
    if (now - lastHeartbeatAt < 8000) return
    lastHeartbeatAt = now
    writeLine(
      `@@HEARTBEAT@@${JSON.stringify({
        stage: stageLabel || opts.heartbeatLabel || 'generating',
        chars: streamChars,
      })}`,
    )
  }

  if (
    structured() &&
    opts.emitLoadedSkills !== false &&
    session.__loadedSkills
  ) {
    writeLine(`@@SKILLS_LOADED@@${JSON.stringify(session.__loadedSkills)}`)
  }

  return session.subscribe((event) => {
    if (event.type === 'message_update') {
      const sub = event.assistantMessageEvent
      if (
        sub?.type === 'text_delta' ||
        sub?.type === 'thinking_delta' ||
        sub?.type === 'toolcall_delta'
      ) {
        streamChars += String(sub.delta || '').length
        maybeEmitHeartbeat()
      }
      if (!opts.quietText && sub?.type === 'text_delta') {
        writeRaw(sub.delta)
      }
    }
    if (event.type === 'message_end' && event.message?.role === 'assistant') {
      ensureNewline()
      const message = event.message
      if (message.stopReason === 'error' && message.errorMessage) {
        writeLine(`[error] ${message.errorMessage}`)
      }
      if (message.stopReason === 'length') {
        writeLine(
          '[error] 输出被模型上限截断，请提高 maxTokens 或缩小单页复杂度',
        )
      }
    }
    if (event.type === 'tool_execution_start') {
      const callKey = event.toolCallId || event.toolName
      startedAt.set(callKey, Date.now())
      activeArgs.set(callKey, event.args || {})
      const pages = event.args?.pages
      const sharedComponents = event.args?.sharedComponents
      if (
        structured() &&
        event.toolName === 'plan_check' &&
        Array.isArray(pages)
      ) {
        writeLine(`@@PLAN_PAGES@@${JSON.stringify({ pages })}`)
        if (Array.isArray(sharedComponents) && sharedComponents.length > 0) {
          writeLine(
            `@@SHARED_COMPONENTS@@${JSON.stringify({ components: sharedComponents })}`,
          )
        }
      }
      if (event.toolName === 'plan_check' && Array.isArray(pages)) {
        const compTip =
          Array.isArray(sharedComponents) && sharedComponents.length > 0
            ? ` / ${sharedComponents.length} 个共用组件`
            : ''
        writeLine(`[tool] plan_check ${pages.length} 个页面${compTip}`)
      } else {
        writeLine(
          `[tool] ${event.toolName} ${summarizeToolArgs(event.toolName, event.args)}`,
        )
      }
    }
    if (event.type === 'tool_execution_end') {
      const callKey = event.toolCallId || event.toolName
      const t0 = startedAt.get(callKey)
      const args = activeArgs.get(callKey) || {}
      startedAt.delete(callKey)
      activeArgs.delete(callKey)
      const details = event.result?.details
      const ok = !event.isError && details?.ok !== false
      writeLine(`[tool] ${event.toolName}${ok ? ' 完成' : ' 失败'}`)

      if (structured()) {
        const traceItem = {
          tool: event.toolName,
          ok,
          durationMs: t0 ? Date.now() - t0 : 0,
        }
        if (event.toolName === 'read') {
          traceItem.skillPath = details?.skillPath || String(args.path || '')
        }
        if (event.toolName === 'write_page') {
          traceItem.pageId = String(args.id || details?.data?.id || '')
        }
        if (
          event.toolName === 'revise_page' ||
          event.toolName === 'revise_region' ||
          event.toolName === 'read_page'
        ) {
          traceItem.pageId = String(args.pageId || '')
        }
        if (!ok && details?.error) {
          traceItem.error = String(details.error).slice(0, 200)
        }
        writeLine(`@@RUN_TRACE@@${JSON.stringify(traceItem)}`)

        if (
          ok &&
          event.toolName === 'write_page' &&
          opts.emitPageWritten !== false &&
          details?.data
        ) {
          writeLine(`@@PAGE_WRITTEN@@${JSON.stringify(details.data)}`)
        }
        if (ok && event.toolName === 'write_components' && details?.data) {
          writeLine(
            `@@SHARED_COMPONENTS@@${JSON.stringify({
              components: details.data.components || [],
              dataKeys: details.data.dataKeys || [],
            })}`,
          )
        }
        if (
          ok &&
          (event.toolName === 'revise_page' ||
            event.toolName === 'revise_region') &&
          details?.data
        ) {
          writeLine(`@@REVISE_RESULT@@${JSON.stringify(details.data)}`)
        }
      }
      if (opts.onToolResult) {
        opts.onToolResult(event.toolName, details)
      }
    }
  })
}

export function runFailure(session) {
  const messages = session.messages || []
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message?.role !== 'assistant') continue
    if (message.stopReason === 'error') {
      return message.errorMessage || '模型请求失败（未返回错误详情）'
    }
    if (message.stopReason === 'length') {
      return '输出被模型输出上限截断'
    }
    if (message.stopReason === 'aborted') {
      return '运行被中断'
    }
    return null
  }
  return '模型没有产生任何回复'
}
