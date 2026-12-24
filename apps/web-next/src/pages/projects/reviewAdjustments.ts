import type { ProjectRequirement } from '../../api/client'
import { ESTIMATE_ROLES } from './projectMeta'

export type EstimateRole = (typeof ESTIMATE_ROLES)[number]
export type RoleEstimate = Record<EstimateRole, number>

export type DraftAdjustment = {
  estimate: RoleEstimate
  reason: string
}

export type ReviewAdjustmentPayload = {
  requirement_id: string
  estimate: RoleEstimate
  reason: string
}

export type ReviewSummary = {
  originalTotal: number
  adjustedTotal: number
  netDelta: number
  changedCount: number
  packedAdjustments: ReviewAdjustmentPayload[]
}

export function roundHours(value: number): number {
  return Math.round(value * 10) / 10
}

export function normalizeRoleEstimate(
  estimate?: Record<string, number> | null,
): RoleEstimate {
  const result = {} as RoleEstimate
  for (const key of ESTIMATE_ROLES) {
    const raw = Number(estimate?.[key] ?? 0)
    result[key] = Number.isFinite(raw) && raw >= 0 ? roundHours(raw) : 0
  }
  return result
}

export function sumRoleEstimate(estimate: RoleEstimate): number {
  return roundHours(
    ESTIMATE_ROLES.reduce((sum, key) => sum + (estimate[key] ?? 0), 0),
  )
}

export function hasEstimateChanged(
  before: RoleEstimate,
  after: RoleEstimate,
): boolean {
  return ESTIMATE_ROLES.some(
    (key) => Math.round(before[key] * 10) !== Math.round(after[key] * 10),
  )
}

/**
 * 顶栏「核定并批准」与面板批准共用：同一份调时草稿、同一个打包口径，
 * 避免顶栏用空 adjustments 把评审人录入的调时静默丢弃。
 */
export function packReviewSummary(
  requirements: ProjectRequirement[],
  draftAdjustments: Record<string, DraftAdjustment>,
): ReviewSummary {
  let originalTotal = 0
  let adjustedTotal = 0
  const packedAdjustments: ReviewAdjustmentPayload[] = []
  for (const req of requirements) {
    const orig = normalizeRoleEstimate(req.estimate)
    const origSum = sumRoleEstimate(orig)
    originalTotal += origSum
    const draft = draftAdjustments[req.id]
    if (draft && hasEstimateChanged(orig, draft.estimate)) {
      adjustedTotal += sumRoleEstimate(draft.estimate)
      packedAdjustments.push({
        requirement_id: req.id,
        estimate: draft.estimate,
        reason: draft.reason.trim(),
      })
    } else {
      adjustedTotal += origSum
    }
  }
  const roundedOriginal = roundHours(originalTotal)
  const roundedAdjusted = roundHours(adjustedTotal)
  return {
    originalTotal: roundedOriginal,
    adjustedTotal: roundedAdjusted,
    netDelta: roundHours(roundedAdjusted - roundedOriginal),
    changedCount: packedAdjustments.length,
    packedAdjustments,
  }
}
