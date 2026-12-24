#!/usr/bin/env node
/**
 * 单条库外共创功能的五岗位工时估算 Pi 会话。
 *
 * 输入 stdin（JSON）：
 *   { project: {...}, requirement: {...}, reference_atoms?: [...], model? }
 *   reference_atoms：服务端召回的同租户已发布相似标准功能（公司口径参考锚点）。
 * 输出 stdout（单个 JSON）：
 *   { ok: true, model, data: { estimate: { product, design, frontend, backend, test }, reason } }
 *   { ok: false, error, model }
 *
 * 模型只负责给工时；是否落库、谁能覆盖由 Python 受控服务决定。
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
import {
  createSubmitGuard,
  validateEstimate,
} from '../../shared/src/submit-guard.js'

loadEnvFiles()
applyProjectConfig()

const sdk = await import('@earendil-works/pi-coding-agent')
const { createAgentSession, DefaultResourceLoader, SessionManager } = sdk

function formatReferenceAtoms(referenceAtoms) {
  if (!Array.isArray(referenceAtoms) || referenceAtoms.length === 0) return []
  const lines = ['相似已发布标准功能（reference_atoms）：']
  for (const atom of referenceAtoms) {
    const estimate = atom?.estimate || {}
    const roles = ['product', 'design', 'frontend', 'backend', 'test']
      .map((role) => {
        const hours = estimate[role]
        if (hours === undefined || hours === null) return null
        return `${role}:${hours}`
      })
      .filter(Boolean)
      .join('、')
    lines.push(
      [
        `- ${atom.code || ''} ${atom.name || ''}（模块：${atom.module_path || '未分类'}）`,
        roles ? `五岗位工时：${roles}` : '',
        atom.estimate_total !== undefined && atom.estimate_total !== null
          ? `合计：${atom.estimate_total}h`
          : '',
      ]
        .filter(Boolean)
        .join('，'),
    )
  }
  return lines
}

/** 项目范围红线与既定决策（直接影响工时：红线不做的不计工时，口径影响复杂度）。 */
function formatProjectMemories(memories) {
  if (!Array.isArray(memories) || memories.length === 0) return []
  const labels = {
    exclusion: '范围红线（不做）',
    decision: '已拍板决策',
    waiver: '已知悉豁免',
    fact: '项目事实',
    preference: '项目偏好',
  }
  const lines = ['项目范围红线与既定决策（直接影响工时，必须遵守）：']
  for (const item of memories) {
    const label = labels[item.category] || item.category || '记忆'
    lines.push(`- 【${label}】${item.title || ''}：${item.content || ''}`)
  }
  lines.push(
    '红线里明确不做的部分不计工时；与既定决策冲突的假设要按决策口径调整。',
  )
  return lines
}

export function buildPrompt(payload) {
  const project = payload.project || {}
  const requirement = payload.requirement || {}
  const lines = [`项目：${project.code || ''} ${project.name || ''}`.trim()]
  lines.push(...formatProjectMemories(payload.project_memories))
  if (project.industry) lines.push(`所属行业：${project.industry}`)
  if (Array.isArray(project.endpoints) && project.endpoints.length) {
    lines.push(`适用终端与业务端：${project.endpoints.join(' / ')}`)
  }
  if (Array.isArray(project.tech_stack) && project.tech_stack.length) {
    lines.push(`技术栈偏好：${project.tech_stack.join(' + ')}`)
  }
  lines.push(`功能名称：${requirement.name || ''}`)
  if (requirement.module_path)
    lines.push(`所属模块：${requirement.module_path}`)
  if (requirement.terminal) lines.push(`使用端：${requirement.terminal}`)
  if (requirement.layer) lines.push(`实现层：${requirement.layer}`)
  if (requirement.page_name) lines.push(`所属页面：${requirement.page_name}`)
  if (
    Array.isArray(requirement.backend_dependencies) &&
    requirement.backend_dependencies.length
  ) {
    lines.push(`依赖后端能力：${requirement.backend_dependencies.join('、')}`)
  }
  if (requirement.description) {
    lines.push(`功能说明：${String(requirement.description).slice(0, 2000)}`)
  }
  lines.push(...formatReferenceAtoms(payload.reference_atoms))
  lines.push('请按系统规范估算五岗位工时，并调用 submit_estimate 提交。')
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
  const requestedModel = String(payload.model || '').trim()
  const model = agentModelRef('estimate-agent', requestedModel)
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

  const guard = createSubmitGuard(validateEstimate)
  const basePrompt = fs.readFileSync(
    path.join(AI_CONFIG_DIR, 'prompts', 'estimate.md'),
    'utf8',
  )
  const systemPrompt = `${basePrompt}${buildActiveSkillContext('estimate-agent', PI_AGENT_DIR)}${buildGuardRulesContext('estimate-agent')}`
  const mcpExtensions = loadAgentMcpExtensions(
    sdk,
    'estimate-agent',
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
    systemPrompt,
  })
  await resourceLoader.reload()

  const isBackendOnly =
    String(payload?.requirement?.layer || '')
      .trim()
      .toLowerCase() === 'backend'
  const hourSchema = (description) =>
    Type.Number({ minimum: 0, multipleOf: 0.5, description })
  const estimateShape = {
    product: hourSchema('产品工时（小时，0.5 的倍数）'),
    ...(isBackendOnly
      ? {}
      : {
          design: hourSchema('设计工时（小时，0.5 的倍数）'),
          frontend: hourSchema('前端工时（小时，0.5 的倍数）'),
        }),
    backend: hourSchema('后端工时（小时，0.5 的倍数）'),
    test: hourSchema('测试工时（小时，0.5 的倍数）'),
  }

  let session
  const submitTool = {
    name: 'submit_estimate',
    label: '提交五岗位工时估算',
    description: '提交这一条功能的岗位预估工时（小时）与一句话依据。',
    parameters: Type.Object(
      {
        estimate: Type.Object(estimateShape, { additionalProperties: false }),
        reason: Type.Optional(Type.String({ description: '一句话估算依据' })),
      },
      { additionalProperties: false },
    ),
    execute: async (_id, params) => {
      const normalized = isBackendOnly
        ? {
            ...params,
            estimate: {
              design: 0,
              frontend: 0,
              ...(params?.estimate || {}),
            },
          }
        : params
      const result = guard.submit(normalized)
      if (result.ok || result.fatal) {
        queueMicrotask(() => {
          void Promise.resolve(session?.abort?.()).catch(() => {})
        })
      }
      return {
        content: [
          {
            type: 'text',
            text: result.ok
              ? '工时估算已提交，服务端将据此回填需求工时。'
              : result.text,
          },
        ],
        details: { ok: result.ok },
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
      customTools: [submitTool],
      noTools: true,
      thinkingLevel: agentThinkingLevel('estimate-agent', '', 'low'),
    }))
    if (
      mcpExtensions.length > 0 &&
      typeof session.bindExtensions === 'function'
    ) {
      await session.bindExtensions({})
    }
    await session.prompt(buildPrompt(payload))
  } catch (error) {
    promptError = error
  }

  if (guard.state.fatal) {
    writeJson({ ok: false, error: guard.state.fatal, model })
    return
  }
  if (promptError && !guard.state.captured) {
    writeJson({
      ok: false,
      error: String(promptError?.message || promptError),
      model: resolvedModel?.ref || model,
    })
    return
  }
  const failure = modelFailure(session)
  if (failure && !guard.state.captured) {
    writeJson({ ok: false, error: failure, model })
    return
  }
  if (!guard.state.captured) {
    writeJson({ ok: false, error: '模型未调用 submit_estimate', model })
    return
  }
  writeJson({ ok: true, model, data: guard.state.captured })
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
