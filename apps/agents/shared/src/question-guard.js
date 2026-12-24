import { findCurrency, findWord, getList, getRange } from './guard-rules.js'

const isText = (value) => typeof value === 'string' && value.trim().length > 0

const isPlainObject = (value) =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

export function wordingProblems(label, text, problems) {
  const value = String(text ?? '')
  const currency = findCurrency(value)
  if (currency) {
    problems.push(
      `${label}里出现了货币金额「${currency}」，请改成不带金额的业务描述`,
    )
  }
  const jargon = findWord(value, 'wordlists.jargon')
  if (jargon) problems.push(`${label}里有技术黑话「${jargon}」，请改成大白话`)
}

export function questionProblems(questions, problems) {
  const { min, max } = getRange('requirement.questions')
  if (questions.length < min || questions.length > max) {
    problems.push(`澄清问题要 ${min}~${max} 条，当前 ${questions.length} 条`)
  }
  const optionRange = getRange('requirement.options')
  const titleRange = getRange('requirement.optionTitleChars')
  const vague = getList('wordlists.vagueOptions').map((word) =>
    word.toLowerCase(),
  )
  questions.forEach((raw, index) => {
    const label = `第 ${index + 1} 个问题`
    if (typeof raw === 'string') {
      if (!isText(raw)) problems.push(`${label}不能为空`)
      else wordingProblems(label, raw, problems)
      return
    }
    if (!isPlainObject(raw)) {
      problems.push(`${label}不是对象`)
      return
    }
    const question = String(raw.question ?? raw.text ?? '').trim()
    if (!question) problems.push(`${label}缺少问题内容`)
    if (!isText(raw.why)) problems.push(`${label}必须说明为什么要确认（why）`)
    wordingProblems(label, question, problems)
    const kind = String(raw.kind ?? '')
      .trim()
      .toLowerCase()
    if (kind && !['single', 'endpoints', 'tech_stack'].includes(kind))
      problems.push(`${label}的 kind 只能是 single / endpoints / tech_stack`)
    if (kind !== 'endpoints' && kind !== 'tech_stack') {
      const options = Array.isArray(raw.options) ? raw.options : []
      if (
        options.length < optionRange.min ||
        options.length > optionRange.max
      ) {
        problems.push(
          `${label}要给 ${optionRange.min}~${optionRange.max} 个选项，当前 ${options.length} 个`,
        )
      }
      options.forEach((option, position) => {
        const optionLabel = `${label}的第 ${position + 1} 个选项`
        if (!isPlainObject(option)) {
          problems.push(`${optionLabel}不是对象`)
          return
        }
        const title = String(option.label ?? '').trim()
        const value = String(option.value ?? '').trim()
        if (title.length < titleRange.min || title.length > titleRange.max) {
          problems.push(
            `${optionLabel}标题「${title}」要 ${titleRange.min}~${titleRange.max} 字`,
          )
        }
        if (!value) problems.push(`${optionLabel}缺少完整确认口径`)
        for (const text of [title, value]) {
          if (vague.includes(text.toLowerCase())) {
            problems.push(
              `${optionLabel}「${text}」是空泛说法，必须给出贴合当前业务的具体口径`,
            )
          }
        }
        wordingProblems(optionLabel, `${title} ${value}`, problems)
      })
    }
  })
}
