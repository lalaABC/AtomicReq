import {
  type CandidateReviewItem,
  type IndustrySolutionSummary,
  type ProjectRequirement,
  request,
} from './client'

export type CreateProjectFromSolutionInput = {
  solution_id: string
  code: string
  name: string
  customer_id?: string | null
  industry?: string | null
  endpoints?: string[]
  tech_stack?: string[]
  region?: string | null
  initial_brief?: string | null
}

export type ProjectFromSolutionResult = {
  id: string
  code: string
  name: string
  stage?: string
  requirement_count?: number
  total_hours?: number
}

export type CreateBlankProjectInput = {
  code: string
  name: string
  industry?: string | null
  initial_brief?: string | null
  stage?: string
}

export type CreateBlankProjectResult = {
  id: string
  code: string
  name: string
  stage: string
}

export type UpdateProjectRequirementInput = {
  name?: string
  priority?: string
  estimate?: Record<string, number>
  status?: string
  custom_module_path?: string | null
  description?: string | null
  /** 人工纠偏实现层；AI 判错时由用户改写并落库。 */
  layer?: 'frontend' | 'backend' | 'both'
  /** 人工纠偏所属页面。 */
  page_name?: string
  backend_dependencies?: string[]
  acceptance_overrides?: unknown[]
}

export type DraftGrowthCandidateInput = {
  raw_text: string
  project_id?: string | null
  model?: string | null
}

export type ProjectReviewDecisionResponse = {
  id?: string
  status?: string
  promotion_candidates_created?: number
  [key: string]: unknown
}

export function listStartupSolutions(): Promise<IndustrySolutionSummary[]> {
  return request<IndustrySolutionSummary[]>('/projects/startup-solutions')
}

export function createProjectFromSolution(
  payload: CreateProjectFromSolutionInput,
): Promise<ProjectFromSolutionResult> {
  return request<ProjectFromSolutionResult>('/projects/from-solution', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function createBlankProject(
  payload: CreateBlankProjectInput,
): Promise<CreateBlankProjectResult> {
  return request<CreateBlankProjectResult>('/projects', {
    method: 'POST',
    body: JSON.stringify({
      code: payload.code,
      name: payload.name,
      industry: payload.industry || null,
      initial_brief: payload.initial_brief || null,
      stage: payload.stage ?? 'lead',
    }),
  })
}

export function updateProjectRequirement(
  projectId: string,
  requirementId: string,
  payload: UpdateProjectRequirementInput,
): Promise<Partial<ProjectRequirement>> {
  return request<Partial<ProjectRequirement>>(
    `/projects/${encodeURIComponent(projectId)}/requirements/${encodeURIComponent(requirementId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  )
}

export function deleteProjectRequirement(
  projectId: string,
  requirementId: string,
): Promise<{ id: string; status: string }> {
  return request<{ id: string; status: string }>(
    `/projects/${encodeURIComponent(projectId)}/requirements/${encodeURIComponent(requirementId)}`,
    {
      method: 'DELETE',
    },
  )
}

export function draftGrowthCandidate(
  payload: DraftGrowthCandidateInput,
): Promise<CandidateReviewItem> {
  return request<CandidateReviewItem>('/candidates/draft', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
