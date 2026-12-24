#!/usr/bin/env node
/**
 * 项目方案闭环审核 Pi 会话（只读）。
 *
 * 输入 stdin（JSON）：
 *   { scope: { requirements: [{ id, name, ... }], ...其余业务信息 }, model? }
 * 输出 stdout（单个 JSON）：
 *   { ok: true, model, data: { verdict, summary, issues } }
 *   { ok: false, error, model }
 *
 * 本文件只做 CLI 编排：配置读取、输入校验、调用 SDK 会话、校验报告并输出。
 * 范围压缩在 closure-review-scope.js，报告契约在 closure-review-report.js，
 * Pi 会话在 closure-review-sdk.js。
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  AI_CONFIG_DIR,
  agentModelRef,
  applyProjectConfig,
  checkProjectConfig,
  loadEnvFiles,
  PI_AGENT_DIR,
} from '../../shared/src/config.js'
import { buildGuardRulesContext } from '../../shared/src/guard-rules.js'
import { buildActiveSkillContext } from '../../shared/src/skills-loader.js'
import { isPlainObject, ReviewError } from './closure-review-common.js'
import {
  buildRequirementLookup,
  MAX_ISSUES,
  safeModelError,
  validateReviewData,
} from './closure-review-report.js'
import {
  buildReviewPrompt,
  buildScopeJson,
  buildScopePayload,
  hasOpenRequiredQuestion,
  MAX_REQUIREMENTS,
  MAX_SCOPE_CHARS,
  normalizeScope,
  scopeCharBudget,
} from './closure-review-scope.js'
import {
  resolveConfiguredModel,
  runReviewSession,
  TOOL_NAME,
} from './closure-review-sdk.js'

export {
  buildRequirementLookup,
  buildReviewPrompt,
  buildScopeJson,
  buildScopePayload,
  MAX_ISSUES,
  MAX_REQUIREMENTS,
  MAX_SCOPE_CHARS,
  normalizeScope,
  resolveConfiguredModel,
  scopeCharBudget,
  TOOL_NAME,
  validateReviewData,
}

function writeResult(result) {
  process.stdout.write(JSON.stringify(result))
}

function readStdin() {
  return new Promise((resolve, reject) => {
    let raw = ''
    process.stdin.setEncoding('utf8')
    process.stdin.on('data', (chunk) => {
      raw += chunk
    })
    process.stdin.on('end', () => resolve(raw))
    process.stdin.on('error', reject)
  })
}

function readConfigJson(file, label) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch {
    throw new ReviewError(`共享 AI 配置 ${label} 不可读或不是合法 JSON`)
  }
}

function readSystemPrompt() {
  let basePrompt
  try {
    basePrompt = fs.readFileSync(
      path.join(AI_CONFIG_DIR, 'prompts', 'closure-review.md'),
      'utf8',
    )
  } catch {
    throw new ReviewError('审核提示词缺失，无法启动审核')
  }
  return `${basePrompt}${buildActiveSkillContext(
    'closure-review-agent',
    PI_AGENT_DIR,
  )}${buildGuardRulesContext('closure-review-agent')}`
}

/**
 * 执行一次只读审核。
 *
 * @param {Record<string, unknown>} payload
 * @param {{ timeoutMs?: number }} [options]
 * @returns {Promise<{ok: true, model: string, data: object} | {ok: false, error: string, model: string}>}
 */
export async function runClosureReview(payload, options = {}) {
  let model = ''
  try {
    if (!isPlainObject(payload)) {
      throw new ReviewError('输入 JSON 必须是对象')
    }

    // 先做输入校验：坏数据不进入模型，也不会消耗 token。
    const { scope, ids } = normalizeScope(payload.scope)

    if (
      payload.model !== undefined &&
      payload.model !== null &&
      typeof payload.model !== 'string'
    ) {
      throw new ReviewError('model 必须是字符串')
    }
    const requestedModel =
      typeof payload.model === 'string' ? payload.model.trim() : ''

    loadEnvFiles()
    applyProjectConfig()

    const config = checkProjectConfig()
    model = agentModelRef('closure-review-agent', requestedModel)
    if (!config.ok) {
      const missing = config.missing
        .map((file) => path.basename(file))
        .join('、')
      throw new ReviewError(`缺少共享 AI 配置：${missing}`)
    }
    if (!model) {
      throw new ReviewError('未配置默认模型，请先在 Agent 配置中选择模型')
    }

    const modelsJson = readConfigJson(
      path.join(PI_AGENT_DIR, 'models.json'),
      'models.json',
    )
    const settings = readConfigJson(
      path.join(PI_AGENT_DIR, 'settings.json'),
      'settings.json',
    )
    const resolved = resolveConfiguredModel(model, modelsJson, settings)
    model = resolved.ref
    const providerConfig = modelsJson?.providers?.[resolved.providerId]
    const modelConfig = (
      Array.isArray(providerConfig?.models) ? providerConfig.models : []
    ).find((item) => item?.id === resolved.modelId)

    const scopePayload = buildScopePayload(scope, scopeCharBudget(modelConfig))
    const reviewHistory =
      payload.review_history && typeof payload.review_history === 'object'
        ? payload.review_history
        : null
    const promptText = buildReviewPrompt(
      scopePayload.json,
      ids.length,
      scopePayload.truncated,
      Array.isArray(payload.known_issues) ? payload.known_issues : [],
      reviewHistory,
      payload.extra_instruction || '',
    )
    const session = await runReviewSession({
      resolved,
      systemPrompt: readSystemPrompt(),
      promptText,
      timeoutMs: options.timeoutMs,
      round: reviewHistory?.round,
    })
    model = session.model

    const knownIssueCount = Array.isArray(payload.known_issues)
      ? payload.known_issues.length
      : 0
    const validated = validateReviewData(
      session.captured,
      buildRequirementLookup(scope.requirements),
      {
        hasOpenRequiredQuestion: hasOpenRequiredQuestion(scope),
        truncated: scopePayload.truncated,
        knownIssueCount,
        round: reviewHistory?.round,
        scope,
      },
    )
    if (!validated.ok) {
      throw new ReviewError(validated.error)
    }
    return { ok: true, model, data: validated.data }
  } catch (error) {
    const message =
      error instanceof ReviewError
        ? error.message
        : safeModelError(error?.message || error)
    return { ok: false, error: message, model }
  }
}

export async function main() {
  let payload
  try {
    payload = JSON.parse(await readStdin())
  } catch {
    writeResult({ ok: false, error: '输入 JSON 无效', model: '' })
    return
  }
  const result = await runClosureReview(payload)
  writeResult(result)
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
  main().catch(() => {
    writeResult({ ok: false, error: '审核进程异常，请稍后重试', model: '' })
  })
}
