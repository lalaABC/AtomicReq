import { Button, HStack, StackItem, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { ResizeHandle, useResizable } from '@astryxdesign/core/Resizable'
import { useQueryClient } from '@tanstack/react-query'
import { type CSSProperties, useEffect, useRef, useState } from 'react'
import type {
  ProjectDetail,
  ProjectRequirement,
  UserInfo,
} from '../../api/client'
import {
  canApproveProjectReview,
  canChatAgent,
  canEditProject,
  canEditScope,
  canReviewPromotions,
  canSubmitProjectReview,
} from '../../auth/permissions'
import {
  effectiveWorkspaceTab,
  navigate,
  projectHref,
  visibleWorkspaceTabs,
  type WorkspaceTab,
} from '../../shell/router'
import { ChatPane } from './agent-panel/ChatPane'
import { shouldApplyReviewerPose } from './projectMeta'
import type { DraftAdjustment } from './reviewAdjustments'
import { useWorkspaceAssistant } from './useWorkspaceAssistant'
import { useWorkspaceReviewAction } from './useWorkspaceReviewAction'
import { WorkspaceCanvas } from './WorkspaceCanvas'
import { WorkspaceOverlays } from './WorkspaceOverlays'
import { WorkspaceTopBar } from './WorkspaceTopBar'
import { shellStyles } from './workspaceShellStyles'

const LEFT_COLLAPSED_KEY = '{{SECRET_nk3ztxur}}_workspace_left_collapsed'
const NARROW_WORKSPACE_MAX_WIDTH = 860

function readCollapsedPref(): boolean {
  try {
    return window.localStorage.getItem(LEFT_COLLAPSED_KEY) === '1'
  } catch {
    return false
  }
}

// 与旧版 AI 沟通面板的 requirementOriginKey 口径一致：复用 = 非 greenfield
function isReusedRequirement(req: ProjectRequirement): boolean {
  return req.origin !== 'greenfield' && Boolean(req.atom_version_id)
}

export function WorkspaceBody({
  project,
  projectId,
  tab,
  user,
}: {
  project: ProjectDetail
  projectId: string
  tab: WorkspaceTab
  user: UserInfo
}) {
  const { id: userId, role } = user
  const allowChat = canChatAgent(user)
  const allowScopeEdit = canEditScope(user)
  const allowProjectEdit = canEditProject(user)
  const allowPromotions = canReviewPromotions(user)
  const canSubmit = canSubmitProjectReview(user)
  const canDecide = canApproveProjectReview(user)
  const queryClient = useQueryClient()
  const [actionError, setActionError] = useState<string | null>(null)
  const [primaryError, setPrimaryError] = useState<string | null>(null)
  const [primaryPending, setPrimaryPending] = useState(false)
  const [leftCollapsed, setLeftCollapsed] = useState(readCollapsedPref)
  const [demoMode, setDemoMode] = useState(false)
  const [pendingOpen, setPendingOpen] = useState(false)
  const [editProjectOpen, setEditProjectOpen] = useState(false)
  const [mobileCanvasOpen, setMobileCanvasOpen] = useState(false)
  const bodyRef = useRef<HTMLDivElement | null>(null)
  // 批准时抽取的待入库资产数：顶栏批准与面板批准共用，>0 时展示快捷入库。
  const [promotedCount, setPromotedCount] = useState(0)
  // 为了在锁版与工时核定之间来回切换时不丢草稿，草稿与意见提升到工作台层。
  const [draftAdjustments, setDraftAdjustments] = useState<
    Record<string, DraftAdjustment>
  >({})
  const [reviewComment, setReviewComment] = useState('')

  // 首页「去沟通确认」带 focus=question 进来时，直接打开待确认抽屉。
  useEffect(() => {
    const focus = new URLSearchParams(window.location.hash.split('?')[1]).get(
      'focus',
    )
    if (focus === 'question') setPendingOpen(true)
  }, [])
  const chatResize = useResizable({
    defaultSize: 420,
    minSize: 320,
    maxSize: 640,
    autoSaveId: 'atomicreq-workspace-chat-width',
  })

  const openScopeCanvas = () => {
    const width = bodyRef.current?.offsetWidth ?? Infinity
    navigate(projectHref(project.id, 'scope'))
    if (width <= NARROW_WORKSPACE_MAX_WIDTH && !leftCollapsed && !demoMode) {
      setMobileCanvasOpen(true)
    }
  }

  const {
    composerInputRef,
    runs,
    composer,
    confirmation,
    activeMemoryCount,
    pendingMemoryCount,
    memoryDrawerOpen,
    setMemoryDrawerOpen,
    requirements,
    review,
  } = useWorkspaceAssistant({
    project,
    userId,
    queryClient,
    setActionError,
  })

  const { actionLabel, actionDisabled, actionTooltip, runPrimaryAction } =
    useWorkspaceReviewAction({
      project,
      projectId,
      canSubmit,
      canDecide,
      primaryPending,
      setPrimaryPending,
      setPrimaryError,
      draftAdjustments,
      setDraftAdjustments,
      reviewComment,
      setReviewComment,
      setPromotedCount,
    })

  // 只有用户手动点折叠按钮才写偏好；自动姿态（reviewer 待审）不落盘。
  const usedCollapsedPref = useRef(false)
  useEffect(() => {
    if (!usedCollapsedPref.current) return
    try {
      window.localStorage.setItem(LEFT_COLLAPSED_KEY, leftCollapsed ? '1' : '0')
    } catch {
      /* 隐私模式存储不可用：折叠只在本次会话生效 */
    }
  }, [leftCollapsed])

  const isReviewerPending =
    (canDecide &&
      !allowChat &&
      (project.stage === 'review' || project.stage === 'pending_review')) ||
    shouldApplyReviewerPose(role, project.stage)
  const [appliedReviewerPose, setAppliedReviewerPose] = useState(false)
  // 角色默认姿态：评审人打开待审项目时自动收起左栏并停在「定稿与管理」。
  useEffect(() => {
    if (!allowChat) {
      setLeftCollapsed(true)
    }
    if (appliedReviewerPose || !isReviewerPending) return
    setAppliedReviewerPose(true)
    setLeftCollapsed(true)
    if (tab !== 'review') navigate(projectHref(projectId, 'review'))
  }, [allowChat, appliedReviewerPose, isReviewerPending, projectId, tab])

  const includedRequirements = project.requirements.filter(
    (req) => req.status === 'included',
  )
  const reusedCount = includedRequirements.filter(isReusedRequirement).length
  const reuseRatePct =
    includedRequirements.length > 0
      ? Math.round((reusedCount / includedRequirements.length) * 100)
      : null
  const pendingCandidateCount = review.pendingCandidates.length

  const effectiveTab: WorkspaceTab = effectiveWorkspaceTab(tab, demoMode)
  const visibleTabs = [...visibleWorkspaceTabs(demoMode)]

  const canvas = (
    <WorkspaceCanvas
      project={project}
      effectiveTab={effectiveTab}
      demoMode={demoMode}
      user={user}
      allowChat={allowChat}
      allowScopeEdit={allowScopeEdit}
      allowPromotions={allowPromotions}
      promotedCount={promotedCount}
      setPromotedCount={setPromotedCount}
      draftAdjustments={draftAdjustments}
      setDraftAdjustments={setDraftAdjustments}
      reviewComment={reviewComment}
      setReviewComment={setReviewComment}
      composer={composer}
      runs={runs}
      review={review}
      confirmation={confirmation}
      requirements={requirements}
      userId={userId}
      setActionError={setActionError}
    />
  )

  return (
    <VStack gap={0} xstyle={shellStyles.root}>
      {primaryError && (
        <HStack paddingInline={3} paddingBlock={2}>
          <Banner
            status="error"
            title="操作失败"
            description={primaryError}
            isDismissable
            onDismiss={() => setPrimaryError(null)}
          />
        </HStack>
      )}
      {actionError && (
        <HStack paddingInline={3} paddingBlock={2}>
          <Banner
            status="error"
            title="候选处理失败"
            description={actionError}
            isDismissable
            onDismiss={() => setActionError(null)}
          />
        </HStack>
      )}
      <WorkspaceTopBar
        project={project}
        demoMode={demoMode}
        allowProjectEdit={allowProjectEdit}
        allowChat={allowChat}
        leftCollapsed={leftCollapsed}
        onExpandChat={() => {
          usedCollapsedPref.current = true
          setLeftCollapsed(false)
        }}
        onEditProject={() => setEditProjectOpen(true)}
        effectiveTab={effectiveTab}
        visibleTabs={visibleTabs}
        pendingCandidateCount={pendingCandidateCount}
        onTabChange={(value) => {
          navigate(projectHref(project.id, value as WorkspaceTab))
          const width = bodyRef.current?.offsetWidth ?? Infinity
          if (
            width <= NARROW_WORKSPACE_MAX_WIDTH &&
            !leftCollapsed &&
            !demoMode
          ) {
            setMobileCanvasOpen(true)
          }
        }}
        pendingMemoryCount={pendingMemoryCount}
        activeMemoryCount={activeMemoryCount}
        pendingConfirmCount={confirmation.pendingConfirmCount}
        reuseRatePct={reuseRatePct}
        reusedCount={reusedCount}
        includedCount={includedRequirements.length}
        actionLabel={actionLabel}
        actionPending={primaryPending}
        actionDisabled={actionDisabled}
        actionTooltip={actionTooltip}
        onMemoryOpen={() => setMemoryDrawerOpen(true)}
        onToggleDemo={() => setDemoMode((value) => !value)}
        onPendingOpen={() => setPendingOpen(true)}
        onAction={() => void runPrimaryAction()}
      />
      {demoMode && (
        <Banner
          status="info"
          title="对客演示模式已开启"
          description="已自动隐藏 AI 对话草稿、标准复用率、库外共创标签与五岗位内部成本。"
          endContent={
            <Button
              label="退出演示"
              variant="secondary"
              size="sm"
              onClick={() => setDemoMode(false)}
            />
          }
        />
      )}
      <HStack ref={bodyRef} gap={0} xstyle={shellStyles.body}>
        {allowChat && !leftCollapsed && !demoMode && (
          <>
            <StackItem
              size="static"
              xstyle={shellStyles.leftPane}
              style={
                {
                  '--workspace-chat-width':
                    typeof chatResize.size === 'number'
                      ? `${chatResize.size}px`
                      : chatResize.size,
                } as CSSProperties
              }
            >
              <ChatPane
                project={project}
                runs={runs}
                composer={composer}
                review={review}
                confirmation={confirmation}
                includedRequirements={requirements.includedRequirements}
                onSelectRunInList={(runId) => runs.setSelectedRunId(runId)}
                onOpenScope={openScopeCanvas}
                onCollapse={() => {
                  usedCollapsedPref.current = true
                  setLeftCollapsed(true)
                }}
                contextNotice={
                  effectiveTab === 'proto'
                    ? '正在看「页面原型」：本轮对话会带上页面上下文。'
                    : undefined
                }
                setActionError={setActionError}
                composerInputRef={composerInputRef}
              />
            </StackItem>
            <ResizeHandle
              direction="horizontal"
              resizable={chatResize.props}
              pillPlacement="start"
              hasDivider
              label="拖动调整 AI 顾问面板宽度"
              xstyle={shellStyles.resizeHandleWrap}
            />
          </>
        )}
        <StackItem
          size="fill"
          xstyle={[
            shellStyles.canvas,
            (leftCollapsed || demoMode) && shellStyles.canvasFull,
          ]}
        >
          <VStack
            gap={0}
            id="workspace-tabpanel"
            role="tabpanel"
            aria-labelledby={`workspace-tab-${effectiveTab}`}
            xstyle={shellStyles.canvasSurface}
          >
            {canvas}
          </VStack>
        </StackItem>
      </HStack>
      <WorkspaceOverlays
        project={project}
        effectiveTab={effectiveTab}
        canvas={canvas}
        mobileCanvasOpen={mobileCanvasOpen}
        onMobileCanvasOpenChange={setMobileCanvasOpen}
        pendingOpen={pendingOpen}
        onPendingOpenChange={setPendingOpen}
        memoryDrawerOpen={memoryDrawerOpen}
        onMemoryDrawerOpenChange={setMemoryDrawerOpen}
        editProjectOpen={editProjectOpen}
        onEditProjectOpenChange={setEditProjectOpen}
        review={review}
        requirements={requirements}
      />
    </VStack>
  )
}
