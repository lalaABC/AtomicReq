import { VStack } from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import { Children, Fragment, isValidElement, type ReactNode } from 'react'

const styles = stylex.create({
  row: {
    paddingBlock: 'var(--spacing-3)',
    paddingInline: 'var(--spacing-2)',
  },
  selected: {
    backgroundColor: colorVars['--color-background-muted'],
    borderRadius: radiusVars['--radius-element'],
  },
})

/** Children.toArray 会给每个子节点补上稳定的键，取不到时退回序号。 */
function rowKey(child: ReactNode, index: number): string {
  if (isValidElement(child) && child.key != null) return String(child.key)
  if (typeof child === 'string' || typeof child === 'number')
    return String(child)
  return `row-${index}`
}

/**
 * 列表行组：行与行之间用发丝线分隔，不逐条套边框卡片。
 *
 * 选中/待办的一行用淡填充标出（填充带内边距向外出血，文字仍与其它行左对齐）。
 */
export function ListRows({ children }: { children: ReactNode }) {
  const items = Children.toArray(children)
  return (
    <VStack gap={0}>
      {items.map((child, index) => (
        <Fragment key={rowKey(child, index)}>
          {index > 0 ? <Divider /> : null}
          {child}
        </Fragment>
      ))}
    </VStack>
  )
}

/** 列表行：内容竖排；isSelected 时整行铺淡填充。 */
export function ListRow({
  children,
  isSelected = false,
  gap = 2,
}: {
  children: ReactNode
  isSelected?: boolean
  gap?: 1 | 2 | 3
}) {
  return (
    <VStack
      gap={gap}
      xstyle={isSelected ? [styles.row, styles.selected] : styles.row}
    >
      {children}
    </VStack>
  )
}
