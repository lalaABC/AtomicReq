import {
  type BusinessRuleItem,
  type IndustrySolutionSummary,
  type ProcessAiDraft,
  type RuleAiDraft,
  request,
} from '../../api/client'
import {
  draftStepType,
  type ParamDraftRow,
  ruleTypeLabel,
  type SeverityValue,
  type StepDraftRow,
  severityMeta,
} from './ruleFlowsShared'
import { extractParamRows, extractParamSchemaFields } from './ruleParams'
/** 把服务端草案的可调参数转成页面可编辑的参数行。 */
export function draftParamRows(draft: RuleAiDraft): ParamDraftRow[] {
  const fields = extractParamSchemaFields(draft.parameter_schema ?? {})
  const defaults = draft.default_params ?? {}
  const keys = Array.from(
    new Set([...Object.keys(defaults), ...Object.keys(fields)]),
  )
  return keys.map((key) => {
    const field = fields[key] as
      | { title?: string; description?: string }
      | undefined
    const raw = defaults[key]
    return {
      id: `p-${key}`,
      key,
      value: raw === undefined || raw === null ? '' : String(raw),
      unit: field?.title || field?.description || '',
    }
  })
}

/** 把服务端草案的步骤链转成页面可编辑的步骤行。 */
export function draftFlowSteps(draft: ProcessAiDraft): StepDraftRow[] {
  return draft.steps.map((step, index) => ({
    id: `s-${step.step_key || index}`,
    stepKey: step.step_key,
    stepType: draftStepType(step.step_type),
    role: step.role || '',
    condition:
      step.condition ||
      (typeof step.inputs?.description === 'string'
        ? step.inputs.description
        : ''),
    rejectBranch: step.reject_branch || '',
  }))
}

/** 按描述里的行业 / 方案关键词挑出可关联的行业方案。 */
export function matchSolutionIds(
  text: string,
  solutions: IndustrySolutionSummary[],
): string[] {
  return solutions
    .filter(
      (sol) =>
        text.includes(sol.industry_name) ||
        text.includes(sol.name) ||
        sol.industry_name
          .split(/[/、\s]+/)
          .some((tok) => tok.length >= 2 && text.includes(tok)),
    )
    .map((sol) => sol.id)
}

export function nextCode(prefix: 'RL' | 'FL', count: number): string {
  return `${prefix}-${String(count + 1).padStart(3, '0')}`
}

export function toParamDraftRows(rule: BusinessRuleItem): ParamDraftRow[] {
  const rows = extractParamRows(rule)
  if (!rows.length) {
    return [{ id: `p-${Date.now()}`, key: '', value: '', unit: '' }]
  }
  return rows.map((row, index) => ({
    id: `p-${index}-${row.key}`,
    key: row.key,
    value: row.value === '未设置' ? '' : row.value,
    unit: row.description,
  }))
}

export function parseRuleFromPrompt(
  prompt: string,
  solutions: IndustrySolutionSummary[],
) {
  const text = prompt.trim()
  let ruleType = 'validation'
  if (/调度|派单|排班|分流|路由/.test(text)) ruleType = 'scheduling'
  else if (/超时|时窗|分钟|小时|天内|截止|有效期/.test(text))
    ruleType = 'time_window'
  else if (/计费|核算|折扣|税率|费率|阶梯|加权/.test(text))
    ruleType = 'calculation'
  else if (/脱敏|掩码|加密|隐私|隐藏/.test(text)) ruleType = 'masking'
  else if (/风控|频控|限流|黑名单|拦截|防刷|异常/.test(text))
    ruleType = 'risk_control'

  let severity: SeverityValue = 'warning'
  if (/拦截|禁止|拒绝|阻断|强制|必须|自动关闭|释放/.test(text)) {
    severity = 'blocking'
  } else if (/提醒|通知|建议|参考|记录/.test(text)) {
    severity = 'info'
  }

  const sentences = text
    .split(/[，,。；;\n]+/)
    .map((s) => s.trim())
    .filter(Boolean)
  const whenPart = sentences[0] || text
  const thenPart =
    sentences.slice(1).join('，') || '系统按规则执行判定并输出校验结果'
  const statement = `WHEN：${whenPart}\nTHEN：${thenPart}`

  const cleanTitle = whenPart
    .replace(/^(当|如果|若|凡是|针对)/, '')
    .slice(0, 22)
  const name = cleanTitle.endsWith('规则') ? cleanTitle : `${cleanTitle}规则`

  const params: ParamDraftRow[] = []
  const unitKeyMap: Array<{ re: RegExp; key: string; unit: string }> = [
    {
      re: /(\d+(?:\.\d+)?)\s*(分钟|min)/i,
      key: 'timeout_minutes',
      unit: '分钟',
    },
    { re: /(\d+(?:\.\d+)?)\s*(小时|h|hr)/i, key: 'window_hours', unit: '小时' },
    { re: /(\d+(?:\.\d+)?)\s*(天|日)/, key: 'limit_days', unit: '天' },
    { re: /(\d+(?:\.\d+)?)\s*(次|笔)/, key: 'max_count', unit: '次' },
    { re: /(\d+(?:\.\d+)?)\s*(℃|度)/, key: 'temp_threshold', unit: '℃' },
    { re: /(\d+(?:\.\d+)?)\s*(%|％)/, key: 'ratio_percent', unit: '%' },
    {
      re: /(\d+(?:\.\d+)?)\s*(元|万)/,
      key: 'threshold_value',
      unit: '数值阈值',
    },
  ]
  for (const item of unitKeyMap) {
    const match = text.match(item.re)
    if (match) {
      params.push({
        id: `p-${Date.now()}-${params.length}`,
        key: item.key,
        value: match[1],
        unit: `${item.unit}（可按项目调整）`,
      })
    }
  }
  if (!params.length) {
    const anyNum = text.match(/(\d+(?:\.\d+)?)/)
    params.push({
      id: `p-${Date.now()}-0`,
      key: 'threshold',
      value: anyNum ? anyNum[1] : '100',
      unit: '默认阈值（可按项目调整）',
    })
  }

  const matchedSolutionIds = matchSolutionIds(text, solutions)

  return {
    name,
    ruleType,
    severity,
    statement,
    params,
    matchedSolutionIds,
    summary: `已提取规则「${name}」（${ruleTypeLabel(ruleType)} / ${severityMeta(severity).label}），识别 ${params.length} 项可调参数并自动填入表单。`,
  }
}

export function parseFlowFromPrompt(
  prompt: string,
  solutions: IndustrySolutionSummary[],
) {
  const text = prompt.trim()
  const slaMatch = text.match(
    /([^，,。；;]*(?:小时|分钟|天|SLA|超时|升级|自动通过|自动转交)[^，,。；;]*)/i,
  )
  const slaPolicy = slaMatch ? slaMatch[1].trim() : ''

  const rejectMatch = text.match(/驳回[^，,。；;]*/)
  const defaultReject = rejectMatch
    ? rejectMatch[0].trim()
    : '退回发起人补充材料'

  const roleCandidates = [
    '申请人',
    '业务员',
    '商务',
    '客服主管',
    '部门主管',
    '运营主管',
    '项目经理',
    '评审负责人',
    '财务审核',
    '财务总监',
    '法务审核',
    '风控专员',
    '技术负责人',
    '总经理',
    '副总裁',
  ]
  const foundRoles = roleCandidates.filter((role) => text.includes(role))

  const steps: StepDraftRow[] = []
  steps.push({
    id: `s-${Date.now()}-1`,
    stepKey: 'submit',
    stepType: 'requirement',
    role: foundRoles[0] || '业务发起人',
    condition: '提交业务申请单与佐证材料',
    rejectBranch: '',
  })

  if (/超过|大于|小于|条件|分支|阈值/.test(text)) {
    const condMatch = text.match(
      /([^，,。；;]*(?:超过|大于|小于|达到)[^，,。；;]*)/,
    )
    steps.push({
      id: `s-${Date.now()}-2`,
      stepKey: 'route_check',
      stepType: 'decision',
      role: '系统判定',
      condition: condMatch
        ? condMatch[1].trim()
        : '按规则阈值路由至对应审核节点',
      rejectBranch: '未达阈值直接进入常规通道',
    })
  }

  const approvers = foundRoles.filter(
    (role) => role !== '申请人' && role !== '业务员' && role !== '商务',
  )
  const effectiveApprovers = approvers.length
    ? approvers
    : ['部门主管', '评审负责人']

  effectiveApprovers.forEach((role, idx) => {
    steps.push({
      id: `s-${Date.now()}-ap-${idx + 1}`,
      stepKey:
        idx === effectiveApprovers.length - 1
          ? 'final_approve'
          : `approve_${idx + 1}`,
      stepType: 'approval',
      role,
      condition:
        idx === 0 ? '初审核验业务合规性与附件完整性' : '终审签核确认放行',
      rejectBranch: defaultReject,
    })
  })

  steps.push({
    id: `s-${Date.now()}-notify`,
    stepKey: 'notify_result',
    stepType: 'notification',
    role: '系统通知',
    condition: '向发起人及相关协同角色推送处理结果',
    rejectBranch: '',
  })

  const shortStem = text
    .split(/[，,。；;\n]+/)[0]
    .replace(/^(当|如果|若|针对)/, '')
    .slice(0, 20)
  const name = shortStem.endsWith('流程') ? shortStem : `${shortStem}协同流程`

  const matchedSolutionIds = matchSolutionIds(text, solutions)

  return {
    name,
    description: text,
    slaPolicy,
    steps,
    matchedSolutionIds,
    summary: `已提取流程「${name}」，共生成 ${steps.length} 个流转节点${slaPolicy ? `，SLA：${slaPolicy}` : ''}，并自动填入表单。`,
  }
}

export async function syncSolutionsMembership(
  solutions: IndustrySolutionSummary[],
  field: 'rule_ids' | 'flow_ids',
  assetId: string,
  selectedSolutionIds: string[],
) {
  const selectedSet = new Set(selectedSolutionIds)
  const updates: Array<Promise<unknown>> = []
  for (const sol of solutions) {
    const currentIds = Array.isArray(sol[field]) ? sol[field] : []
    const hasNow = currentIds.includes(assetId)
    const shouldHave = selectedSet.has(sol.id)
    if (hasNow === shouldHave) continue
    const nextIds = shouldHave
      ? Array.from(new Set([...currentIds, assetId]))
      : currentIds.filter((id) => id !== assetId)
    updates.push(
      request(`/industry-solutions/${encodeURIComponent(sol.id)}`, {
        method: 'PATCH',
        body: JSON.stringify({ [field]: nextIds }),
      }),
    )
  }
  if (updates.length) {
    await Promise.all(updates)
  }
}

export const toggleSolutionId = (
  list: string[],
  setter: (next: string[]) => void,
  solutionId: string,
  pressed: boolean,
) => {
  setter(
    pressed
      ? Array.from(new Set([...list, solutionId]))
      : list.filter((id) => id !== solutionId),
  )
}
