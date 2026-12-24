import { ROLE_FIELDS, SEMVER_RE } from './constants'
import type { FullAtomVersion, RoleKey } from './types'

export function makeLocalId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export function emptyEstimate(): Record<RoleKey, string> {
  return {
    product: '0',
    design: '0',
    frontend: '0',
    backend: '0',
    test: '0',
  }
}

export function estimateToDraft(
  source: Record<string, number> | undefined | null,
): Record<RoleKey, string> {
  const result = emptyEstimate()
  if (!source) return result
  for (const field of ROLE_FIELDS) {
    const raw = source[field.key] ?? source[field.alias]
    if (typeof raw === 'number' && Number.isFinite(raw)) {
      result[field.key] = String(raw)
    }
  }
  return result
}

export function parseHours(value: string): number | null {
  const trimmed = value.trim()
  if (!trimmed) return 0
  const parsed = Number(trimmed)
  if (!Number.isFinite(parsed) || parsed < 0) return null
  return Math.round(parsed * 100) / 100
}

export function nextMinorSemver(
  versions: FullAtomVersion[] | undefined,
  fallback: string,
): string {
  const existing = new Set<string>()
  let maxTuple: [number, number, number] | null = null
  for (const item of versions ?? []) {
    existing.add(item.semver)
    const match = SEMVER_RE.exec(item.semver)
    if (!match) continue
    const tuple: [number, number, number] = [
      Number(match[1]),
      Number(match[2]),
      Number(match[3]),
    ]
    if (
      !maxTuple ||
      tuple[0] > maxTuple[0] ||
      (tuple[0] === maxTuple[0] && tuple[1] > maxTuple[1]) ||
      (tuple[0] === maxTuple[0] &&
        tuple[1] === maxTuple[1] &&
        tuple[2] > maxTuple[2])
    ) {
      maxTuple = tuple
    }
  }
  const baseMatch = SEMVER_RE.exec(fallback)
  const major = maxTuple ? maxTuple[0] : baseMatch ? Number(baseMatch[1]) : 0
  let minor = maxTuple
    ? maxTuple[1] + 1
    : baseMatch
      ? Number(baseMatch[2]) + 1
      : 1
  let candidate = `${major}.${minor}.0`
  while (existing.has(candidate)) {
    minor += 1
    candidate = `${major}.${minor}.0`
  }
  return candidate
}

export function defaultAtomCode(suggestedSequence: number): string {
  const num = Math.max(1, suggestedSequence)
  return `AT-${String(num).padStart(3, '0')}`
}

export function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter(
    (item): item is string =>
      typeof item === 'string' && item.trim().length > 0,
  )
}

export function formatHours(value: number): string {
  return `${value.toFixed(1)}h`
}

export function formatDays(hours: number): string {
  return `${(hours / 8).toFixed(2)}d`
}
