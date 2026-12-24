/** 权限码：手工维护需求工时（商务组长/评审负责人与系统管理员）。 */
export const ESTIMATE_EDIT_PERMISSION = 'estimate.edit'

/** 纯函数：给门禁与单测共用，不依赖 React。 */
export function hasPermission(
  user: { permissions?: string[] | null } | null | undefined,
  permission: string,
): boolean {
  return Boolean(user?.permissions?.includes(permission))
}
