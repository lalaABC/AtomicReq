import { Heading, HStack, Icon, StackItem, Text } from '@astryxdesign/core'
import { IconButton } from '@astryxdesign/core/IconButton'
import { Link } from '@astryxdesign/core/Link'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Toolbar } from '@astryxdesign/core/Toolbar'
import {
  ArrowLeftIcon,
  ChevronDoubleRightIcon,
  PencilSquareIcon,
} from '@heroicons/react/24/outline'
import type { ProjectDetail } from '../../api/client'
import {
  allProjectsHref,
  WORKSPACE_TAB_LABELS,
  type WorkspaceTab,
} from '../../shell/router'
import {
  ProjectStatusCluster,
  SummaryControls,
} from './WorkspaceSummaryControls'
import { shellStyles } from './workspaceShellStyles'

/** 工作台顶栏：返回、项目名、编辑、页签与右侧摘要动作。 */
export function WorkspaceTopBar({
  project,
  demoMode,
  allowProjectEdit,
  allowChat,
  leftCollapsed,
  onExpandChat,
  onEditProject,
  effectiveTab,
  visibleTabs,
  pendingCandidateCount,
  onTabChange,
  pendingMemoryCount,
  activeMemoryCount,
  pendingConfirmCount,
  reuseRatePct,
  reusedCount,
  includedCount,
  actionLabel,
  actionPending,
  actionDisabled,
  actionTooltip,
  onMemoryOpen,
  onToggleDemo,
  onPendingOpen,
  onAction,
}: {
  project: ProjectDetail
  demoMode: boolean
  allowProjectEdit: boolean
  allowChat: boolean
  leftCollapsed: boolean
  onExpandChat: () => void
  onEditProject: () => void
  effectiveTab: WorkspaceTab
  visibleTabs: WorkspaceTab[]
  pendingCandidateCount: number
  onTabChange: (value: string) => void
  pendingMemoryCount: number
  activeMemoryCount: number
  pendingConfirmCount: number
  reuseRatePct: number | null
  reusedCount: number
  includedCount: number
  actionLabel: string
  actionPending: boolean
  actionDisabled: boolean
  actionTooltip?: string
  onMemoryOpen: () => void
  onToggleDemo: () => void
  onPendingOpen: () => void
  onAction: () => void
}) {
  return (
    <StackItem size="static" xstyle={shellStyles.topBarWrap}>
      <Toolbar
        label="项目工作台顶栏"
        size="sm"
        gap={3}
        dividers={['bottom']}
        startContent={
          <HStack gap={2} vAlign="center" wrap="nowrap">
            {!demoMode && (
              <Link
                href={allProjectsHref()}
                color="secondary"
                tooltip="返回全部项目列表"
              >
                <HStack gap={1} vAlign="center">
                  <Icon icon={ArrowLeftIcon} size="sm" />
                </HStack>
              </Link>
            )}
            <Heading level={3}>{project.name}</Heading>
            {!demoMode && !project.revision_locked && allowProjectEdit && (
              <IconButton
                label="编辑项目属性"
                tooltip="编辑项目属性（名称、行业、端点与技术栈）"
                variant="ghost"
                size="sm"
                icon={<Icon icon={PencilSquareIcon} size="sm" />}
                onClick={onEditProject}
              />
            )}
            {!demoMode && <ProjectStatusCluster project={project} />}
            {!demoMode && allowChat && leftCollapsed && (
              <IconButton
                label="展开 AI 对话"
                tooltip="展开 AI 对话"
                variant="ghost"
                size="sm"
                icon={<Icon icon={ChevronDoubleRightIcon} size="sm" />}
                onClick={onExpandChat}
              />
            )}
          </HStack>
        }
        centerContent={
          <TabList
            role="tablist"
            aria-label="项目工作台主视图"
            value={effectiveTab}
            onChange={onTabChange}
            size="md"
          >
            {visibleTabs.map((item) => (
              <Tab
                key={item}
                value={item}
                id={`workspace-tab-${item}`}
                panelId="workspace-tabpanel"
                label={WORKSPACE_TAB_LABELS[item]}
                endContent={
                  item === 'scope' && !demoMode && pendingCandidateCount > 0 ? (
                    <HStack
                      gap={0}
                      vAlign="center"
                      xstyle={shellStyles.softPendingPill}
                    >
                      <Text type="supporting" hasTabularNumbers>
                        待采纳 {pendingCandidateCount}
                      </Text>
                    </HStack>
                  ) : undefined
                }
              />
            ))}
          </TabList>
        }
        endContent={
          <SummaryControls
            project={project}
            demoMode={demoMode}
            onMemoryOpen={onMemoryOpen}
            pendingMemoryCount={pendingMemoryCount}
            activeMemoryCount={activeMemoryCount}
            onToggleDemo={onToggleDemo}
            onPendingOpen={onPendingOpen}
            pendingConfirmCount={pendingConfirmCount}
            reuseRatePct={reuseRatePct}
            reusedCount={reusedCount}
            includedCount={includedCount}
            actionLabel={actionLabel}
            actionPending={actionPending}
            actionDisabled={actionDisabled}
            actionTooltip={actionTooltip}
            onAction={onAction}
          />
        }
      />
    </StackItem>
  )
}
