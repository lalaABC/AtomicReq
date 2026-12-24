import type {
  ProjectDetail,
  ProjectFlowItem,
  ProjectRequirement,
} from '../../api/client'
import type { ProjectPageEntry } from './pageListModel'

export interface MobilePageSpecTarget {
  id: string
  title: string
  module: string
  channelLabel?: string
}

export function normalizeKey(value: string | null | undefined): string {
  return String(value || '')
    .trim()
    .toLowerCase()
    .replace(/\s+/g, '')
}

export function extractStringList(raw: unknown): string[] {
  if (!Array.isArray(raw)) return []
  const result: string[] = []
  for (const item of raw) {
    if (typeof item === 'string' && item.trim()) {
      result.push(item.trim())
    } else if (item && typeof item === 'object') {
      const obj = item as Record<string, unknown>
      const text = String(
        obj.title ||
          obj.name ||
          obj.label ||
          obj.rule ||
          obj.content ||
          obj.text ||
          obj.description ||
          '',
      ).trim()
      if (text) result.push(text)
    }
  }
  return result
}

function bigramOverlap(a: string, b: string): number {
  if (a.length < 2 || b.length < 2) return 0
  const gramsA = new Set<string>()
  for (let i = 0; i < a.length - 1; i += 1) gramsA.add(a.slice(i, i + 2))
  let hits = 0
  for (let i = 0; i < b.length - 1; i += 1) {
    if (gramsA.has(b.slice(i, i + 2))) hits += 1
  }
  return hits
}

export function matchProjectPage(
  uiPages: ProjectPageEntry[],
  activePage: MobilePageSpecTarget | null,
): ProjectPageEntry | null {
  if (!activePage || uiPages.length === 0) return null
  const idKey = normalizeKey(activePage.id)
  const titleKey = normalizeKey(activePage.title)

  const byExactName = uiPages.find((p) => normalizeKey(p.name) === titleKey)
  if (byExactName) return byExactName

  const byPartial = uiPages.find((p) => {
    const pName = normalizeKey(p.name)
    return (
      pName.length >= 2 &&
      titleKey.length >= 2 &&
      (pName.includes(titleKey) || titleKey.includes(pName))
    )
  })
  if (byPartial) return byPartial

  const byCode = uiPages.find(
    (p) => normalizeKey(p.pageCode) === idKey || normalizeKey(p.id) === idKey,
  )
  if (
    byCode &&
    (!titleKey || bigramOverlap(titleKey, normalizeKey(byCode.name)) >= 1)
  ) {
    return byCode
  }
  return null
}

export function resolvePageRequirements(
  project: ProjectDetail,
  uiPages: ProjectPageEntry[],
  activePage: MobilePageSpecTarget | null,
): {
  matchedPage: ProjectPageEntry | null
  requirements: ProjectRequirement[]
} {
  const matchedPage = matchProjectPage(uiPages, activePage)
  const allReqs = project.requirements ?? []
  if (matchedPage && matchedPage.requirementIds.length > 0) {
    const idSet = new Set(matchedPage.requirementIds)
    return {
      matchedPage,
      requirements: allReqs.filter((req) => idSet.has(req.id)),
    }
  }
  if (!activePage) return { matchedPage, requirements: [] }
  const titleKey = normalizeKey(activePage.title)
  const moduleKey = normalizeKey(activePage.module)
  const byNameOverlap = allReqs.filter((req) => {
    const rName = normalizeKey(req.name || req.customer_name)
    const pName = normalizeKey(req.page_name)
    if (pName && (pName === titleKey || titleKey.includes(pName))) return true
    return bigramOverlap(titleKey, rName) >= 2
  })
  if (byNameOverlap.length > 0) {
    return { matchedPage, requirements: byNameOverlap }
  }
  return {
    matchedPage,
    requirements: allReqs.filter((req) => {
      const mod = normalizeKey(req.custom_module_path || req.module_path)
      return Boolean(moduleKey && mod?.includes(moduleKey))
    }),
  }
}

export function requirementDisplayName(
  req: ProjectRequirement,
  demoMode: boolean,
): string {
  if (demoMode && req.customer_name?.trim()) return req.customer_name.trim()
  return req.name?.trim() || req.customer_name?.trim() || req.code
}

export function requirementSummary(req: ProjectRequirement): string {
  const scoped = req.effective_scope?.description?.trim()
  if (scoped) return scoped
  return String(req.description || '').trim()
}

export function splitScopeTagsAndNotes(
  req: ProjectRequirement,
  summary: string,
): { shortTags: string[]; scopeNotes: string[] } {
  const shortTags: string[] = []
  const scopeNotes: string[] = []
  const seen = new Set<string>()
  const summaryKey = normalizeKey(summary)

  const addTag = (raw: string) => {
    const clean = raw.trim()
    if (!clean || seen.has(clean)) return
    seen.add(clean)
    shortTags.push(clean)
  }

  for (const role of req.effective_scope?.roles ?? []) {
    addTag(String(role || ''))
  }
  if (!shortTags.length && req.role?.trim()) {
    addTag(req.role)
  }

  for (const item of req.customer_scope ?? []) {
    const clean = String(item || '').trim()
    if (!clean || seen.has(clean)) continue
    if (summaryKey && normalizeKey(clean) === summaryKey) continue
    seen.add(clean)
    if (clean.length <= 12) {
      shortTags.push(clean)
    } else {
      scopeNotes.push(clean)
    }
  }
  return {
    shortTags: shortTags.slice(0, 6),
    scopeNotes: scopeNotes.slice(0, 4),
  }
}

export function matchRelatedFlows(
  flows: ProjectFlowItem[],
  requirements: ProjectRequirement[],
): ProjectFlowItem[] {
  if (flows.length === 0 || requirements.length === 0) return []
  const codes = new Set(
    requirements
      .flatMap((req) => [req.code, req.atom_code || ''])
      .map((c) => normalizeKey(c))
      .filter(Boolean),
  )
  return flows.filter(
    (flow) =>
      flow.status !== 'archived' &&
      (flow.related_requirement_codes ?? []).some((code) =>
        codes.has(normalizeKey(code)),
      ),
  )
}
