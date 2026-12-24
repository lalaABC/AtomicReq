import { request } from './http'

export type AssetStatus = 'draft' | 'active' | 'archived'
export type RequirementMode = 'required' | 'optional'
export type CowStrategy = 'fork_variant' | 'update_master' | 'local_override'

export interface ModuleVariantItemDetail extends Record<string, unknown> {
  id: string
  module_variant_id: string
  atom_id: string
  atom_code: string
  atom_name: string
  atom_version_id: string
  atom_semver: string | null
  statement: string
  feature_group: string
  requirement_mode: RequirementMode
  sort_order: number
  base_estimate: Record<string, number>
  local_estimate_override: Record<string, number> | null
  effective_estimate: Record<string, number>
  effective_total_hours: number
  disabled_in_solution: boolean
  shared_module_count: number
}

export type ModuleVariantGroup = {
  feature_group: string
  item_count: number
  total_hours: number
  items: ModuleVariantItemDetail[]
}

export interface ModuleVariantSummary extends Record<string, unknown> {
  id: string
  module_id: string | null
  code: string
  name: string
  diff_note: string | null
  tech_stack: string[] | Record<string, unknown>
  status: AssetStatus
  item_count: number
  role_hours: Record<string, number>
  total_hours: number
  total_days: number
  created_at: string | null
  updated_at: string | null
}

export interface ModuleVariantDetail extends ModuleVariantSummary {
  items: ModuleVariantItemDetail[]
  groups: ModuleVariantGroup[]
}

export type ModuleVariantCreateInput = {
  module_id?: string | null
  code: string
  name: string
  diff_note?: string | null
  tech_stack?: string[] | Record<string, unknown>
  status?: AssetStatus
}

export type ModuleVariantItemCreateInput = {
  atom_id: string
  atom_version_id?: string | null
  feature_group?: string
  requirement_mode?: RequirementMode
  sort_order?: number
  local_estimate_override?: Record<string, number> | null
}

export type EditFeatureCowInput = {
  strategy: CowStrategy
  new_code?: string | null
  name?: string | null
  statement?: string | null
  estimate?: Record<string, number> | null
  feature_group?: string | null
  requirement_mode?: RequirementMode | null
  local_estimate_override?: Record<string, number> | null
  clear_local_estimate_override?: boolean
}

export type EditFeatureCowResult = {
  strategy: CowStrategy
  module_variant_id: string
  item_id: string
  source_atom_id: string
  atom_id: string
  atom_code: string
  atom_version_id: string
  semver: string
  affected_module_variant_ids: string[]
  variant: ModuleVariantDetail
}

export type BoundSolutionModule = {
  binding_id: string
  sort_order: number
  module_variant_id: string
  module_id: string | null
  code: string
  name: string
  diff_note: string | null
  tech_stack: string[] | Record<string, unknown>
  status: AssetStatus
  base_role_hours: Record<string, number>
  base_total_hours: number
  role_hours: Record<string, number>
  total_hours: number
  total_days: number
  items: ModuleVariantItemDetail[]
  groups: ModuleVariantGroup[]
}

export interface IndustrySolutionSummary extends Record<string, unknown> {
  id: string
  industry_name: string
  code: string
  name: string
  description: string | null
  terminals: string[]
  tech_stack: Record<string, unknown> | string[]
  disabled_atom_codes: string[]
  rule_ids: string[]
  flow_ids: string[]
  status: AssetStatus
  module_count: number
  active_item_count: number
  disabled_item_count: number
  role_hours: Record<string, number>
  total_hours: number
  total_days: number
  created_at: string | null
  updated_at: string | null
}

export interface IndustrySolutionDetail extends IndustrySolutionSummary {
  modules: BoundSolutionModule[]
}

export type IndustrySolutionCreateInput = {
  industry_name: string
  code: string
  name: string
  description?: string | null
  terminals?: string[]
  tech_stack?: Record<string, unknown> | string[]
  disabled_atom_codes?: string[]
  rule_ids?: string[]
  flow_ids?: string[]
  status?: AssetStatus
}

export type SolutionDisabledAtomsInput = {
  atom_code?: string
  disabled?: boolean
  disabled_atom_codes?: string[]
}

export type AtomLineageReference = {
  module_variant_id: string
  code: string
  name: string
  status: AssetStatus
  item_id: string
  feature_group: string
  requirement_mode: RequirementMode
  atom_version_id: string
}

export type AtomLineage = {
  atom_id: string
  atom_code: string
  atom_name: string
  reference_count: number
  module_variants: AtomLineageReference[]
}

export type ModuleVariantLineageReference = {
  solution_id: string
  code: string
  name: string
  industry_name: string
  status: AssetStatus
  sort_order: number
}

export type ModuleVariantLineage = {
  module_variant_id: string
  code: string
  name: string
  reference_count: number
  industry_solutions: ModuleVariantLineageReference[]
}

export function listIndustrySolutions(params?: {
  industryName?: string
  status?: string
}): Promise<IndustrySolutionSummary[]> {
  const search = new URLSearchParams()
  if (params?.industryName) search.set('industry_name', params.industryName)
  if (params?.status) search.set('status', params.status)
  const qs = search.toString()
  return request<IndustrySolutionSummary[]>(
    qs ? `/industry-solutions?${qs}` : '/industry-solutions',
  )
}

export function getIndustrySolution(
  solutionId: string,
): Promise<IndustrySolutionDetail> {
  return request<IndustrySolutionDetail>(
    `/industry-solutions/${encodeURIComponent(solutionId)}`,
  )
}

export function createIndustrySolution(
  payload: IndustrySolutionCreateInput,
): Promise<IndustrySolutionDetail> {
  return request<IndustrySolutionDetail>('/industry-solutions', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function deleteIndustrySolution(
  solutionId: string,
): Promise<{ id: string; status: string }> {
  return request(`/industry-solutions/${encodeURIComponent(solutionId)}`, {
    method: 'DELETE',
  })
}

export function bindSolutionModule(
  solutionId: string,
  moduleVariantId: string,
  sortOrder = 0,
): Promise<IndustrySolutionDetail> {
  return request<IndustrySolutionDetail>(
    `/industry-solutions/${encodeURIComponent(solutionId)}/modules`,
    {
      method: 'POST',
      body: JSON.stringify({
        module_variant_id: moduleVariantId,
        sort_order: sortOrder,
      }),
    },
  )
}

export function unbindSolutionModule(
  solutionId: string,
  moduleVariantId: string,
): Promise<IndustrySolutionDetail> {
  return request<IndustrySolutionDetail>(
    `/industry-solutions/${encodeURIComponent(solutionId)}/modules/${encodeURIComponent(moduleVariantId)}`,
    {
      method: 'DELETE',
    },
  )
}

export function updateSolutionDisabledAtoms(
  solutionId: string,
  payload: SolutionDisabledAtomsInput,
): Promise<IndustrySolutionDetail> {
  return request<IndustrySolutionDetail>(
    `/industry-solutions/${encodeURIComponent(solutionId)}/disabled-atoms`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  )
}

export function listModuleVariants(params?: {
  moduleId?: string
  status?: string
}): Promise<ModuleVariantSummary[]> {
  const search = new URLSearchParams()
  if (params?.moduleId) search.set('module_id', params.moduleId)
  if (params?.status) search.set('status', params.status)
  const qs = search.toString()
  return request<ModuleVariantSummary[]>(
    qs ? `/module-variants?${qs}` : '/module-variants',
  )
}

export function getModuleVariant(
  variantId: string,
): Promise<ModuleVariantDetail> {
  return request<ModuleVariantDetail>(
    `/module-variants/${encodeURIComponent(variantId)}`,
  )
}

export function createModuleVariant(
  payload: ModuleVariantCreateInput,
): Promise<ModuleVariantDetail> {
  return request<ModuleVariantDetail>('/module-variants', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function deleteModuleVariant(
  variantId: string,
): Promise<{ id: string; status: string }> {
  return request(`/module-variants/${encodeURIComponent(variantId)}`, {
    method: 'DELETE',
  })
}

export function addModuleVariantItem(
  variantId: string,
  payload: ModuleVariantItemCreateInput,
): Promise<{ item_id: string; variant: ModuleVariantDetail }> {
  return request(`/module-variants/${encodeURIComponent(variantId)}/items`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function removeModuleVariantItem(
  variantId: string,
  itemId: string,
): Promise<{ id: string; status: string; variant: ModuleVariantDetail }> {
  return request(
    `/module-variants/${encodeURIComponent(variantId)}/items/${encodeURIComponent(itemId)}`,
    {
      method: 'DELETE',
    },
  )
}

export function editFeatureCow(
  variantId: string,
  itemId: string,
  payload: EditFeatureCowInput,
): Promise<EditFeatureCowResult> {
  return request<EditFeatureCowResult>(
    `/module-variants/${encodeURIComponent(variantId)}/items/${encodeURIComponent(itemId)}/edit-feature`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}

export function getAtomLineage(atomId: string): Promise<AtomLineage> {
  return request<AtomLineage>(
    `/asset-hierarchy/atoms/${encodeURIComponent(atomId)}/lineage`,
  )
}

export function getModuleVariantLineage(
  variantId: string,
): Promise<ModuleVariantLineage> {
  return request<ModuleVariantLineage>(
    `/asset-hierarchy/module-variants/${encodeURIComponent(variantId)}/lineage`,
  )
}
