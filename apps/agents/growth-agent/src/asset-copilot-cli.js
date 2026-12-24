#!/usr/bin/env node
/**
 * 资产维护 AI 助手 Pi 会话 CLI。
 *
 * 输入：{ message, history?, section?, active_label?, summary?, context_items?, model? }
 * 输出：{ ok, model, data: { reply, references: [{ type, code, name }], draft_seed? } }
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { Type } from 'typebox'
import {
  configuredModelExists,
  modelFailure,
  readStdin,
  writeJson,
} from '../../shared/src/cli-common.js'
import {
  AGENT_DIR,
  AI_CONFIG_DIR,
  agentModelRef,
  agentThinkingLevel,
  applyProjectConfig,
  checkProjectConfig,
  loadAgentMcpExtensions,
  loadEnvFiles,
  PI_AGENT_DIR,
  resolveSessionModel,
} from '../../shared/src/config.js'
import { buildGuardRulesContext } from '../../shared/src/guard-rules.js'
import { buildActiveSkillContext } from '../../shared/src/skills-loader.js'
import { createSubmitGuard } from '../../shared/src/submit-guard.js'

loadEnvFiles()
applyProjectConfig()

const sdk = await import('@earendil-works/pi-coding-agent')
const { createAgentSession, DefaultResourceLoader, SessionManager } = sdk

const SECTION_LABELS = {
  solutions: '行业方案库',
  modules: '功能模块库',
  atoms: '标准功能库',
  rules: '规则与流程库',
  candidates: '入库待审台',
}

function loadSystemPrompt() {
  const published = path.join(AI_CONFIG_DIR, 'prompts', 'asset-copilot.md')
  const seed = path.join(
    AGENT_DIR,
    'growth-agent',
    'prompts',
    'asset-copilot.md',
  )
  const base = fs.existsSync(published)
    ? fs.readFileSync(published, 'utf8')
    : fs.readFileSync(seed, 'utf8')
  return `${base}${buildActiveSkillContext('growth-agent', PI_AGENT_DIR)}${buildGuardRulesContext('growth-agent')}`
}

function extractLastReply(session) {
  const messages = session?.messages || []
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const msg = messages[i]
    if (msg?.role !== 'assistant') continue
    const parts = Array.isArray(msg.content) ? msg.content : []
    const text = parts
      .filter((item) => item?.type === 'text' && typeof item.text === 'string')
      .map((item) => item.text)
      .join('')
      .trim()
    if (text) return text
  }
  return ''
}

function formatContextLines(payload) {
  const lines = []
  const sec = SECTION_LABELS[payload.section] || '标准资产全局视角'
  lines.push(`当前浏览页面：${sec}`)
  if (payload.active_label) {
    lines.push(`当前选中对象：${String(payload.active_label)}`)
  }
  const summary = payload.summary || {}
  lines.push(
    `四库实时盘点：行业方案 ${summary.solution_count ?? 0} 套，模块变体 ${summary.variant_count ?? 0} 个，标准功能 ${summary.atom_count ?? 0} 项，通用规则 ${summary.rule_count ?? 0} 条，业务流程 ${summary.process_count ?? 0} 条，待入库审核 ${summary.pending_candidate_count ?? 0} 项。`,
  )
  const items = Array.isArray(payload.context_items)
    ? payload.context_items
    : []
  if (items.length > 0) {
    lines.push('从真实资产库中召回的参考条目（引用时仅限使用以下编码）：')
    for (const item of items) {
      lines.push(
        `- [${item.type || ''}] ${item.code || ''} ${item.name || ''}${item.extra ? `（${item.extra}）` : ''}`,
      )
    }
  } else {
    lines.push(
      '本次未在资产库中命中高相关条目，如有需要请建议管理员新建或入库。',
    )
  }
  const history = Array.isArray(payload.history) ? payload.history : []
  if (history.length > 0) {
    lines.push('近期对话摘录：')
    for (const turn of history.slice(-6)) {
      const roleLabel = turn?.role === 'assistant' ? '助手' : '管理员'
      lines.push(`${roleLabel}：${String(turn?.text || '').slice(0, 300)}`)
    }
  }
  lines.push(
    `本次问题：${String(payload.message || '')}`,
    '请调用 submit_asset_advice 输出结构化中文回复与真实引用（未提及真实引用时传空数组）。',
  )
  return lines.join('\n')
}

async function main() {
  let payload
  try {
    payload = JSON.parse(await readStdin())
  } catch (error) {
    writeJson({
      ok: false,
      error: `输入 JSON 无效：${error.message}`,
      model: '',
    })
    return
  }
  const config = checkProjectConfig()
  const model = agentModelRef(
    'growth-agent',
    String(payload.model || '').trim(),
  )
  if (!config.ok) {
    writeJson({
      ok: false,
      error: `缺少共享 AI 配置：${config.missing.join(', ')}`,
      model,
    })
    return
  }
  if (!configuredModelExists(model)) {
    writeJson({
      ok: false,
      error: `模型 ${model || '(未设置)'} 不在共享 AI 配置中`,
      model,
    })
    return
  }

  const knownCodes = new Set(
    (Array.isArray(payload.context_items) ? payload.context_items : [])
      .map((item) => String(item?.code || '').trim())
      .filter(Boolean),
  )

  const guard = createSubmitGuard((params) => {
    const reply = String(params?.reply || '').trim()
    if (!reply) {
      return { ok: false, text: 'reply 不能为空' }
    }
    const refs = (Array.isArray(params.references) ? params.references : [])
      .filter((ref) => ref && knownCodes.has(String(ref.code || '').trim()))
      .slice(0, 8)
      .map((ref) => ({
        type: String(ref.type || ''),
        code: String(ref.code || '').trim(),
        name: String(ref.name || '').trim(),
      }))
    return {
      ok: true,
      data: {
        reply,
        references: refs,
        draft_seed: params.draft_seed
          ? String(params.draft_seed).trim()
          : undefined,
      },
    }
  })

  const mcpExtensions = loadAgentMcpExtensions(
    sdk,
    'growth-agent',
    PI_AGENT_DIR,
  )
  const resourceLoader = new DefaultResourceLoader({
    cwd: AGENT_DIR,
    agentDir: PI_AGENT_DIR,
    noContextFiles: true,
    noExtensions: true,
    ...(mcpExtensions.length ? { extensionFactories: mcpExtensions } : {}),
    noThemes: true,
    noSkills: true,
    systemPrompt: loadSystemPrompt(),
  })
  await resourceLoader.reload()

  let session
  const adviceTool = {
    name: 'submit_asset_advice',
    label: '输出资产维护建议',
    description:
      '返回资产维护中文答复、库内真实关联条目以及可选候选入库草稿文本。',
    parameters: Type.Object(
      {
        reply: Type.String({ description: '简洁明确的中文回答与维护建议' }),
        references: Type.Array(
          Type.Object(
            {
              type: Type.String({
                description:
                  'solution | module_variant | atom | rule | process',
              }),
              code: Type.String({
                description: '必须完全匹配上下文中给出过的真实编码',
              }),
              name: Type.String({ description: '资产名称' }),
            },
            { additionalProperties: false },
          ),
        ),
        draft_seed: Type.Optional(
          Type.String({
            description:
              '仅当建议沉淀为一条新标准资产或规则草案时提供完整脱敏描述',
          }),
        ),
      },
      { additionalProperties: false },
    ),
    execute: async (_id, params) => {
      const res = guard.submit(params)
      if (res.ok || res.fatal) {
        queueMicrotask(() => {
          void Promise.resolve(session?.abort?.()).catch(() => {})
        })
      }
      return {
        content: [{ type: 'text', text: res.ok ? '已记录建议。' : res.text }],
        details: { ok: res.ok },
      }
    },
  }

  let resolvedModel
  let promptError = null
  try {
    resolvedModel = await resolveSessionModel(sdk, model)
    ;({ session } = await createAgentSession({
      cwd: AGENT_DIR,
      agentDir: PI_AGENT_DIR,
      modelRuntime: resolvedModel.runtime,
      model: resolvedModel.model,
      resourceLoader,
      sessionManager: SessionManager.inMemory(AGENT_DIR),
      customTools: [adviceTool],
      noTools: true,
      thinkingLevel: agentThinkingLevel('growth-agent', '', 'medium'),
    }))
    if (
      mcpExtensions.length > 0 &&
      typeof session.bindExtensions === 'function'
    ) {
      await session.bindExtensions({})
    }
    await session.prompt(formatContextLines(payload))
  } catch (error) {
    promptError = error
  }

  if (guard.state.captured) {
    writeJson({
      ok: true,
      model: resolvedModel?.ref || model,
      data: guard.state.captured,
    })
    return
  }
  if (promptError) {
    writeJson({
      ok: false,
      error: String(promptError?.message || promptError),
      model: resolvedModel?.ref || model,
    })
    return
  }
  const failure = modelFailure(session)
  if (failure) {
    writeJson({ ok: false, error: failure, model: resolvedModel?.ref || model })
    return
  }
  const textFallback = extractLastReply(session)
  if (textFallback) {
    writeJson({
      ok: true,
      model: resolvedModel?.ref || model,
      data: { reply: textFallback, references: [] },
    })
    return
  }
  writeJson({
    ok: false,
    error: '模型未返回有效答复',
    model: resolvedModel?.ref || model,
  })
}

const invokedDirectly =
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
if (invokedDirectly) {
  main().catch((error) => {
    writeJson({
      ok: false,
      error: String(error?.message || error),
      model: '',
    })
  })
}
