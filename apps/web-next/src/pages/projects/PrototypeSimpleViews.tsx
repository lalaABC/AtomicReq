import {
  Button,
  Card,
  EmptyState,
  Heading,
  HStack,
  Icon,
  SegmentedControl,
  SegmentedControlItem,
  StackItem,
  Token,
  Toolbar,
  VStack,
} from '@astryxdesign/core'
import {
  ArrowsPointingInIcon,
  DevicePhoneMobileIcon,
  Squares2X2Icon,
} from '@heroicons/react/24/outline'
import * as stylex from '@stylexjs/stylex'
import { IPhoneFrame } from './IPhoneFrame'
import { MobilePageSpecPanel } from './MobilePageSpecPanel'
import { MobilePrototypeGridView } from './MobilePrototypeGridView'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeStageState } from './usePrototypeStage'

type DemoProps = {
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
}

export function PrototypeDemoView({
  core,
  directory,
  generation,
  stage,
}: DemoProps) {
  const { project, activePrototype } = core
  const { mobileDirectoryItems, selectedPageId, selectedPageItem, uiPages } =
    directory
  const { liveRunId } = generation
  const {
    frameSrc,
    mobileViewMode,
    setMobileViewMode,
    frameEpoch,
    setFrameEpoch,
    wireframeMode,
    setWireframeMode,
    revisionTick,
    stageIframeRef,
    stageReadyRef,
    pendingStageMessagesRef,
    openPageFromGrid,
  } = stage

  const flushStageMessages = () => {
    stageReadyRef.current = true
    const win = stageIframeRef.current?.contentWindow
    const pending = pendingStageMessagesRef.current
    pendingStageMessagesRef.current = []
    for (const message of pending) win?.postMessage(message, '*')
  }

  const hasMobileDemo =
    mobileDirectoryItems.length > 0 && Boolean(activePrototype?.id)
  return (
    <VStack gap={0} height="100%" style={{ minHeight: 0 }}>
      {frameSrc ? (
        hasMobileDemo ? (
          <VStack gap={0} height="100%" style={{ minHeight: 0 }}>
            <StackItem size="static" xstyle={protoStyles.noShrink}>
              <Toolbar
                label="客户原型演示工具栏"
                size="sm"
                gap={2}
                dividers={['bottom']}
                startContent={
                  <HStack gap={2} vAlign="center">
                    <Heading level={4} maxLines={1}>
                      {mobileViewMode === 'grid'
                        ? `${project.name} · 移动端页面总览`
                        : selectedPageItem?.title || project.name}
                    </Heading>
                    <Token
                      size="sm"
                      label={`移动端 ${mobileDirectoryItems.length} 页`}
                    />
                  </HStack>
                }
                endContent={
                  <HStack gap={2} vAlign="center">
                    <SegmentedControl
                      label="显示风格"
                      size="sm"
                      value={wireframeMode ? 'wireframe' : 'hifi'}
                      onChange={(val) => setWireframeMode(val === 'wireframe')}
                    >
                      <SegmentedControlItem value="hifi" label="高保真" />
                      <SegmentedControlItem value="wireframe" label="线框" />
                    </SegmentedControl>
                    <SegmentedControl
                      label="演示视图"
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
                        label="单页交互"
                        icon={<Icon icon={DevicePhoneMobileIcon} size="sm" />}
                      />
                      <SegmentedControlItem
                        value="grid"
                        label="宫格总览"
                        icon={<Icon icon={Squares2X2Icon} size="sm" />}
                      />
                    </SegmentedControl>
                  </HStack>
                }
              />
            </StackItem>

            {mobileViewMode === 'grid' && activePrototype ? (
              <MobilePrototypeGridView
                project={project}
                prototypeId={activePrototype.id}
                pages={mobileDirectoryItems}
                uiPages={uiPages}
                activePageId={selectedPageId}
                liveRunId={liveRunId}
                revisionTick={revisionTick}
                wireframeMode={wireframeMode}
                onSelectPage={openPageFromGrid}
              />
            ) : (
              <HStack gap={0} xstyle={protoStyles.demoSplitBody}>
                <VStack gap={0} xstyle={protoStyles.demoPhoneStage}>
                  <IPhoneFrame>
                    <iframe
                      ref={stageIframeRef}
                      title="项目原型预览"
                      key={frameEpoch}
                      src={frameSrc}
                      onLoad={flushStageMessages}
                      {...stylex.props(protoStyles.canvasIframe)}
                    />
                  </IPhoneFrame>
                </VStack>
                <MobilePageSpecPanel
                  project={project}
                  uiPages={uiPages}
                  activePage={selectedPageItem}
                  demoMode
                />
              </HStack>
            )}
          </VStack>
        ) : (
          <VStack gap={0} xstyle={protoStyles.presentFrame}>
            <iframe
              ref={stageIframeRef}
              title="项目原型预览"
              key={frameEpoch}
              src={frameSrc}
              onLoad={flushStageMessages}
              {...stylex.props(protoStyles.canvasIframe)}
            />
          </VStack>
        )
      ) : (
        <VStack gap={3} padding={6}>
          <EmptyState
            title="该项目暂无页面原型"
            description="原型生成后将在此展示。"
          />
        </VStack>
      )}
    </VStack>
  )
}

export function PrototypePresentView({
  stage,
}: {
  stage: PrototypeStageState
}) {
  const { frameSrc, setPresentMode, frameEpoch, setFrameEpoch } = stage
  if (!frameSrc) return null
  return (
    <VStack gap={0} xstyle={protoStyles.presentRoot}>
      <Card padding={0} elevation="high" xstyle={protoStyles.presentExitPill}>
        <Button
          label="退出纯净演示（Esc）"
          size="sm"
          variant="secondary"
          icon={<Icon icon={ArrowsPointingInIcon} size="sm" />}
          onClick={() => {
            setPresentMode(false)
            setFrameEpoch((e) => e + 1)
          }}
        />
      </Card>
      <VStack gap={0} xstyle={protoStyles.presentFrame}>
        <iframe
          title="项目原型纯净演示"
          key={frameEpoch}
          src={frameSrc}
          {...stylex.props(protoStyles.canvasIframe)}
        />
      </VStack>
    </VStack>
  )
}
