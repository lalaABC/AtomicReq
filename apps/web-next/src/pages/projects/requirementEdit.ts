/**
 * Pure draft/patch helpers for the requirement detail drawer.
 *
 * Contract notes:
 * - `acceptance_overrides` is a lossless JSON array: string entries stay strings,
 *   object entries keep every unknown key, and unsupported JSON values are kept
 *   verbatim instead of being coerced.
 * - The requirement PATCH endpoint applies only non-null fields. An omitted or
 *   `null` field means "no change", so clearing a nullable text field must send
 *   an empty string.
 * - `acceptance_overrides` shadows the atom version acceptance. An empty array
 *   means "inherit from the atom version", so untouched overrides are never sent.
 */

export const ACCEPTANCE_FIELDS = ['scenario', 'given', 'when', 'then'] as const
export type AcceptanceField = (typeof ACCEPTANCE_FIELDS)[number]

export const DEFAULT_ESTIMATE_ROLES = [
  'product',
  'design',
  'frontend',
  'backend',
  'test',
] as const

export type EstimateDraft = Record<string, string>

type StructuredAcceptanceDraft = {
  key: string
  kind: 'structured'
  original: Record<string, unknown>
  scenario: string
  scenarioFallback: string
  given: string
  when: string
  then: string
  isNew: boolean
}

export type AcceptanceDraftItem =
  | {
      key: string
      kind: 'text'
      text: string
      originalText: string | null
      isNew: boolean
    }
  | StructuredAcceptanceDraft
  | {
      key: string
      kind: 'raw'
      value: unknown
    }

export type RequirementEditSource = {
  name?: string | null
  description?: string | null
  priority?: string | null
  status?: string | null
  role?: string | null
  terminal?: string | null
  acceptance_overrides?: unknown
  estimate?: Record<string, number> | null
}

export type RequirementEditDraft = {
  name: string
  description: string
  priority: string
  status: string
  role: string
  terminals: string[]
  acceptance: AcceptanceDraftItem[]
  estimate: EstimateDraft
}

export type RequirementPatch = {
  name?: string
  description?: string
  priority?: string
  status?: string
  role?: string
  terminal?: string
  acceptance_overrides?: unknown[]
  estimate?: Record<string, number>
}

let acceptanceKeySeed = 0

function nextAcceptanceKey(prefix: string): string {
  acceptanceKeySeed += 1
  return `${prefix}-${acceptanceKeySeed}`
}

export function parseTerminals(raw: string | null | undefined): string[] {
  if (!raw) return []
  return raw
    .split(/[,，、/|]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

export function parseHours(raw: string | undefined): number {
  const parsed = Number.parseFloat(raw ?? '0')
  if (!Number.isFinite(parsed) || parsed < 0) return 0
  return Math.round(parsed * 100) / 100
}

export function estimateToDraft<Role extends string>(
  estimate: Record<string, number> | null | undefined,
  roles: readonly Role[],
): Record<Role, string> {
  const draft = {} as Record<Role, string>
  for (const role of roles) {
    draft[role] = String(Number(estimate?.[role] ?? 0))
  }
  return draft
}

function normalizePriority(raw: string | null | undefined): string {
  return raw && ['P0', 'P1', 'P2'].includes(raw) ? raw : 'P1'
}

function normalizeStatus(raw: string | null | undefined): string {
  return raw === 'excluded' ? 'excluded' : 'included'
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function stringOf(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function firstString(...values: unknown[]): string {
  for (const value of values) {
    if (typeof value === 'string') return value
  }
  return ''
}

function hasOwn(record: Record<string, unknown>, key: string): boolean {
  return Object.hasOwn(record, key)
}

/**
 * Objects with non-string scenario/given/when/then values are not safely editable
 * with text inputs, so they are kept as raw entries.
 */
function isStructuredAcceptance(record: Record<string, unknown>): boolean {
  for (const field of ACCEPTANCE_FIELDS) {
    if (hasOwn(record, field) && typeof record[field] !== 'string') return false
  }
  const looksLikeAcceptance =
    ACCEPTANCE_FIELDS.some((field) => typeof record[field] === 'string') ||
    ['title', 'text', 'name'].some((field) => typeof record[field] === 'string')
  return looksLikeAcceptance
}

export function createAcceptanceDraft(raw: unknown): AcceptanceDraftItem[] {
  if (!Array.isArray(raw)) return []
  const items: AcceptanceDraftItem[] = []
  for (const entry of raw) {
    if (typeof entry === 'string') {
      items.push({
        key: nextAcceptanceKey('text'),
        kind: 'text',
        text: entry,
        originalText: entry,
        isNew: false,
      })
      continue
    }
    if (isRecord(entry) && isStructuredAcceptance(entry)) {
      const scenarioFallback = firstString(
        entry.scenario,
        entry.title,
        entry.text,
        entry.name,
      )
      items.push({
        key: nextAcceptanceKey('structured'),
        kind: 'structured',
        original: entry,
        scenario: scenarioFallback,
        scenarioFallback,
        given: stringOf(entry.given),
        when: stringOf(entry.when),
        // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
        then: stringOf(entry.then),
        isNew: false,
      })
      continue
    }
    items.push({
      key: nextAcceptanceKey('raw'),
      kind: 'raw',
      value: entry,
    })
  }
  return items
}

export function createBlankAcceptanceItem(
  kind: 'text' | 'structured',
): AcceptanceDraftItem {
  if (kind === 'text') {
    return {
      key: nextAcceptanceKey('text'),
      kind: 'text',
      text: '',
      originalText: null,
      isNew: true,
    }
  }
  return {
    key: nextAcceptanceKey('structured'),
    kind: 'structured',
    original: {},
    scenario: '',
    scenarioFallback: '',
    given: '',
    when: '',
    // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
    then: '',
    isNew: true,
  }
}

export function acceptanceExtraKeys(item: AcceptanceDraftItem): string[] {
  if (item.kind !== 'structured') return []
  return Object.keys(item.original).filter(
    (key) => !(ACCEPTANCE_FIELDS as readonly string[]).includes(key),
  )
}

export function serializeAcceptanceDraft(
  items: readonly AcceptanceDraftItem[],
): unknown[] {
  const serialized: unknown[] = []
  for (const item of items) {
    if (item.kind === 'text') {
      if (item.isNew && item.text.trim() === '') continue
      serialized.push(item.text)
      continue
    }
    if (item.kind === 'raw') {
      serialized.push(item.value)
      continue
    }

    const next: Record<string, unknown> = { ...item.original }
    if (item.isNew) {
      next.scenario = item.scenario
      next.given = item.given
      next.when = item.when
      // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
      next.then = item.then
      if (
        ACCEPTANCE_FIELDS.every(
          (field) => String(next[field] ?? '').trim() === '',
        )
      ) {
        continue
      }
    } else {
      if (hasOwn(item.original, 'scenario')) {
        next.scenario = item.scenario
      } else if (
        item.scenario !== item.scenarioFallback &&
        item.scenario.trim() !== ''
      ) {
        next.scenario = item.scenario
      }
      for (const field of ['given', 'when', 'then'] as const) {
        if (hasOwn(item.original, field)) {
          next[field] = item[field]
        } else if (item[field].trim() !== '') {
          next[field] = item[field]
        }
      }
    }
    serialized.push(next)
  }
  return serialized
}

function canonicalJson(value: unknown): string {
  if (value === null || value === undefined) return 'null'
  if (typeof value === 'number') {
    return Number.isFinite(value) ? JSON.stringify(value) : `"${String(value)}"`
  }
  if (typeof value === 'string' || typeof value === 'boolean') {
    return JSON.stringify(value)
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => canonicalJson(item)).join(',')}]`
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, item]) => item !== undefined)
      .sort(([left], [right]) => (left < right ? -1 : left > right ? 1 : 0))
    return `{${entries
      .map(([key, item]) => `${JSON.stringify(key)}:${canonicalJson(item)}`)
      .join(',')}}`
  }
  return JSON.stringify(String(value))
}

export function jsonEqual(left: unknown, right: unknown): boolean {
  return canonicalJson(left) === canonicalJson(right)
}

function normalizeTerminals(terminals: readonly string[]): string[] {
  const seen = new Set<string>()
  const normalized: string[] = []
  for (const terminal of terminals) {
    const value = terminal.trim()
    if (!value || seen.has(value)) continue
    seen.add(value)
    normalized.push(value)
  }
  return normalized
}

function sameTerminalSet(
  left: readonly string[],
  right: readonly string[],
): boolean {
  if (left.length !== right.length) return false
  const rightSet = new Set(right)
  return left.every((item) => rightSet.has(item))
}

function roundToBackendQuantum(value: number): number {
  return Math.round(value * 100) / 100
}

export function createRequirementEditDraft(
  source: RequirementEditSource,
  roles: readonly string[] = DEFAULT_ESTIMATE_ROLES,
): RequirementEditDraft {
  return {
    name: source.name ?? '',
    description: source.description ?? '',
    priority: normalizePriority(source.priority),
    status: normalizeStatus(source.status),
    role: source.role ?? '',
    terminals: parseTerminals(source.terminal),
    acceptance: createAcceptanceDraft(source.acceptance_overrides),
    estimate: estimateToDraft(source.estimate, roles),
  }
}

export function buildRequirementPatch(
  source: RequirementEditSource,
  draft: RequirementEditDraft,
  roles: readonly string[] = DEFAULT_ESTIMATE_ROLES,
): RequirementPatch {
  const patch: RequirementPatch = {}

  const originalName = source.name ?? ''
  const nextName = draft.name.trim()
  if (nextName !== originalName.trim()) patch.name = nextName

  const originalDescription = source.description ?? ''
  const nextDescription = draft.description.trim()
  if (nextDescription !== originalDescription.trim()) {
    // null is ignored by the PATCH endpoint, so empty string is the clear signal.
    patch.description = nextDescription
  }

  const originalPriority = normalizePriority(source.priority)
  if (draft.priority !== originalPriority) patch.priority = draft.priority

  const originalStatus = normalizeStatus(source.status)
  if (draft.status !== originalStatus) patch.status = draft.status

  const originalRole = (source.role ?? '').trim()
  const nextRole = draft.role.trim()
  if (nextRole !== originalRole) {
    // null is ignored by the PATCH endpoint; empty string clears the role.
    patch.role = nextRole
  }

  const originalTerminals = normalizeTerminals(parseTerminals(source.terminal))
  const nextTerminals = normalizeTerminals(draft.terminals)
  if (!sameTerminalSet(originalTerminals, nextTerminals)) {
    // Preserve the project's canonical separator only when the user changed it.
    patch.terminal = nextTerminals.join(' / ')
  }

  const originalAcceptance = Array.isArray(source.acceptance_overrides)
    ? source.acceptance_overrides
    : []
  const nextAcceptance = serializeAcceptanceDraft(draft.acceptance)
  if (!jsonEqual(originalAcceptance, nextAcceptance)) {
    // [] is meaningful: it drops project overrides and restores inheritance.
    patch.acceptance_overrides = nextAcceptance
  }

  const originalEstimate = source.estimate ?? {}
  const nextEstimate: Record<string, number> = { ...originalEstimate }
  let estimateChanged = false
  for (const role of roles) {
    const current = parseHours(draft.estimate[role])
    const originalValue = Number(originalEstimate[role] ?? 0)
    const original = Number.isFinite(originalValue)
      ? roundToBackendQuantum(originalValue)
      : 0
    if (current !== original) {
      nextEstimate[role] = current
      estimateChanged = true
    }
  }
  if (estimateChanged) patch.estimate = nextEstimate

  return patch
}
