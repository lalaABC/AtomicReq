import { request } from '../../../api/client'
import { PROMOTION_TYPE_OPTIONS } from './constants'
import type {
  ExtendedCandidateItem,
  ExtendedDraft,
  PromotionTypeKey,
  RoleKey,
  SolutionFeatureRow,
} from './types'

export function promotionMeta(type: string | undefined) {
  return (
    PROMOTION_TYPE_OPTIONS.find((item) => item.value === type) ??
    PROMOTION_TYPE_OPTIONS[1]
  )
}

export function hasDraft(
  item: ExtendedCandidateItem,
): item is ExtendedCandidateItem & { draft: ExtendedDraft } {
  return Boolean(
    (item.draft as ExtendedDraft)?.code && (item.draft as ExtendedDraft)?.name,
  )
}

export function resolvePromotionType(
  item: ExtendedCandidateItem,
): PromotionTypeKey {
  const raw =
    item.promotion_type ||
    (hasDraft(item) ? item.draft.promotion_type : undefined) ||
    'standard_feature'
  const matched = PROMOTION_TYPE_OPTIONS.find((opt) => opt.value === raw)
  return matched ? matched.value : 'standard_feature'
}

export function normalizeRoleEstimate(
  estimate: Record<string, number> | undefined,
): Record<RoleKey, number> {
  const src = estimate ?? {}
  const toNum = (v: unknown) => {
    const n = Number(v)
    return Number.isFinite(n) && n >= 0 ? Number(n.toFixed(1)) : 0
  }
  return {
    product: toNum(src.product ?? src.pm),
    design: toNum(src.design ?? src.ui),
    frontend: toNum(src.frontend ?? src.fe),
    backend: toNum(src.backend ?? src.be),
    test: toNum(src.test ?? src.qa),
  }
}

export function sumRoleEstimate(estimate: Record<RoleKey, number>): number {
  return Number(
    (
      estimate.product +
      estimate.design +
      estimate.frontend +
      estimate.backend +
      estimate.test
    ).toFixed(1),
  )
}

export function originalHoursOf(item: ExtendedCandidateItem): number {
  const roi = item.roi ?? (hasDraft(item) ? item.draft.roi : undefined)
  if (roi && typeof roi.original_hours === 'number' && roi.original_hours > 0) {
    return roi.original_hours
  }
  if (!hasDraft(item)) return 0
  return sumRoleEstimate(normalizeRoleEstimate(item.draft.estimate))
}

export function reuseFactorOf(item: ExtendedCandidateItem): number {
  const roi = item.roi ?? (hasDraft(item) ? item.draft.roi : undefined)
  if (
    roi &&
    typeof roi.reuse_factor === 'number' &&
    roi.reuse_factor > 0 &&
    roi.reuse_factor <= 1
  ) {
    return roi.reuse_factor
  }
  return 0.32
}

export function computeRoi(originalHours: number, reuseFactor: number) {
  const safeOriginal = Number.isFinite(originalHours)
    ? Math.max(0, originalHours)
    : 0
  const reuseHours = Number((safeOriginal * reuseFactor).toFixed(1))
  const savedHours = Number(Math.max(0, safeOriginal - reuseHours).toFixed(1))
  const savedDays = Number((savedHours / 8).toFixed(2))
  const efficiencyPct =
    safeOriginal > 0
      ? Math.round((savedHours / safeOriginal) * 100)
      : Math.round((1 - reuseFactor) * 100)
  return {
    originalHours: Number(safeOriginal.toFixed(1)),
    reuseHours,
    savedHours,
    savedDays,
    efficiencyPct,
  }
}

export function extractAcceptanceStrings(raw: unknown): string[] {
  if (!Array.isArray(raw)) return []
  return raw
    .map((entry) => {
      if (typeof entry === 'string') return entry
      if (entry && typeof entry === 'object' && 'scenario' in entry) {
        return String((entry as { scenario?: unknown }).scenario ?? '')
      }
      return ''
    })
    .filter(Boolean)
}

export function deriveSolutionRows(
  item: ExtendedCandidateItem,
): SolutionFeatureRow[] {
  if (!hasDraft(item)) return []
  const draft = item.draft
  const rawList =
    (Array.isArray(draft.features) && draft.features.length
      ? draft.features
      : Array.isArray(draft.items) && draft.items.length
        ? draft.items
        : null) ?? null

  if (rawList) {
    return rawList.map((row, index) => {
      const estHours = row.estimate
        ? sumRoleEstimate(normalizeRoleEstimate(row.estimate))
        : 0
      const hours =
        typeof row.hours === 'number' && row.hours >= 0
          ? Number(row.hours.toFixed(1))
          : estHours
      return {
        id: row.id || `sf-${index + 1}`,
        included: true,
        moduleName:
          row.module_name ||
          row.module ||
          draft.module_path?.split('/')[0] ||
          '核心业务模块',
        featureGroup:
          row.feature_group ||
          row.group ||
          draft.module_path?.split('/')[1] ||
          '默认分组',
        featureName: row.name || `子功能 ${index + 1}`,
        hours,
      }
    })
  }

  const totalOrig = originalHoursOf(item)
  const segments = (
    draft.module_path ||
    item.module_path ||
    '核心业务模块/基础能力'
  )
    .split(/[/›>]/)
    .map((s) => s.trim())
    .filter(Boolean)
  const modName = segments[0] || '核心业务模块'
  const grpName = segments[1] || '标准能力分组'
  const criteria = extractAcceptanceStrings(draft.acceptance)

  if (criteria.length >= 2) {
    const perRow = Number((totalOrig / criteria.length).toFixed(1))
    return criteria.map((text, idx) => ({
      id: `sf-${idx + 1}`,
      included: true,
      moduleName: modName,
      featureGroup: grpName,
      featureName: text,
      hours: perRow,
    }))
  }

  return [
    {
      id: 'sf-1',
      included: true,
      moduleName: modName,
      featureGroup: grpName,
      featureName: draft.name,
      hours: totalOrig || 16,
    },
  ]
}

export function patchCandidateDraft(
  candidateId: string,
  payload: {
    promotion_type?: PromotionTypeKey
    reuse_factor?: number
    original_hours?: number
    estimate?: Record<string, number>
    code?: string
    name?: string
    module_path?: string
    domain?: string | null
    statement?: string
    acceptance?: Array<{ scenario: string; category: string }>
  },
): Promise<ExtendedCandidateItem> {
  return request<ExtendedCandidateItem>(
    `/candidates/${encodeURIComponent(candidateId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  )
}

/** 读取服务端 AI 微调留下的已应用动作，供审核人核对。 */
export function appliedTweaks(item: ExtendedCandidateItem): string[] {
  const raw = (item.draft as unknown as Record<string, unknown>)?.last_tweak
  if (!raw || typeof raw !== 'object') return []
  const applied = (raw as { applied?: unknown }).applied
  if (!Array.isArray(applied)) return []
  return applied.filter((entry): entry is string => typeof entry === 'string')
}

export function listAllCandidates(): Promise<{
  total: number
  items: ExtendedCandidateItem[]
}> {
  return request<{ total: number; items: ExtendedCandidateItem[] }>(
    '/candidates?review_status=&limit=100',
  )
}
