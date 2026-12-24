import { HStack, StatusDot, Text } from '@astryxdesign/core'
import { toneDotVariant } from '../../../shared/ui'
import type { Tone } from '../projectMeta'

// 常态/完成/进行中只用色点 + supporting 文本承载，Badge 留给需要人动作的状态
export function StatusLabel({ tone, label }: { tone: Tone; label: string }) {
  return (
    <HStack gap={1} vAlign="center" wrap="wrap">
      <StatusDot variant={toneDotVariant(tone)} label={label} />
      <Text type="supporting">{label}</Text>
    </HStack>
  )
}
