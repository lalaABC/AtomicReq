import { request } from './http'

export interface ProjectMemberItem extends Record<string, unknown> {
  id: string
  project_id: string
  user_id: string
  display_name: string
  email: string | null
  role: string | null
  department: string | null
  created_at: string | null
}

export type ProjectMemberCandidate = {
  id: string
  display_name: string
  email: string
  role: string
  department: string | null
}

export type ProjectMembersResponse = {
  project_id: string
  owner_id: string | null
  items: ProjectMemberItem[]
  candidates: ProjectMemberCandidate[]
}

export function fetchProjectMembers(
  projectId: string,
): Promise<ProjectMembersResponse> {
  return request<ProjectMembersResponse>(
    `/projects/${encodeURIComponent(projectId)}/members`,
  )
}

export function addProjectMemberApi(
  projectId: string,
  userId: string,
): Promise<ProjectMemberItem> {
  return request<ProjectMemberItem>(
    `/projects/${encodeURIComponent(projectId)}/members`,
    {
      method: 'POST',
      body: JSON.stringify({ user_id: userId }),
    },
  )
}

export function removeProjectMemberApi(
  projectId: string,
  userId: string,
): Promise<{ deleted: boolean; project_id: string; user_id: string }> {
  return request(
    `/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`,
    { method: 'DELETE' },
  )
}
