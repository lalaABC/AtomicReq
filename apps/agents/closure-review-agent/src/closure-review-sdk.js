/**
 * 闭环审核的 Pi SDK 会话入口。
 *
 * 这里负责共享 provider/model 解析、ModelRuntime、单工具只读会话、超时与
 * 工具调用协议；不负责输入范围压缩，也不负责报告字段校验。
 */

import path from 'node:path'
import { Type } from 'typebox'
import {
  AGENT_DIR,
  agentThinkingLevel,
  applyGatewayThinkingCompat,
  loadAgentMcpExtensions,
  PI_AGENT_DIR,
  resolveModelRef,
} from '../../shared/src/config.js'
import { getList } from '../../shared/src/guard-rules.js'
import {
  createSubmitGuard,
  validateClosureReview,
} from '../../shared/src/submit-guard.js'
import { ReviewError, TOOL_NAME } from './closure-review-common.js'
import {
  normalizeVerdictWord,
  safeModelError,
} from './closure-review-report.js'

export { TOOL_NAME }

const DEFAULT_TIMEOUT_MS = 360_000

/**
 * 把配置里的 "provider/model" 或自带斜杠的裸模型 ID 解析成确定的 provider + model。
 */
export function resolveConfiguredModel(ref, modelsJson, settings = {}) {
  try {
    return resolveModelRef(ref, modelsJson, settings)
  } catch (error) {
    throw new ReviewError(
      error?.message || '未配置默认模型，请先在 Agent 配置中选择模型',
    )
  }
}

function resolveTimeoutMs(override) {
  const raw = override ?? process.env.CLOSURE_REVIEW_TIMEOUT_MS
  const value = Number(raw)
  if (Number.isFinite(value) && value > 0) {
    return Math.min(Math.max(Math.floor(value), 100), 600_000)
  }
  return DEFAULT_TIMEOUT_MS
}

function modelFailure(session) {
  const messages = session.messages || []
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i]
    if (message?.role !== 'assistant') continue
    if (message.stopReason === 'error')
      return message.errorMessage || '模型请求失败'
    if (message.stopReason === 'length') return '模型输出被上限截断'
    if (message.stopReason === 'aborted') return '模型运行被中断'
    return null
  }
  return '模型没有产生任何回复'
}

function sessionModelRef(session, fallback) {
  const active = session?.routedModel?.model || session?.model
  if (active?.provider && active?.id) return `${active.provider}/${active.id}`
  return fallback
}

async function importSdk() {
  try {
    return await import('@earendil-works/pi-coding-agent')
  } catch {
    throw new ReviewError('无法加载 Pi 运行时，请检查 Node 依赖')
  }
}

async function createRuntime(sdk) {
  try {
    return await sdk.ModelRuntime.create({
      authPath: path.join(PI_AGENT_DIR, 'auth.json'),
      modelsPath: path.join(PI_AGENT_DIR, 'models.json'),
    })
  } catch {
    throw new ReviewError('无法加载共享模型配置，请检查 Agent 配置')
  }
}

const DEFAULT_DIMENSIONS = [
  '发起与角色',
  '正常处理与交接',
  '异常与退回',
  '结束与验收',
  '通知与下一节点',
  '前置数据与规则',
]

function createSubmitTool(guard, getSession) {
  const dimensions = getList('closureReview.dimensions')
  const dimLiterals = (dimensions.length ? dimensions : DEFAULT_DIMENSIONS).map(
    (d) => Type.Literal(d),
  )

  return {
    name: TOOL_NAME,
    label: '提交项目方案闭环审核',
    description:
      '提交当前项目方案清单的闭环审核结论；仅作只读建议，不修改需求、审批或工时。必须且只能调用一次。',
    parameters: Type.Object(
      {
        verdict: Type.Union(
          [
            Type.Literal('closed'),
            Type.Literal('gaps'),
            Type.Literal('insufficient'),
          ],
          {
            description:
              '闭环结论：closed 闭环 / gaps 有缺口 / insufficient 信息不足',
          },
        ),
        summary: Type.String({ description: '给商务/产品看的中文审核摘要' }),
        issues: Type.Array(
          Type.Object(
            {
              title: Type.String({ description: '一句话问题标题' }),
              dimension: Type.Union(dimLiterals, {
                description: `问题维度：${(dimensions.length ? dimensions : DEFAULT_DIMENSIONS).join(' / ')}`,
              }),
              severity: Type.Union(
                [
                  Type.Literal('blocker'),
                  Type.Literal('clarify'),
                  Type.Literal('suggestion'),
                ],
                { description: '严重级别' },
              ),
              requirement_ids: Type.Array(Type.String(), {
                description:
                  '必须来自 scope.requirements[].id；项目级问题用空数组，严禁编造',
              }),
              evidence: Type.String({
                description: '引用 scope 中真实字段或原文作为依据',
              }),
              suggestion: Type.String({ description: '可执行的补齐建议' }),
              suggested_answers: Type.Optional(
                Type.Array(Type.String(), {
                  description:
                    '可选：几条可直接点击写入需求或项目全局口径的大白话补齐答案（最多 4 条，单条不超过 140 字）',
                }),
              ),
            },
            { additionalProperties: false },
          ),
        ),
      },
      { additionalProperties: false },
    ),
    execute: async (_id, params) => {
      const result = guard.submit(params)
      if (!result.ok) {
        // 打回原因回传模型重写；连续打回到上限就终止本次运行。
        if (result.fatal) {
          queueMicrotask(() => {
            void Promise.resolve(getSession()?.abort?.()).catch(() => {})
          })
        }
        return {
          content: [{ type: 'text', text: result.text }],
          details: { ok: false },
        }
      }
      // 提交即收敛：结论已捕获，立即结束本会话。否则模型常在工具返回后继续
      // 长篇续写，把一次审核拖到分钟级甚至超时（复审/大项目尤其明显）。
      queueMicrotask(() => {
        void Promise.resolve(getSession()?.abort?.()).catch(() => {})
      })
      return {
        content: [{ type: 'text', text: '方案闭环审核结论已接收。' }],
        details: { ok: true },
      }
    },
  }
}

/**
 * 执行一次只读审核会话。
 *
 * @param {{
 *   resolved: { providerId: string, modelId: string, ref: string },
 *   systemPrompt: string,
 *   promptText: string,
 *   timeoutMs?: number,
 *   round?: number,
 * }} options
 * @returns {Promise<{ model: string, captured: Record<string, unknown> }>}
 */
export async function runReviewSession({
  resolved,
  systemPrompt,
  promptText,
  timeoutMs,
  round = 1,
}) {
  const sdk = await importSdk()
  const runtime = await createRuntime(sdk)
  const rawModel = runtime.getModel(resolved.providerId, resolved.modelId)
  if (!rawModel) {
    throw new ReviewError(`模型 ${resolved.ref} 无法在共享配置中加载`)
  }
  const modelObject = applyGatewayThinkingCompat(rawModel)

  const mcpExtensions = loadAgentMcpExtensions(
    sdk,
    'closure-review-agent',
    PI_AGENT_DIR,
  )
  const resourceLoader = new sdk.DefaultResourceLoader({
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

  let toolExecutionFailed = false
  let session
  const guard = createSubmitGuard((params) => {
    const problems = validateClosureReview(params, { round })
    const verdict = normalizeVerdictWord(params?.verdict)
    if (!verdict) {
      problems.push('verdict 必须是 closed / gaps / insufficient')
    } else if (verdict === 'insufficient' && params.issues.length === 0) {
      problems.push('判为信息不足时至少要报 1 条问题，说明缺什么信息')
    }
    return problems
  })
  const submitTool = createSubmitTool(guard, () => session)

  try {
    ;({ session } = await sdk.createAgentSession({
      cwd: AGENT_DIR,
      agentDir: PI_AGENT_DIR,
      modelRuntime: runtime,
      // SDK 的 model 参数是 Model 对象；不能把 "provider/model" 字符串直接传进来。
      model: modelObject,
      resourceLoader,
      sessionManager: sdk.SessionManager.inMemory(AGENT_DIR),
      customTools: [submitTool],
      // 只允许这一个工具（外加可选绑定的 MCP 扩展）。
      ...(mcpExtensions.length ? {} : { tools: [TOOL_NAME] }),
      noTools: 'all',
      thinkingLevel: agentThinkingLevel('closure-review-agent', '', 'medium'),
    }))
    if (
      mcpExtensions.length > 0 &&
      typeof session.bindExtensions === 'function'
    ) {
      await session.bindExtensions({})
    }
  } catch (error) {
    throw new ReviewError(safeModelError(error?.message || error))
  }

  let timedOut = false
  let promptError = null
  let unsubscribe
  const timer = setTimeout(() => {
    timedOut = true
    void Promise.resolve(session?.abort?.()).catch(() => {})
  }, resolveTimeoutMs(timeoutMs))

  try {
    unsubscribe = session.subscribe((event) => {
      if (
        event.type === 'tool_execution_end' &&
        event.toolName === TOOL_NAME &&
        event.isError
      ) {
        toolExecutionFailed = true
      }
    })
    // 用户数据里即使出现 slash command / skill 片段，也不能被当成模板展开。
    await session.prompt(promptText, { expandPromptTemplates: false })
    // 容错自愈：首轮结束但模型没调提交工具时，同一会话内补发 1 次简短纠偏。
    // 超时、或首轮已发生模型故障（402/401/429/中断等记在 session.messages 里、
    // 不一定抛异常）时都不再补发，避免白调第二次 LLM。
    if (!guard.state.captured && !timedOut && !modelFailure(session)) {
      const nudge = guard.state.rejects
        ? `你上一次的 ${TOOL_NAME} 提交被打回了。请按打回原因逐条改正后重新调用 ${TOOL_NAME}，不要输出正文。`
        : `你还没有调用 ${TOOL_NAME} 工具。请立即调用一次 ${TOOL_NAME}，把审核结论（verdict/summary/issues）作为工具参数提交，不要输出正文。`
      await session.prompt(nudge, { expandPromptTemplates: false })
    }
  } catch (error) {
    promptError = error
  } finally {
    clearTimeout(timer)
    unsubscribe?.()
  }

  const actualModel = sessionModelRef(session, resolved.ref)
  const failure = modelFailure(session)
  try {
    session.dispose()
  } catch {
    // 清理失败不影响已经产生的审核结论
  }

  if (timedOut) {
    throw new ReviewError('模型审核超时，请稍后重试')
  }
  const captured = guard.state.captured
  if (guard.state.fatal) {
    throw new ReviewError(guard.state.fatal)
  }
  if (promptError && !captured) {
    // 工具已捕获结论后，主动 abort 引发的中断异常不能吞掉已拿到的结果。
    throw new ReviewError(safeModelError(promptError?.message || promptError))
  }
  // 提交后主动 abort 是预期收尾（stopReason=aborted）；只要结论已捕获就不算失败。
  if (failure && !captured) {
    throw new ReviewError(safeModelError(failure))
  }
  if (toolExecutionFailed && !captured) {
    throw new ReviewError('审核工具执行失败，请重试')
  }
  if (!captured) {
    throw new ReviewError(`模型未调用 ${TOOL_NAME}，未形成审核结论`)
  }

  return { model: actualModel, captured }
}
