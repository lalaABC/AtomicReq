import { useQuery } from '@tanstack/react-query'
import { me, type UserInfo } from './auth'
import { getToken } from './http'
import { hasPermission } from './permissions'

export * from './permissions'

export const SESSION_QUERY_KEY = ['session'] as const

/** 复用 App 已建立的 ['session'] 查询，避免为门禁再拉一次 /auth/me。 */
export function useSessionUser(): UserInfo | null {
  const { data } = useQuery({
    queryKey: SESSION_QUERY_KEY,
    queryFn: me,
    enabled: Boolean(getToken()),
    staleTime: 5 * 60_000,
  })
  return data ?? null
}

export function useHasPermission(permission: string): boolean {
  return hasPermission(useSessionUser(), permission)
}
