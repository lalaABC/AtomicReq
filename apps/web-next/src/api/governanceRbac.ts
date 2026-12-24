import { type DataScope, mergeMaxDataScope } from './governance'
import { governanceRequest } from './governanceClient'

export interface RbacRoleMember {
  id: string
  display_name: string
  email: string
  department: string | null
  is_active: boolean
}

export interface RbacRole extends Record<string, unknown> {
  id: string
  code: string
  name: string
  description: string | null
  is_system: boolean
  data_scope: DataScope
  permissions: string[]
  member_count?: number
  members?: RbacRoleMember[]
  created_at?: string | null
  updated_at?: string | null
}

export interface RbacRoleCreateInput {
  code: string
  name: string
  description?: string | null
  data_scope: DataScope
  permissions: string[]
}

export interface RbacRoleUpdateInput {
  name?: string
  description?: string | null
  data_scope?: DataScope
  permissions?: string[]
}

export async function listRbacRoles(): Promise<RbacRole[]> {
  const data = await governanceRequest<RbacRole[] | { items: RbacRole[] }>(
    '/rbac/roles',
  )
  return Array.isArray(data) ? data : (data.items ?? [])
}

export function createRbacRole(
  payload: RbacRoleCreateInput,
): Promise<RbacRole> {
  return governanceRequest<RbacRole>('/rbac/roles', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateRbacRole(
  roleId: string,
  payload: RbacRoleUpdateInput,
): Promise<RbacRole> {
  return governanceRequest<RbacRole>(
    `/rbac/roles/${encodeURIComponent(roleId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  )
}

export function deleteRbacRole(roleId: string): Promise<void> {
  return governanceRequest<void>(`/rbac/roles/${encodeURIComponent(roleId)}`, {
    method: 'DELETE',
  })
}

export function resetRbacRole(roleId: string): Promise<RbacRole> {
  return governanceRequest<RbacRole>(
    `/rbac/roles/${encodeURIComponent(roleId)}/reset`,
    { method: 'POST' },
  )
}

export interface DepartmentMember {
  id: string
  display_name: string
  email: string
  role: string
  is_active: boolean
}

export interface DepartmentItem extends Record<string, unknown> {
  id: string
  name: string
  description: string | null
  member_count: number
  project_count: number
  members?: DepartmentMember[]
  created_at?: string | null
  updated_at?: string | null
}

export async function listDepartments(): Promise<DepartmentItem[]> {
  const data = await governanceRequest<DepartmentItem[]>('/rbac/departments')
  return Array.isArray(data) ? data : []
}

export function createDepartment(payload: {
  name: string
  description?: string | null
}): Promise<DepartmentItem> {
  return governanceRequest<DepartmentItem>('/rbac/departments', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateDepartment(
  departmentId: string,
  payload: { name?: string; description?: string | null },
): Promise<DepartmentItem> {
  return governanceRequest<DepartmentItem>(
    `/rbac/departments/${encodeURIComponent(departmentId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  )
}

export function deleteDepartment(departmentId: string): Promise<void> {
  return governanceRequest<void>(
    `/rbac/departments/${encodeURIComponent(departmentId)}`,
    { method: 'DELETE' },
  )
}

export interface UserRoleAssignment {
  user_id: string
  role_ids: string[]
  role_codes: string[]
  roles: RbacRole[]
  data_scope: DataScope
  permissions: string[]
}

function normalizeUserRoleAssignment(
  userId: string,
  raw: unknown,
): UserRoleAssignment {
  const obj = (raw && typeof raw === 'object' ? raw : {}) as {
    user_id?: string
    role_ids?: string[]
    role_codes?: string[]
    roles?: RbacRole[]
    data_scope?: DataScope
    permissions?: string[]
  }
  const roles = Array.isArray(obj.roles) ? obj.roles : []
  const roleIds = Array.isArray(obj.role_ids)
    ? obj.role_ids
    : roles.map((r) => r.id)
  const roleCodes = Array.isArray(obj.role_codes)
    ? obj.role_codes
    : roles.map((r) => r.code)
  const dataScope =
    obj.data_scope ?? mergeMaxDataScope(roles.map((r) => r.data_scope))
  const permissions = Array.isArray(obj.permissions)
    ? obj.permissions
    : Array.from(new Set(roles.flatMap((r) => r.permissions)))

  return {
    user_id: obj.user_id ?? userId,
    role_ids: roleIds,
    role_codes: roleCodes,
    roles,
    data_scope: dataScope,
    permissions,
  }
}

export async function getUserRoles(
  userId: string,
): Promise<UserRoleAssignment> {
  const data = await governanceRequest<unknown>(
    `/rbac/users/${encodeURIComponent(userId)}/roles`,
  )
  return normalizeUserRoleAssignment(userId, data)
}

export async function updateUserRoles(
  userId: string,
  roleIds: string[],
): Promise<UserRoleAssignment> {
  const data = await governanceRequest<unknown>(
    `/rbac/users/${encodeURIComponent(userId)}/roles`,
    {
      method: 'PUT',
      body: JSON.stringify({ role_ids: roleIds }),
    },
  )
  return normalizeUserRoleAssignment(userId, data)
}
