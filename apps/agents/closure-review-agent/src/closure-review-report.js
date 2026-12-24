/**
 * 闭环审核的报告结构与安全错误归类（2.0 容错版）。
 *
 * 只处理模型返回的 verdict/issues 契约与对外错误文案，不创建会话、不碰 SDK。
 * 所有对外错误都归类成安全中文，绝不回传 provider 原文、密钥、URL 或堆栈。
 *
 * 2.0 变化：小格式瑕疵不再整份拒绝——severity 同义词映射、requirement id 按
 * id -> code -> name 智能映射、缺失字段兜底、无法定位的引用剔除后降级为项目级
 * 问题；每条问题附带稳定指纹（fingerprint）供「豁免此项」与跨轮对齐。
 */

import { createHash } from 'node:crypto'
import { isPlainObject } from './closure-review-common.js'

export const MAX_ISSUES = 50
export const MAX_SUGGESTED_ANSWERS = 4
export const MAX_SUGGESTED_ANSWER_CHARS = 140
export const FINGERPRINT_LENGTH = 12

const VERDICTS = new Set(['closed', 'gaps', 'insufficient'])
const SEVERITIES = new Set(['blocker', 'clarify', 'suggestion'])

const SEVERITY_ALIASES = {
  critical: 'blocker',
  error: 'blocker',
  high: 'blocker',
  question: 'clarify',
  confirm: 'clarify',
  pending: 'clarify',
  info: 'suggestion',
  minor: 'suggestion',
  low: 'suggestion',
}

const VERDICT_ALIASES = [
  ['closed', 'closed'],
  ['close', 'closed'],
  ['pass', 'closed'],
  ['passed', 'closed'],
  ['通过', 'closed'],
  ['闭环', 'closed'],
  ['gaps', 'gaps'],
  ['gap', 'gaps'],
  ['fail', 'gaps'],
  ['缺口', 'gaps'],
  ['insufficient', 'insufficient'],
  ['信息不足', 'insufficient'],
]

/** 把 provider/SDK 的原始错误归类成安全中文。 */
export function safeModelError(raw) {
  const text = String(raw ?? '').toLowerCase()
  if (!text.trim()) return '模型审核失败，请稍后重试'
  if (
    /截断|max_tokens|maximum context|context length|length limit/.test(text)
  ) {
    return '模型输出超过上限（截断），请缩小审核范围后重试'
  }
  if (/超时|timeout|timed out|etimedout/.test(text)) {
    return '模型响应超时，请稍后重试'
  }
  if (
    /insufficient[_\s-]*balance|insufficient[_\s-]*quota|\b402\b|payment required|余额不足|欠费/.test(
      text,
    )
  ) {
    return '模型账户余额不足，请充值或在 Agent 配置中更换模型'
  }
  if (
    /no api key|api key|credential|unauthorized|\b401\b|authentication|invalid.*key/.test(
      text,
    )
  ) {
    return '模型凭据无效或不可用，请检查 Agent 配置'
  }
  if (/429|rate limit|quota|too many requests/.test(text)) {
    return '模型服务限流，请稍后重试'
  }
  if (
    /\b5\d\d\b|internal server|bad gateway|service unavailable|overloaded/.test(
      text,
    )
  ) {
    return '模型服务暂时不可用，请稍后重试'
  }
  if (/econnrefused|enotfound|fetch failed|network|socket hang up/.test(text)) {
    return '无法连接模型服务，请检查网络或配置'
  }
  if (/abort|中断|cancel/.test(text)) {
    return '模型运行被中断，请重试'
  }
  if (/未调用|no tool|did not call/.test(text)) {
    return '模型未调用审核工具，未形成审核结论'
  }
  return '模型审核失败，请稍后重试'
}

function cleanText(value, limit) {
  if (typeof value !== 'string') return ''
  const text = value.trim()
  return text ? text.slice(0, limit) : ''
}

function norm(value) {
  return String(value ?? '')
    .trim()
    .toLowerCase()
}

function normTopic(value) {
  return norm(value).replace(
    /[\s，。；：、「」『』（）【】[\](),.;:!?'"\-—_/\\]+/g,
    '',
  )
}

/** 稳定问题指纹：维度 + 排序后的需求集合 + 清洗后主题（与 Python 端一致）。 */
export function issueFingerprint(dimension, requirementIds, title) {
  const payload = `${norm(dimension)}|${[...new Set(requirementIds)].sort().join(',')}|${normTopic(title)}`
  return createHash('sha256')
    .update(payload, 'utf8')
    .digest('hex')
    .slice(0, FINGERPRINT_LENGTH)
}

export function normalizeVerdictWord(raw) {
  const value = norm(raw)
  if (VERDICTS.has(value)) return value
  for (const [token, mapped] of VERDICT_ALIASES) {
    if (value.includes(token)) return mapped
  }
  return null
}

function normalizeSeverity(raw) {
  const value = norm(raw)
  if (SEVERITIES.has(value)) return value
  return SEVERITY_ALIASES[value] ?? 'suggestion'
}

/**
 * 构造需求智能映射表：真实 id、code、name 三个键都指向真实 id。
 * requirements: [{ id, code, name }]
 */
export function buildRequirementLookup(requirements) {
  const table = new Map()
  for (const row of requirements || []) {
    if (!isPlainObject(row)) continue
    const realId = String(row.id ?? '').trim()
    if (!realId) continue
    if (!table.has(realId)) table.set(realId, realId)
    for (const key of ['code', 'name']) {
      const value = String(row[key] ?? '').trim()
      if (value && !table.has(value.toLowerCase())) {
        table.set(value.toLowerCase(), realId)
      }
    }
  }
  return table
}

function resolveRequirementId(raw, table) {
  if (typeof raw === 'number' && Number.isFinite(raw)) raw = String(raw)
  if (typeof raw !== 'string') return null
  const value = raw.trim()
  if (!value) return null
  return table.get(value) ?? table.get(value.toLowerCase()) ?? null
}

function normalizeSuggestedAnswers(raw) {
  if (!Array.isArray(raw)) return []
  const answers = []
  const seen = new Set()
  for (const item of raw) {
    if (typeof item !== 'string') continue
    const text = item.trim().slice(0, MAX_SUGGESTED_ANSWER_CHARS).trim()
    if (!text || seen.has(text)) continue
    seen.add(text)
    answers.push(text)
    if (answers.length >= MAX_SUGGESTED_ANSWERS) break
  }
  return answers
}

/** 单条问题容错归一化；连标题都没有的条目剔除（返回 null）。 */
export function normalizeIssue(raw, table) {
  if (!isPlainObject(raw)) return null
  const title =
    cleanText(raw.title, 300) || cleanText(raw.summary ?? raw.name, 300)
  if (!title) return null
  const dimension = cleanText(raw.dimension, 120) || '未分类维度'
  const severity = normalizeSeverity(raw.severity)
  const rawIds = Array.isArray(raw.requirement_ids)
    ? raw.requirement_ids
    : typeof raw.requirement_ids === 'string'
      ? [raw.requirement_ids]
      : []
  const requirementIds = []
  for (const item of rawIds) {
    const resolved = resolveRequirementId(item, table)
    if (resolved && !requirementIds.includes(resolved))
      requirementIds.push(resolved)
  }
  const issue = {
    title,
    dimension,
    severity,
    requirement_ids: requirementIds,
    evidence: cleanText(raw.evidence, 2000) || '模型未提供证据原文。',
    suggestion:
      cleanText(raw.suggestion, 2000) ||
      '请结合需求上下文补充该缺口的处理口径。',
    suggested_answers: normalizeSuggestedAnswers(raw.suggested_answers),
  }
  issue.fingerprint = issueFingerprint(dimension, requirementIds, title)
  return issue
}

function hasOpenRequiredQuestion(scope) {
  const questions = Array.isArray(scope?.confirmation_questions)
    ? scope.confirmation_questions
    : []
  return questions.some(
    (question) =>
      isPlainObject(question) &&
      Boolean(question.required) &&
      question.status === 'open',
  )
}

/**
 * 校验并归一化模型返回的结构化结论（2.0 契约）。
 *
 * 结构性失败仍拒绝：非对象、verdict 完全无法映射、summary 空、issues 不是数组
 * 或超过上限。其余瑕疵逐条自愈；豁免过滤后无阻断问题时 verdict 对齐为 closed，
 * 复审第 3 轮起 clarify 不再阻断（自动降级 suggestion）。
 */
export function validateReviewData(raw, lookup, options = {}) {
  const table = lookup instanceof Map ? lookup : buildRequirementLookup(lookup)
  if (!isPlainObject(raw)) {
    return { ok: false, error: '模型返回的审核结果不是对象' }
  }

  const verdict = normalizeVerdictWord(raw.verdict)
  if (!verdict) {
    return { ok: false, error: '模型返回的 verdict 不合法' }
  }
  const summary = cleanText(raw.summary, 8000)
  if (!summary) {
    return { ok: false, error: '模型返回的 summary 为空' }
  }
  if (!Array.isArray(raw.issues)) {
    return { ok: false, error: '模型返回的 issues 不是数组' }
  }
  if (raw.issues.length > MAX_ISSUES) {
    return {
      ok: false,
      error: `模型返回的问题条目超过上限（${MAX_ISSUES} 条）`,
    }
  }

  const issues = []
  const seen = new Set()
  for (const row of raw.issues) {
    const issue = normalizeIssue(row, table)
    if (!issue || seen.has(issue.fingerprint)) continue
    seen.add(issue.fingerprint)
    issues.push(issue)
  }

  const round = Number(options.round) >= 3 ? Number(options.round) : 1
  if (round >= 3) {
    // 严格收敛：clarify 不再阻断闭环，就地降级为 suggestion。
    for (const issue of issues) {
      if (issue.severity === 'clarify') issue.severity = 'suggestion'
    }
  }
  const blocking = issues.filter((issue) => issue.severity !== 'suggestion')
  const hasKnownIssues = Boolean(options.knownIssueCount)
  const openQuestion = hasOpenRequiredQuestion(options.scope)

  let finalVerdict
  // 服务端确定性硬伤（knownIssueCount）与 blocker/clarify 同样参与阻断判断，
  // 保证「模型不重复罗列已知硬伤」时结论不会被误归一化为 closed。
  if (blocking.length === 0 && !openQuestion && !hasKnownIssues) {
    finalVerdict = 'closed'
  } else if (verdict === 'insufficient') {
    finalVerdict = 'insufficient'
  } else {
    finalVerdict = 'gaps'
  }

  const finalSummary =
    finalVerdict === verdict
      ? summary
      : verdict === 'closed'
        ? '系统预检发现方案还有必须补齐的缺口，结论为有缺口（见问题清单），补齐后再重新发起闭环审核。'
        : '已生效豁免覆盖了模型报出的缺口，且无其余阻断问题，系统终判为闭环（可交付）。'

  if (finalVerdict === 'closed' && options.truncated) {
    return {
      ok: false,
      error:
        '审核快照包含被截断的业务字段，不能判定为 closed，请缩小审核范围或补全数据后重试',
    }
  }
  return {
    ok: true,
    data: { verdict: finalVerdict, summary: finalSummary, issues },
  }
}
