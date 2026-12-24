import { Card, HStack, Icon, VStack } from '@astryxdesign/core'
import type { DropdownMenuOption } from '@astryxdesign/core/DropdownMenu'
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  ArrowTopRightOnSquareIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  LinkIcon,
  PencilSquareIcon,
  PresentationChartBarIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import { PrototypeChrome } from './PrototypeChrome'
import { PrototypeDialogs } from './PrototypeDialogs'
import { PrototypeDirectoryColumn } from './PrototypeDirectoryColumn'
import { PrototypeDrawer } from './PrototypeDrawer'
import { PrototypeEmptyState } from './PrototypeEmptyState'
import { PrototypeDemoView, PrototypePresentView } from './PrototypeSimpleViews'
import { PrototypeStageArea } from './PrototypeStageArea'
import {
  PROTO_AGENT_SHORT_LABEL,
  type Props,
  type ProtoAgentSummaryItem,
} from './projectPrototypeModel'
import { protoStyles } from './projectPrototypeStyles'
import { usePrototypeAnnotations } from './usePrototypeAnnotations'
import { usePrototypeDirectory } from './usePrototypeDirectory'
import { usePrototypeGenerationActions } from './usePrototypeGenerationActions'
import { usePrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import { usePrototypePanelCore } from './usePrototypePanelCore'
import { usePrototypeRunEvents } from './usePrototypeRunEvents'
import { usePrototypeStage } from './usePrototypeStage'

export function ProjectPrototypePanel({
  project,
  demoMode = false,
  canConfigureAi = false,
}: Props) {
  const core = usePrototypePanelCore(project, demoMode)
  const generation = usePrototypeGenerationState(project)
  const directory = usePrototypeDirectory(project, core, generation)
  const stage = usePrototypeStage(core, directory, generation)
  const events = usePrototypeRunEvents(core, directory, generation, stage)
  const actions = usePrototypeGenerationActions(
    project,
    core,
    directory,
    generation,
    stage,
    events,
  )
  const annotations = usePrototypeAnnotations(project, core, directory, stage)

  const {
    frameSrc,
    setFrameEpoch,
    setAnnotateMode,
    setPresentMode,
    copiedLink,
  } = stage
  const { directoryItems } = directory
  const { drawerTab, setDrawerTab, setEmptyPlannerOpen } = core
  const { activePrototype, downloadingZip, busy } = core
  const { openAnnotationCount } = annotations
  const { refreshPreview, handleCopyDemoLink } = stage

  const hasWorkbench = directoryItems.length > 0 || Boolean(frameSrc)

  const protoAgentSummary = projectAgentSummary(core.aiConfigQuery.data)
  const moreMenuItems = buildMoreMenuItems({
    hasWorkbench,
    frameSrc,
    activePrototype,
    viewerBaseUrl: stage.viewerBaseUrl,
    downloadingZip,
    copiedLink,
    busy,
    openAnnotationCount,
    drawerTab,
    setDrawerTab,
    setEmptyPlannerOpen,
    setAnnotateMode,
    setPresentMode,
    setFrameEpoch,
    setZipDialogOpen: core.setZipDialogOpen,
    handleCopyDemoLink,
    refreshPreview,
  })

  // 对客演示：只保留原型预览本身，生成/规划/提示词与内部评审入口全部不渲染。
  // 移动端原型在演示态支持「单页交互 + 贴右通高客户功能说明」与「宫格总览」一键切换。
  if (demoMode) {
    return (
      <PrototypeDemoView
        core={core}
        directory={directory}
        generation={generation}
        stage={stage}
      />
    )
  }

  // 纯净演示模式：只隐藏工作台自己的 chrome（顶栏工具条、左栏页面目录、
  // 右栏抽屉）。iframe 里的原型产物 AppShell 外壳与导航属于产物内容，必须原样
  // 展示且可点击切页；因此画布容器按完整视口重算，不再套手机窄框。
  if (stage.presentMode && frameSrc) {
    return <PrototypePresentView stage={stage} />
  }

  return (
    <VStack gap={0} xstyle={protoStyles.panelRoot}>
      <PrototypeChrome
        core={core}
        directory={directory}
        generation={generation}
        stage={stage}
        actions={actions}
        annotations={annotations}
        events={events}
        moreMenuItems={moreMenuItems}
        hasWorkbench={hasWorkbench}
      />

      {/* 两栏全高工作室主体（左栏单行菜单 + 中栏最大化舞台；批注/局部修改/生成收进右侧按需抽屉） */}
      {hasWorkbench ? (
        <Card padding={0} xstyle={protoStyles.workbenchCard}>
          <HStack gap={0} vAlign="stretch" xstyle={protoStyles.workbenchRow}>
            {/* 左栏 220px：单行文本菜单 + 精修锁 + 待补画单页一键生成 */}
            <PrototypeDirectoryColumn
              core={core}
              directory={directory}
              generation={generation}
              stage={stage}
              actions={actions}
              annotations={annotations}
            />
            <PrototypeStageArea
              core={core}
              directory={directory}
              generation={generation}
              stage={stage}
            />
          </HStack>
        </Card>
      ) : (
        <PrototypeEmptyState
          demoMode={demoMode}
          canConfigureAi={canConfigureAi}
          core={core}
          directory={directory}
          generation={generation}
          stage={stage}
          actions={actions}
          protoAgentSummary={protoAgentSummary}
        />
      )}

      {/* 右侧按需抽屉：批注协作 / 局部修改反写 / 按页面清单生成 */}
      <PrototypeDrawer
        demoMode={demoMode}
        canConfigureAi={canConfigureAi}
        core={core}
        directory={directory}
        generation={generation}
        stage={stage}
        actions={actions}
        annotations={annotations}
        events={events}
        protoAgentSummary={protoAgentSummary}
      />

      <PrototypeDialogs
        core={core}
        actions={actions}
        annotations={annotations}
      />
    </VStack>
  )
}

function projectAgentSummary(
  config: { agentConfigs?: Array<Record<string, unknown>> } | undefined,
): ProtoAgentSummaryItem[] {
  const configs = config?.agentConfigs ?? []
  return configs
    .filter((item) => Boolean(PROTO_AGENT_SHORT_LABEL[String(item.id)]))
    .map((item) => {
      const id = String(item.id)
      return {
        id,
        label: PROTO_AGENT_SHORT_LABEL[id] ?? String(item.name),
        model: String(item.effectiveModel || item.model || '未选择'),
        thinkingLevel: String(item.effectiveThinkingLevel || 'medium'),
      }
    })
}

type MoreMenuArgs = {
  hasWorkbench: boolean
  frameSrc: string | null
  activePrototype: PrototypeCoreState['activePrototype']
  viewerBaseUrl: string | null
  downloadingZip: boolean
  copiedLink: boolean
  busy: boolean
  openAnnotationCount: number
  drawerTab: 'annotations' | 'revise' | 'generate' | null
  setDrawerTab: PrototypeCoreState['setDrawerTab']
  setEmptyPlannerOpen: PrototypeCoreState['setEmptyPlannerOpen']
  setAnnotateMode: (value: boolean) => void
  setPresentMode: (value: boolean) => void
  setFrameEpoch: (updater: (value: number) => number) => void
  setZipDialogOpen: (open: boolean) => void
  handleCopyDemoLink: () => Promise<void>
  refreshPreview: () => Promise<void>
}

function buildMoreMenuItems(args: MoreMenuArgs): DropdownMenuOption[] {
  const {
    hasWorkbench,
    frameSrc,
    activePrototype,
    viewerBaseUrl,
    downloadingZip,
    copiedLink,
    busy,
    openAnnotationCount,
    setDrawerTab,
    setEmptyPlannerOpen,
    setAnnotateMode,
    setPresentMode,
    setFrameEpoch,
    setZipDialogOpen,
    handleCopyDemoLink,
    refreshPreview,
  } = args
  const moreMenuItems: DropdownMenuOption[] = []
  if (hasWorkbench) {
    moreMenuItems.push({
      id: 'open-annotations-drawer',
      label:
        openAnnotationCount > 0
          ? `批注清单 (${openAnnotationCount})`
          : '批注清单',
      icon: <Icon icon={ChatBubbleLeftRightIcon} size="sm" />,
      onClick: () =>
        setDrawerTab((cur) => (cur === 'annotations' ? null : 'annotations')),
    })
  }
  moreMenuItems.push({
    id: 'open-revise-drawer',
    label: '局部修改',
    icon: <Icon icon={PencilSquareIcon} size="sm" />,
    isDisabled: !hasWorkbench,
    onClick: () => setDrawerTab('revise'),
  })
  moreMenuItems.push({
    id: 'open-generate-drawer',
    label: hasWorkbench ? '重新生成' : '生成原型',
    icon: <Icon icon={SparklesIcon} size="sm" />,
    onClick: () => {
      if (hasWorkbench) {
        setDrawerTab('generate')
      } else {
        setEmptyPlannerOpen(true)
      }
    },
  })
  if (frameSrc) {
    moreMenuItems.push({
      id: 'enter-present-mode',
      label: '全屏演示',
      icon: <Icon icon={PresentationChartBarIcon} size="sm" />,
      onClick: () => {
        setAnnotateMode(false)
        setPresentMode(true)
        setFrameEpoch((e) => e + 1)
      },
    })
  }
  if (activePrototype && (hasWorkbench || Boolean(viewerBaseUrl))) {
    moreMenuItems.push({ type: 'divider' })
    moreMenuItems.push({
      id: 'download-zip',
      label: downloadingZip ? '打包离线 ZIP 中…' : '下载离线 ZIP',
      icon: <Icon icon={ArrowDownTrayIcon} size="sm" />,
      isDisabled: downloadingZip,
      onClick: () => setZipDialogOpen(true),
    })
  }
  if (frameSrc) {
    moreMenuItems.push({
      id: 'copy-demo-link',
      label: copiedLink ? '已复制本机预览链接' : '复制本机预览链接',
      icon: <Icon icon={copiedLink ? CheckIcon : LinkIcon} size="sm" />,
      onClick: () => void handleCopyDemoLink(),
    })
    moreMenuItems.push({
      id: 'open-new-window',
      label: '新窗演示',
      icon: <Icon icon={ArrowTopRightOnSquareIcon} size="sm" />,
      onClick: () => {
        const cleanUrl = new URL(frameSrc, window.location.origin)
        cleanUrl.searchParams.delete('annotate')
        cleanUrl.searchParams.delete('embed')
        window.open(cleanUrl.toString(), '_blank', 'noopener')
      },
    })
  }
  if (activePrototype) {
    moreMenuItems.push({
      id: 'refresh-preview',
      label: '刷新预览',
      icon: <Icon icon={ArrowPathIcon} size="sm" />,
      isDisabled: busy,
      onClick: () => void refreshPreview(),
    })
  }
  return moreMenuItems
}
