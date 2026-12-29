import { Spinner, VStack } from '@astryxdesign/core'
import * as stylex from '@stylexjs/stylex'
import { IPhoneFrame } from './IPhoneFrame'
import { MobilePageSpecPanel } from './MobilePageSpecPanel'
import { MobilePrototypeGridView } from './MobilePrototypeGridView'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeStageState } from './usePrototypeStage'

type Props = {
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
}

export function PrototypeStageArea({
  core,
  directory,
  generation,
  stage,
}: Props) {
  const { project, activePrototype } = core
  const {
    mobileDirectoryItems,
    selectedPageId,
    selectedPageItem,
    viewportMode,
    uiPages,
  } = directory
  const { liveRunId } = generation
  const {
    frameSrc,
    mobileViewMode,
    setMobileViewMode,
    frameEpoch,
    setFrameEpoch,
    pageSwitching,
    annotateMode,
    wireframeMode,
    mobileSpecOpen,
    setMobileSpecOpen,
    revisionTick,
    stageIframeRef,
    stageReadyRef,
    pendingStageMessagesRef,
    openPageFromGrid,
  } = stage

  return (
    <>
      {/* 中栏 flex:1：全高画布（移动端支持单页居中真机 / 全览宫格视图） */}
      <VStack gap={0} xstyle={protoStyles.centerStageCol}>
        {frameSrc &&
        mobileViewMode === 'grid' &&
        activePrototype &&
        mobileDirectoryItems.length > 0 ? (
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
            onExitGrid={() => {
              setMobileViewMode('single')
              setFrameEpoch((e) => e + 1)
            }}
          />
        ) : (
          <VStack gap={0} xstyle={protoStyles.stageCanvasArea}>
            {frameSrc ? (
              viewportMode === 'mobile' ? (
                <IPhoneFrame isAnnotated={annotateMode}>
                  {pageSwitching && (
                    <VStack gap={0} xstyle={protoStyles.pageSwitchBar} />
                  )}
                  <iframe
                    ref={stageIframeRef}
                    key={frameEpoch}
                    title="项目原型预览"
                    src={frameSrc}
                    onLoad={() => {
                      // 画布就绪：补发加载窗口期里暂存的切页/打点消息
                      stageReadyRef.current = true
                      const win = stageIframeRef.current?.contentWindow
                      const pending = pendingStageMessagesRef.current
                      pendingStageMessagesRef.current = []
                      for (const message of pending)
                        win?.postMessage(message, '*')
                    }}
                    {...stylex.props(protoStyles.canvasIframe)}
                  />
                </IPhoneFrame>
              ) : (
                <VStack
                  gap={0}
                  xstyle={[
                    protoStyles.canvasFrameWrap,
                    protoStyles.canvasFrameWrapDesktop,
                    annotateMode && protoStyles.canvasFrameWrapAnnotate,
                  ]}
                >
                  {pageSwitching && (
                    <VStack gap={0} xstyle={protoStyles.pageSwitchBar} />
                  )}
                  <iframe
                    ref={stageIframeRef}
                    key={frameEpoch}
                    title="项目原型预览"
                    src={frameSrc}
                    onLoad={() => {
                      // 画布就绪：补发加载窗口期里暂存的切页/打点消息
                      stageReadyRef.current = true
                      const win = stageIframeRef.current?.contentWindow
                      const pending = pendingStageMessagesRef.current
                      pendingStageMessagesRef.current = []
                      for (const message of pending)
                        win?.postMessage(message, '*')
                    }}
                    {...stylex.props(protoStyles.canvasIframe)}
                  />
                </VStack>
              )
            ) : (
              <VStack
                gap={2}
                vAlign="center"
                hAlign="center"
                style={{ flex: 1, minHeight: 0 }}
              >
                <Spinner label="正在加载原型预览画布…" />
              </VStack>
            )}
          </VStack>
        )}
      </VStack>

      {/* 右栏通高停靠：移动端单页预览时贴右完整展示当前页面功能说明 */}
      {frameSrc &&
        viewportMode === 'mobile' &&
        mobileViewMode === 'single' &&
        mobileSpecOpen && (
          <MobilePageSpecPanel
            project={project}
            uiPages={uiPages}
            activePage={selectedPageItem}
            onCollapse={() => setMobileSpecOpen(false)}
          />
        )}
    </>
  )
}
