/**
 * 客户版（audience === 'customer'）受限内容检查：内部研发用语、内部编号、
 * 权限码、敏感信息、正文编号、内部视角说法与技术黑话，统一在这里拦截。
 * 同时提供 FR/AC/TBD/NFR 编号识别，供主校验流程复用。
 */

import { findWord } from '../../shared/src/guard-rules.js'

const IDENTIFIER_RE = /(?<![A-Za-z0-9])(?:NFR|FR|AC|TBD)-[a-zA-Z0-9_-]+/gi
const INTERNAL_VIEW = ['标准复用', '定制开发', '定制改造']
const INTERNAL_TERM_RE =
  /内部评审|内部权限|权限码|五岗位|客户原话|原始对话|原始文本|内部字段|模型日志|候选编号|original_text|raw_text|权限标识|测试步骤/i
const INTERNAL_CODE_RE =
  /(?:ASM|ATOM|REQ|CAP|FL|RL|PROC|RULE|ATM)-[a-z0-9_-]+|(?:preq|prj|run|cand|prt|prun|av|atm|bas|prev)_[a-z0-9]+|[a-z]{1,15}_[a-f0-9]{16,32}/i
const PERMISSION_CODE_RE =
  /(?<![A-Za-z0-9_.-])[a-z][a-z0-9_.-]*:[a-z][a-z0-9_.:-]*/
// 凭据只认明确赋值或已知令牌格式，避免把「密码登录」「修改密码」等业务短语当成秘密。
const SENSITIVE_RULES = [
  [
    '联系方式或证件信息',
    /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\d{17}[\dXx](?!\d)/i,
  ],
  [
    '登录凭据',
    /(?:Bearer\s+)[A-Za-z0-9._~-]+|(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{20,})|(?:密码|口令|密钥|令牌|Secret|Token|API\s*Key|Pass\w+)\s*(?:[:：]\s*(?![，,；;。\s\u4e00-\u9fff])[^，,；;。\s]{5,}|[=＝]\s*[^，,；;。\s]{5,})/i,
  ],
  [
    '内网地址',
    /localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}/i,
  ],
]

function findSensitive(text) {
  for (const [label, pattern] of SENSITIVE_RULES) {
    if (pattern.test(text)) return label
  }
  return ''
}

export function findIdentifiers(text) {
  return String(text || '').match(IDENTIFIER_RE) || []
}

function bodyTextWithoutFeatureCol(draft) {
  const parts = [draft.title, draft.subtitle]
  for (const section of draft.sections || []) {
    for (const block of section.blocks || []) {
      if (block.type === 'table') {
        parts.push(...(block.headers || []))
        for (const row of block.rows || []) parts.push(...row.slice(1))
      } else if (block.type === 'bullets') {
        parts.push(...(block.items || []))
      } else if (typeof block.text === 'string') {
        parts.push(block.text)
      }
    }
  }
  for (const conflict of draft.conflicts || []) {
    if (typeof conflict?.question === 'string') parts.push(conflict.question)
  }
  return parts.join('\n')
}

/**
 * 客户版专属受限内容检查，命中的问题原地追加进 problems。
 *
 * @param {string} modelText 草稿全部字符串拼接成的正文
 * @param {object} data submit_requirement_document 工具入参
 * @param {string[]} problems 中文问题数组
 */
export function checkCustomerRestrictions(modelText, data, problems) {
  if (INTERNAL_TERM_RE.test(modelText)) {
    problems.push(
      '客户版含内部研发用语或过程说明等受限内容，请仅保留对客业务事实',
    )
  }
  if (INTERNAL_CODE_RE.test(modelText)) {
    problems.push('客户版含内部编号或系统标识等受限内容，请删除并改用业务名称')
  }
  if (PERMISSION_CODE_RE.test(modelText)) {
    problems.push(
      '客户版含权限码等受限内容，请改用业务人员能看懂的角色和操作权限说明',
    )
  }
  const sensitive = findSensitive(modelText)
  if (sensitive) {
    problems.push(
      `客户版含受限内容：检测到${sensitive}。请删除具体值并仅保留可对客业务事实`,
    )
  }
  const body = bodyTextWithoutFeatureCol(data)
  if (findIdentifiers(body).length > 0) {
    problems.push(
      '客户版正文（除五列表首列外）不得出现 FR/AC/TBD/NFR 等编号，请改用业务语言',
    )
  }
  for (const word of INTERNAL_VIEW) {
    if (body.includes(word)) {
      problems.push(`客户版不要出现「${word}」等内部研发视角说法`)
    }
  }
  const jargon = findWord(body, 'wordlists.jargon')
  if (jargon) {
    problems.push(`客户版正文有技术黑话「${jargon}」，请改成业务语言`)
  }
}
