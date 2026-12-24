import type { DropdownMenuOption } from '@astryxdesign/core/DropdownMenu'
import { Icon } from '@astryxdesign/core/Icon'
import {
  Cog6ToothIcon,
  DocumentTextIcon,
  UsersIcon,
} from '@heroicons/react/24/outline'
import { directoryHref, navigate } from './router'

export function buildAccountMenuItems({
  allowManageRbac,
  allowManageAi,
  onLogout,
}: {
  allowManageRbac: boolean
  allowManageAi: boolean
  onLogout: () => void
}): DropdownMenuOption[] {
  const adminItems: DropdownMenuOption[] = [
    ...(allowManageRbac
      ? ([
          {
            id: 'users',
            label: '成员与权限',
            icon: <Icon icon={UsersIcon} size="sm" />,
            onClick: () => navigate(directoryHref('users')),
          },
        ] satisfies DropdownMenuOption[])
      : []),
    ...(allowManageAi
      ? ([
          {
            id: 'ai',
            label: '智能体中心',
            icon: <Icon icon={Cog6ToothIcon} size="sm" />,
            onClick: () => navigate(directoryHref('ai')),
          },
        ] satisfies DropdownMenuOption[])
      : []),
    {
      id: 'templates',
      label: '文档模板',
      icon: <Icon icon={DocumentTextIcon} size="sm" />,
      onClick: () => navigate(directoryHref('templates')),
    },
  ]

  return [
    ...adminItems,
    ...(adminItems.length > 0
      ? ([{ type: 'divider' }] satisfies DropdownMenuOption[])
      : []),
    { id: 'logout', label: '退出登录', onClick: onLogout },
  ]
}
