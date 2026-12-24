import { Button, Text } from '@astryxdesign/core'
import { AppShell } from '@astryxdesign/core/AppShell'
import { Avatar } from '@astryxdesign/core/Avatar'
import { BreadcrumbItem, Breadcrumbs } from '@astryxdesign/core/Breadcrumbs'
import {
  DropdownMenu,
  type DropdownMenuOption,
} from '@astryxdesign/core/DropdownMenu'
import { HStack } from '@astryxdesign/core/HStack'
import { Icon } from '@astryxdesign/core/Icon'
import { NavIcon } from '@astryxdesign/core/NavIcon'
import {
  SideNav,
  SideNavCollapseButton,
  SideNavItem,
  SideNavSection,
} from '@astryxdesign/core/SideNav'
import { StackItem } from '@astryxdesign/core/Stack'
import { TextInput } from '@astryxdesign/core/TextInput'
import { TopNav, TopNavHeading } from '@astryxdesign/core/TopNav'
import {
  ArrowsRightLeftIcon,
  BoltIcon,
  CircleStackIcon,
  ClipboardDocumentCheckIcon,
  Cog6ToothIcon,
  CubeIcon,
  FolderIcon,
  HomeIcon,
  MagnifyingGlassIcon,
  RectangleGroupIcon,
  RocketLaunchIcon,
  SparklesIcon,
  SquaresPlusIcon,
} from '@heroicons/react/24/outline'
import {
  ArrowsRightLeftIcon as ArrowsRightLeftSolidIcon,
  BoltIcon as BoltSolidIcon,
  CircleStackIcon as CircleStackSolidIcon,
  ClipboardDocumentCheckIcon as ClipboardDocumentCheckSolidIcon,
  FolderIcon as FolderSolidIcon,
  HomeIcon as HomeSolidIcon,
  RectangleGroupIcon as RectangleGroupSolidIcon,
  RocketLaunchIcon as RocketLaunchSolidIcon,
  SquaresPlusIcon as SquaresPlusSolidIcon,
} from '@heroicons/react/24/solid'
import { type MouseEvent, type ReactNode, useEffect, useState } from 'react'
import type { UserInfo } from '../api/client'
import {
  canApproveProjectReview,
  canEditAssets,
  canManageAiHub,
  canManageRbac,
  canReviewPromotions,
  canViewAssets,
} from '../auth/permissions'
import { roleLabel } from '../pages/projects/projectMeta'
import { buildAccountMenuItems } from './accountMenuItems'
import { GlobalCopilotDrawer } from './GlobalCopilotDrawer'
import {
  allProjectsHref,
  atomsHref,
  candidatesHref,
  type DirectorySection,
  modulesHref,
  navigate,
  projectHref,
  projectsHref,
  reviewQueueHref,
  rulesHref,
  solutionsHref,
  WORKSPACE_TAB_LABELS,
  WORKSPACE_TABS,
  type WorkspaceTab,
} from './router'

const SIDENAV_COLLAPSED_STORAGE_KEY = 'atomicreq_sidenav_collapsed'

function readStoredCollapse(fallback: boolean): boolean {
  try {
    const raw = window.localStorage.getItem(SIDENAV_COLLAPSED_STORAGE_KEY)
    if (raw === '1') return true
    if (raw === '0') return false
  } catch {
    // 忽略受限环境存储异常
  }
  return fallback
}

function writeStoredCollapse(collapsed: boolean): void {
  try {
    window.localStorage.setItem(
      SIDENAV_COLLAPSED_STORAGE_KEY,
      collapsed ? '1' : '0',
    )
  } catch {
    // 忽略受限环境存储异常
  }
}

function navLinkProps(href: string) {
  return {
    href,
    onClick: (event: MouseEvent) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
        return
      }
      event.preventDefault()
      navigate(href)
    },
  }
}

export type ProjectShellContext = {
  id: string
  code: string
  name: string
  tab: WorkspaceTab
}

type Props = {
  user: UserInfo | null
  activeNav:
    | 'projects'
    | 'project'
    | 'projectsAll'
    | 'reviews'
    | 'solutions'
    | 'modules'
    | 'atoms'
    | 'rules'
    | 'candidates'
    | DirectorySection
  onLogout: () => void
  breadcrumb: { parent: string; current: string; parentHref?: string }
  projectContext?: ProjectShellContext | null
  activeProject?: { id: string; code: string; name: string } | null
  projectCount?: number
  pendingReviewCount?: number
  pendingCandidateCount?: number
  children: ReactNode
}

/**
 * 公共应用壳：沿用 Astryx 官方 AppShell + SideNav 原生能力；
 * 右上角仅向管理员与资产维护人员开放「资产维护助手」，系统配置收纳于左下角字符头像菜单。
 */
export function AppShellLayout({
  user,
  activeNav,
  breadcrumb,
  projectContext,
  activeProject,
  projectCount,
  pendingReviewCount,
  pendingCandidateCount,
  children,
  onLogout,
}: Props) {
  const [searchQuery, setSearchQuery] = useState('')
  const navProject = projectContext ?? activeProject ?? null
  const allowAssets = canViewAssets(user)
  const allowEditAssets = canEditAssets(user)
  const allowReviewProjects = canApproveProjectReview(user)
  const allowReviewCandidates = canReviewPromotions(user)
  const allowManageRbac = canManageRbac(user)
  const allowManageAi = canManageAiHub(user)
  const showTodoSection = allowReviewProjects || allowReviewCandidates
  const canUseAssetCopilot =
    allowEditAssets || allowReviewCandidates || allowManageAi || allowManageRbac

  const [sideNavCollapsed, setSideNavCollapsed] = useState(() =>
    readStoredCollapse(Boolean(projectContext)),
  )

  const handleCollapseChange = (next: boolean) => {
    setSideNavCollapsed(next)
    writeStoredCollapse(next)
  }

  const avatarName = user?.display_name?.trim() || '未登录'
  const avatarInitial = avatarName.slice(0, 1)
  const roleDisplay =
    user?.role_names && user.role_names.length > 0
      ? user.role_names.join(' / ')
      : roleLabel(user?.role)
  const accountLabel = `${avatarName} · ${roleDisplay}`

  const accountMenuItems: DropdownMenuOption[] = buildAccountMenuItems({
    allowManageRbac,
    allowManageAi,
    onLogout,
  })

  const [isCopilotOpen, setIsCopilotOpen] = useState(false)

  useEffect(() => {
    if (!canUseAssetCopilot) return
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'j') {
        event.preventDefault()
        setIsCopilotOpen((open) => !open)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [canUseAssetCopilot])

  const submitSearch = () => {
    const trimmed = searchQuery.trim()
    navigate(allProjectsHref(trimmed || undefined))
  }

  return (
    <AppShell
      variant="elevated"
      contentPadding={0}
      style={{ height: '100%', minHeight: 0 }}
      topNav={
        <TopNav
          label="顶部导航"
          heading={
            <TopNavHeading
              heading="AtomicReq"
              headingHref={projectsHref()}
              logo={<NavIcon icon={<Icon icon={CubeIcon} size="sm" />} />}
            />
          }
          startContent={
            <StackItem style={{ maxWidth: '22rem', minWidth: 0 }}>
              <Breadcrumbs variant="supporting" label="位置">
                <BreadcrumbItem
                  href={
                    breadcrumb.parentHref ??
                    (activeNav === 'projects' || activeNav === 'projectsAll'
                      ? projectsHref()
                      : atomsHref())
                  }
                >
                  {breadcrumb.parent}
                </BreadcrumbItem>
                <BreadcrumbItem>
                  <Text type="supporting" maxLines={1}>
                    {breadcrumb.current}
                  </Text>
                </BreadcrumbItem>
              </Breadcrumbs>
            </StackItem>
          }
          centerContent={
            <StackItem
              size="fill"
              style={{ maxWidth: '18rem', minWidth: '8rem' }}
            >
              <TextInput
                label="全局搜索"
                isLabelHidden
                value={searchQuery}
                onChange={setSearchQuery}
                placeholder="搜项目编号或名称…"
                startIcon={MagnifyingGlassIcon}
                hasClear
                size="sm"
                inputMode="search"
                enterKeyHint="search"
                width="100%"
                onKeyDown={(event) => {
                  if (event.nativeEvent.isComposing || event.keyCode === 229)
                    return
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    submitSearch()
                  }
                }}
              />
            </StackItem>
          }
          endContent={
            canUseAssetCopilot ? (
              <Button
                label="资产维护助手 (⌘J)"
                variant="ghost"
                size="sm"
                icon={<Icon icon={SparklesIcon} size="sm" />}
                onClick={() => setIsCopilotOpen((open) => !open)}
              />
            ) : undefined
          }
        />
      }
      sideNav={
        <SideNav
          collapsible={{
            isCollapsed: sideNavCollapsed,
            onCollapsedChange: handleCollapseChange,
            hasButton: false,
            buttonLabel: '展开或收起侧边导航',
          }}
          footer={
            sideNavCollapsed ? (
              <DropdownMenu
                placement="above"
                alignment="start"
                menuWidth="13rem"
                items={accountMenuItems}
                renderTrigger={(triggerProps) => (
                  <Avatar
                    {...triggerProps}
                    name={avatarInitial}
                    alt={accountLabel}
                    tooltip={accountLabel}
                    size="sm"
                  />
                )}
              />
            ) : (
              <HStack gap={1} hAlign="between" vAlign="center" wrap="nowrap">
                <StackItem size="fill" style={{ minWidth: 0 }}>
                  <DropdownMenu
                    placement="above"
                    alignment="start"
                    menuWidth="13rem"
                    hasChevron={false}
                    items={accountMenuItems}
                    button={{
                      label: accountLabel,
                      variant: 'ghost',
                      size: 'sm',
                      icon: (
                        <Avatar
                          name={avatarInitial}
                          alt={accountLabel}
                          tooltip={false}
                          size="xsm"
                        />
                      ),
                      endContent: <Icon icon={Cog6ToothIcon} size="sm" />,
                      width: '100%',
                    }}
                  />
                </StackItem>
                <SideNavCollapseButton />
              </HStack>
            )
          }
          footerIcons={sideNavCollapsed ? <SideNavCollapseButton /> : undefined}
        >
          <SideNavSection title="工作空间">
            <SideNavItem
              label="首页"
              icon={HomeIcon}
              selectedIcon={HomeSolidIcon}
              {...navLinkProps(projectsHref())}
              isSelected={activeNav === 'projects' && !projectContext}
            />
            <SideNavItem
              label="全部项目"
              icon={FolderIcon}
              selectedIcon={FolderSolidIcon}
              {...navLinkProps(allProjectsHref())}
              isSelected={activeNav === 'projectsAll'}
              endContent={
                projectCount === undefined ? undefined : (
                  <Text type="supporting" hasTabularNumbers>
                    {projectCount}
                  </Text>
                )
              }
            />
          </SideNavSection>

          {navProject && (
            <SideNavSection title="最近项目">
              <SideNavItem
                label={navProject.name || navProject.code}
                icon={RocketLaunchIcon}
                selectedIcon={RocketLaunchSolidIcon}
                {...navLinkProps(projectHref(navProject.id, 'scope'))}
                collapsible={{ defaultIsCollapsed: true }}
              >
                {WORKSPACE_TABS.map((tab, index) => (
                  <SideNavItem
                    key={tab}
                    label={`${index + 1}. ${WORKSPACE_TAB_LABELS[tab]}`}
                    isSelected={projectContext?.tab === tab}
                    {...navLinkProps(projectHref(navProject.id, tab))}
                  />
                ))}
              </SideNavItem>
            </SideNavSection>
          )}

          {showTodoSection && (
            <SideNavSection title="待我处理">
              {allowReviewProjects && (
                <SideNavItem
                  label="项目待审"
                  icon={ClipboardDocumentCheckIcon}
                  selectedIcon={ClipboardDocumentCheckSolidIcon}
                  {...navLinkProps(reviewQueueHref())}
                  isSelected={activeNav === 'reviews'}
                  endContent={
                    pendingReviewCount !== undefined &&
                    pendingReviewCount > 0 ? (
                      <Text type="supporting" hasTabularNumbers>
                        {pendingReviewCount}
                      </Text>
                    ) : undefined
                  }
                />
              )}
              {allowReviewCandidates && (
                <SideNavItem
                  label="入库待审"
                  icon={SquaresPlusIcon}
                  selectedIcon={SquaresPlusSolidIcon}
                  {...navLinkProps(candidatesHref())}
                  isSelected={activeNav === 'candidates'}
                  endContent={
                    pendingCandidateCount !== undefined &&
                    pendingCandidateCount > 0 ? (
                      <Text type="supporting" hasTabularNumbers>
                        {pendingCandidateCount}
                      </Text>
                    ) : undefined
                  }
                />
              )}
            </SideNavSection>
          )}

          {allowAssets && (
            <SideNavSection title="标准资产库">
              <SideNavItem
                label="行业方案库"
                icon={RectangleGroupIcon}
                selectedIcon={RectangleGroupSolidIcon}
                isSelected={
                  activeNav === 'solutions' || activeNav === 'industries'
                }
                {...navLinkProps(solutionsHref())}
              />
              <SideNavItem
                label="功能模块库"
                icon={BoltIcon}
                selectedIcon={BoltSolidIcon}
                isSelected={activeNav === 'modules'}
                {...navLinkProps(modulesHref())}
              />
              <SideNavItem
                label="标准功能库"
                icon={CircleStackIcon}
                selectedIcon={CircleStackSolidIcon}
                {...navLinkProps(atomsHref())}
                isSelected={activeNav === 'atoms'}
              />
              <SideNavItem
                label="规则与流程库"
                icon={ArrowsRightLeftIcon}
                selectedIcon={ArrowsRightLeftSolidIcon}
                isSelected={activeNav === 'rules'}
                {...navLinkProps(rulesHref())}
              />
            </SideNavSection>
          )}
        </SideNav>
      }
    >
      {children}
      {canUseAssetCopilot && (
        <GlobalCopilotDrawer
          isOpen={isCopilotOpen}
          onClose={() => setIsCopilotOpen(false)}
          activeSection={activeNav}
          canReviewCandidates={allowReviewCandidates}
        />
      )}
    </AppShell>
  )
}
