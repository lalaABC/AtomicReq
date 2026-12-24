import type { BadgeVariant } from '@astryxdesign/core'
import type { ProjectRequirement } from '../../../api/client'
import type {
  ClosureIssue,
  ClosureReviewResult,
  ClosureSeverity,
  ClosureVerdict,
} from '../../../api/closureReview'

export type ClosureStatusKind =
  | 'loading'
  | 'reviewing'
  | 'error'
  | 'unreviewed'
  | 'empty'
  | 'closed'
  | 'gaps'
  | 'insufficient'
  | 'stale'

type ClosureStatusPresentation = {
  kind: ClosureStatusKind
  label: string
  variant: BadgeVariant
}

export function closureStatusPresentation(
  kind: ClosureStatusKind,
  issueCount: number,
  pendingEstimateCount = 0,
): ClosureStatusPresentation {
  switch (kind) {
    case 'loading':
    case 'reviewing':
      return { kind, label: '审查中', variant: 'info' }
    case 'error':
      return { kind, label: '审查失败·重试', variant: 'error' }
    case 'empty':
      return { kind, label: '清单为空', variant: 'neutral' }
    case 'unreviewed':
      return { kind, label: '待完善审查', variant: 'neutral' }
    case 'closed':
      return pendingEstimateCount > 0
        ? {
            kind,
            label: `待评估工时 ${pendingEstimateCount}`,
            variant: 'warning',
          }
        : { kind, label: '已闭环 · 已评估', variant: 'success' }
    case 'gaps':
      return {
        kind,
        label: issueCount > 0 ? `待补缺口 ${issueCount}` : '存在缺口',
        variant: 'warning',
      }
    case 'insufficient':
      return { kind, label: '依据不足', variant: 'warning' }
    case 'stale':
      return { kind, label: '待复审评估', variant: 'warning' }
  }
}

const SEVERITY_ORDER: Record<ClosureSeverity, number> = {
  blocker: 0,
  clarify: 1,
  suggestion: 2,
}

export function closureIssueKey(issue: ClosureIssue, index: number): string {
  return `${index}-${issue.title}`
}

export function sortClosureIssues(issues: ClosureIssue[]): ClosureIssue[] {
  return [...issues].sort(
    (left, right) =>
      SEVERITY_ORDER[left.severity] - SEVERITY_ORDER[right.severity],
  )
}

export function closureSeverityPresentation(severity: ClosureSeverity): {
  label: string
  variant: BadgeVariant
} {
  if (severity === 'blocker') {
    return { label: '必须补齐', variant: 'error' }
  }
  if (severity === 'clarify') {
    return { label: '需要澄清', variant: 'warning' }
  }
  return { label: '可选优化', variant: 'info' }
}

export function closureVerdictLabel(verdict: ClosureVerdict): string {
  if (verdict === 'closed') return '范围已闭环'
  if (verdict === 'gaps') return '存在缺口'
  return '依据不足'
}

export function shortScopeHash(value: string | null | undefined): string {
  if (!value) return '—'
  return value.length <= 14 ? value : `${value.slice(0, 14)}…`
}

export function formatReviewTime(value: string | null | undefined): string {
  if (!value) return '时间未知'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
    .format(date)
    .replace(/\//g, '-')
}

export function includedRequirementsOf(
  requirements: ProjectRequirement[],
): ProjectRequirement[] {
  return requirements.filter((requirement) => requirement.status === 'included')
}

export function resolveIssueRequirements(
  issue: ClosureIssue,
  requirements: ProjectRequirement[],
): {
  valid: ProjectRequirement[]
  missingIds: string[]
} {
  const byId = new Map(
    includedRequirementsOf(requirements).map((requirement) => [
      requirement.id,
      requirement,
    ]),
  )
  const seen = new Set<string>()
  const valid: ProjectRequirement[] = []
  const missingIds: string[] = []

  for (const rawId of issue.requirement_ids) {
    const id = rawId.trim()
    if (!id || seen.has(id)) continue
    seen.add(id)
    const requirement = byId.get(id)
    if (requirement) {
      valid.push(requirement)
    } else {
      missingIds.push(id)
    }
  }

  return { valid, missingIds }
}

export function closureLiveMessage(
  kind: ClosureStatusKind,
  issueCount: number,
): string {
  switch (kind) {
    case 'loading':
      return '正在读取范围闭环审核状态。'
    case 'reviewing':
      return '正在发起 AI 范围闭环审核，请稍候。'
    case 'error':
      return '审核服务不可用，请重试。'
    case 'empty':
      return '当前方案没有纳入本期的需求。'
    case 'unreviewed':
      return '当前方案尚未发起逻辑审查。'
    case 'closed':
      return '逻辑已闭环审查通过。'
    case 'gaps':
      return `逻辑审查发现 ${issueCount} 个缺口，建议先补齐或说明。`
    case 'insufficient':
      return '逻辑审查依据不足，需要补充范围说明与验收标准。'
    case 'stale':
      return '方案已变更，确认完善后可复审并评估工时。'
  }
}

export type ClosureTriggerSpec = {
  label: string
  tooltip: string
  variant: 'secondary' | 'ghost'
  hasPopover: boolean
}

export function closureTriggerSpec({
  statusKind,
  displayIssuesCount,
  summary,
  pendingEstimateCount,
}: {
  statusKind: ClosureStatusKind
  displayIssuesCount: number
  summary?: string
  pendingEstimateCount: number
}): ClosureTriggerSpec {
  switch (statusKind) {
    case 'loading':
    case 'reviewing':
      return {
        label: '审查中…',
        tooltip: '正在核查功能、流程与规则逻辑闭环并准备评估工时',
        variant: 'secondary',
        hasPopover: false,
      }
    case 'closed':
      return pendingEstimateCount > 0
        ? {
            label: `待评估工时 (${pendingEstimateCount})`,
            tooltip: `逻辑已闭环，仍有 ${pendingEstimateCount} 项库外共创功能待评估工时`,
            variant: 'secondary',
            hasPopover: true,
          }
        : {
            label: '已闭环 · 已评估',
            tooltip:
              summary || '逻辑闭环审查通过且共创工时已完整评估，点击查看详情',
            variant: 'secondary',
            hasPopover: true,
          }
    case 'stale':
      return {
        label: '待复审评估',
        tooltip: '方案口径或清单已更新，完善后点击复审并评估工时',
        variant: 'secondary',
        hasPopover: true,
      }
    case 'gaps':
      return {
        label:
          displayIssuesCount > 0
            ? `待补缺口 ${displayIssuesCount}`
            : '存在缺口',
        tooltip: summary || '点击打开审查抽屉逐项回答并补齐逻辑缺口',
        variant: 'secondary',
        hasPopover: false,
      }
    case 'insufficient':
      return {
        label: '依据不足',
        tooltip: summary || '点击打开审查抽屉补充业务口径',
        variant: 'secondary',
        hasPopover: false,
      }
    case 'error':
      return {
        label: '审查失败',
        tooltip: '审查服务异常，点击查看详情并重试',
        variant: 'secondary',
        hasPopover: false,
      }
    case 'empty':
      return {
        label: '发起逻辑审查',
        tooltip: '纳入本期需求后可完善逻辑并发起审查',
        variant: 'ghost',
        hasPopover: false,
      }
    case 'unreviewed':
      return {
        label: '发起逻辑审查',
        tooltip: '先完善描述、页面与规则，再主动发起逻辑审查与缺口排查',
        variant: 'secondary',
        hasPopover: false,
      }
  }
}

export function closureResultAnnouncement(data: ClosureReviewResult): string {
  const report = data.review
  if (!report) {
    return data.status === 'stale'
      ? '方案已变更，需要重新审查。'
      : '当前方案尚未发起逻辑审查。'
  }
  if (data.status === 'stale') {
    return `方案已变更，旧报告曾判定${closureVerdictLabel(report.verdict)}，请重新审查。`
  }
  if (report.verdict === 'closed') {
    return '逻辑已闭环审查通过。'
  }
  if (report.verdict === 'gaps') {
    return `逻辑审查发现 ${report.issues.length} 个缺口，请查看证据并补齐。`
  }
  return '逻辑审查依据不足，请补充范围说明与验收标准。'
}
