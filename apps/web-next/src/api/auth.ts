import { request, setToken } from './http'

export type UserInfo = {
  id: string
  tenant_id: string
  tenant_code: string
  email: string
  display_name: string
  role: string
  /** 生效最大数据范围：own / department / all */
  data_scope?: 'own' | 'department' | 'all' | string
  /** 多角色绑定后的全部角色码；前端门禁看 roles + permissions，不看单值 role。 */
  roles: string[]
  role_ids?: string[]
  role_names?: string[]
  /** 合并后的权限码集合。 */
  permissions: string[]
  department: string | null
  is_superuser: boolean
  is_active?: boolean
}

export async function login(
  tenantCode: string,
  email: string,
  password: string,
): Promise<{ access_token: string; user: UserInfo }> {
  const result = await request<{ access_token: string; user: UserInfo }>(
    '/auth/login',
    {
      method: 'POST',
      body: JSON.stringify({ tenant_code: tenantCode, email, password }),
    },
  )
  setToken(result.access_token)
  return result
}

export function me(): Promise<UserInfo> {
  return request<UserInfo>('/auth/me')
}
