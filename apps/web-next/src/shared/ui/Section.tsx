import { HStack, Text, VStack } from '@astryxdesign/core'
import type { ReactNode } from 'react'

/**
 * 分区：安静标题 + 可选计数 + 可选右侧操作，内容之间只用间距分隔，不套卡片。
 *
 * 用于把「每部分一张带标题的 Card」改回「标题 + 内容」；需要独立操作时放 action。
 */
export function Section({
  title,
  count,
  action,
  children,
  gap = 3,
}: {
  title: ReactNode
  count?: ReactNode
  action?: ReactNode
  children: ReactNode
  gap?: 2 | 3 | 4
}) {
  return (
    <VStack gap={gap}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Text type="body" weight="semibold">
            {title}
          </Text>
          {count !== undefined && count !== null ? (
            <Text type="supporting" hasTabularNumbers>
              {count}
            </Text>
          ) : null}
        </HStack>
        {action}
      </HStack>
      {children}
    </VStack>
  )
}
