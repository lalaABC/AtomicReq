/**
 * 智能体硬规则阈值与词表（单一事实源）。
 *
 * 默认值在 shared/guard-rules.default.json（与 Python 端 guard_rules.py 共用），
 * 后台「智能体中心 → 硬规则」保存的覆盖值在 AI_CONFIG_DIR/guard-rules.json。
 * 每次调用都重新读盘：后台改完，下一次运行即生效。
 */
import fs from 'node:fs'
import path from 'node:path'
import { AGENT_DIR, AI_CONFIG_DIR } from './config.js'

const DEFAULT_PATH = path.join(AGENT_DIR, 'shared', 'guard-rules.default.json')
const OVERRIDE_PATH = path.join(AI_CONFIG_DIR, 'guard-rules.json')

export function loadGuardRules() {
  const { values } = JSON.parse(fs.readFileSync(DEFAULT_PATH, 'utf8'))
  const merged = { ...values }
  try {
    const overrides = JSON.parse(fs.readFileSync(OVERRIDE_PATH, 'utf8'))
    for (const [key, value] of Object.entries(overrides)) {
      if (Object.hasOwn(values, key)) merged[key] = value
    }
  } catch {
    // 覆盖文件缺失或损坏时按默认值运行，不让智能体起不来。
  }
  return merged
}

export function getInt(key) {
  const value = loadGuardRules()[key]
  if (!Number.isInteger(value)) {
    throw new Error(`硬规则配置项 ${key} 不是整数`)
  }
  return value
}

export function getIntOrFallback(key, fallback) {
  try {
    const value = loadGuardRules()[key]
    return Number.isInteger(value) ? value : fallback
  } catch {
    return fallback
  }
}

export function getRange(key) {
  const value = loadGuardRules()[key]
  if (!Number.isInteger(value?.min) || !Number.isInteger(value?.max)) {
    throw new Error(`硬规则配置项 ${key} 不是范围`)
  }
  return { min: value.min, max: value.max }
}

/** 需求装配问题归一化的上限：直接读后台硬规则配置。 */
export function getQuestionLimits() {
  return {
    maxQuestions: getRange('requirement.questions').max,
    maxOptions: getRange('requirement.options').max,
  }
}

export function getList(key) {
  const value = loadGuardRules()[key]
  if (!Array.isArray(value)) {
    throw new Error(`硬规则配置项 ${key} 不是词表`)
  }
  return value.map(String)
}

// 「数字 + 元/万元/块钱」；排除「3单元」「5元件」这类误报。
const AMOUNT_RE =
  /(?<![\d.])\d[\d,]*(?:\.\d+)?\s*(?:万元|块钱|元)(?![素组件数据])/

/** 返回文本里第一处货币金额或货币禁用词；没有则 null。 */
export function findCurrency(text) {
  const value = String(text ?? '')
  const match = value.match(AMOUNT_RE)
  return match ? match[0] : findWord(value, 'wordlists.currency')
}

/** 返回文本里第一个命中的词表词（不区分大小写）；没有则 null。 */
export function findWord(text, key) {
  const lowered = String(text).toLowerCase()
  for (const word of getList(key)) {
    const target = word.toLowerCase()
    // 纯英文词按字母边界匹配，避免 "API" 误伤 "capital"
    const hit = /^[a-z]+$/.test(target)
      ? new RegExp(`(?<![a-z])${target}(?![a-z])`).test(lowered)
      : lowered.includes(target)
    if (hit) return word
  }
  return null
}

const span = (r) => `${r.min}~${r.max}`

const SECTIONS = {
  'estimate-agent': (r) => [
    `- 单条功能五个岗位合计工时必须在 ${span(r['estimate.featureHours'])} 小时之间`,
  ],
  'growth-agent': (r) => [
    `- 每条候选资产至少写 ${r['growth.acceptanceMinCount']} 条验收标准`,
    '- 任何字段都不得出现手机号、身份证号、邮箱、银行卡号',
  ],
  'requirement-agent': (r) => [
    `- 澄清阶段每轮提 ${span(r['requirement.questions'])} 个问题，每个问题给 ${span(r['requirement.options'])} 个选项`,
    '- 问题可带 kind：multi（多选）/ endpoints（多选适用终端）/ tech_stack（三段技术栈）/ confirm（是 否两键）/ number（数字+unit 单位）/ text（原文照抄）/ fields（项目信息短字段）/ table（columns+rows 表格）；endpoints、tech_stack、fields 的答案会写回项目属性；其余问题不填 kind',
    `- 选项标题 ${span(r['requirement.optionTitleChars'])} 字，且不得是空泛说法：${r['wordlists.vagueOptions'].join('、')}`,
    `- 连续追问最多 ${r['requirement.maxConsecutiveClarifyRounds']} 轮，之后必须进入装配`,
    `- 库外共创功能写 ${span(r['requirement.acceptanceCount'])} 条验收标准`,
    `- 功能名称、描述、验收标准里禁止出现货币金额：${r['wordlists.currency'].join('、')}，以及「数字+元/万元/块钱」`,
    `- 禁止技术黑话：${r['wordlists.jargon'].join('、')}`,
  ],
  'requirement-document-agent': (r) => [
    `- 五列表「异常与验收」单元格不超过 ${r['document.acceptanceCellMaxChars']} 字`,
    `- 单个段落或要点不超过 ${r['document.paragraphMaxChars']} 字，每条要点最多 ${r['document.bulletMaxSentences']} 句`,
    `- 每张业务域表下方「关键边界」「走查与待确认」各 ${span(r['document.domainPoints'])} 条`,
    `- 客户版正文不得出现 FR/AC/TBD/NFR 编号、「标准复用/定制开发」等内部说法和技术黑话：${r['wordlists.jargon'].join('、')}`,
  ],
  'closure-review-agent': (r) => [
    `- summary 不超过 ${r['closureReview.summaryMaxChars']} 字`,
    `- 初审最多提 ${r['closureReview.firstPassMaxIssues']} 条问题`,
    `- 每个问题给 ${span(r['closureReview.suggestedAnswers'])} 条建议答案`,
    `- dimension 只能取：${r['closureReview.dimensions'].join('、')}`,
    `- 禁止技术黑话：${r['wordlists.jargon'].join('、')}`,
  ],
  'prototype-agent': (r) => [
    `- 每页 ${span(r['prototype.dataRegions'])} 个语义锚点 data-region`,
    `- 页面可见文字与属性里禁止出现万金油假数据：${r['wordlists.fakeData'].join('、')}`,
  ],
  'prototype-mobile-agent': (r) => [
    `- 每页 ${span(r['prototype.dataRegions'])} 个语义锚点 data-region`,
    `- 页面可见文字与属性里禁止出现万金油假数据：${r['wordlists.fakeData'].join('、')}`,
  ],
  'prototype-admin-agent': (r) => [
    `- 每页 ${span(r['prototype.dataRegions'])} 个语义锚点 data-region`,
    `- 数据表格建议 ${span(r['prototype.tableRows'])} 行，末列操作最多 ${r['prototype.maxRowActions']} 个`,
    `- 页面可见文字与属性里禁止出现万金油假数据：${r['wordlists.fakeData'].join('、')}`,
  ],
  'prototype-screen-agent': (r) => [
    `- 每页 ${span(r['prototype.dataRegions'])} 个语义锚点 data-region`,
    `- 页面可见文字与属性里禁止出现万金油假数据：${r['wordlists.fakeData'].join('、')}`,
  ],
}

/** 拼出注入系统提示词的「当前生效的硬规则」块；该智能体没有硬规则时返回空串。 */
export function buildGuardRulesContext(agentId) {
  const build = SECTIONS[agentId]
  if (!build) return ''
  const lines = build(loadGuardRules())
  return `\n\n## 当前生效的硬规则（程序按同一份配置校验）\n\n${lines.join('\n')}\n\n违反任意一条都会被退回并要求重写，不要自行放宽；数值与词表以本节为准。`
}
