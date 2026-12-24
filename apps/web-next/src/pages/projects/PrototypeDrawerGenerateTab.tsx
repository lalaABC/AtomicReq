import { Text, VStack } from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import type { ProjectDetail } from '../../api/client'
import { PrototypeGeneratePanel } from './PrototypeGeneratePanel'
import {
  PROTO_AGENT_SHORT_LABEL,
  type ProtoAgentSummaryItem,
} from './projectPrototypeModel'
import { protoStyles } from './projectPrototypeStyles'
import type { PrototypeAnnotationsState } from './usePrototypeAnnotations'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationActions } from './usePrototypeGenerationActions'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeRunEventsState } from './usePrototypeRunEvents'
import type { PrototypeStageState } from './usePrototypeStage'

type Props = {
  project: ProjectDetail
  demoMode: boolean
  canConfigureAi: boolean
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
  actions: PrototypeGenerationActions
  annotations: PrototypeAnnotationsState
  events: PrototypeRunEventsState
  protoAgentSummary: ProtoAgentSummaryItem[]
}

export function PrototypeDrawerGenerateTab({
  project,
  demoMode,
  canConfigureAi,
  core,
  directory,
  generation,
  stage,
  actions,
  events,
  protoAgentSummary,
}: Props) {
  const { latestTrace } = events
  return (
    <VStack gap={3} id="proto-drawer-generate" role="tabpanel">
      <PrototypeGeneratePanel
        project={project}
        demoMode={demoMode}
        canConfigureAi={canConfigureAi}
        core={core}
        directory={directory}
        generation={generation}
        stage={stage}
        actions={actions}
        protoAgentSummary={protoAgentSummary}
      />
      {latestTrace && (
        <>
          <Divider />
          <VStack gap={1} padding={2} xstyle={protoStyles.summaryBox}>
            <Text type="supporting" weight="semibold">
              最近一次生成轨迹（可核验）
            </Text>
            <Text type="supporting">
              已读技能：
              {latestTrace.skillsRead?.length
                ? latestTrace.skillsRead.join('、')
                : '无'}
            </Text>
            <Text type="supporting" hasTabularNumbers>
              已生成页数：{latestTrace.pagesWritten?.length ?? 0} 页 ·
              工具调用：{latestTrace.toolCalls?.length ?? 0} 次 · 耗时：
              {latestTrace.durationMs
                ? `${(latestTrace.durationMs / 1000).toFixed(1)}s`
                : '—'}
            </Text>
            {latestTrace.modelsByAgent &&
              Object.keys(latestTrace.modelsByAgent).length > 0 && (
                <Text type="supporting">
                  实际分端配置：
                  {Object.entries(latestTrace.modelsByAgent)
                    .map(([aid, modelName]) => {
                      const shortLabel = PROTO_AGENT_SHORT_LABEL[aid] ?? aid
                      const th = latestTrace.thinkingByAgent?.[aid]
                      return th
                        ? `${shortLabel} ${modelName} (思考 ${th})`
                        : `${shortLabel} ${modelName}`
                    })
                    .join(' · ')}
                </Text>
              )}
          </VStack>
        </>
      )}
    </VStack>
  )
}
