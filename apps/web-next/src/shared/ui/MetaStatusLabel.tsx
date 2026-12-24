import { HStack, StatusDot, Text } from '@astryxdesign/core'
import type { CSSProperties } from 'react'
import { type StatusTone, toneDotVariant } from './statusTone'

export function MetaStatusLabel({
  meta,
  style,
}: {
  meta: { label: string; variant: StatusTone }
  style?: CSSProperties
}) {
  return (
    <HStack gap={1} vAlign="center" style={style}>
      <StatusDot variant={toneDotVariant(meta.variant)} label={meta.label} />
      <Text type="supporting" maxLines={1}>
        {meta.label}
      </Text>
    </HStack>
  )
}
