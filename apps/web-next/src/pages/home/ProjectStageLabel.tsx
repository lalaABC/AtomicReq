import { MetaStatusLabel } from '../../shared/ui'
import { stageOf } from '../projects/projectMeta'

// 进度是常态信息：用色点 + supporting 文本承载，不再占用 Badge 的视觉权重
export function ProjectStageLabel({ stage }: { stage: string }) {
  return <MetaStatusLabel meta={stageOf(stage)} />
}
