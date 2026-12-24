/**
 * 全局 AI 配置目录。
 *
 * 所有 pi agent 会话（原型生成、后续原子侧 Agent）共用同一份配置：
 * `AI_CONFIG_DIR`（默认 <仓库根>/data/ai），内含 models.json / settings.json /
 * mcp.json / .env。目录由 Python 端的 ai_config_service 播种与读写，Node 只读。
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))

/** 智能体包根目录（apps/agents），其下每个智能体一个子目录 */
export const AGENT_DIR = path.resolve(HERE, '..', '..')

/** Python 内核目录（apps/api） */
export const API_ROOT =
  process.env.PROTOTYPE_API_ROOT || path.resolve(AGENT_DIR, '..', 'api')

/** 仓库根（AtomicReq/） */
const REPO_ROOT = path.resolve(AGENT_DIR, '..', '..')

/** 数据根：相对路径按仓库根解析，与 Python 端 paths.DATA_ROOT 一致 */
const DATA_ROOT = path.resolve(REPO_ROOT, process.env.DATA_ROOT || 'data')

/** 全局 AI 配置目录：默认数据根下的 data/ai，与 Python 端 paths.AI_CONFIG_DIR 一致 */
export const AI_CONFIG_DIR =
  process.env.AI_CONFIG_DIR || path.join(DATA_ROOT, 'ai')

/** pi 的配置目录（与 AI_CONFIG_DIR 同一处） */
export const PI_AGENT_DIR = AI_CONFIG_DIR

/** 加载 AI_CONFIG_DIR/.env；已存在的环境变量优先，不覆盖。 */
export function loadEnvFiles() {
  const file = path.join(AI_CONFIG_DIR, '.env')
  if (!fs.existsSync(file)) return []
  try {
    process.loadEnvFile(file)
    return [file]
  } catch {
    // .env 格式错误不应阻断启动，交给凭据检查报错
    return []
  }
}

/** 固定 pi 使用全局 AI 配置目录。 */
export function applyProjectConfig() {
  process.env.PI_CODING_AGENT_DIR = PI_AGENT_DIR
  process.env.PI_CODING_AGENT_SESSION_DIR = path.join(AI_CONFIG_DIR, 'sessions')
  process.env.PI_SKIP_VERSION_CHECK ??= '1'
  process.env.PI_OFFLINE ??= '1'
  process.env.PI_TELEMETRY ??= '0'
  return PI_AGENT_DIR
}

/** 配置是否就位（目录 + 模型清单）。 */
export function checkProjectConfig() {
  const modelsPath = path.join(PI_AGENT_DIR, 'models.json')
  const settingsPath = path.join(PI_AGENT_DIR, 'settings.json')
  const missing = [modelsPath, settingsPath].filter(
    (file) => !fs.existsSync(file),
  )
  return { ok: missing.length === 0, missing }
}

const VALID_THINKING_LEVELS = new Set([
  'off',
  'minimal',
  'low',
  'medium',
  'high',
])

function isPlainObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function readJsonSilent(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch {
    return fallback
  }
}

/**
 * 把 "provider/model" 或自带斜杠的裸模型 ID（如 "auto/glm-5.3-flash"）
 * 解析成确定的 { providerId, modelId, ref }。
 *
 * 规则：先判断首个 "/" 前缀是否命中已配置的 provider；命中则按 provider/model
 * 拆解，未命中则按完整 modelId 在默认 provider 或唯一匹配 provider 中查找。
 */
export function resolveModelRef(ref, modelsJson, settings) {
  const raw = String(ref || '').trim()
  if (!raw) {
    throw new Error('未配置默认模型，请先在 Agent 配置中选择模型')
  }
  const modelsDoc =
    modelsJson ?? readJsonSilent(path.join(PI_AGENT_DIR, 'models.json'), {})
  const settingsDoc =
    settings ?? readJsonSilent(path.join(PI_AGENT_DIR, 'settings.json'), {})
  const providers = isPlainObject(modelsDoc?.providers)
    ? modelsDoc.providers
    : {}

  const slash = raw.indexOf('/')
  let providerId = ''
  let modelId = ''

  if (slash >= 0 && isPlainObject(providers[raw.slice(0, slash)])) {
    providerId = raw.slice(0, slash)
    modelId = raw.slice(slash + 1)
  } else {
    // 无斜杠，或斜杠前缀并非已配置的 provider：按完整 modelId 匹配（支持 auto/glm-5.3-flash 等）
    const matches = Object.entries(providers).filter(
      ([, provider]) =>
        isPlainObject(provider) &&
        Array.isArray(provider.models) &&
        provider.models.some((model) => model?.id === raw),
    )
    const preferred = String(settingsDoc?.defaultProvider || '')
    const preferredMatch = matches.find(([id]) => id === preferred)
    if (preferredMatch) {
      providerId = preferredMatch[0]
      modelId = raw
    } else if (matches.length === 1) {
      providerId = matches[0][0]
      modelId = raw
    } else if (matches.length > 1) {
      throw new Error(
        `模型 ${raw} 在多个 provider 中存在，请使用 provider/model 指定`,
      )
    } else if (slash >= 0) {
      const candidateProvider = raw.slice(0, slash)
      throw new Error(
        `模型 ${raw} 的 provider ${candidateProvider} 不在共享 AI 配置中`,
      )
    } else {
      throw new Error(`模型 ${raw} 不在共享 AI 配置中`)
    }
  }

  if (!providerId || !modelId) {
    throw new Error(`模型 ${raw || '(未设置)'} 不在共享 AI 配置中`)
  }
  const provider = providers[providerId]
  if (!isPlainObject(provider)) {
    throw new Error(`模型 ${raw} 的 provider ${providerId} 不在共享 AI 配置中`)
  }
  const exists = (Array.isArray(provider.models) ? provider.models : []).some(
    (model) => model?.id === modelId,
  )
  if (!exists) {
    throw new Error(`模型 ${raw} 不在共享 AI 配置中`)
  }
  return { providerId, modelId, ref: `${providerId}/${modelId}` }
}

/**
 * 为自定义 OpenAI 兼容网关（本地代理、聚合网关等）补齐常见推理模型的思考控制协议。
 * 仅在模型未显式配置 compat.thinkingFormat 时按模型家族推断，避免影响标准 OpenAI 模型。
 */
export function applyGatewayThinkingCompat(modelObject) {
  if (!modelObject || typeof modelObject !== 'object') return modelObject
  if (modelObject.api !== 'openai-completions') return modelObject
  if (modelObject.compat?.thinkingFormat) return modelObject
  const baseUrl = String(modelObject.baseUrl || '').toLowerCase()
  if (baseUrl.includes('api.openai.com')) return modelObject

  const id = String(modelObject.id || '')
  let thinkingFormat = ''
  if (/(?:^|\/|-)glm[-_0-9]/i.test(id)) {
    thinkingFormat = 'zai'
  } else if (/(?:^|\/|-)deepseek/i.test(id)) {
    thinkingFormat = 'deepseek'
  } else if (/(?:^|\/|-)qwen/i.test(id)) {
    thinkingFormat = 'qwen'
  }
  if (!thinkingFormat) return modelObject

  return {
    ...modelObject,
    reasoning: true,
    compat: {
      ...(modelObject.compat || {}),
      thinkingFormat,
    },
  }
}

/** 检查 provider/model 或裸模型 ID 是否存在于共享 models.json。 */
export function configuredModelExists(ref) {
  try {
    resolveModelRef(ref)
    return true
  } catch {
    return false
  }
}

/** 读取默认模型，返回 "provider/model" 形式。 */
export function defaultModelRef() {
  const settings = readJsonSilent(path.join(PI_AGENT_DIR, 'settings.json'), {})
  const provider = settings.defaultProvider
  const model = settings.defaultModel
  if (provider && model) return `${provider}/${model}`
  return model || ''
}

const AGENT_FALLBACK_PARENT = {
  'prototype-mobile-agent': 'prototype-agent',
  'prototype-admin-agent': 'prototype-agent',
  'prototype-screen-agent': 'prototype-agent',
}

function agentOverrideChain(agentId) {
  const chain = []
  if (agentId) {
    chain.push(agentId)
    if (AGENT_FALLBACK_PARENT[agentId]) {
      chain.push(AGENT_FALLBACK_PARENT[agentId])
    }
  }
  return chain
}

/** 读取指定智能体的独立模型覆盖（原型子智能体未设时回退 prototype-agent）；再回退全局默认模型。 */
export function agentModelRef(agentId, explicitRef = '') {
  const explicit = String(explicitRef || '').trim()
  if (explicit) return explicit
  const settings = readJsonSilent(path.join(PI_AGENT_DIR, 'settings.json'), {})
  const overrides = isPlainObject(settings.agentOverrides)
    ? settings.agentOverrides
    : {}
  for (const id of agentOverrideChain(agentId)) {
    const entry = isPlainObject(overrides[id]) ? overrides[id] : null
    const provider = String(entry?.provider || '').trim()
    const model = String(entry?.model || '').trim()
    if (provider && model) return `${provider}/${model}`
  }
  return defaultModelRef()
}

/** 读取默认思考强度（来自 settings.json 的 defaultThinkingLevel）。 */
export function defaultThinkingLevel(fallback = 'medium') {
  const settings = readJsonSilent(path.join(PI_AGENT_DIR, 'settings.json'), {})
  const raw = String(settings.defaultThinkingLevel || '').trim()
  if (VALID_THINKING_LEVELS.has(raw)) return raw
  return VALID_THINKING_LEVELS.has(fallback) ? fallback : 'medium'
}

/** 读取指定智能体的独立思考强度；未配置时回退父级原型智能体、全局默认与 fallback。 */
export function agentThinkingLevel(
  agentId,
  explicitLevel = '',
  fallback = 'medium',
) {
  const explicit = String(explicitLevel || '').trim()
  if (VALID_THINKING_LEVELS.has(explicit)) return explicit
  const settings = readJsonSilent(path.join(PI_AGENT_DIR, 'settings.json'), {})
  const overrides = isPlainObject(settings.agentOverrides)
    ? settings.agentOverrides
    : {}
  for (const id of agentOverrideChain(agentId)) {
    const entry = isPlainObject(overrides[id]) ? overrides[id] : null
    const overrideLevel = String(entry?.thinkingLevel || '').trim()
    if (VALID_THINKING_LEVELS.has(overrideLevel)) return overrideLevel
  }
  return defaultThinkingLevel(fallback)
}

/**
 * 统一解析并加载 Pi SDK 可直接使用的 ModelRuntime 与 Model 对象。
 * 避免直接把 "provider/model" 字符串传给 createAgentSession 导致凭据查找失败。
 */
export async function resolveSessionModel(sdk, ref) {
  const resolved = resolveModelRef(ref || defaultModelRef())
  const runtime = await sdk.ModelRuntime.create({
    authPath: path.join(PI_AGENT_DIR, 'auth.json'),
    modelsPath: path.join(PI_AGENT_DIR, 'models.json'),
  })
  const rawModel = runtime.getModel(resolved.providerId, resolved.modelId)
  if (!rawModel) {
    throw new Error(`模型 ${resolved.ref} 无法在共享配置中加载`)
  }
  return {
    ...resolved,
    runtime,
    model: applyGatewayThinkingCompat(rawModel),
  }
}

/** 按 settings.json 的 agentToolOverrides 过滤可选工具；核心必选工具（requiredNames）永远保留。 */
export function filterEnabledAgentTools(
  agentId,
  tools,
  { requiredNames = [], aiConfigDir = PI_AGENT_DIR } = {},
) {
  const list = Array.isArray(tools) ? tools : []
  if (!agentId || list.length === 0) return list
  const settings = readJsonSilent(path.join(aiConfigDir, 'settings.json'), {})
  const overrides = isPlainObject(settings.agentToolOverrides?.[agentId])
    ? settings.agentToolOverrides[agentId]
    : {}
  const requiredSet = new Set(requiredNames)
  return list.filter((tool) => {
    const name = String(tool?.name || '')
    if (!name || requiredSet.has(name)) return true
    return overrides[name] !== false
  })
}

/** 读取某个智能体当前绑定的已启用 MCP 服务器清单。 */
export function resolveBoundMcpEntries(agentId, aiConfigDir = PI_AGENT_DIR) {
  const mcpPath = path.join(aiConfigDir, 'mcp.json')
  const mcpDoc = readJsonSilent(mcpPath, { mcpServers: {} })
  const rawServers = isPlainObject(mcpDoc?.mcpServers) ? mcpDoc.mcpServers : {}
  const settings = readJsonSilent(path.join(aiConfigDir, 'settings.json'), {})
  const bindings = isPlainObject(settings.agentMcpBindings?.[agentId])
    ? settings.agentMcpBindings[agentId]
    : {}
  const isPrototypeFamily =
    agentId === 'prototype-agent' ||
    String(agentId || '').startsWith('prototype-')

  const entries = []
  for (const [name, srvConfig] of Object.entries(rawServers)) {
    if (!isPlainObject(srvConfig) || srvConfig.enabled === false) continue
    const bound = Object.hasOwn(bindings, name)
      ? Boolean(bindings[name])
      : isPrototypeFamily
    if (!bound) continue
    entries.push({
      name,
      config: srvConfig,
      source: mcpPath,
      scope: 'global',
    })
  }
  return entries
}

/** 当智能体绑定了至少一个已启用的 MCP 服务时返回对应的扩展工厂，否则返回空数组避免无谓启动开销。 */
export function loadAgentMcpExtensions(
  sdk,
  agentId,
  aiConfigDir = PI_AGENT_DIR,
) {
  if (typeof sdk?.createMcpExtension !== 'function' || !agentId) return []
  const servers = resolveBoundMcpEntries(agentId, aiConfigDir)
  if (servers.length === 0) return []
  return [
    sdk.createMcpExtension({
      loadConfig: () => ({ servers, errors: [] }),
    }),
  ]
}
