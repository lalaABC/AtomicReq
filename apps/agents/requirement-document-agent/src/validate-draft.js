/**
 * Node 侧需求文档草稿预校验：与 Python `ai_document_validation.py` /
 * `ai_document_writing_rules.py` 共用 `guard-rules.js` 阈值和词表，
 * 在工具调用阶段直接打回不合规草稿让模型原地重写，减少 Python 整轮重试。
 */

import { getInt, getRange } from '../../shared/src/guard-rules.js'
import {
  checkCustomerRestrictions,
  findIdentifiers,
} from './customer-restrictions.js'

const VERSION_TAG_RE =
  /初稿|草稿|定稿|终稿|正式版|交付版|评审版|版本|[VvRr]\d+(?:\.\d+)*|第[一二三四五六七八九十\d]+版/
const SYSTEM_HEADING_RE =
  /版本修订记录|页面清单|验收明细|待确认清单|追踪矩阵|工时|流程图/
const STRENGTH_TAG_RE =
  /[(（【「『](?:必须|建议|可选)[)）】」』]|^\s*(?:必须|建议|可选)\s*[:：]/
const INTRO_SUBSECTIONS = ['1.1', '1.2', '1.3', '1.4']
const DOMAIN_HEADINGS = ['业务联动', '关键边界', '走查与待确认']
const SENTENCE_END_RE = /[。！？!?]/g
const DEFAULT_SCOPE_HEADERS = [
  '编号',
  '名称',
  '需求描述',
  '业务规则',
  '异常与验收',
]
const FORBIDDEN_RE =
  // biome-ignore lint/suspicious/noControlCharactersInRegex: 这里就是要把控制字符当禁用内容拦下
  /[￥¥]|人民币|报价单|合同总价|工时单价|\d+(?:\.\d+)?\s*(?:元\/人天|人天|工时|[hd]\b)|(?:总工时|工时|岗位投入).{0,10}\d+(?:\.\d+)?\s*(?:小时|天)|客户已签字|已批准锁版|已通过验收|确认验收通过|(?<![A-Za-z])P[012]\b|https?:\/\/|<[/!]?[a-zA-Z][^>]*>|\x60{3}|(?:^|\n)\s*#{1,6}\s|[\x00-\x08\x0b-\x1f]/i
const METRIC_RE =
  /(?<![\d.])-?\d+(?:\.\d+)?\s*(?:%|％|毫秒|ms|秒钟?|分钟|小时|天|个月|年|周|字节|字符|像素|千米|公里|米|元|GB|MB|KB|TB|px|QPS|TPS)/gi
const CN_DIGIT = {
  零: '0',
  一: '1',
  二: '2',
  两: '2',
  三: '3',
  四: '4',
  五: '5',
  六: '6',
  七: '7',
  八: '8',
  九: '9',
}
const CN_METRIC_RE =
  /(?<![一二两三四五六七八九十])([一二两三四五六七八九])\s*(毫秒|秒钟?|分钟|小时|天|个月|年|周|字节|字符|像素|千米|公里|米|元)/g

const isText = (value) => typeof value === 'string' && value.trim().length > 0

function allStrings(value, out = []) {
  if (typeof value === 'string') out.push(value)
  else if (Array.isArray(value)) {
    value.forEach((v) => {
      allStrings(v, out)
    })
  } else if (value && typeof value === 'object') {
    Object.values(value).forEach((v) => {
      allStrings(v, out)
    })
  }
  return out
}

function collectMetrics(value) {
  const found = new Set()
  const norm = (s) =>
    s.toLowerCase().replace(/\s+/g, '').replace('％', '%').replace('秒钟', '秒')
  for (const line of allStrings(value)) {
    for (const token of line.match(METRIC_RE) || []) found.add(norm(token))
    for (const m of line.matchAll(CN_METRIC_RE)) {
      found.add(norm(`${CN_DIGIT[m[1]] || m[1]}${m[2]}`))
    }
  }
  return found
}

function arraysEqual(a, b) {
  return (
    Array.isArray(a) &&
    Array.isArray(b) &&
    a.length === b.length &&
    a.every((v, idx) => v === b[idx])
  )
}

function validateScopeSection(scopeSection, payload, problems) {
  const features = Array.isArray(payload.requirements)
    ? payload.requirements
    : []
  const headersExpected =
    payload.template?.scope_headers || DEFAULT_SCOPE_HEADERS
  const groups = new Map()
  for (const feat of features) {
    if (!groups.has(feat.group)) groups.set(feat.group, [])
    groups.get(feat.group).push(feat)
  }

  const byCode = new Map()
  for (const block of scopeSection.blocks || []) {
    if (block.type !== 'table') continue
    if (
      !Array.isArray(block.rows) ||
      block.rows.some((row) => !Array.isArray(row) || row.length !== 5)
    ) {
      problems.push('第 4 章功能表必须固定 5 列')
      return
    }
    if (!arraysEqual(block.headers, headersExpected)) {
      problems.push(
        `第 4 章表头必须与输入五列逐字一致：${headersExpected.join('、')}`,
      )
      return
    }
    for (const row of block.rows) {
      if (byCode.has(row[0])) {
        problems.push(`第 4 章功能编号 ${row[0]} 重复出现`)
        return
      }
      byCode.set(row[0], row)
    }
  }

  if (
    byCode.size !== features.length ||
    features.some((f) => !byCode.has(f.code))
  ) {
    problems.push(
      '第 4 章功能表需完整覆盖输入清单中的所有功能编号，不缺项不多项',
    )
    return
  }

  const allFeatureNames = new Set(features.map((f) => f.name))
  const maxCell = getInt('document.acceptanceCellMaxChars', 220)
  for (const feat of features) {
    const row = byCode.get(feat.code)
    if (row[1] !== feat.name && allFeatureNames.has(row[1])) {
      problems.push(`${feat.code} 的名称与另一条功能串行，请按原编号核对`)
      return
    }
    const refs = findIdentifiers(row.slice(2).join(' '))
    const allowed = new Set([
      ...(feat.acceptance_ids || []),
      ...(feat.pending_id ? [feat.pending_id] : []),
    ])
    if (
      refs.some((r) => !allowed.has(r)) ||
      refs.length !== new Set(refs).size
    ) {
      problems.push(
        `${feat.code} 表格单元格存在无效或重复编号引用，关联编号由系统追加`,
      )
      return
    }
    if (String(row[4] || '').length > maxCell) {
      problems.push(
        `${feat.code} 的「异常与验收」超过 ${maxCell} 字上限，请精简为业务边界要点`,
      )
      return
    }
  }

  // 与 Python _group_blocks + domain_points 对齐：按业务域归集表下子区块
  const order = new Map()
  for (const feat of features) order.set(feat.code, feat.group)
  const domainBody = new Map()
  for (const g of groups.keys()) domainBody.set(g, [])
  let seenTable = false
  let current = ''
  for (const block of scopeSection.blocks || []) {
    if (block.type === 'table') {
      seenTable = true
      const domains = new Set(
        block.rows.map((r) => order.get(r[0])).filter(Boolean),
      )
      current = domains.size === 1 ? [...domains][0] : ''
      continue
    }
    if (block.type === 'heading') {
      const domain = [...groups.keys()].find((g) => block.text.includes(g))
      if (domain) {
        current = domain
        if (block.text.replace(/^[\d.、\s]+/, '') === domain) continue
      }
    }
    if ((seenTable || current) && current && domainBody.has(current)) {
      domainBody.get(current).push(block)
    }
  }

  const dpRange = getRange('document.domainPoints', 2, 3)
  for (const group of groups.keys()) {
    const blocks = domainBody.get(group) || []
    const found = new Map()
    blocks.forEach((blk, idx) => {
      if (blk.type !== 'heading') return
      const name = DOMAIN_HEADINGS.find((n) => blk.text.includes(n))
      if (!name || found.has(name)) return
      const next = blocks[idx + 1]
      found.set(
        name,
        next?.type === 'bullets' && Array.isArray(next.items) ? next.items : [],
      )
    })
    const missing = DOMAIN_HEADINGS.filter((n) => !found.has(n))
    if (missing.length) {
      problems.push(
        `业务域「${group}」表下缺少「${missing.join('」「')}」小标题，三块必备`,
      )
      return
    }
    for (const name of DOMAIN_HEADINGS.slice(1)) {
      const items = found.get(name) || []
      if (items.length < dpRange.min || items.length > dpRange.max) {
        problems.push(
          `业务域「${group}」的「${name}」需写 ${dpRange.min}~${dpRange.max} 条要点，当前 ${items.length} 条`,
        )
        return
      }
    }
  }
}

/**
 * 校验文档草稿结构体与关键写作规则；返回中文问题数组（空数组表示通过）。
 *
 * @param {object} data submit_requirement_document 工具入参
 * @param {object} payload 生成文档输入载荷
 * @returns {string[]}
 */
export function validateDocumentDraft(data, payload) {
  const problems = []
  if (!data || typeof data !== 'object') {
    return ['提交参数必须是对象']
  }
  if (!isText(data.title)) problems.push('文档 title 不能为空')
  if (!isText(data.subtitle)) problems.push('文档 subtitle 不能为空')
  else if (VERSION_TAG_RE.test(data.subtitle)) {
    problems.push(
      '副标题不要写版本或阶段标签，系统会在开篇自动插入版本修订记录',
    )
  }
  if (!Array.isArray(data.conflicts)) {
    problems.push('conflicts 必须是数组（无冲突传空数组）')
  }
  if (!Array.isArray(data.sections)) {
    problems.push('sections 必须是数组')
    return problems
  }

  const expectedIds = (payload.sectionOutline || []).map((s) => s.id)
  const actualIds = data.sections.map((s) => s?.id)
  if (
    expectedIds.length > 0 &&
    (actualIds.length !== expectedIds.length ||
      new Set(actualIds).size !== expectedIds.length ||
      expectedIds.some((id) => !actualIds.includes(id)))
  ) {
    problems.push(
      `请完整提交 ${expectedIds.join(' / ')} 全部章节，不要缺章、重章或自创章节标识`,
    )
    return problems
  }

  const byId = new Map(data.sections.map((s) => [s.id, s]))
  const intro = byId.get('intro')
  if (intro) {
    const introText = (intro.blocks || [])
      .map((blk) =>
        blk.type === 'bullets' ? (blk.items || []).join('\n') : blk.text || '',
      )
      .join('\n')
    const missing = INTRO_SUBSECTIONS.filter(
      (num) =>
        !new RegExp(`(?<!\\d)${num.replace('.', '\\.')}(?!\\d)`).test(
          introText,
        ),
    )
    if (missing.length) {
      problems.push(
        `引言缺少 ${missing.join('、')} 子节，请按 1.1 编写目的、1.2 本期范围与边界、1.3 关键业务术语、1.4 依据与参考资料 逐节交代`,
      )
    }
  }

  const maxChars = getInt('document.paragraphMaxChars', 150)
  const maxSentences = getInt('document.bulletMaxSentences', 2)
  for (const section of data.sections) {
    if (!Array.isArray(section.blocks) || section.blocks.length === 0) {
      problems.push(`章节 ${section.id} 的 blocks 不能为空`)
      continue
    }
    for (const block of section.blocks) {
      if (block.type === 'table' && section.id !== 'scope') {
        problems.push(
          '只在第 4 章（scope）提交五列功能表，其他章节请用段落或列表',
        )
        return problems
      }
      if (
        block.type === 'heading' &&
        SYSTEM_HEADING_RE.test(block.text || '')
      ) {
        problems.push(`「${block.text}」由系统自动插入，请勿手写该标题`)
      } else if (block.type === 'paragraph') {
        const clean = String(block.text || '')
          .replace(/^\s*>\s*/gm, '')
          .trim()
        if (!clean) problems.push(`章节 ${section.id} 存在空白段落`)
        else if (clean.length > maxChars) {
          problems.push(
            `段落有 ${clean.length} 字，超过 ${maxChars} 字上限，请拆成短要点`,
          )
        }
      } else if (block.type === 'bullets') {
        if (!Array.isArray(block.items) || block.items.length === 0) {
          problems.push(`章节 ${section.id} 的 bullets.items 不能为空`)
          continue
        }
        for (const rawItem of block.items) {
          const item = String(rawItem || '')
            .replace(/^\s*(?:>|[-*])\s*/gm, '')
            .trim()
          if (!item) problems.push(`章节 ${section.id} 存在空白要点`)
          else {
            if (item.length > maxChars) {
              problems.push(
                `要点有 ${item.length} 字，超过 ${maxChars} 字上限，请精简`,
              )
            }
            const sentences = item.match(SENTENCE_END_RE) || []
            if (sentences.length > maxSentences) {
              problems.push(
                `要点「${item.slice(0, 12)}…」超过 ${maxSentences} 句，请精简`,
              )
            }
          }
        }
      } else if (block.type === 'table') {
        for (const row of block.rows || []) {
          if (
            row
              .slice(1)
              .some((cell) => STRENGTH_TAG_RE.test(String(cell || '')))
          ) {
            problems.push(
              '五列表不写「必须/建议/可选」等需求强度，纳入项均为本期内容',
            )
            break
          }
        }
      }
    }
  }

  const scope = byId.get('scope')
  if (scope) validateScopeSection(scope, payload, problems)

  const modelText = allStrings(data).join('\n')
  if (FORBIDDEN_RE.test(modelText) || /^#/m.test(modelText)) {
    problems.push(
      '请去掉外部链接、Markdown # 标题、优先级代号（P0/P1/P2）和工时数字',
    )
  }

  const payloadMetrics = collectMetrics(payload)
  const draftMetrics = collectMetrics(data)
  for (const m of draftMetrics) {
    if (!payloadMetrics.has(m)) {
      problems.push(`正文出现输入资料未提供的新量化指标「${m}」，请保留原口径`)
      break
    }
  }

  const validFr = new Set(payload.ids?.fr || [])
  for (const conflict of data.conflicts || []) {
    if (
      !validFr.has(conflict?.feature) ||
      !payload.prototype ||
      findIdentifiers(conflict?.question).length > 0
    ) {
      problems.push(
        'conflicts 必须关联已有原型，且 feature 须是清单已有功能编号',
      )
      break
    }
  }

  const knownCodes = new Set(Object.values(payload.ids || {}).flat())
  for (const line of allStrings(data)) {
    const refs = findIdentifiers(line)
    if (refs.some((code) => !knownCodes.has(code))) {
      problems.push('正文出现清单之外的编号，请移除示例编号及不存在编号')
      break
    }
  }

  if (payload.audience === 'customer') {
    checkCustomerRestrictions(modelText, data, problems)
  }

  return problems
}
