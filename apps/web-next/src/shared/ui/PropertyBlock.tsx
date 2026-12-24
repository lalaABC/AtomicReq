import { Grid, Text, VStack } from '@astryxdesign/core'
import type { ReactNode } from 'react'

export type PropertyBlockItem = {
  /** 这条事实的短标签，显示在值上方。 */
  label: string
  /** 事实值；字符串/数字自动套 body 文本，复杂节点原样渲染。 */
  value: ReactNode
  /** 可选的补充说明，显示在值下方。 */
  hint?: ReactNode
}

/**
 * 短事实块：标签在上、值在下，按容器宽度自动换列（2→1），不套任何框。
 *
 * 用于状态、优先级、数量、工时等成组阅读的短事实；长文本与文件不放进这里。
 */
export function PropertyBlock({
  items,
  minWidth = 120,
  max = 4,
  gap = 4,
}: {
  items: PropertyBlockItem[]
  minWidth?: number
  max?: number
  gap?: 2 | 3 | 4
}) {
  return (
    <Grid columns={{ minWidth, max }} gap={gap}>
      {items.map((item) => (
        <VStack key={item.label} gap={1}>
          <Text type="supporting">{item.label}</Text>
          {typeof item.value === 'string' || typeof item.value === 'number' ? (
            <Text type="body" weight="semibold">
              {item.value}
            </Text>
          ) : (
            item.value
          )}
          {item.hint ? <Text type="supporting">{item.hint}</Text> : null}
        </VStack>
      ))}
    </Grid>
  )
}
