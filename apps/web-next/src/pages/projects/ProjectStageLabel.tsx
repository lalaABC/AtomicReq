import { MetaStatusLabel } from '../../shared/ui'
import { stageOf } from './projectMeta'

// 当前进度属于每行常态信息：用色点 + supporting 文本，避免每行重复 Badge
export function ProjectStageLabel({ stage }: { stage: string }) {
  return <MetaStatusLabel meta={stageOf(stage)} />
}
