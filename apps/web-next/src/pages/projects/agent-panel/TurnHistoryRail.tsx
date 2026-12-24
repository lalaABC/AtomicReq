import { Button, HStack, Text, VStack } from '@astryxdesign/core'
import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import { useState } from 'react'
import type { AssemblyRun } from '../../../api/client'

const railStyles = stylex.create({
  anchor: {
    position: 'absolute',
    right: '6px',
    top: '50%',
    transform: 'translateY(-50%)',
    zIndex: 12,
    alignItems: 'flex-end',
  },
  track: {
    paddingBlock: '6px',
    paddingInline: '4px',
    borderRadius: radiusVars['--radius-full'],
    backgroundColor: 'transparent',
    alignItems: 'flex-end',
  },
  tickBtn: {
    appearance: 'none',
    borderWidth: 0,
    backgroundColor: 'transparent',
    paddingBlock: '4px',
    paddingInline: '3px',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'flex-end',
  },
  tickBar: {
    display: 'block',
    height: '2px',
    width: '10px',
    borderRadius: radiusVars['--radius-full'],
    backgroundColor: colorVars['--color-border-emphasized'],
    transition: 'width 120ms ease, background-color 120ms ease',
  },
  tickBarActive: {
    width: '16px',
    height: '2.5px',
    backgroundColor: colorVars['--color-accent'],
  },
  popover: {
    position: 'absolute',
    right: '24px',
    top: '50%',
    transform: 'translateY(-50%)',
    width: '232px',
    maxHeight: '320px',
    borderRadius: radiusVars['--radius-container'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    backgroundColor: colorVars['--color-background-card'],
    boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
    overflow: 'hidden',
  },
  popoverHeader: {
    paddingInline: '10px',
    paddingBlock: '7px',
    borderBottomWidth: '1px',
    borderBottomStyle: 'solid',
    borderBottomColor: colorVars['--color-border'],
  },
  popoverList: {
    padding: '4px',
    overflowY: 'auto',
    maxHeight: '276px',
  },
  turnItemBtn: {
    appearance: 'none',
    borderWidth: 0,
    width: '100%',
    textAlign: 'left',
    backgroundColor: {
      default: 'transparent',
      ':hover': colorVars['--color-background-muted'],
    },
    borderRadius: radiusVars['--radius-element'],
    paddingInline: '8px',
    paddingBlock: '6px',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
  },
  turnItemActive: {
    backgroundColor: colorVars['--color-background-muted'],
  },
})

function turnSnippet(run: AssemblyRun): string {
  const clean = (run.input_text ?? '').replace(/\s+/g, ' ').trim()
  if (!clean) return '系统装配动作'
  return clean.length > 26 ? `${clean.slice(0, 26)}…` : clean
}

export function TurnHistoryRail({
  runs,
  activeRunId,
  hasMore,
  loadingOlder,
  onSelectRun,
  onLoadOlder,
}: {
  runs: AssemblyRun[]
  activeRunId: string | null
  hasMore: boolean
  loadingOlder: boolean
  onSelectRun: (runId: string) => void
  onLoadOlder: () => void
}) {
  const [open, setOpen] = useState(false)

  if (runs.length === 0) return null

  // 时间正序：最早在最上，最新在最下，与聊天流方向一致
  const chronological = [...runs].reverse()

  const handleJump = (runId: string) => {
    onSelectRun(runId)
    const target =
      document.getElementById(`user-${runId}`) ??
      document.getElementById(`assistant-${runId}`)
    target?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    setOpen(false)
  }

  return (
    <VStack
      gap={0}
      xstyle={railStyles.anchor}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      {open && (
        <VStack gap={0} xstyle={railStyles.popover}>
          <HStack
            hAlign="between"
            vAlign="center"
            gap={2}
            xstyle={railStyles.popoverHeader}
          >
            <Text type="supporting" weight="semibold" hasTabularNumbers>
              对话导航 · {chronological.length} 轮
            </Text>
            {hasMore && (
              <Button
                label={loadingOlder ? '加载中…' : '加载更早'}
                size="sm"
                variant="ghost"
                isDisabled={loadingOlder}
                onClick={onLoadOlder}
              />
            )}
          </HStack>
          <VStack gap={0} xstyle={railStyles.popoverList}>
            {chronological.map((run, index) => {
              const isActive = run.id === activeRunId
              return (
                <button
                  key={run.id}
                  type="button"
                  {...stylex.props(
                    railStyles.turnItemBtn,
                    isActive && railStyles.turnItemActive,
                  )}
                  onClick={() => handleJump(run.id)}
                >
                  <Text
                    type="supporting"
                    weight={isActive ? 'semibold' : 'normal'}
                    color={isActive ? 'accent' : 'secondary'}
                    hasTabularNumbers
                    style={{ flexShrink: 0 }}
                  >
                    {index + 1}
                  </Text>
                  <Text
                    type="supporting"
                    weight={isActive ? 'semibold' : 'normal'}
                    color={isActive ? 'primary' : 'secondary'}
                    maxLines={1}
                  >
                    {turnSnippet(run)}
                  </Text>
                </button>
              )
            })}
          </VStack>
        </VStack>
      )}

      <VStack
        gap={0}
        xstyle={railStyles.track}
        role="navigation"
        aria-label="历史对话轮次导航"
      >
        {chronological.map((run, index) => {
          const isActive = run.id === activeRunId
          return (
            <button
              key={run.id}
              type="button"
              aria-label={`跳转到第 ${index + 1} 轮：${turnSnippet(run)}`}
              {...stylex.props(railStyles.tickBtn)}
              onClick={() => handleJump(run.id)}
            >
              <VStack
                gap={0}
                xstyle={[
                  railStyles.tickBar,
                  isActive && railStyles.tickBarActive,
                ]}
              />
            </button>
          )
        })}
      </VStack>
    </VStack>
  )
}
