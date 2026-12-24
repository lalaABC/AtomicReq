import { ROLE_FIELDS } from './constants'

export type EstimateDraft = Record<string, string>

export function formatHours(value: number | undefined): string {
  const num = Number(value ?? 0)
  return Number.isFinite(num) ? `${num.toFixed(1)}h` : '0.0h'
}

export function formatDays(value: number | undefined): string {
  const num = Number(value ?? 0)
  return Number.isFinite(num) ? `${num.toFixed(2)}d` : '0.00d'
}

export function nextVariantCode(count: number): string {
  return `MOD-${String(count + 1).padStart(3, '0')}`
}

export function estimateToDraft(
  source: Record<string, number> | null | undefined,
): EstimateDraft {
  const draft: EstimateDraft = {}
  for (const field of ROLE_FIELDS) {
    const val = source?.[field.key] ?? 0
    draft[field.key] = String(val)
  }
  return draft
}

export function draftToEstimate(draft: EstimateDraft): Record<string, number> {
  const result: Record<string, number> = {}
  for (const field of ROLE_FIELDS) {
    const parsed = Number.parseFloat(draft[field.key] ?? '0')
    result[field.key] = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0
  }
  return result
}

export function sumDraftHours(draft: EstimateDraft): number {
  return ROLE_FIELDS.reduce((acc, field) => {
    const parsed = Number.parseFloat(draft[field.key] ?? '0')
    return acc + (Number.isFinite(parsed) && parsed >= 0 ? parsed : 0)
  }, 0)
}

export function extractTechStackList(
  raw: string[] | Record<string, unknown>,
): string[] {
  if (Array.isArray(raw)) return raw.map((item) => String(item)).filter(Boolean)
  if (!raw || typeof raw !== 'object') return []
  return Object.values(raw)
    .flatMap((val) => (Array.isArray(val) ? val : [val]))
    .map((item) => String(item).trim())
    .filter(Boolean)
}
