import { request } from './http'

export interface SearchHit extends Record<string, unknown> {
  atom_id: string
  version_id: string
  code: string
  name: string
  aliases: string[]
  statement: string
  module_path: string
  family_name: string | null
  quality_score: number
  usage_count: number
  tags: string[]
  terminals: string[]
  roles: string[]
  status: string
  semver: string
  version_count: number
  estimate_total: number | null
  variant_count: number
  acceptance_count: number
  updated_at: string
}

export type SearchResponse = {
  total: number
  items: SearchHit[]
  query?: string
  mode?: string
}

export type FacetItem = { value: string; count: number }
export type FamilyFacet = {
  id: string
  code: string
  name: string
  count: number
}

export type Facets = {
  total: number
  families: FamilyFacet[]
  terminals: FacetItem[]
  roles: FacetItem[]
  domains: FacetItem[]
  capabilities: FacetItem[]
  subcapabilities: FacetItem[]
  industries: FacetItem[]
  requirement_types: FacetItem[]
}

export type AtomDetail = {
  id: string
  code: string
  name: string
  aliases: string[]
  module_path: string
  status: string
  quality_score: number
  usage_count: number
  current_version: {
    id: string
    semver: string
    status: string
    statement: string
    rules: string[]
    exclusions: string[]
    scope: Record<string, unknown>
  } | null
  rules: string[]
  exclusions: string[]
  acceptance_criteria: Array<{
    id: string
    seq: number
    scenario: string
    given?: string
    when?: string
    then?: string
  }>
  variant_options: Array<{
    id: string
    key: string
    name: string
    type: string
    default_value: unknown
    estimate_delta: Record<string, number>
  }>
}

export function searchAtoms(params: {
  q: string
  includeDrafts: boolean
  limit: number
  offset: number
  status?: string
  familyId?: string
  terminal?: string
  role?: string
}): Promise<SearchResponse> {
  const search = new URLSearchParams()
  search.set('q', params.q)
  search.set('include_drafts', String(params.includeDrafts))
  search.set('limit', String(params.limit))
  search.set('offset', String(params.offset))
  if (params.status) search.set('status', params.status)
  if (params.familyId) search.set('family_id', params.familyId)
  if (params.terminal) search.set('terminal', params.terminal)
  if (params.role) search.set('role', params.role)
  return request<SearchResponse>(`/atoms/search?${search.toString()}`)
}

export function facets(includeDrafts: boolean): Promise<Facets> {
  return request<Facets>(`/atoms/facets?include_drafts=${includeDrafts}`)
}

export function getAtom(atomId: string): Promise<AtomDetail> {
  return request<AtomDetail>(`/atoms/${encodeURIComponent(atomId)}`)
}
