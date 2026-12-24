import { updateProjectRequirement } from '../../../api/batch1'
import { createProjectMemory, type ProjectDetail } from '../../../api/client'
import {
  type ClosureIssue,
  draftClosureAcceptance,
} from '../../../api/closureReview'
import { resolveIssueRequirements } from './closureSignals'
import {
  appendAcceptanceOverride,
  isAcceptanceIssue,
  isScopeExpandingOption,
  minimalScopeOptionOf,
} from './scopeClarification'

export const GLOBAL_TARGET_KEY = '__project_global__'
export { isScopeExpandingOption, minimalScopeOptionOf }

export type BatchCandidateItem = {
  key: string
  issue: ClosureIssue
  note: string
}

export function collectMinimalScopeBatch(
  entries: { key: string; issue: ClosureIssue }[],
  fixedKeys: ReadonlySet<string>,
): BatchCandidateItem[] {
  const result: BatchCandidateItem[] = []
  for (const entry of entries) {
    if (fixedKeys.has(entry.key)) continue
    if (entry.issue.severity === 'suggestion') continue
    const note = minimalScopeOptionOf(entry.issue)
    if (!note) continue
    result.push({ key: entry.key, issue: entry.issue, note })
  }
  return result
}

/**
 * 把一条质检缺口的确认口径落成结构化项目记忆（业务决策），不再往
 * initial_brief 或需求描述尾巴拼字符串：AI 装配、原型、估时与质检都会严守。
 * 验收缺口仍然直写 acceptance_overrides（验收标准与需求正文是两种事实）。
 */
function closureScopeKey(issue: ClosureIssue): string | null {
  return issue.fingerprint ? `closure:${issue.fingerprint}` : null
}

function closureSourceRef(
  issue: ClosureIssue,
  requirementIds: string[],
): Record<string, unknown> {
  return {
    origin: 'closure_review_fix',
    issue_title: issue.title,
    issue_fingerprint: issue.fingerprint ?? null,
    requirement_ids: requirementIds,
  }
}

export async function applyClosureIssueFix(params: {
  project: ProjectDetail
  issue: ClosureIssue
  note: string
  targetIds?: string[]
}): Promise<{ count: number; memory: boolean; isAcceptance: boolean }> {
  const { project, issue, note } = params
  if (project.revision_locked) {
    throw new Error('当前项目已锁版，请先开启新修订版后再修改。')
  }
  const { valid } = resolveIssueRequirements(issue, project.requirements)
  const resolvedTargets =
    params.targetIds && params.targetIds.length > 0
      ? params.targetIds
      : valid.length === 0
        ? [GLOBAL_TARGET_KEY]
        : valid.map((req) => req.id)

  const relatedIds = resolvedTargets.filter((id) => id !== GLOBAL_TARGET_KEY)
  const isAcceptance = isAcceptanceIssue(issue)

  if (
    resolvedTargets.length === 1 &&
    resolvedTargets[0] === GLOBAL_TARGET_KEY
  ) {
    // 项目级口径：直接写项目记忆（已拍板决策），关联需求为空即项目全局。
    await createProjectMemory(project.id, {
      category: 'decision',
      title: issue.title,
      content: note.trim(),
      scope_key: closureScopeKey(issue),
      source: 'human',
      source_ref: closureSourceRef(issue, []),
    })
    return { count: 1, memory: true, isAcceptance: false }
  }

  if (isAcceptance) {
    // 验收缺口：直写每条需求的 acceptance_overrides（可观察验收与决策分离）。
    let perReqDrafts: Record<string, string> = {}
    if (relatedIds.length > 1) {
      try {
        perReqDrafts = await draftClosureAcceptance(project.id, relatedIds)
      } catch {
        perReqDrafts = {}
      }
    }
    let updatedCount = 0
    for (const reqId of relatedIds) {
      const req = project.requirements.find(
        (item) => item.id === reqId && item.status === 'included',
      )
      if (!req) continue
      const tailoredNote = (perReqDrafts[reqId] ?? '').trim() || note
      const acceptance_overrides = appendAcceptanceOverride(req, tailoredNote)
      await updateProjectRequirement(project.id, reqId, {
        acceptance_overrides,
      })
      updatedCount += 1
    }
    if (updatedCount === 0) {
      throw new Error('当前关联需求已移出本期范围，请重新查看。')
    }
    // 验收口径同时沉淀为决策记忆，便于后续装配与质检复用。
    await createProjectMemory(project.id, {
      category: 'decision',
      title: issue.title,
      content: note.trim(),
      scope_key: closureScopeKey(issue),
      source: 'human',
      source_ref: closureSourceRef(issue, relatedIds),
    })
    return { count: updatedCount, memory: true, isAcceptance: true }
  }

  // 业务决策缺口：一条缺口只写 1 条项目记忆，关联需求 id 全放进 source_ref，
  // 绝不按需求条数刷出 N 条正文重复的记忆。同指纹再次补齐时自动取代旧口径。
  const stillIncluded = relatedIds.filter((reqId) =>
    project.requirements.some(
      (item) => item.id === reqId && item.status === 'included',
    ),
  )
  if (stillIncluded.length === 0) {
    throw new Error('当前关联需求已移出本期范围，请重新查看。')
  }
  await createProjectMemory(project.id, {
    category: 'decision',
    title: issue.title,
    content: note.trim(),
    scope_key: closureScopeKey(issue),
    source: 'human',
    source_ref: closureSourceRef(issue, stillIncluded),
  })
  return { count: stillIncluded.length, memory: true, isAcceptance: false }
}

/** 质检「豁免此项」：客户确认接受该缺口，写入已知悉豁免记忆并让后续复审不再报。 */
export async function waiveClosureIssue(params: {
  project: ProjectDetail
  issue: ClosureIssue
}): Promise<void> {
  const { project, issue } = params
  if (project.revision_locked) {
    throw new Error('当前项目已锁版，请先开启新修订版后再操作。')
  }
  if (!issue.fingerprint) {
    throw new Error('这条缺口缺少稳定指纹，请先重新发起一次质检再豁免。')
  }
  const { valid } = resolveIssueRequirements(issue, project.requirements)
  await createProjectMemory(project.id, {
    category: 'waiver',
    title: issue.title,
    content: `${issue.title}：客户已确认接受，本期不处理。${issue.suggestion ? `处理建议留档：${issue.suggestion}` : ''}`,
    scope_key: `waiver:${issue.fingerprint}`,
    source: 'closure_review',
    source_ref: {
      issue_fingerprint: issue.fingerprint,
      issue_title: issue.title,
      requirement_ids: valid.map((req) => req.id),
    },
  })
}
