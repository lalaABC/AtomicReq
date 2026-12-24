#!/usr/bin/env node
/**
 * 需求装配 Pi 会话入口（Python ↔ Node 双向 NDJSON）。
 *
 * stdin（Python → Node，逐行 JSON）：
 *   {"type":"init","payload":{project,message,history,module_scope,flows,model?,...}}
 *   {"type":"tool_response","id":"1","ok":true,"data":...}
 *   {"type":"tool_response","id":"1","ok":false,"error":"..."}
 *
 * stdout（Node → Python，逐行 JSON）：
 *   {"type":"delta","text":"..."}                       给商务看的正文增量
 *   {"type":"tool_request","id":"1","name":"...","args":{}}  只读查询交给 Python 执行
 *   {"type":"done","result":{"ok":true,"model":"...","data":{...}}}
 *   {"type":"error","error":"...","model":"..."}
 *
 * 模型只做理解/追问/结构化意图；只读查询与候选落库都由 Python 受控服务执行。
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { Type } from 'typebox'
import {
  configuredModelExists,
  modelFailure,
  writeJson,
} from '../../shared/src/cli-common.js'
import {
  AGENT_DIR,
  AI_CONFIG_DIR,
  agentModelRef,
  agentThinkingLevel,
  applyProjectConfig,
  checkProjectConfig,
  filterEnabledAgentTools,
  loadAgentMcpExtensions,
  loadEnvFiles,
  PI_AGENT_DIR,
  resolveSessionModel,
} from '../../shared/src/config.js'
import {
  buildGuardRulesContext,
  getInt,
  getQuestionLimits,
} from '../../shared/src/guard-rules.js'
import { buildActiveSkillContext } from '../../shared/src/skills-loader.js'
import {
  createSubmitGuard,
  validateRequirementSubmission,
} from '../../shared/src/submit-guard.js'
import { questionsSchema } from './question-schema.js'
import {
  buildPrompt,
  createLineReader,
  createToolClient,
  createTurnText,
  normalizeQuestions,
  normalizeRequirementResult,
  resolveRequirementPhase,
} from './requirement-protocol.js'
import { createReadOnlyTools } from './requirement-tools.js'

export {
  normalizeQuestions,
  normalizeRequirementResult,
  resolveRequirementPhase,
}

loadEnvFiles()
applyProjectConfig()

const sdk = await import('@earendil-works/pi-coding-agent')
const { createAgentSession, DefaultResourceLoader, SessionManager } = sdk

function emitRecord(record) {
  writeJson(record)
}

function finish(result) {
  if (result.ok) emitRecord({ type: 'done', result })
  else
    emitRecord({
      type: 'error',
      error: result.error,
      model: result.model || '',
    })
}

function createSubmitTool(guard, schemaOpts = {}, getSession = () => null) {
  const endpoints = Array.isArray(schemaOpts.endpoints)
    ? schemaOpts.endpoints.map((ep) => String(ep || '').trim()).filter(Boolean)
    : []
  const allowClarify = schemaOpts.allowClarify !== false
  const terminalSchema = endpoints.length
    ? Type.Union(
        endpoints.map((ep) => Type.Literal(ep)),
        {
          description: `使用端：必须从本项目已启用端选择（${endpoints.join(' / ')}）`,
        },
      )
    : Type.String({
        description: '使用端：从项目适用终端与业务端里选一个，不要自造',
      })

  const tool = {
    name: 'submit_requirement_analysis',
    label: '提交系统级需求装配方案',
    description:
      '提交本次需求理解、分层系统功能清单、复用资产编码与追问；调用后由服务端受控创建候选。',
    parameters: Type.Object(
      {
        phase: allowClarify
          ? Type.Optional(
              Type.Union([Type.Literal('clarify'), Type.Literal('assemble')], {
                description:
                  '本轮阶段：clarify 先澄清关键口径不输出功能清单 / assemble 输出完整功能清单与业务流程',
              }),
            )
          : Type.Literal('assemble', {
              description:
                '已达连续追问上限，本轮必须直接输出完整功能清单（assemble）',
            }),
        reply: Type.Optional(
          Type.String({
            description:
              '兜底用：仅在还没用自然语言输出正文时才填，内容同正文；不要重复已输出的正文',
          }),
        ),
        questions: questionsSchema,
        matched_solution_codes: Type.Optional(
          Type.Array(Type.String(), {
            description: '命中的公司 L1 行业方案编码',
          }),
        ),
        matched_module_codes: Type.Optional(
          Type.Array(Type.String(), {
            description: '命中的公司 L2 功能模块编码',
          }),
        ),
        system_features: Type.Optional(
          Type.Array(
            Type.Object({
              module_l1: Type.String({ description: '一级业务模块名称' }),
              module_l2: Type.Optional(
                Type.String({ description: '二级子模块名称' }),
              ),
              name: Type.String({ description: '三级功能名称' }),
              atom_code: Type.Optional(
                Type.String({
                  description: '命中的 L3 标准功能编码（严禁编造）',
                }),
              ),
              origin: Type.Optional(
                Type.Union(
                  [
                    Type.Literal('reuse'),
                    Type.Literal('variant'),
                    Type.Literal('greenfield'),
                  ],
                  { description: 'reuse | variant | greenfield' },
                ),
              ),
              priority: Type.Optional(
                Type.Union(
                  [Type.Literal('P0'), Type.Literal('P1'), Type.Literal('P2')],
                  { description: 'P0 | P1 | P2' },
                ),
              ),
              description: Type.Optional(
                Type.String({ description: '一句话功能说明' }),
              ),
              terminal: Type.Optional(terminalSchema),
              role: Type.Optional(
                Type.String({ description: '主要使用角色（大白话）' }),
              ),
              layer: Type.Optional(
                Type.Union(
                  [
                    Type.Literal('frontend'),
                    Type.Literal('backend'),
                    Type.Literal('both'),
                  ],
                  { description: '实现层：frontend | backend | both' },
                ),
              ),
              page: Type.Optional(
                Type.String({
                  description: '所属页面名（前端功能必填，用大白话）',
                }),
              ),
              backend_dependencies: Type.Optional(
                Type.Array(Type.String(), {
                  description: '依赖的后端能力名称数组',
                }),
              ),
              acceptance: Type.Optional(
                Type.Array(Type.String(), {
                  description:
                    '贴合本功能具体业务的大白话可观察验收标准（严格不增范围；greenfield 功能必填）',
                }),
              ),
              estimate: Type.Optional(
                Type.Object({
                  product: Type.Optional(Type.Number()),
                  design: Type.Optional(Type.Number()),
                  frontend: Type.Optional(Type.Number()),
                  backend: Type.Optional(Type.Number()),
                  test: Type.Optional(Type.Number()),
                }),
              ),
              op: Type.Optional(
                Type.Union(
                  [
                    Type.Literal('add'),
                    Type.Literal('update'),
                    Type.Literal('remove'),
                  ],
                  { description: 'add | update | remove，默认 add' },
                ),
              ),
              target_code: Type.Optional(
                Type.String({
                  description:
                    'op 为 update/remove 时必填：项目已纳入需求的 code',
                }),
              ),
              target_name: Type.Optional(
                Type.String({
                  description:
                    'op 为 update/remove 且拿不到 code 时，填已有需求名称',
                }),
              ),
            }),
            {
              description:
                '本轮功能变更清单：首轮建盘给完整系统，增量轮次只给新增/修改/移除',
            },
          ),
        ),
        flows: Type.Optional(
          Type.Array(
            Type.Object({
              title: Type.String({ description: '流程名称' }),
              steps: Type.Array(
                Type.Object({
                  label: Type.String({ description: '节点名称' }),
                  role: Type.Optional(Type.String({ description: '执行角色' })),
                  step_type: Type.Optional(
                    Type.Union(
                      [
                        Type.Literal('process'),
                        Type.Literal('decision'),
                        Type.Literal('approval'),
                        Type.Literal('notification'),
                        Type.Literal('handoff'),
                      ],
                      {
                        description:
                          'process | decision | approval | notification | handoff',
                      },
                    ),
                  ),
                  sla: Type.Optional(Type.String({ description: '时限要求' })),
                  decision_label: Type.Optional(
                    Type.String({ description: '判断节点名称' }),
                  ),
                  pass_label: Type.Optional(
                    Type.String({ description: '通过分支文案' }),
                  ),
                  exception_label: Type.Optional(
                    Type.String({ description: '异常分支文案' }),
                  ),
                  exception_action: Type.Optional(
                    Type.String({ description: '异常处理动作' }),
                  ),
                }),
                { description: '按真实先后顺序排列的流程节点，至少 2 个' },
              ),
              related_requirement_codes: Type.Optional(
                Type.Array(Type.String(), {
                  description: '关联的项目需求 code',
                }),
              ),
              note: Type.Optional(Type.String()),
            }),
            {
              description:
                '本轮识别或更新的项目业务流程（结构化节点，不要用 mermaid 文本代替）',
            },
          ),
        ),
        intents: Type.Optional(
          Type.Array(
            Type.Object({
              action: Type.String({ description: '标准动作 key' }),
              object: Type.String({ description: '业务对象中文名' }),
              module: Type.Optional(Type.String()),
              terminal: Type.Optional(Type.String()),
              role: Type.Optional(Type.String()),
              config: Type.Optional(Type.Record(Type.String(), Type.Unknown())),
              permissions: Type.Optional(Type.Array(Type.String())),
              rules: Type.Optional(Type.Array(Type.String())),
            }),
            { description: '可选兼容字段：结构化业务意图' },
          ),
        ),
        memory_proposals: Type.Optional(
          Type.Array(
            Type.Object({
              category: Type.Union(
                [
                  Type.Literal('exclusion'),
                  Type.Literal('decision'),
                  Type.Literal('fact'),
                  Type.Literal('preference'),
                ],
                {
                  description:
                    '提议类别：明确不做项用 exclusion，拍板口径用 decision',
                },
              ),
              scope_key: Type.Optional(
                Type.String({
                  description:
                    '可选短英文槽位键，如 exclusion:wechat_miniapp；同一主题更新时便于自动取代旧口径',
                }),
              ),
              title: Type.String({
                description: '一句话标题（80 字内），商务能看懂的大白话',
              }),
              content: Type.String({
                description:
                  '完整清晰口径：写成可直接生效的业务结论，不留模糊措辞',
              }),
            }),
            {
              maxItems: 8,
              description:
                '仅当识别到新的业务边界或客户明确不要的功能时提议（最多 8 条）；落库为待确认状态，经人工确认后才生效，严禁把已确认事项重复提议',
            },
          ),
        ),
      },
      { additionalProperties: false },
    ),
    execute: async (_id, params) => {
      const result = guard.submit(params)
      if (result.ok || result.fatal) {
        queueMicrotask(() => {
          void Promise.resolve(getSession()?.abort?.()).catch(() => {})
        })
      }
      return {
        content: [
          {
            type: 'text',
            text: result.ok
              ? '系统级需求方案已提交，服务端将据此生成分层候选清单。'
              : result.text,
          },
        ],
        details: { ok: result.ok },
      }
    },
  }
  return tool
}

async function runAgent(reader, payload) {
  const config = checkProjectConfig()
  const requestedModel = String(payload.model || '').trim()
  const model = agentModelRef('requirement-agent', requestedModel)
  if (!config.ok) {
    finish({
      ok: false,
      error: `缺少共享 AI 配置：${config.missing.join(', ')}`,
      model,
    })
    return
  }
  if (!configuredModelExists(model)) {
    finish({
      ok: false,
      error: `模型 ${model || '(未设置)'} 不在共享 AI 配置中`,
      model,
    })
    return
  }

  const toolClient = createToolClient({ reader, emit: emitRecord })
  const endpoints = Array.isArray(payload.project?.endpoints)
    ? payload.project.endpoints
    : []
  const clarifyRounds = Number(payload.clarify_rounds) || 0
  const maxClarifyRounds = getInt('requirement.maxConsecutiveClarifyRounds', 2)
  const isIncrement = payload.assembly_mode === 'increment'
  let inspectedScope = false
  let session

  const guard = createSubmitGuard((params) =>
    validateRequirementSubmission(params, {
      phase: resolveRequirementPhase(
        params,
        normalizeQuestions(params?.questions, getQuestionLimits()),
      ),
      endpoints,
      clarifyRounds,
      projectName: String(payload.project?.name || ''),
      requireScopeCheck: isIncrement && !inspectedScope,
    }),
  )
  const submitGuard = {
    state: guard.state,
    submit: (params) => {
      const result = guard.submit(params)
      if (result.ok) {
        const earlyQuestions = normalizeQuestions(
          params?.questions,
          getQuestionLimits(),
        )
        if (earlyQuestions.length > 0) {
          emitRecord({ type: 'questions_ready', questions: earlyQuestions })
        }
      }
      return result
    },
  }
  const submitTool = createSubmitTool(
    submitGuard,
    { endpoints, allowClarify: clarifyRounds < maxClarifyRounds },
    () => session,
  )
  const basePrompt = fs.readFileSync(
    path.join(AI_CONFIG_DIR, 'prompts', 'requirement.md'),
    'utf8',
  )
  const systemPrompt = `${basePrompt}${buildActiveSkillContext(
    'requirement-agent',
    PI_AGENT_DIR,
  )}${buildGuardRulesContext('requirement-agent')}`
  const mcpExtensions = loadAgentMcpExtensions(
    sdk,
    'requirement-agent',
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

  const enabledReadOnlyTools = filterEnabledAgentTools(
    'requirement-agent',
    createReadOnlyTools(toolClient, {
      onTool: (toolName) => {
        if (toolName === 'inspect_project_scope') inspectedScope = true
        turnText.onTool()
      },
    }),
    { requiredNames: ['submit_requirement_analysis'] },
  )

  const turnText = createTurnText(emitRecord)
  let resolvedModel
  let thinkingChars = 0
  let lastThinkingEmitAt = 0
  let promptError = null
  const emitThinking = (force = false) => {
    const now = Date.now()
    if (!force && now - lastThinkingEmitAt < 1000) return
    lastThinkingEmitAt = now
    emitRecord({ type: 'thinking', chars: thinkingChars })
  }
  try {
    resolvedModel = await resolveSessionModel(sdk, model)
    ;({ session } = await createAgentSession({
      cwd: AGENT_DIR,
      agentDir: PI_AGENT_DIR,
      modelRuntime: resolvedModel.runtime,
      model: resolvedModel.model,
      resourceLoader,
      sessionManager: SessionManager.inMemory(AGENT_DIR),
      customTools: [...enabledReadOnlyTools, submitTool],
      noTools: true,
      thinkingLevel: agentThinkingLevel('requirement-agent', '', 'medium'),
    }))
    if (
      mcpExtensions.length > 0 &&
      typeof session.bindExtensions === 'function'
    ) {
      await session.bindExtensions({})
    }
    session.subscribe((event) => {
      if (event?.type !== 'message_update') return
      const update = event.assistantMessageEvent
      if (update?.type === 'thinking_start') {
        emitThinking(true)
        return
      }
      if (update?.type === 'thinking_delta') {
        thinkingChars += String(update.delta || '').length
        emitThinking(false)
        return
      }
      if (update?.type !== 'text_delta') return
      turnText.onText(update.delta || '')
    })
    await session.prompt(buildPrompt(payload))
  } catch (error) {
    promptError = error
  }

  // 本轮没调工具时，暂存的正文在这里一次性放行（不重复下发已发出的部分）。
  turnText.flush()

  const actualModel = resolvedModel?.ref || model
  if (guard.state.fatal) {
    finish({ ok: false, error: guard.state.fatal, model: actualModel })
    return
  }
  if (promptError && !guard.state.captured) {
    finish({
      ok: false,
      error: String(promptError?.message || promptError),
      model: actualModel,
    })
    return
  }
  const failure = modelFailure(session)
  if (failure && !guard.state.captured) {
    finish({ ok: false, error: failure, model: actualModel })
    return
  }
  const captured = guard.state.captured
  if (!captured) {
    finish({
      ok: false,
      error: '模型未调用 submit_requirement_analysis',
      model: actualModel,
    })
    return
  }
  // 落库正文取用户实际看到的全部流式文本；模型没先输出正文时用 reply 兜底，
  // 并把兜底正文补发一次，保证流式展示与落库一致。
  const result = normalizeRequirementResult(
    turnText.applyReply(captured),
    getQuestionLimits(),
  )
  finish({ ok: true, model: actualModel, data: result })
}

async function main() {
  const reader = createLineReader()
  try {
    const first = await reader.next()
    if (first === null) {
      finish({ ok: false, error: '缺少初始化输入', model: '' })
      return
    }
    let payload
    try {
      const parsed = JSON.parse(first)
      payload = parsed && parsed.type === 'init' ? parsed.payload : parsed
    } catch (error) {
      finish({
        ok: false,
        error: `输入 JSON 无效：${error.message}`,
        model: '',
      })
      return
    }
    await runAgent(reader, payload || {})
  } finally {
    reader.close()
  }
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
    finish({ ok: false, error: String(error?.message || error), model: '' })
    process.stdin.destroy()
  })
}
