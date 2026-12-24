/**
 * 提交工具的硬规则闸门。
 *
 * 校验不过就不保存、不静默纠正：把原因原样回传模型让它重写；
 * 连续打回到上限就终止本次运行，调用方据此输出明确错误。
 * 阈值与词表全部读 guard-rules.js（与 Python 端同一份配置）。
 */
import { findWord, getInt, getList, getRange } from './guard-rules.js'
import { questionProblems, wordingProblems } from './question-guard.js'

export const MAX_SUBMIT_REJECTS = 3

export function createSubmitGuard(validate) {
  const state = { captured: null, rejects: 0, fatal: '' }

  const submit = (params) => {
    if (state.captured) {
      return { ok: false, text: '已经提交成功，不要重复调用提交工具。' }
    }
    const problems = validate(params)
    if (!problems.length) {
      state.captured = params
      return { ok: true, text: '' }
    }
    state.rejects += 1
    if (state.rejects >= MAX_SUBMIT_REJECTS) {
      state.fatal = `连续 ${state.rejects} 次提交都没通过硬规则校验：${problems.join('；')}`
      return {
        ok: false,
        fatal: true,
        text: `${state.fatal}\n本次运行已终止。`,
      }
    }
    return {
      ok: false,
      text: `提交被打回（第 ${state.rejects}/${MAX_SUBMIT_REJECTS} 次），没有保存。请逐条改正后重新提交：\n${problems.map((p) => `- ${p}`).join('\n')}`,
    }
  }

  return { state, submit }
}

const isText = (value) => typeof value === 'string' && value.trim().length > 0

const isPlainObject = (value) =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

// 个人敏感信息：手机号、身份证号、邮箱、银行卡号。
const PII_PATTERNS = [
  ['手机号', /(?<!\d)1[3-9]\d{9}(?!\d)/],
  ['身份证号', /(?<!\d)\d{17}[\dXx](?!\d)/],
  ['邮箱', /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/],
  ['银行卡号', /(?<!\d)\d{16,19}(?!\d)/],
]

export function findPii(text) {
  const value = String(text ?? '')
  for (const [label, pattern] of PII_PATTERNS) {
    const match = value.match(pattern)
    if (match) return `${label}「${match[0]}」`
  }
  return null
}

function piiProblems(fields) {
  const problems = []
  for (const [label, text] of fields) {
    const hit = findPii(text)
    if (hit) problems.push(`${label}里还有${hit}，必须换成脱敏后的说法`)
  }
  return problems
}

// ---------------------------------------------------------------- 工时估算

export const ESTIMATE_ROLES = [
  ['product', '产品'],
  ['design', '设计'],
  ['frontend', '前端'],
  ['backend', '后端'],
  ['test', '测试'],
]

export function validateEstimate(params) {
  const estimate = params?.estimate
  if (!isPlainObject(estimate)) return ['缺少 estimate 五个岗位的工时']
  const problems = []
  let total = 0
  for (const [role, label] of ESTIMATE_ROLES) {
    const value = estimate[role]
    if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
      problems.push(`${label}岗位工时必须是非负数字`)
    } else {
      total += value
    }
  }
  const { min, max } = getRange('estimate.featureHours')
  if (!problems.length && (total < min || total > max)) {
    problems.push(`五个岗位合计 ${total} 小时，必须在 ${min}~${max} 小时之间`)
  }
  return problems
}

// ---------------------------------------------------------------- 资产成长

const CODE_RE = /^[A-Z0-9]+(?:-[A-Z0-9]+)*$/
const MODULE_PATH_RE = /^[^/\s]+\/[^/\s]+$/

/**
 * @param {object} params 提交工具入参
 * @param {string[]} knownCodes 服务端召回的相似标准功能编码；变体只能挂这里面的
 */
export function validateGrowthDraft(params, knownCodes = []) {
  const problems = []
  for (const [key, label] of [
    ['code', '建议编码'],
    ['name', '资产名称'],
    ['statement', '标准功能描述'],
    ['module_path', '模块路径'],
    ['sanitized_text', '脱敏后的需求原文'],
    ['reply', '给复核人的说明'],
  ]) {
    if (!isText(params?.[key])) problems.push(`${label}不能为空`)
  }
  const code = String(params?.code ?? '').trim()
  if (code && !CODE_RE.test(code)) {
    problems.push('建议编码只能由大写字母、数字和短横线组成')
  }
  const modulePath = String(params?.module_path ?? '').trim()
  if (modulePath && !MODULE_PATH_RE.test(modulePath)) {
    problems.push('模块路径必须写成「业务域/模块」两段')
  }
  const acceptance = Array.isArray(params?.acceptance)
    ? params.acceptance.filter(isText)
    : []
  const minCount = getInt('growth.acceptanceMinCount')
  if (acceptance.length < minCount) {
    problems.push(`验收标准至少 ${minCount} 条，当前 ${acceptance.length} 条`)
  }
  const similar = String(params?.similar_atom_code ?? '').trim()
  if (similar && !knownCodes.includes(similar)) {
    problems.push(
      `相似标准功能编码 ${similar} 不在参考清单里，严禁编造；没有命中就留空`,
    )
  }
  if (params?.promotion_type === 'feature_variant' && !similar) {
    problems.push(
      '判为已有功能变体时必须填参考清单里的相似标准功能编码；没有命中就改判为新功能',
    )
  }
  if (params?.promotion_type !== 'feature_variant' && similar) {
    problems.push('只有判为已有功能变体时才填相似标准功能编码')
  }
  const questions = Array.isArray(params?.questions) ? params.questions : []
  problems.push(
    ...piiProblems([
      ['资产名称', params?.name],
      ['标准功能描述', params?.statement],
      ['脱敏后的需求原文', params?.sanitized_text],
      ['给复核人的说明', params?.reply],
      ...acceptance.map((item, i) => [`验收标准第 ${i + 1} 条`, item]),
      ...questions.map((item, i) => [`待确认问题第 ${i + 1} 条`, item]),
    ]),
  )
  return problems
}

// ---------------------------------------------------------------- 闭环审核

/**
 * @param {object} params 提交工具入参
 * @param {{ round?: number }} [options] round：审核轮次，1 为初审
 */
export function validateClosureReview(params, { round = 1 } = {}) {
  const problems = []
  const summary =
    typeof params?.summary === 'string' ? params.summary.trim() : ''
  const maxSummary = getInt('closureReview.summaryMaxChars')
  if (!summary) problems.push('summary 不能为空')
  else if (summary.length > maxSummary) {
    problems.push(`summary 有 ${summary.length} 字，超过上限 ${maxSummary} 字`)
  }

  const issues = params?.issues
  if (!Array.isArray(issues)) {
    problems.push('issues 必须是数组')
    return problems
  }
  const firstPassMax = getInt('closureReview.firstPassMaxIssues')
  if (round <= 1 && issues.length > firstPassMax) {
    problems.push(
      `初审最多报 ${firstPassMax} 条问题，当前 ${issues.length} 条；同类请合并`,
    )
  }
  const dimensions = getList('closureReview.dimensions')
  const { min, max } = getRange('closureReview.suggestedAnswers')
  issues.forEach((issue, index) => {
    const label = `第 ${index + 1} 条问题`
    if (!isPlainObject(issue)) {
      problems.push(`${label}不是对象`)
      return
    }
    const title = String(
      issue.title ?? issue.summary ?? issue.name ?? '',
    ).trim()
    const dimension = String(issue.dimension ?? '').trim()
    const evidence = String(issue.evidence ?? '').trim()
    const suggestion = String(issue.suggestion ?? '').trim()
    if (!title) problems.push(`${label}缺少标题`)
    if (!dimensions.includes(dimension)) {
      problems.push(
        `${label}的维度「${dimension || '空'}」不在六个维度里：${dimensions.join('、')}`,
      )
    }
    if (!evidence) problems.push(`${label}缺少证据原文`)
    if (!suggestion) problems.push(`${label}缺少补齐建议`)
    const answers = Array.isArray(issue.suggested_answers)
      ? issue.suggested_answers
          .map((item) => String(item ?? '').trim())
          .filter(Boolean)
      : []
    if (answers.length < min || answers.length > max) {
      problems.push(
        `${label}的补齐答案要 ${min}~${max} 条，当前 ${answers.length} 条`,
      )
    }
    const ownWords = [
      ['标题', title],
      ['补齐建议', suggestion],
      ...answers.map((answer, i) => [`第 ${i + 1} 项答案`, answer]),
    ]
    for (const [field, text] of ownWords) {
      const hit = findWord(text, 'wordlists.jargon')
      if (hit)
        problems.push(`${label}的${field}里有技术黑话「${hit}」，请改成大白话`)
    }
  })
  return problems
}

// ---------------------------------------------------------------- 需求装配

const FEATURE_LAYERS = ['frontend', 'backend', 'both']
const FEATURE_ORIGINS = ['reuse', 'variant', 'greenfield']
const FEATURE_OPS = ['add', 'update', 'remove']
const FEATURE_PRIORITIES = ['P0', 'P1', 'P2']
const STEP_TYPES = [
  'process',
  'decision',
  'approval',
  'notification',
  'handoff',
]
const CLARIFY_EMPTY_FIELDS = [
  ['system_features', '功能清单'],
  ['matched_solution_codes', '命中的行业方案编码'],
  ['matched_module_codes', '命中的功能模块编码'],
  ['flows', '业务流程'],
  ['intents', '业务意图'],
]

function featureProblems(features, { endpoints, projectName }, problems) {
  const acceptanceRange = getRange('requirement.acceptanceCount')
  features.forEach((feat, index) => {
    const label = `第 ${index + 1} 个功能`
    if (!isPlainObject(feat)) {
      problems.push(`${label}不是对象`)
      return
    }
    const name = String(feat.name ?? '').trim()
    if (!name) {
      problems.push(`${label}缺少功能名称`)
      return
    }
    const op = String(feat.op ?? 'add')
      .trim()
      .toLowerCase()
    if (!FEATURE_OPS.includes(op)) {
      problems.push(
        `${label}「${name}」的 op 只能是 ${FEATURE_OPS.join(' / ')}`,
      )
      return
    }
    // 修改/移除只要求指向真实需求；指向是否存在由服务端查库复核。
    if (op !== 'add') {
      if (!isText(feat.target_code) && !isText(feat.target_name)) {
        problems.push(
          `${label}「${name}」标记为${op === 'update' ? '修改' : '移除'}，必须填项目里已有需求的编码或名称`,
        )
      }
      wordingProblems(
        `${label}「${name}」`,
        `${name} ${feat.description ?? ''}`,
        problems,
      )
      return
    }
    const origin = String(feat.origin ?? '')
      .trim()
      .toLowerCase()
    const layer = String(feat.layer ?? '')
      .trim()
      .toLowerCase()
    const priority = String(feat.priority ?? '')
      .trim()
      .toUpperCase()
    const terminal = String(feat.terminal ?? '').trim()
    const role = String(feat.role ?? '').trim()
    const page = String(feat.page ?? '').trim()
    const own = `${label}「${name}」`
    if (!FEATURE_ORIGINS.includes(origin)) {
      problems.push(`${own}的 origin 只能是 ${FEATURE_ORIGINS.join(' / ')}`)
    }
    if (!FEATURE_PRIORITIES.includes(priority)) {
      problems.push(
        `${own}的 priority 只能是 ${FEATURE_PRIORITIES.join(' / ')}`,
      )
    }
    if (!terminal) {
      problems.push(`${own}缺少使用端 terminal`)
    } else if (endpoints.length && !endpoints.includes(terminal)) {
      problems.push(
        `${own}的使用端「${terminal}」不在项目适用终端里：${endpoints.join('、')}`,
      )
    }
    if (!role) problems.push(`${own}缺少主要使用角色 role`)
    if (!FEATURE_LAYERS.includes(layer)) {
      problems.push(`${own}的 layer 只能是 ${FEATURE_LAYERS.join(' / ')}`)
    } else if (layer !== 'backend') {
      if (!page) {
        problems.push(`${own}是前端功能，必须填所属页面 page`)
      } else {
        const placeholders = [projectName, feat.module_l1, feat.module_l2]
          .map((item) => String(item ?? '').trim())
          .filter(Boolean)
        if (placeholders.includes(page)) {
          problems.push(
            `${own}的所属页面「${page}」只是项目名或模块名，请写到具体页面`,
          )
        }
      }
    }
    const acceptance = Array.isArray(feat.acceptance)
      ? feat.acceptance.filter(isText)
      : []
    if (
      origin === 'greenfield' &&
      (acceptance.length < acceptanceRange.min ||
        acceptance.length > acceptanceRange.max)
    ) {
      problems.push(
        `${own}是库外共创功能，验收标准要 ${acceptanceRange.min}~${acceptanceRange.max} 条，当前 ${acceptance.length} 条`,
      )
    }
    if (
      (origin === 'reuse' || origin === 'variant') &&
      !isText(feat.atom_code)
    ) {
      problems.push(
        `${own}判为${origin === 'reuse' ? '标准复用' : '变体'}，必须填命中的标准功能编码 atom_code；没有命中就改判为 greenfield`,
      )
    }
    wordingProblems(
      own,
      [name, feat.description, role, page, ...acceptance].join(' '),
      problems,
    )
  })
}

function flowProblems(flows, problems) {
  flows.forEach((flow, index) => {
    const label = `第 ${index + 1} 个流程`
    if (!isPlainObject(flow)) {
      problems.push(`${label}不是对象`)
      return
    }
    if (!isText(flow.title)) problems.push(`${label}缺少名称`)
    const steps = Array.isArray(flow.steps) ? flow.steps : []
    if (steps.length < 2) {
      problems.push(
        `${label}「${flow.title ?? ''}」至少要 2 个节点，当前 ${steps.length} 个`,
      )
    }
    steps.forEach((step, position) => {
      const stepLabel = `${label}的第 ${position + 1} 个节点`
      if (!isPlainObject(step) || !isText(step.label)) {
        problems.push(`${stepLabel}缺少名称`)
      } else if (step.step_type && !STEP_TYPES.includes(step.step_type)) {
        problems.push(
          `${stepLabel}的 step_type 只能是 ${STEP_TYPES.join(' / ')}`,
        )
      }
    })
  })
}

/**
 * @param {object} params 提交工具入参
 * @param {{ phase?: string, endpoints?: string[], clarifyRounds?: number, projectName?: string }} ctx
 *   phase：本轮阶段；endpoints：项目适用终端；clarifyRounds：此前已连续追问的轮数
 */
export function validateRequirementSubmission(params, ctx = {}) {
  const {
    phase = 'assemble',
    endpoints = [],
    clarifyRounds = 0,
    projectName = '',
    requireScopeCheck = false,
  } = ctx
  const problems = []
  const list = (key) => (Array.isArray(params?.[key]) ? params[key] : [])
  if (phase === 'clarify') {
    for (const [key, label] of CLARIFY_EMPTY_FIELDS) {
      if (list(key).length) problems.push(`澄清阶段不要提交${label}，只提问题`)
    }
    const maxRounds = getInt('requirement.maxConsecutiveClarifyRounds')
    if (clarifyRounds >= maxRounds) {
      problems.push(
        `已经连续追问 ${clarifyRounds} 轮，本轮必须给出装配结果，不能再只提问题`,
      )
    }
    questionProblems(list('questions'), problems)
    return problems
  }
  if (requireScopeCheck) {
    problems.push(
      '增量变更装配前必须先调用 inspect_project_scope 查询项目当前已纳入需求，避免重复提议或漏改',
    )
  }
  featureProblems(list('system_features'), { endpoints, projectName }, problems)
  flowProblems(list('flows'), problems)
  for (const question of list('questions')) {
    const text =
      typeof question === 'string'
        ? question
        : `${question?.question ?? ''} ${question?.why ?? ''}`
    wordingProblems('补充问题', text, problems)
  }
  return problems
}
