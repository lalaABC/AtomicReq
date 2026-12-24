import type {
  AssemblyRun,
  ProjectDetail,
  ProjectRequirement,
} from '../../../api/client'

export function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export function runErrorText(error?: string | null): string {
  if (!error) return '没有匹配到公司标准能力'
  if (error === 'No capability template matched')
    return '没有匹配到公司标准能力'
  return error
}

/**
 * 助手正文只取落库的回复原文；没有正文时只给失败/未命中两种错误态提示，
 * 不再用罐头话术替模型说话。
 */
export function runSummary(run: AssemblyRun): string {
  if (run.assistant_text) {
    return run.assistant_text
  }
  if (run.status === 'failed') {
    return `本轮装配失败：${run.error || '未知错误'}。可以换一种大白话描述再试。`
  }
  if (run.status === 'review_required' && run.error) {
    return `本轮暂未直接命中标准功能：${runErrorText(run.error)}。你可以换一种说法，或者直接按库外共创项加入清单。`
  }
  return ''
}

export function buildWechatQuestionScript(question: string): string {
  return `老板您好，为了给您更准确地出方案和排期，方便确认一下：\n${question}\n（如果不确定也没关系，我们可以先按行业常规做法配好方案。）`
}

export function buildAggregatedWechatScript(
  projectName: string,
  pendingQuestions: string[],
  greenfieldItems: Array<{ name: string; hours: number }>,
): string {
  if (pendingQuestions.length === 0 && greenfieldItems.length === 0) {
    return `老板您好，「${projectName}」当前核心业务细节与功能边界均已对齐，我们将按已确认的方案清单继续推进下一步原型与排期评估，如有补充随时沟通！`
  }
  const sections: string[] = [
    `老板您好，关于「${projectName}」的方案我们已经按公司标准能力配好初版，为了确保后续排期与验收口径完全对齐，方便帮忙确认以下几项吗：`,
  ]
  if (pendingQuestions.length > 0) {
    sections.push(
      `【待确认业务细节（共 ${pendingQuestions.length} 项）】\n${pendingQuestions
        .map((q, idx) => `${idx + 1}. ${q}`)
        .join('\n')}`,
    )
  }
  if (greenfieldItems.length > 0) {
    sections.push(
      `【库外共创 / 定制功能提醒（共 ${greenfieldItems.length} 项）】\n以下功能属于结合贵司业务新设计的共创项，建议一并确认业务规则与预期验收口径：\n${greenfieldItems
        .map((item) =>
          item.hours > 0
            ? `- ${item.name}（初评约 ${item.hours.toFixed(1)} h）`
            : `- ${item.name}`,
        )
        .join('\n')}`,
    )
  }
  sections.push(
    '如果不确定也没关系，我们可以先按行业常规做法为您配好初版方案，您方便时回复序号即可，感谢支持！',
  )
  return sections.join('\n\n')
}

export {
  candidateName,
  candidateOriginKey,
  candidateOriginMeta,
  candidateTitle,
  computeMergeDiff,
  type MergeDiffEntry,
  type MergeSyncPlan,
  normalizeScopeName,
  planMergeSync,
} from './scopeIdentity'

export function slotLabel(slot: string): string {
  if (slot === 'config:fields') return '涉及字段（选填）'
  if (slot === 'config:columns') return '列表展示内容（选填）'
  if (slot === 'permission') return '谁可以操作（选填）'
  if (slot === 'terminal') return '使用端（选填）'
  if (slot === 'role') return '使用角色（选填）'
  if (slot.startsWith('rule:')) return '业务说明（选填）'
  if (slot === 'atom_instance') return '标准功能'
  return slot
}

export function slotPlaceholder(slot: string): string {
  if (slot === 'config:fields') return '例如：订单号、数量（可先不填）'
  if (slot === 'config:columns') return '例如：订单号、状态（可先不填）'
  if (slot === 'permission') return '不填默认按常规权限处理'
  if (slot === 'terminal') return '例如：小程序、管理后台'
  if (slot === 'role') return '例如：管理员、客户'
  return '选填，可后续在方案清单里细化'
}

export function ruleSeverityMeta(severity: string | null): {
  label: string
  variant: 'error' | 'warning' | 'info' | 'neutral'
} {
  if (severity === 'blocking') return { label: '强校验', variant: 'error' }
  if (severity === 'warning') return { label: '预警', variant: 'warning' }
  if (severity === 'info') return { label: '参考', variant: 'info' }
  return { label: severity || '常规', variant: 'neutral' }
}

export function formatRuleDefaultParams(
  params: Record<string, unknown> | undefined,
): string {
  if (!params) return ''
  const entries = Object.entries(params)
  if (entries.length === 0) return ''
  return entries
    .map(([key, val]) => {
      const formatted =
        val === null || val === undefined
          ? '—'
          : typeof val === 'object'
            ? JSON.stringify(val)
            : String(val)
      return `${key}: ${formatted}`
    })
    .join(' · ')
}

export type MountedProjectRule = {
  id: string
  reqId: string
  reqName: string
  title: string
  content: string
  statusLabel: string
  sourceLabel: string
}

export function extractMountedProjectRules(
  requirements: ProjectRequirement[],
): MountedProjectRule[] {
  const results: MountedProjectRule[] = []
  const seen = new Set<string>()

  const pushRule = (item: MountedProjectRule) => {
    const dedupKey = `${item.reqId}::${item.content.trim().toLowerCase()}`
    if (!item.content.trim() || seen.has(dedupKey)) return
    seen.add(dedupKey)
    results.push(item)
  }

  for (const req of requirements) {
    const rawRules = Array.isArray(req.project_rules) ? req.project_rules : []
    rawRules.forEach((entry, idx) => {
      if (typeof entry === 'string') {
        const cleaned = entry.trim()
        if (cleaned) {
          pushRule({
            id: `${req.id}:pr:${idx}`,
            reqId: req.id,
            reqName: req.name,
            title: '功能挂载规则',
            content: cleaned,
            statusLabel: '已挂载',
            sourceLabel: '项目规则',
          })
        }
        return
      }
      if (!entry || typeof entry !== 'object') return
      const rec = entry as Record<string, unknown>
      if (rec.kind === 'agent_assembly_confirmation') {
        const rawConstraints = Array.isArray(rec.constraints)
          ? rec.constraints
          : rec.constraints
            ? [rec.constraints]
            : []
        rawConstraints.forEach((c, cIdx) => {
          const textVal = String(c)
            .trim()
            .replace(/^(?:约束\s*[:：]\s*)+/, '')
            .trim()
          if (textVal) {
            pushRule({
              id: `${req.id}:pr:${idx}:c:${cIdx}`,
              reqId: req.id,
              reqName: req.name,
              title: '业务约束',
              content: textVal,
              statusLabel: '已确认',
              sourceLabel: '对话约束',
            })
          }
        })
        const rawPerms = Array.isArray(rec.permissions)
          ? rec.permissions.map((p) => String(p).trim()).filter(Boolean)
          : []
        if (rawPerms.length > 0) {
          pushRule({
            id: `${req.id}:pr:${idx}:perm`,
            reqId: req.id,
            reqName: req.name,
            title: '权限边界',
            content: `允许操作角色：${rawPerms.join('、')}`,
            statusLabel: '已确认',
            sourceLabel: '权限口径',
          })
        }
        return
      }
      const title = String(
        rec.name ?? rec.code ?? rec.title ?? rec.rule_id ?? '挂载规则',
      ).trim()
      const content = String(
        rec.statement ??
          rec.description ??
          rec.condition ??
          rec.text ??
          rec.name ??
          rec.code ??
          '',
      ).trim()
      if (content) {
        pushRule({
          id: `${req.id}:pr:${idx}:obj`,
          reqId: req.id,
          reqName: req.name,
          title: title || '挂载规则',
          content,
          statusLabel: rec.status === 'draft' ? '草稿' : '已挂载',
          sourceLabel: '项目规则',
        })
      }
    })

    const scopes = Array.isArray(req.customer_scope) ? req.customer_scope : []
    scopes.forEach((line, sIdx) => {
      if (typeof line !== 'string') return
      const trimmed = line.trim()
      if (!trimmed) return
      const isConstraint = /^约束[:：]/.test(trimmed)
      const content = trimmed.replace(/^约束[:：]\s*/, '').trim()
      if (!content) return
      pushRule({
        id: `${req.id}:cs:${sIdx}`,
        reqId: req.id,
        reqName: req.name,
        title: isConstraint ? '客户业务约束' : '客户范围口径',
        content,
        statusLabel: '已落定',
        sourceLabel: '客户口径',
      })
    })
  }

  return results
}

export function buildProjectMatchKeywords(
  project: ProjectDetail,
  requirements: ProjectRequirement[],
): string[] {
  const tokens = new Set<string>()
  const rawSources = [
    project.name,
    project.industry,
    ...requirements.map((r) => r.name),
    ...requirements.map((r) => r.custom_module_path || r.module_path || ''),
  ]
  for (const src of rawSources) {
    if (!src) continue
    for (const part of src.split(/[\s/、,，·\-_]+/)) {
      const cleaned = part.trim().toLowerCase()
      if (cleaned.length >= 2) tokens.add(cleaned)
    }
  }
  return Array.from(tokens)
}

export function matchesProjectKeywords(
  haystack: string,
  keywords: string[],
): boolean {
  if (!haystack || keywords.length === 0) return false
  const lower = haystack.toLowerCase()
  return keywords.some((kw) => lower.includes(kw))
}

export function requirementOriginKey(
  req: ProjectRequirement,
): 'standard' | 'variant' | 'greenfield' {
  if (req.origin === 'greenfield' || !req.atom_version_id) {
    return 'greenfield'
  }
  if (req.origin === 'variant' || req.derived_variant_id) {
    return 'variant'
  }
  return 'standard'
}

export function originBadgeMetaByKey(
  key: 'standard' | 'variant' | 'greenfield',
): {
  label: string
  variant: 'warning' | 'info' | 'neutral'
} {
  if (key === 'greenfield') {
    return { label: '库外共创', variant: 'warning' }
  }
  if (key === 'variant') {
    return { label: '功能变体', variant: 'info' }
  }
  return { label: '标准复用', variant: 'neutral' }
}

export function isPromotableRequirement(req: ProjectRequirement): boolean {
  return (
    req.origin === 'greenfield' ||
    req.origin === 'variant' ||
    !req.atom_version_id ||
    Boolean(req.derived_variant_id)
  )
}
