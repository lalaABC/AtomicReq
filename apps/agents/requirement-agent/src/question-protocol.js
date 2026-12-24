const DEFAULT_QUESTION_LIMITS = { maxQuestions: 10, maxOptions: 6 } // 后台硬规则允许范围

const REQUIREMENT_PHASES = new Set(['clarify', 'assemble'])

export const QUESTION_KINDS = new Set([
  'single',
  'multi',
  'endpoints',
  'tech_stack',
  'confirm',
  'number',
  'text',
  'fields',
  'table',
])
/** 不走普通 options 校验的题卡形态（endpoints/tech_stack/number/text/fields/table）。 */
export const STRUCTURED_QUESTION_KINDS = new Set([
  'endpoints',
  'tech_stack',
  'number',
  'text',
  'fields',
  'table',
])

/** 题卡的受控扩展字段：按 kind 只保留合法形态的附件数据。 */
function normalizeQuestionExtras(raw, kind) {
  const extras = {}
  if (kind === 'number' && typeof raw.unit === 'string' && raw.unit.trim()) {
    extras.unit = raw.unit.trim().slice(0, 12)
  }
  if (kind === 'table' && Array.isArray(raw.columns)) {
    const columns = raw.columns
      .map((column) => String(column ?? '').trim())
      .filter(Boolean)
      .slice(0, 8)
    if (columns.length) extras.columns = columns
  }
  if (kind === 'table' && Array.isArray(raw.rows)) {
    const rows = raw.rows
      .filter((row) => Array.isArray(row))
      .slice(0, 12)
      .map((row) => row.map((cell) => String(cell ?? '').trim()).slice(0, 8))
      .filter((row) => row.some(Boolean))
    if (rows.length) extras.rows = rows
  }
  if (kind === 'fields' && Array.isArray(raw.fields)) {
    const fields = raw.fields
      .filter(
        (field) => isPlainObject(field) && String(field.label ?? '').trim(),
      )
      .slice(0, 6)
      .map((field) => ({
        label: String(field.label).trim(),
        value: String(field.value ?? '').trim(),
      }))
    if (fields.length) extras.fields = fields
  }
  return extras
}

function isPlainObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function normalizeQuestionOption(raw) {
  if (typeof raw === 'string') {
    const text = raw.trim()
    return text ? { label: text, value: text, impact: '' } : null
  }
  if (!isPlainObject(raw)) return null
  let label = typeof raw.label === 'string' ? raw.label.trim() : ''
  let value = typeof raw.value === 'string' ? raw.value.trim() : ''
  if (!label && value) label = value
  if (!value && label) value = label
  if (!label && !value) return null
  const impact = typeof raw.impact === 'string' ? raw.impact.trim() : ''
  return { label, value, impact }
}

/** 规范化澄清问题数组，去重并保留到传入上限（调用方读后台硬规则）。 */
export function normalizeQuestions(rawQuestions, limits = {}) {
  if (!Array.isArray(rawQuestions)) return []
  const positiveLimit = (value, fallback) =>
    Math.max(1, Number(value) || fallback)
  const maxQuestions = positiveLimit(
    limits?.maxQuestions,
    DEFAULT_QUESTION_LIMITS.maxQuestions,
  )
  const maxOptions = positiveLimit(
    limits?.maxOptions,
    DEFAULT_QUESTION_LIMITS.maxOptions,
  )
  const result = []
  const seen = new Set()
  for (const raw of rawQuestions) {
    let item = null
    if (typeof raw === 'string') {
      const question = raw.trim()
      if (question) {
        item = { question, why: '', required: true, options: [] }
      }
    } else if (isPlainObject(raw)) {
      const question =
        typeof raw.question === 'string'
          ? raw.question.trim()
          : typeof raw.text === 'string'
            ? raw.text.trim()
            : ''
      if (question) {
        const why = typeof raw.why === 'string' ? raw.why.trim() : ''
        const required =
          raw.required === undefined ? true : Boolean(raw.required)
        const rawKind =
          typeof raw.kind === 'string' ? raw.kind.trim().toLowerCase() : ''
        const options = []
        const seenValues = new Set()
        if (Array.isArray(raw.options)) {
          for (const rawOption of raw.options) {
            const option = normalizeQuestionOption(rawOption)
            if (!option || seenValues.has(option.value)) continue
            seenValues.add(option.value)
            options.push(option)
            if (options.length >= maxOptions) break
          }
        }
        item = { question, why, required, options }
        if (QUESTION_KINDS.has(rawKind) && rawKind !== 'single') {
          item.kind = rawKind
        }
        Object.assign(item, normalizeQuestionExtras(raw, rawKind))
      }
    }
    if (!item || seen.has(item.question)) continue
    seen.add(item.question)
    result.push(item)
    if (result.length >= maxQuestions) break
  }
  return result
}

/**
 * 解析本轮阶段：优先采用模型显式返回的 clarify/assemble；
 * 未显式返回时，无 features/intents/solutions/modules 且存在 required 问题则判 clarify，否则 assemble。
 */
export function resolveRequirementPhase(raw, normalizedQuestions = []) {
  if (typeof raw?.phase === 'string') {
    const candidate = raw.phase.trim().toLowerCase()
    if (REQUIREMENT_PHASES.has(candidate)) return candidate
  }
  const hasFeatures =
    Array.isArray(raw?.system_features) && raw.system_features.length > 0
  const hasIntents = Array.isArray(raw?.intents) && raw.intents.length > 0
  const hasSolutions =
    Array.isArray(raw?.matched_solution_codes) &&
    raw.matched_solution_codes.length > 0
  const hasModules =
    Array.isArray(raw?.matched_module_codes) &&
    raw.matched_module_codes.length > 0
  const hasRequiredQuestions = normalizedQuestions.some((item) => item.required)
  if (
    !hasFeatures &&
    !hasIntents &&
    !hasSolutions &&
    !hasModules &&
    hasRequiredQuestions
  ) {
    return 'clarify'
  }
  return 'assemble'
}

/** 规范化模型提交的需求装配结果，确保 phase、questions 与空清单在 clarify 阶段合法落库。 */
export function normalizeRequirementResult(raw, limits = {}) {
  const source = isPlainObject(raw) ? raw : {}
  const questions = normalizeQuestions(source.questions, limits)
  const phase = resolveRequirementPhase(source, questions)
  return {
    ...source,
    phase,
    questions,
    matched_solution_codes: Array.isArray(source.matched_solution_codes)
      ? source.matched_solution_codes
      : [],
    matched_module_codes: Array.isArray(source.matched_module_codes)
      ? source.matched_module_codes
      : [],
    system_features: Array.isArray(source.system_features)
      ? source.system_features
      : [],
    flows: Array.isArray(source.flows) ? source.flows : [],
    intents: Array.isArray(source.intents) ? source.intents : [],
    memory_proposals: (Array.isArray(source.memory_proposals)
      ? source.memory_proposals
      : []
    )
      .filter(
        (item) => item && typeof item === 'object' && !Array.isArray(item),
      )
      .slice(0, 8),
  }
}
