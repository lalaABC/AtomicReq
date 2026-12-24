import type { ClosureIssue } from '../../../api/closureReview'

export function isAcceptanceIssue(
  issue: Pick<ClosureIssue, 'dimension' | 'title'>,
): boolean {
  const text = `${issue.dimension ?? ''} ${issue.title ?? ''}`
  return /验收|完成标准/.test(text)
}

export function appendAcceptanceOverride(
  requirement: { acceptance_overrides?: unknown[] },
  value: string,
): unknown[] {
  const note = value.trim()
  const existing = Array.isArray(requirement.acceptance_overrides)
    ? [...requirement.acceptance_overrides]
    : []
  if (!note) return existing
  const already = existing.some(
    (item) => typeof item === 'string' && item.trim() === note,
  )
  return already ? existing : [...existing, note]
}

/** 判断某条建议回答是否属于扩张范围/加工作量的备选项。 */
export function isScopeExpandingOption(text: string): boolean {
  return /增范围|另计工时|另行计费|额外工时/.test(text)
}

/** 提取某条缺口用于「最小范围一键补齐」的首选保守口径；若均标明增范围则返回 null。 */
export function minimalScopeOptionOf(
  issue: Pick<ClosureIssue, 'suggested_answers'>,
): string | null {
  const answers = (issue.suggested_answers ?? [])
    .map((item) => item.trim())
    .filter(Boolean)
  if (answers.length === 0) return null
  return answers.find((item) => !isScopeExpandingOption(item)) ?? null
}
