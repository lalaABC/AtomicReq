#!/usr/bin/env node
/**
 * 资产成长候审草案 Pi 会话。
 *
 * 输入：{ raw_text, project_id?, similar_assets?, model? }
 *   similar_assets：服务端召回的同租户已发布相似标准功能（区分新功能/变体/规则流程）。
 * 输出：{ ok, model, data: { code, name, statement, module_path, domain,
 *         sanitized_text, promotion_type, similar_atom_code, estimate,
 *         original_hours, acceptance, confidence, reply, questions } }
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
  validateGrowthDraft,
} from '../../shared/src/submit-guard.js'

loadEnvFiles()
applyProjectConfig()

const sdk = await import('@earendil-works/pi-coding-agent')
const { createAgentSession, DefaultResourceLoader, SessionManager } = sdk

// 与 candidate_service.PROMOTION_TYPES 保持一致（normalize_promotion_type 接受的口径）。
export const PROMOTION_TYPES = [
  'solution_package',
  'standard_feature',
  'feature_variant',
  'business_rule',
  'business_process',
  'customer_private',
]

export function formatSimilarAssets(similarAssets) {
  if (!Array.isArray(similarAssets) || similarAssets.length === 0) return []
  const lines = ['相似已发布标准功能（similar_assets）：']
  for (const asset of similarAssets) {
    lines.push(
      [
        `- ${asset.code || ''} ${asset.name || ''}（模块：${asset.module_path || '未分类'}）`,
        asset.similarity !== undefined ? `相似度：${asset.similarity}` : '',
        asset.statement ? `说明：${String(asset.statement).slice(0, 120)}` : '',
      ]
        .filter(Boolean)
        .join('，'),
    )
  }
  return lines
}

export function buildGrowthPrompt(payload) {
  const text = String(payload.raw_text || '')
  return [
    payload.project_id ? `项目 ID：${payload.project_id}` : '',
    ...formatSimilarAssets(payload.similar_assets),
    `需求原文：${text}`,
    '请按系统规范抽取并调用 submit_growth_draft 提交草案。',
  ]
    .filter(Boolean)
    .join('\n')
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
  const model = agentModelRef('growth-agent', requestedModel)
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

  const knownCodes = (
    Array.isArray(payload.similar_assets) ? payload.similar_assets : []
  )
    .map((asset) => String(asset?.code || '').trim())
    .filter(Boolean)
  const guard = createSubmitGuard((params) =>
    validateGrowthDraft(params, knownCodes),
  )
  const basePrompt = fs.readFileSync(
    path.join(AI_CONFIG_DIR, 'prompts', 'growth.md'),
    'utf8',
  )
  const systemPrompt = `${basePrompt}${buildActiveSkillContext('growth-agent', PI_AGENT_DIR)}${buildGuardRulesContext('growth-agent')}`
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
    systemPrompt,
  })
  await resourceLoader.reload()

  const allowedTypes = knownCodes.length
    ? PROMOTION_TYPES
    : PROMOTION_TYPES.filter((value) => value !== 'feature_variant')
  const submitShape = {
    code: Type.String({ description: '建议编码，大写字母/数字/短横线' }),
    name: Type.String({ description: '候选资产名称' }),
    statement: Type.String({ description: '可复用的标准功能描述' }),
    module_path: Type.String({ description: '业务域/模块' }),
    domain: Type.Optional(Type.String()),
    sanitized_text: Type.String({ description: '脱敏后的需求原文' }),
    promotion_type: Type.Union(
      allowedTypes.map((value) => Type.Literal(value)),
      {
        description: `入库类型：${allowedTypes.join(' | ')}`,
      },
    ),
    ...(knownCodes.length
      ? {
          similar_atom_code: Type.Optional(
            Type.Union(
              knownCodes.map((code) => Type.Literal(code)),
              {
                description:
                  '判为已有功能变体时必填；必须从参考清单的已有标准功能编码中选取',
              },
            ),
          ),
        }
      : {}),
    estimate: Type.Object(
      {
        product: Type.Number({ minimum: 0, description: '产品工时（小时）' }),
        design: Type.Number({ minimum: 0, description: '设计工时（小时）' }),
        frontend: Type.Number({ minimum: 0, description: '前端工时（小时）' }),
        backend: Type.Number({ minimum: 0, description: '后端工时（小时）' }),
        test: Type.Number({ minimum: 0, description: '测试工时（小时）' }),
      },
      { additionalProperties: false, description: '五岗位工时草案' },
    ),
    original_hours: Type.Optional(
      Type.Number({
        minimum: 0,
        description: '原项目工时；不填时服务端按 estimate 汇总',
      }),
    ),
    acceptance: Type.Array(Type.String(), { description: '可验收检查点' }),
    confidence: Type.Number({
      minimum: 0,
      maximum: 1,
      description: '0-1 的草案置信度',
    }),
    reply: Type.String({ description: '给复核人的中文说明' }),
    questions: Type.Array(Type.String()),
  }

  let session
  const submitTool = {
    name: 'submit_growth_draft',
    label: '提交资产候选草案',
    description:
      '提交脱敏后的候选资产草案，供人工复核；不会直接写入正式标准库。',
    parameters: Type.Object(submitShape, { additionalProperties: false }),
    execute: async (_id, params) => {
      const result = guard.submit(params)
      if (result.ok || result.fatal) {
        queueMicrotask(() => {
          void Promise.resolve(session?.abort?.()).catch(() => {})
        })
      }
      return {
        content: [
          {
            type: 'text',
            text: result.ok ? '候选草案已提交，等待人工复核。' : result.text,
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
      thinkingLevel: agentThinkingLevel('growth-agent', '', 'medium'),
    }))
    if (
      mcpExtensions.length > 0 &&
      typeof session.bindExtensions === 'function'
    ) {
      await session.bindExtensions({})
    }
    await session.prompt(buildGrowthPrompt(payload))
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
    writeJson({ ok: false, error: '模型未调用 submit_growth_draft', model })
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
