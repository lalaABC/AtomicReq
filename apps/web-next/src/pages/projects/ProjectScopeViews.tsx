import { Button, VStack } from '@astryxdesign/core'
import { useToast } from '@astryxdesign/core/Toast'
import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useCallback, useEffect, useState } from 'react'
import {
  type ConfirmationQuestionState,
  listProjectPendingCandidates,
  type ProjectDetail,
} from '../../api/client'
import { agentReviewQueueKey } from '../../api/queryKeys'
import { candidatesHref, navigate } from '../../shell/router'
import type { CandidateReview } from './agent-panel/useCandidateReview'
import type { ChatComposerState } from './agent-panel/useChatComposer'
import { useScopeViewState } from './agent-panel/useScopeViewState'
import { ScopeDocView } from './ProjectScopeViews/ScopeDocView'
import {
  type ScopeCategory,
  ScopeFeaturesView,
} from './ProjectScopeViews/ScopeFeaturesView'
import type { PageChannel } from './pageListModel'
import { ScopeMindmapCanvas } from './ScopeMindmapCanvas'
import type { ExportAudience } from './scope/scopeApi'
import type { ScopeTreeRequirementActions } from './scope-tree-panel/types'
import { useScopeTree } from './useScopeTree'

export type ScopeViewsMode = 'scope' | 'mindmap' | 'doc'

function ScopeMindmapView({
  project,
  demoMode,
}: {
  project: ProjectDetail
  demoMode: boolean
}) {
  const pendingQuery = useQuery({
    queryKey: agentReviewQueueKey(project.id),
    queryFn: () => listProjectPendingCandidates(project.id),
    enabled: !demoMode,
  })
  const tree = useScopeTree({
    project,
    pendingCandidates: demoMode ? undefined : pendingQuery.data,
    demoMode,
  })
  return (
    <VStack gap={0} height="100%" style={{ flex: 1, minHeight: 0 }}>
      <ScopeMindmapCanvas
        project={project}
        nodes={tree.nodes}
        totals={tree.totals}
        treeActions={tree.actions}
        readOnly={demoMode}
      />
    </VStack>
  )
}

export function ProjectScopeViews({
  project,
  view,
  demoMode = false,
  composer,
  review,
  confirmation,
  latestRunStatus,
  requirementActions,
  onAddRequirementForPage,
  onAddRequirement,
  userId,
  setActionError,
  promoteSuccessName,
  onDismissPromote,
  emptyState,
}: {
  project: ProjectDetail
  view: ScopeViewsMode
  demoMode?: boolean
  /** 左栏对话共用同一份 composer：流程/规则面板的「填入提示词」不走假回调。 */
  composer?: Pick<
    ChatComposerState,
    'submit' | 'sending' | 'fillPromptIntoComposer'
  >
  /** 需求级的编辑/删除/提报入库仍走工作台真实 hooks。 */
  requirementActions?: ScopeTreeRequirementActions
  /** 页面行「加」按钮：打开预填模块路径与业务端的新增需求对话框。 */
  onAddRequirementForPage?: (page: {
    module: string
    name: string
    channel: PageChannel
  }) => void
  /** 工具栏「手动加一条」与空态「+ 库外共创项」：打开同一个新增需求对话框，不带预填。 */
  onAddRequirement?: () => void
  /** 当前登录用户：自定义规则草稿按用户隔离，换账号不串。 */
  userId?: string
  /** 流程/规则写失败上报到工作台层，不再静默吞掉。 */
  setActionError?: (message: string | null) => void
  /** 提报入库成功后的需求名，用于展示「已提报至资产入库待审」提示。 */
  promoteSuccessName?: string | null
  onDismissPromote?: () => void
  /** 清单为空时的引导（空轮次：改写/手工指定/标准功能库）。 */
  emptyState?: { title: string; description: string; actions?: ReactNode }
  confirmation?: {
    data: ConfirmationQuestionState[]
    pendingConfirmCount: number
  }
  latestRunStatus?: string | null
  review?: Pick<
    CandidateReview,
    | 'pendingCandidates'
    | 'approvingAll'
    | 'reviewingId'
    | 'onReview'
    | 'directApprove'
    | 'onSupplement'
    | 'onApproveAll'
  >
}) {
  // 三个视图各自成组件：清单专用的候选池/确认问题/业务流程查询只在功能清单视图挂载。
  // 分段控件与提示状态留在这一层，切标签再回来仍是原来的选择。
  const toast = useToast()
  const [category, setCategory] = useState<ScopeCategory>('features')
  const [audience, setAudience] = useState<ExportAudience>('customer')
  const [exportError, setExportError] = useState<string | null>(null)
  const notifyScope = useCallback(
    (value: string | null) => {
      if (!value) return
      toast({
        body: value,
        type: 'info',
        uniqueID: 'scope-notice',
      })
    },
    [toast],
  )
  useEffect(() => {
    if (!promoteSuccessName) return
    const dismiss = toast({
      body: `「${promoteSuccessName}」已提报至资产入库待审`,
      type: 'info',
      uniqueID: `promote-${promoteSuccessName}`,
      endContent: (
        <Button
          label="查看入库待审"
          size="sm"
          variant="ghost"
          onClick={() => {
            dismiss()
            navigate(candidatesHref())
          }}
        />
      ),
    })
    onDismissPromote?.()
  }, [onDismissPromote, promoteSuccessName, toast])
  // 演示态没有「工时核算」项，避免分段控件停在已隐藏的值上。
  useEffect(() => {
    if (demoMode) setCategory('features')
  }, [demoMode])
  // 草稿状态放在三个视图的公共父层：切到结构导图/需求文档再回来，未提交的流程/规则表单仍在。
  const viewState = useScopeViewState()

  if (view === 'mindmap') {
    return <ScopeMindmapView project={project} demoMode={demoMode} />
  }
  if (view === 'doc') {
    return (
      <ScopeDocView
        key={`${project.id}-${demoMode ? 'demo' : audience}`}
        project={project}
        demoMode={demoMode}
        audience={audience}
        onAudienceChange={setAudience}
        onNoticeChange={notifyScope}
        exportError={exportError}
        onExportErrorChange={setExportError}
      />
    )
  }
  return (
    <ScopeFeaturesView
      project={project}
      demoMode={demoMode}
      composer={composer}
      review={review}
      confirmation={confirmation}
      latestRunStatus={latestRunStatus}
      requirementActions={requirementActions}
      onAddRequirementForPage={onAddRequirementForPage}
      onAddRequirement={onAddRequirement}
      userId={userId}
      setActionError={setActionError}
      viewState={viewState}
      emptyState={emptyState}
      category={category}
      onCategoryChange={setCategory}
      onNoticeChange={notifyScope}
      exportError={exportError}
      onExportErrorChange={setExportError}
    />
  )
}
