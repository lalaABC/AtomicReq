import {
  Banner,
  Button,
  Heading,
  HStack,
  Icon,
  MoreMenu,
  SegmentedControl,
  SegmentedControlItem,
  Spinner,
  StackItem,
  StatusDot,
  Text,
  Token,
  Toolbar,
} from '@astryxdesign/core'
import type { DropdownMenuOption } from '@astryxdesign/core/DropdownMenu'
import { Link } from '@astryxdesign/core/Link'
import {
  ChatBubbleLeftRightIcon,
  CursorArrowRaysIcon,
  DevicePhoneMobileIcon,
  Squares2X2Icon,
} from '@heroicons/react/24/outline'
import { projectHref } from '../../shell/router'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeAnnotationsState } from './usePrototypeAnnotations'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationActions } from './usePrototypeGenerationActions'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeRunEventsState } from './usePrototypeRunEvents'
import type { PrototypeStageState } from './usePrototypeStage'

type Props = {
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
  actions: PrototypeGenerationActions
  annotations: PrototypeAnnotationsState
  events: PrototypeRunEventsState
  moreMenuItems: DropdownMenuOption[]
  hasWorkbench: boolean
}

export function PrototypeChrome({
  core,
  directory,
  generation,
  stage,
  actions,
  annotations,
  events,
  moreMenuItems,
  hasWorkbench,
}: Props) {
  const {
    project,
    busy,
    error,
    lockBlockedMessage,
    setError,
    setLockBlockedMessage,
    notice,
    setNotice,
    prototypes,
  } = core
  const {
    selectedPageItem,
    mobileDirectoryItems,
    backendOnlyRequirements,
    viewportMode,
  } = directory
  const { phase, genTargetCount, writtenPages } = generation
  const {
    frameSrc,
    mobileViewMode,
    setMobileViewMode,
    setFrameEpoch,
    annotateMode,
    setAnnotateMode,
    wireframeMode,
    setWireframeMode,
    mobileSpecOpen,
    setMobileSpecOpen,
  } = stage
  const { openAnnotationCount } = annotations
  const { cancellingRun, handleStopGeneration, retryFailedPages } = actions
  const { failedPagesForRetry } = events

  return (
    <>
      {/* 卡片头工具条：官方 Toolbar（start=当前页上下文，end=演示/协作/交付动作） */}
      <StackItem size="static" xstyle={protoStyles.noShrink}>
        <Toolbar
          label="原型预览工具栏"
          size="sm"
          gap={2}
          dividers={['bottom']}
          startContent={
            hasWorkbench ? (
              <>
                <Heading level={3} maxLines={1}>
                  {selectedPageItem ? selectedPageItem.title : '交互原型预览'}
                </Heading>
                {selectedPageItem && (
                  <StackItem size="static">
                    <Token size="sm" label={selectedPageItem.channelLabel} />
                  </StackItem>
                )}
                {selectedPageItem?.locked && (
                  <StackItem size="static">
                    <HStack gap={1} vAlign="center">
                      <StatusDot variant="warning" label="已加锁" />
                      <Text type="supporting">已加锁</Text>
                    </HStack>
                  </StackItem>
                )}
              </>
            ) : (
              <>
                <HStack gap={1} vAlign="center">
                  <StatusDot variant="neutral" label="尚未生成" />
                  <Text type="supporting">尚未生成</Text>
                </HStack>
                {backendOnlyRequirements.length > 0 && (
                  <Text type="supporting">
                    已自动跳过 {backendOnlyRequirements.length} 项纯后台能力
                  </Text>
                )}
              </>
            )
          }
          endContent={
            <>
              {frameSrc && mobileDirectoryItems.length > 0 && (
                <SegmentedControl
                  label="视图"
                  size="sm"
                  value={mobileViewMode}
                  onChange={(val) => {
                    if (val === 'single' || val === 'grid') {
                      setMobileViewMode(val)
                      if (val === 'single') setFrameEpoch((e) => e + 1)
                    }
                  }}
                >
                  <SegmentedControlItem
                    value="single"
                    label="单页"
                    icon={<Icon icon={DevicePhoneMobileIcon} size="sm" />}
                  />
                  <SegmentedControlItem
                    value="grid"
                    label="宫格"
                    icon={<Icon icon={Squares2X2Icon} size="sm" />}
                  />
                </SegmentedControl>
              )}

              {frameSrc && mobileViewMode === 'single' && (
                <SegmentedControl
                  label="操作模式"
                  size="sm"
                  value={annotateMode ? 'annotate' : 'interact'}
                  onChange={(val) => setAnnotateMode(val === 'annotate')}
                >
                  <SegmentedControlItem
                    value="interact"
                    label="交互"
                    icon={<Icon icon={CursorArrowRaysIcon} size="sm" />}
                  />
                  <SegmentedControlItem
                    value="annotate"
                    label={
                      openAnnotationCount > 0
                        ? `批注 (${openAnnotationCount})`
                        : '批注'
                    }
                    icon={<Icon icon={ChatBubbleLeftRightIcon} size="sm" />}
                    isDisabled={project.revision_locked}
                  />
                </SegmentedControl>
              )}

              {frameSrc && (
                <SegmentedControl
                  label="显示风格"
                  size="sm"
                  value={wireframeMode ? 'wireframe' : 'hifi'}
                  onChange={(val) => setWireframeMode(val === 'wireframe')}
                >
                  <SegmentedControlItem value="hifi" label="高保真" />
                  <SegmentedControlItem value="wireframe" label="线框" />
                </SegmentedControl>
              )}

              {hasWorkbench &&
                viewportMode === 'mobile' &&
                mobileViewMode === 'single' &&
                !mobileSpecOpen && (
                  <Button
                    label="说明"
                    variant="ghost"
                    size="sm"
                    onClick={() => setMobileSpecOpen(true)}
                  />
                )}

              {((busy && phase === 'generating') || core.hasRemoteRunning) && (
                <HStack gap={1} vAlign="center" wrap="nowrap">
                  <Spinner size="sm" aria-label="原型生成中" />
                  <Text type="supporting" weight="semibold" hasTabularNumbers>
                    {((busy && phase === 'generating') ||
                      core.hasRemoteRunning) &&
                    genTargetCount > 0
                      ? `生成中 ${writtenPages.length}/${genTargetCount}`
                      : '生成中…'}
                  </Text>
                  <Button
                    label={cancellingRun ? '停止中…' : '停止'}
                    size="sm"
                    variant="ghost"
                    isDisabled={cancellingRun}
                    onClick={() => void handleStopGeneration()}
                  />
                </HStack>
              )}

              <MoreMenu
                label="更多"
                size="sm"
                placement="below"
                alignment="end"
                items={moreMenuItems}
              />
            </>
          }
        />
      </StackItem>

      {/* 定稿锁版全局只读横幅 */}
      {project.revision_locked && (
        <StackItem size="static">
          <Banner
            status="info"
            title="当前项目已定稿锁版，页面原型处于只读保护状态"
            description="只读，修改需先解除定稿锁版。"
            endContent={
              <Link href={projectHref(project.id, 'review')} isStandalone>
                查看定稿与工时评审
              </Link>
            }
          />
        </StackItem>
      )}

      {lockBlockedMessage && (
        <StackItem size="static">
          <Banner
            status="warning"
            title="页面已启用人工精修锁，已阻止覆盖重绘"
            description={lockBlockedMessage}
            onDismiss={() => setLockBlockedMessage(null)}
          />
        </StackItem>
      )}
      {error && (
        <StackItem size="static">
          <Banner
            status="error"
            title="原型流程提示"
            description={error}
            onDismiss={() => setError(null)}
            endContent={
              failedPagesForRetry.length > 0 ? (
                <Button
                  label={`仅重绘失败页面（${failedPagesForRetry.length} 页）`}
                  size="sm"
                  variant="primary"
                  isDisabled={busy || project.revision_locked}
                  onClick={() => void retryFailedPages()}
                />
              ) : undefined
            }
          />
        </StackItem>
      )}
      {notice && (
        <StackItem size="static">
          <Banner
            status="success"
            title={notice}
            onDismiss={() => setNotice('')}
          />
        </StackItem>
      )}
      {prototypes.isError && (
        <StackItem size="static">
          <Banner
            status="error"
            title="原型列表读取失败"
            description={
              prototypes.error instanceof Error
                ? prototypes.error.message
                : '请稍后重试'
            }
          />
        </StackItem>
      )}
    </>
  )
}
