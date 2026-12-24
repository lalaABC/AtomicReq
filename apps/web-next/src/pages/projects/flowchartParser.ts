import type { BusinessProcessItem, BusinessProcessStep } from '../../api/client'

export type FlowchartStep = {
  label: string
  role?: string | null
  sla?: string | null
  stepType?: 'process' | 'decision' | 'approval' | 'notification' | 'handoff'
  decisionLabel?: string | null
  passLabel?: string | null
  exceptionLabel?: string | null
  exceptionAction?: string | null
  exceptionLoopBack?: boolean
  exceptionLoopTargetIndex?: number | null
}

export type ExtractedFlow = {
  id: string
  title: string
  steps: FlowchartStep[]
  mermaidCode?: string
  sourceText?: string
}

const ARROW_SPLIT_RE = /\s*(?:→|->|➡|⇒)\s*/
const ARROW_TEST_RE = /(?:→|->|➡|⇒)/g
const GENERIC_PREFIX_TITLES = new Set([
  '例如',
  '示例',
  '比如',
  '如',
  '说明',
  '备注',
  '流程',
  '如下',
  '流程如下',
])

export const PROCESS_STEP_LABELS: Record<string, string> = {
  create_order: '提交下单',
  pay_order: '订单支付',
  ship_order: '商家发货',
  receive_order: '确认收货',
  notify_result: '结果通知',
  apply_refund: '申请退款',
  approve_refund: '退款审批',
  execute_refund: '执行退款',
  notify_refund: '退款通知',
  submit: '发起提交',
  approve: '审核审批',
  review: '复核审查',
  refund: '退款处理',
  notify: '消息通知',
  upload: '上传文件',
  validate: '校验核验',
  apply: '发起申请',
  finance_review: '财务复核',
  director_review: '主管审批',
}

function stripMarkdownNoise(raw: string): string {
  return raw
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .trim()
}

function cleanEdges(raw: string): string {
  return stripMarkdownNoise(raw)
    .replace(/^[「『“‘"'【[(\s]+/, '')
    .replace(/[」』”’"'.,，。；;！!？?、:：\s]+$/, '')
    .trim()
}

export function cleanStepMeta(raw: string): FlowchartStep | null {
  let label = stripMarkdownNoise(raw)
    .replace(/^[「『“‘"'\s]+/, '')
    .replace(/[」』”’"'.,，。；;！!？?、:：\s]+$/, '')
    .trim()
  if (!label) return null

  let role: string | null = null
  let sla: string | null = null

  // 提取前置 [角色] 或 【角色】
  const rolePrefixMatch = label.match(
    /^(?:\[([^\]\n]{1,14})\]|【([^】\n]{1,14})】)\s*(.+)$/,
  )
  if (rolePrefixMatch) {
    const candidateRole = (
      rolePrefixMatch[1] ||
      rolePrefixMatch[2] ||
      ''
    ).trim()
    const rest = (rolePrefixMatch[3] || '').trim()
    if (candidateRole && rest) {
      role = candidateRole
      label = rest
    }
  }

  // 提取明确的时间/SLA 括号标注，如（24小时内）/ (2h)
  const slaSuffixMatch = label.match(
    /^(.+?)\s*[（(](\s*(?:SLA\s*[:：]\s*)?(?:≤|<=|<)?\s*\d+(?:\.\d+)?\s*(?:h|小时|分钟|min|天|工作日|日)(?:内)?(?:响应|处理|完成|审批|超时)?\s*)[）)]$/i,
  )
  if (slaSuffixMatch) {
    const main = slaSuffixMatch[1].trim()
    const slaText = slaSuffixMatch[2].trim()
    if (main && slaText) {
      label = main
      sla = slaText
    }
  }

  label = cleanEdges(label)
  if (!label) return null
  return { label, role, sla }
}

function hashFlowKey(key: string): string {
  let hash = 0
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) | 0
  }
  return Math.abs(hash).toString(36)
}

function extractTitleAndFirstStep(rawFirstPart: string): {
  title: string | null
  firstStepRaw: string
} {
  const cleaned = stripMarkdownNoise(rawFirstPart)
    .replace(/^\s*(?:[-*+•]|\d+[.)、])\s*/, '')
    .replace(/^#+\s*/, '')
    .trim()

  const colonMatch = cleaned.match(/^(.+)[:：]\s*([^:：]+)$/)
  if (!colonMatch) {
    return { title: null, firstStepRaw: cleaned }
  }

  let prefix = cleanEdges(colonMatch[1])
  const rest = colonMatch[2].trim()
  if (!rest) {
    return { title: null, firstStepRaw: cleaned }
  }

  // 若冒号前有多段引导语（如「按以下链路推进，核心流程」），仅取最后一句作为标题
  if (/[，,。；;]/.test(prefix)) {
    const clauses = prefix
      .split(/[，,。；;]/)
      .map((item) => cleanEdges(item))
      .filter(Boolean)
    prefix = clauses[clauses.length - 1] || prefix
  }

  prefix = prefix.replace(/(?:如下|示意|链路如下|流程如下)$/, '').trim()

  if (!prefix || prefix.length > 26 || GENERIC_PREFIX_TITLES.has(prefix)) {
    return { title: null, firstStepRaw: rest }
  }

  return { title: prefix, firstStepRaw: rest }
}

function trimTrailingCommentary(rawLastPart: string): string {
  const cutBySentence = rawLastPart.split(/[。！？；;]/)[0] ?? rawLastPart
  const cutByClause = cutBySentence
    .replace(/[（(]\s*(?:注|共|以上|支持|可按)[^)）]*[)）]\s*$/, '')
    .replace(/，(?:完成|并|同时|支持|其中|以上|然后|随后|自动).*$/, '')
  return cutByClause.trim()
}

function parseMermaidNodeSteps(mermaidBody: string): FlowchartStep[] {
  const steps: FlowchartStep[] = []
  const seen = new Set<string>()
  const nodeLabelRe =
    /\b[A-Za-z0-9_]+\s*(?:\(\[|\[\/|\[\\|\[\[|\{\{|\(\(|\(|\[|\{)\s*"([^"\n]{1,60})"\s*(?:\]\)|\/\]|\\\]|\]\]|\}\}|\)\)|\)|\]|\})/g
  let match: RegExpExecArray | null = nodeLabelRe.exec(mermaidBody)
  while (match) {
    const rawText = match[1]
      .replace(/<br\s*\/?>/gi, ' ')
      .replace(/^\d+\.\s*/, '')
      .trim()
    if (
      rawText &&
      rawText !== '开始' &&
      rawText !== '结束' &&
      rawText !== '流程完成' &&
      !rawText.startsWith('异常闭环') &&
      !seen.has(rawText)
    ) {
      seen.add(rawText)
      steps.push({ label: rawText })
    }
    match = nodeLabelRe.exec(mermaidBody)
  }
  return steps
}

function normalizeLeadTitle(rawLine: string | null): string | null {
  if (!rawLine) return null
  const cleaned = cleanEdges(
    stripMarkdownNoise(rawLine)
      .replace(/^#+\s*/, '')
      .replace(/^\s*(?:[-*+•]|\d+[.)、])\s*/, '')
      .replace(/(?:如下|示意|流程图如下|流程图)$/, ''),
  )
  if (!cleaned || cleaned.length > 32 || GENERIC_PREFIX_TITLES.has(cleaned)) {
    return null
  }
  return cleaned
}

function isMermaidFlowchartBody(body: string): boolean {
  const lines = body
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith('%%'))
  const firstMeaningful = lines[0] ?? ''
  return /^(?:flowchart|graph)\s+(?:LR|RL|TB|TD|BT)\b/i.test(firstMeaningful)
}

function extractContextClause(
  clauses: string[],
  triggerRe: RegExp,
  actionHintRe: RegExp,
): string | null {
  for (const clause of clauses) {
    if (triggerRe.test(clause) && actionHintRe.test(clause)) {
      const cleaned = clause
        .replace(/^[-*+•\d.)、\s]+/, '')
        .replace(/^(?:若|如果|当|遇到|一旦)/, '')
        .trim()
      if (cleaned.length >= 4 && cleaned.length <= 28) {
        return cleaned
      }
    }
  }
  return null
}

export function inferStepExceptionsFromContext(
  steps: FlowchartStep[],
  contextText: string,
): FlowchartStep[] {
  const fullText = contextText || ''
  const clauses = fullText
    .split(/[\r\n。！？；;]+/)
    .map((c) => c.trim())
    .filter(Boolean)

  const hasAuthFailureContext =
    /(校验|核验|驳回|失败|无效|无权|不通过|异常|错误|拦截|重新|提示|未绑定)/.test(
      fullText,
    )
  const hasSyncFallbackContext =
    /(拿不到接口|接口异常|暂未对接|Excel|导入|同步失败|超时|降级|手工|补偿|重试)/i.test(
      fullText,
    )
  const hasPayFailureContext =
    /(失败|重复支付|退费|退款|异常单|掉单|超时|挂起|冲正|对账)/i.test(fullText)

  return steps.map((step) => {
    if (step.decisionLabel || step.exceptionAction) {
      return step
    }

    const label = step.label

    // 1. 审批 / 复核 / 评审节点
    if (/(审批|审核|复核|评审|会签|初审|终审|核准|签批)/.test(label)) {
      const decisionLabel = /复核/.test(label)
        ? '复核是否通过？'
        : /会签/.test(label)
          ? '会签是否通过？'
          : '审批是否通过？'
      return {
        ...step,
        stepType: 'approval',
        decisionLabel,
        passLabel: '通过',
        exceptionLabel: '驳回',
        exceptionAction: '退回修改重提',
        exceptionLoopBack: true,
      }
    }

    // 2. 支付 / 缴费 / 下单 / 结算节点
    if (
      /(支付|缴费|付款|收款|扣款|下单|结算|出款|打款)/.test(label) &&
      hasPayFailureContext
    ) {
      const hasDup = /重复支付/.test(fullText)
      const hasRefund = /(退费|退款|异常单)/.test(fullText)
      const extracted = extractContextClause(
        clauses,
        /(支付|付款|缴费|重复支付)/,
        /(退费|退款|异常单|人工|挂起)/,
      )
      return {
        ...step,
        stepType: step.stepType ?? 'process',
        decisionLabel: /下单/.test(label)
          ? '下单校验是否通过？'
          : '支付是否成功？',
        passLabel: '成功',
        exceptionLabel: hasDup ? '失败 / 重复支付' : '支付失败 / 超时',
        exceptionAction: hasRefund
          ? '异常单人工处理与退费'
          : extracted || '生成异常单并触发退费/重试',
        exceptionLoopBack: false,
      }
    }

    // 3. 查账单 / 同步 / 拉取 / 接口对接节点
    if (
      /(查账单|账单|同步|拉取|接口|对接|推送|导入|获取|查询)/.test(label) &&
      hasSyncFallbackContext
    ) {
      const hasNoApiOrExcel = /(拿不到接口|暂未对接|Excel)/i.test(fullText)
      const hasExcel = /(Excel|导入)/i.test(fullText)
      return {
        ...step,
        stepType: step.stepType ?? 'process',
        decisionLabel: /(接口|账单|查询)/.test(label)
          ? '接口是否可用？'
          : '数据同步是否成功？',
        passLabel: hasNoApiOrExcel ? '自动同步' : '成功',
        exceptionLabel: hasNoApiOrExcel
          ? '接口异常 / 暂未对接'
          : '同步失败 / 超时',
        exceptionAction: hasExcel
          ? 'Excel 批量导入 + 手工过渡'
          : '重试补偿并告警人工处理',
        exceptionLoopBack: false,
      }
    }

    // 4. 绑户号 / 登录 / 身份校验 / 核验节点
    if (
      /(绑户号|绑定|户号|登录|实名|身份|校验|核验|认证|鉴权|资格|风控|黑名单|白名单)/.test(
        label,
      ) &&
      hasAuthFailureContext
    ) {
      const decisionLabel = /户号/.test(label)
        ? '户号校验是否通过？'
        : /(登录|实名|身份|认证)/.test(label)
          ? '身份校验是否通过？'
          : '核验是否通过？'
      return {
        ...step,
        stepType: step.stepType ?? 'process',
        decisionLabel,
        passLabel: '通过',
        exceptionLabel: /无权/.test(fullText) ? '无权 / 失败' : '校验失败',
        exceptionAction: '提示异常并重新核验',
        exceptionLoopBack: true,
      }
    }

    // 5. 通知 / 转交语义标注（不强行添加无意义假异常）
    if (/(通知|提醒|推送|短信|邮件)/.test(label)) {
      return { ...step, stepType: step.stepType ?? 'notification' }
    }
    if (/(转交|派单|移交|分配)/.test(label)) {
      return { ...step, stepType: step.stepType ?? 'handoff' }
    }

    return { ...step, stepType: step.stepType ?? 'process' }
  })
}

export function extractFlowsFromText(text: string): ExtractedFlow[] {
  if (!text.trim()) return []

  const results: ExtractedFlow[] = []
  const seenKeys = new Set<string>()
  const lines = text.split(/\r?\n/)

  let codeBlockLang: string | null = null
  let codeBlockLines: string[] = []
  let lastLeadLine: string | null = null

  for (const rawLine of lines) {
    const trimmedLine = rawLine.trim()

    if (trimmedLine.startsWith('```')) {
      if (codeBlockLang === null) {
        codeBlockLang = trimmedLine.slice(3).trim().toLowerCase()
        codeBlockLines = []
      } else {
        if (codeBlockLang === 'mermaid') {
          const body = codeBlockLines.join('\n').trim()
          if (body && isMermaidFlowchartBody(body)) {
            const parsedSteps = parseMermaidNodeSteps(body)
            const inferredTitle =
              normalizeLeadTitle(lastLeadLine) ||
              (parsedSteps.length >= 2
                ? `${parsedSteps[0].label} → … → ${parsedSteps[parsedSteps.length - 1].label}`
                : parsedSteps[0]?.label || '业务流程图')
            const canonicalKey = `mermaid:${body}`
            if (!seenKeys.has(canonicalKey)) {
              seenKeys.add(canonicalKey)
              results.push({
                id: `flow-${results.length + 1}-${hashFlowKey(canonicalKey)}`,
                title: inferredTitle,
                steps:
                  parsedSteps.length > 0
                    ? parsedSteps
                    : [{ label: inferredTitle }],
                mermaidCode: body,
                sourceText: body,
              })
            }
          }
        }
        codeBlockLang = null
        codeBlockLines = []
        lastLeadLine = null
      }
      continue
    }

    if (codeBlockLang !== null) {
      codeBlockLines.push(rawLine)
      continue
    }

    if (!trimmedLine) continue
    lastLeadLine = trimmedLine

    if (/^https?:\/\//i.test(trimmedLine)) continue
    // 跳过「一级 → 二级 → 功能」这类纯层级标题说明
    if (/【[^】]*（[^）]*(?:→|->|➡|⇒)[^）]*）[^】]*】/.test(trimmedLine))
      continue
    if (/一级\s*(?:→|->|➡|⇒)\s*二级/.test(trimmedLine)) continue

    const arrowMatches = trimmedLine.match(ARROW_TEST_RE)
    if (!arrowMatches || arrowMatches.length < 2) continue

    const rawParts = trimmedLine.split(ARROW_SPLIT_RE)
    if (rawParts.length < 3) continue

    const { title: explicitTitle, firstStepRaw } = extractTitleAndFirstStep(
      rawParts[0],
    )

    const processedParts = [
      firstStepRaw,
      ...rawParts.slice(1, -1),
      trimTrailingCommentary(rawParts[rawParts.length - 1]),
    ]

    const rawSteps: FlowchartStep[] = []
    for (const part of processedParts) {
      const step = cleanStepMeta(part)
      if (step && step.label.length <= 48) {
        rawSteps.push(step)
      }
    }

    if (rawSteps.length < 3) continue

    const steps = inferStepExceptionsFromContext(rawSteps, text)

    const canonicalKey = steps
      .map((step) => step.label.trim().toLowerCase())
      .join('->')
    if (seenKeys.has(canonicalKey)) continue
    seenKeys.add(canonicalKey)

    const firstLabel = steps[0].label
    const lastLabel = steps[steps.length - 1].label
    const fallbackTitle = `${firstLabel} → … → ${lastLabel}`
    const title = explicitTitle || fallbackTitle

    results.push({
      id: `flow-${results.length + 1}-${hashFlowKey(canonicalKey)}`,
      title,
      steps,
      sourceText: trimmedLine,
    })
  }

  return results
}

function sanitizeMermaidLabel(raw: string): string {
  return raw
    .replace(/[\r\n]+/g, ' ')
    .replace(/"/g, "'")
    .replace(/</g, '‹')
    .replace(/>/g, '›')
    .replace(/`/g, '')
    .replace(/#/g, 'No.')
    .trim()
}

function buildStepDisplayText(index: number, step: FlowchartStep): string {
  const titleLine = `${index + 1}. ${sanitizeMermaidLabel(step.label)}`
  const metaParts = [step.role, step.sla]
    .filter((v): v is string => Boolean(v?.trim()))
    .map((v) => sanitizeMermaidLabel(v))
  if (metaParts.length === 0) return titleLine
  return `${titleLine}<br/>${metaParts.join(' · ')}`
}

export function buildMermaidFlowchart(
  steps: FlowchartStep[],
  direction: 'LR' | 'TD',
  rawMermaid?: string,
): string {
  if (rawMermaid?.trim()) {
    return rawMermaid.trim()
  }

  if (steps.length === 0) {
    return `flowchart ${direction}\n  START(["暂无流程节点"])`
  }

  const lines: string[] = [`flowchart ${direction}`, '  START(["开始"])']

  const startEndIds = ['START', 'END']
  const normalIds: string[] = []
  const decisionIds: string[] = []
  const exceptionIds: string[] = []
  const exceptionLinkIndices: number[] = []
  const entryNodeIds: string[] = []

  let linkIndex = 0
  const pushEdge = (
    from: string,
    arrow: '-->' | '-.->',
    to: string,
    edgeLabel?: string | null,
    isException = false,
  ) => {
    const cleanEdge = edgeLabel ? sanitizeMermaidLabel(edgeLabel) : ''
    if (cleanEdge) {
      lines.push(`  ${from} ${arrow}|"${cleanEdge}"| ${to}`)
    } else {
      lines.push(`  ${from} ${arrow} ${to}`)
    }
    if (isException) {
      exceptionLinkIndices.push(linkIndex)
    }
    linkIndex += 1
  }

  // 预先确定每个步骤的入口节点 ID（用于异常回退跳转）
  for (let i = 0; i < steps.length; i += 1) {
    const step = steps[i]
    const n = i + 1
    const isPureDecision = step.stepType === 'decision'
    entryNodeIds.push(isPureDecision ? `D${n}` : `S${n}`)
  }

  let prevNodeId = 'START'
  let pendingEdgeLabel: string | null = null
  let needsExceptionEnd = false

  for (let i = 0; i < steps.length; i += 1) {
    const step = steps[i]
    const n = i + 1
    const stepNodeId = `S${n}`
    const decisionNodeId = `D${n}`
    const exceptionNodeId = `E${n}`

    const hasDecision = Boolean(
      step.decisionLabel ||
        step.exceptionAction ||
        step.stepType === 'decision' ||
        step.stepType === 'approval',
    )
    const isPureDecision = step.stepType === 'decision' && hasDecision

    if (isPureDecision) {
      const rawDecision =
        step.decisionLabel?.trim() ||
        (/[？?]$/.test(step.label) ? step.label : `${step.label}是否满足？`)
      const decisionText = `${n}. ${sanitizeMermaidLabel(rawDecision)}`
      const metaParts = [step.role, step.sla]
        .filter((v): v is string => Boolean(v?.trim()))
        .map((v) => sanitizeMermaidLabel(v))
      const fullDecision =
        metaParts.length > 0
          ? `${decisionText}<br/>${metaParts.join(' · ')}`
          : decisionText

      lines.push(`  ${decisionNodeId}{"${fullDecision}"}`)
      decisionIds.push(decisionNodeId)
      pushEdge(prevNodeId, '-->', decisionNodeId, pendingEdgeLabel, false)
    } else {
      const stepContent = buildStepDisplayText(i, step)
      lines.push(`  ${stepNodeId}["${stepContent}"]`)
      normalIds.push(stepNodeId)
      pushEdge(prevNodeId, '-->', stepNodeId, pendingEdgeLabel, false)
    }

    if (hasDecision) {
      if (!isPureDecision) {
        const rawDecision =
          step.decisionLabel?.trim() ||
          (step.stepType === 'approval'
            ? '审批是否通过？'
            : '条件校验是否通过？')
        lines.push(
          `  ${decisionNodeId}{"${sanitizeMermaidLabel(rawDecision)}"}`,
        )
        decisionIds.push(decisionNodeId)
        pushEdge(stepNodeId, '-->', decisionNodeId, null, false)
      }

      const excLabel =
        step.exceptionLabel?.trim() ||
        (step.stepType === 'approval' ? '驳回' : '异常 / 不通过')
      const excAction =
        step.exceptionAction?.trim() ||
        (step.exceptionLoopBack ? '退回修改重提' : '转人工介入处理')

      lines.push(`  ${exceptionNodeId}["${sanitizeMermaidLabel(excAction)}"]`)
      exceptionIds.push(exceptionNodeId)
      pushEdge(decisionNodeId, '-.->', exceptionNodeId, excLabel, true)

      if (step.exceptionLoopBack) {
        const targetIdx =
          typeof step.exceptionLoopTargetIndex === 'number' &&
          step.exceptionLoopTargetIndex >= 0 &&
          step.exceptionLoopTargetIndex < entryNodeIds.length
            ? step.exceptionLoopTargetIndex
            : Math.max(0, i - 1)
        const loopTargetId = entryNodeIds[targetIdx] ?? entryNodeIds[0]
        pushEdge(exceptionNodeId, '-.->', loopTargetId, '重新提交', true)
      } else {
        needsExceptionEnd = true
        pushEdge(exceptionNodeId, '-.->', 'END_ERR', null, true)
      }

      prevNodeId = decisionNodeId
      pendingEdgeLabel = step.passLabel?.trim() || '通过'
    } else {
      prevNodeId = stepNodeId
      pendingEdgeLabel = null
    }
  }

  lines.push('  END(["流程完成"])')
  pushEdge(prevNodeId, '-->', 'END', pendingEdgeLabel, false)

  if (needsExceptionEnd) {
    lines.push('  END_ERR(["异常闭环 / 人工介入"])')
    exceptionIds.push('END_ERR')
  }

  lines.push(
    '  classDef startEnd fill:#ecfdf5,stroke:#059669,color:#065f46,stroke-width:1.5px',
  )
  lines.push(
    '  classDef normalStep fill:#eff6ff,stroke:#2563eb,color:#1e3a8a,stroke-width:1.5px',
  )
  lines.push(
    '  classDef decisionNode fill:#fffbeb,stroke:#d97706,color:#92400e,stroke-width:1.5px',
  )
  lines.push(
    '  classDef exceptionNode fill:#fef2f2,stroke:#dc2626,color:#991b1b,stroke-width:1.5px,stroke-dasharray:4 3',
  )

  if (startEndIds.length > 0) {
    lines.push(`  class ${startEndIds.join(',')} startEnd`)
  }
  if (normalIds.length > 0) {
    lines.push(`  class ${normalIds.join(',')} normalStep`)
  }
  if (decisionIds.length > 0) {
    lines.push(`  class ${decisionIds.join(',')} decisionNode`)
  }
  if (exceptionIds.length > 0) {
    lines.push(`  class ${exceptionIds.join(',')} exceptionNode`)
  }
  for (const idx of exceptionLinkIndices) {
    lines.push(
      `  linkStyle ${idx} stroke:#dc2626,color:#991b1b,stroke-width:1.5px`,
    )
  }

  return lines.join('\n')
}

function normalizeStepType(
  rawType: string | undefined,
): FlowchartStep['stepType'] {
  if (
    rawType === 'decision' ||
    rawType === 'approval' ||
    rawType === 'notification' ||
    rawType === 'handoff'
  ) {
    return rawType
  }
  return 'process'
}

function mapProcessStepLabel(step: BusinessProcessStep): string {
  const mapped = PROCESS_STEP_LABELS[step.step_key]
  if (mapped) return mapped
  const isAsciiKey = /^[\x20-\x7E]+$/.test(step.step_key)
  if (isAsciiKey && step.condition?.trim()) {
    return step.condition.trim()
  }
  return step.step_key
}

export function processStepsToFlowchartSteps(
  steps: BusinessProcessStep[] | undefined,
): FlowchartStep[] {
  if (!steps || steps.length === 0) return []
  const sorted = [...steps].sort((a, b) => a.seq - b.seq)
  const keyToIndex = new Map<string, number>()
  sorted.forEach((step, idx) => {
    keyToIndex.set(step.step_key, idx)
  })

  return sorted.map((step, idx) => {
    const label = mapProcessStepLabel(step)
    const roleParts = [step.role, step.terminal].filter((v): v is string =>
      Boolean(v?.trim()),
    )
    const stepType = normalizeStepType(step.step_type)
    const conditionText = step.condition?.trim() || null
    const rejectText = step.reject_branch?.trim() || null
    const hasBranch =
      stepType === 'approval' ||
      stepType === 'decision' ||
      Boolean(rejectText) ||
      Boolean(conditionText && rejectText)

    let decisionLabel: string | null = null
    if (hasBranch) {
      if (conditionText) {
        decisionLabel = /[？?]$/.test(conditionText)
          ? conditionText
          : `${conditionText}？`
      } else if (stepType === 'approval') {
        decisionLabel = '审批是否通过？'
      } else if (stepType === 'decision') {
        decisionLabel = '条件是否满足？'
      } else {
        decisionLabel = '校验是否通过？'
      }
    }

    let exceptionAction: string | null = null
    let exceptionLoopTargetIndex: number | null = null
    if (rejectText) {
      const targetIdx = keyToIndex.get(rejectText)
      if (targetIdx !== undefined && targetIdx <= idx) {
        const targetLabel = mapProcessStepLabel(sorted[targetIdx])
        exceptionAction = `退回至「${targetLabel}」`
        exceptionLoopTargetIndex = targetIdx
      } else {
        exceptionAction = PROCESS_STEP_LABELS[rejectText]
          ? `退回「${PROCESS_STEP_LABELS[rejectText]}」`
          : rejectText
      }
    } else if (hasBranch) {
      exceptionAction =
        stepType === 'approval' ? '退回修改重提' : '转异常处理流程'
    }

    const exceptionLoopBack =
      exceptionLoopTargetIndex !== null ||
      stepType === 'approval' ||
      Boolean(rejectText && /退回|驳回|重提|修改|return|back/i.test(rejectText))

    return {
      label,
      role: roleParts.length > 0 ? roleParts.join(' · ') : null,
      sla: step.optional ? '可选' : null,
      stepType,
      decisionLabel,
      passLabel: hasBranch
        ? stepType === 'approval'
          ? '通过'
          : '满足 / 通过'
        : null,
      exceptionLabel: hasBranch
        ? stepType === 'approval'
          ? '驳回'
          : '不满足 / 异常'
        : null,
      exceptionAction,
      exceptionLoopBack,
      exceptionLoopTargetIndex,
    }
  })
}

export function businessProcessToFlow(
  proc: BusinessProcessItem,
): ExtractedFlow {
  const steps = processStepsToFlowchartSteps(proc.steps)
  return {
    id: `proc-${proc.id}`,
    title: `${proc.name} · 标准流转链路`,
    steps,
    sourceText: steps.map((s) => s.label).join(' → '),
  }
}

export function parseCustomFlowStepsInput(
  rawSteps: string,
  rawException?: string,
): FlowchartStep[] {
  const baseSteps = rawSteps
    .split(ARROW_SPLIT_RE)
    .map((item) => cleanStepMeta(item))
    .filter((item): item is FlowchartStep => Boolean(item))

  if (baseSteps.length === 0) return []

  const exceptionText = (rawException ?? '').trim()
  if (!exceptionText) {
    return inferStepExceptionsFromContext(baseSteps, rawSteps)
  }

  // 先做一轮基础语义识别（保留角色与通知等属性），再将用户手填的异常分支精准挂接到目标步骤
  const enriched = inferStepExceptionsFromContext(
    baseSteps,
    `${rawSteps}\n${exceptionText}`,
  )
  const colonMatch = exceptionText.match(/^([^:：]{1,24})[:：]\s*(.+)$/)

  if (colonMatch) {
    const targetHint = colonMatch[1].trim()
    const actionText = colonMatch[2].trim()
    const matchIdx = enriched.findIndex(
      (s) =>
        s.label.includes(targetHint) ||
        Boolean(s.decisionLabel?.includes(targetHint)),
    )
    const fallbackIdx =
      enriched.findIndex(
        (s) =>
          s.stepType === 'approval' ||
          s.stepType === 'decision' ||
          Boolean(s.decisionLabel),
      ) >= 0
        ? enriched.findIndex(
            (s) =>
              s.stepType === 'approval' ||
              s.stepType === 'decision' ||
              Boolean(s.decisionLabel),
          )
        : Math.max(0, enriched.length - 2)
    const idx = matchIdx >= 0 ? matchIdx : fallbackIdx
    const target = enriched[idx]
    const loopBack = /(退回|驳回|重提|修改)/.test(actionText)
    const mentionedTargetIdx = loopBack
      ? enriched.findIndex((s, i) => i < idx && actionText.includes(s.label))
      : -1
    enriched[idx] = {
      ...target,
      decisionLabel:
        target.decisionLabel ||
        (/[？?]$/.test(targetHint) ? targetHint : `${targetHint}是否通过？`),
      passLabel: target.passLabel || '通过',
      exceptionLabel: /驳回/.test(actionText) ? '驳回' : '异常',
      exceptionAction: actionText,
      exceptionLoopBack: loopBack,
      exceptionLoopTargetIndex:
        mentionedTargetIdx >= 0
          ? mentionedTargetIdx
          : target.exceptionLoopTargetIndex,
    }
    return enriched
  }

  // 无冒号时，优先挂接到已识别的判断/审批/支付节点，否则挂接到末步之前的校验节点
  let targetIdx = -1
  for (let i = enriched.length - 1; i >= 0; i -= 1) {
    if (
      enriched[i].stepType === 'approval' ||
      enriched[i].stepType === 'decision' ||
      enriched[i].decisionLabel
    ) {
      targetIdx = i
      break
    }
  }
  if (targetIdx < 0) {
    targetIdx = enriched.length >= 2 ? enriched.length - 2 : 0
  }

  const target = enriched[targetIdx]
  const loopBack = /(退回|驳回|重提|修改)/.test(exceptionText)
  const mentionedTargetIdx = loopBack
    ? enriched.findIndex(
        (s, i) => i < targetIdx && exceptionText.includes(s.label),
      )
    : -1
  enriched[targetIdx] = {
    ...target,
    decisionLabel:
      target.decisionLabel ||
      (target.stepType === 'approval'
        ? '审批是否通过？'
        : `${target.label}是否正常？`),
    passLabel: target.passLabel || '通过',
    exceptionLabel: /驳回/.test(exceptionText) ? '驳回' : '异常 / 失败',
    exceptionAction: exceptionText,
    exceptionLoopBack: loopBack,
    exceptionLoopTargetIndex:
      mentionedTargetIdx >= 0
        ? mentionedTargetIdx
        : target.exceptionLoopTargetIndex,
  }

  return enriched
}
