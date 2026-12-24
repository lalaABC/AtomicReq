import { HStack } from '@astryxdesign/core'
import type { ReactNode } from 'react'

/** 行尾操作区：一行只留一个主操作与少量图标，其余收进 MoreMenu。 */
export function RowActions({ children }: { children: ReactNode }) {
  return (
    <HStack gap={1} vAlign="center" hAlign="end" wrap="nowrap" width="100%">
      {children}
    </HStack>
  )
}
