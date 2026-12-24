import type { UserInfo } from '../api/auth'

/**
 * 统一权限判断：以 `/auth/me` 返回的多角色合并 `permissions` 为唯一事实源。
 */
export function hasPermission(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
  permission: string,
): boolean {
  if (!user?.permissions?.length) return false
  return user.permissions.includes(permission)
}

export function hasAnyPermission(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
  permissions: readonly string[],
): boolean {
  if (!user?.permissions?.length) return false
  return permissions.some((code) => user.permissions.includes(code))
}

export function canViewAssets(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'asset.view')
}

export function canEditAssets(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'asset.edit')
}

export function canReviewPromotions(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'promotion.review')
}

export function canApproveProjectReview(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'review.approve')
}

export function canSubmitProjectReview(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'review.submit')
}

export function canCreateProject(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'project.create')
}

export function canEditProject(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'project.edit')
}

export function canEditScope(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'scope.edit')
}

export function canChatAgent(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'agent.chat')
}

export function canGeneratePrototype(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'prototype.generate')
}

export function canManageRbac(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'rbac.manage')
}

export function canManageAiHub(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'ai_hub.manage')
}

export function canViewAudit(
  user: Pick<UserInfo, 'permissions'> | null | undefined,
): boolean {
  return hasPermission(user, 'audit.view')
}

export function needsDepartmentAssignment(
  user: Pick<UserInfo, 'data_scope' | 'department'> | null | undefined,
): boolean {
  return user?.data_scope === 'department' && !user.department?.trim()
}
