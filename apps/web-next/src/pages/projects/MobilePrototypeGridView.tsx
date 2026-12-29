import {
  Button,
  Heading,
  HStack,
  StackItem,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { ClickableCard } from '@astryxdesign/core/ClickableCard'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Grid } from '@astryxdesign/core/Grid'
import { ScrollableArea } from '@astryxdesign/core/ScrollableArea'
import { colorVars, spacingVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import type { ProjectDetail } from '../../api/client'
import { IPhoneFrame } from './IPhoneFrame'
import {
  type MobilePageSpecTarget,
  resolvePageRequirements,
} from './mobilePageSpecModel'
import type { ProjectPageEntry } from './pageListModel'

const DESIGN_W = 375
const DESIGN_H = 766
const SCALE = 0.64
const SCREEN_W = Math.round(DESIGN_W * SCALE) // 240px
const SCREEN_H = Math.round(DESIGN_H * SCALE) // 490px

const gridStyles = stylex.create({
  scrollRoot: {
    flex: 1,
    width: '100%',
    height: '100%',
    minHeight: 0,
    backgroundColor: colorVars['--color-background-body'],
  },
  container: {
    width: '100%',
    maxWidth: '1400px',
    marginInlineStart: 'auto',
    marginInlineEnd: 'auto',
    paddingBottom: spacingVars['--spacing-6'],
  },
  cardActive: {
    borderColor: colorVars['--color-accent'],
  },
  scaledIframe: {
    // 绝对定位脱离 flex-shrink 压缩，保证先以 375×766 完整渲染（TabBar 稳贴底部），再等比缩放到 240×490
    position: 'absolute',
    top: 0,
    left: 0,
    width: `${DESIGN_W}px`,
    height: `${DESIGN_H}px`,
    flexShrink: 0,
    borderWidth: 0,
    display: 'block',
    transformOrigin: 'top left',
    transform: `scale(${SCALE})`,
    pointerEvents: 'none',
    backgroundColor: colorVars['--color-background-card'],
  },
})

export interface MobileGridPageItem extends MobilePageSpecTarget {
  channel: string
}

interface Props {
  project: ProjectDetail
  prototypeId: string
  pages: MobileGridPageItem[]
  uiPages: ProjectPageEntry[]
  activePageId: string
  liveRunId?: string | null
  revisionTick?: number
  wireframeMode?: boolean
  onSelectPage: (pageId: string) => void
  onExitGrid?: () => void
}

function buildMobileFrameUrl(
  prototypeId: string,
  pageId: string,
  liveRunId?: string | null,
  revisionTick?: number,
  wireframeMode?: boolean,
): string {
  const params = new URLSearchParams()
  params.set('page', pageId)
  if (liveRunId) params.set('run_id', liveRunId)
  if (revisionTick) params.set('_rev', String(revisionTick))
  if (wireframeMode) params.set('wireframe', '1')
  return `/prototype-mobile/${encodeURIComponent(prototypeId)}?${params.toString()}`
}

export function MobilePrototypeGridView({
  project,
  prototypeId,
  pages,
  uiPages,
  activePageId,
  liveRunId,
  revisionTick,
  wireframeMode,
  onSelectPage,
  onExitGrid,
}: Props) {
  if (pages.length === 0) {
    return (
      <VStack
        gap={3}
        vAlign="center"
        hAlign="center"
        xstyle={gridStyles.scrollRoot}
      >
        <EmptyState
          title="当前暂无移动端页面"
          description="生成移动端页面后，可在此以宫格形式全览所有屏幕。"
        />
      </VStack>
    )
  }

  return (
    <ScrollableArea
      label="移动端全览宫格"
      padding={5}
      xstyle={gridStyles.scrollRoot}
    >
      <VStack gap={4} xstyle={gridStyles.container}>
        <HStack hAlign="between" vAlign="center" gap={3}>
          <Heading level={4}>移动端页面 ({pages.length})</Heading>
          {onExitGrid && (
            <StackItem size="static">
              <Button
                label="返回单页"
                size="sm"
                variant="secondary"
                onClick={onExitGrid}
              />
            </StackItem>
          )}
        </HStack>

        <Grid columns={{ minWidth: 288, max: 4 }} gap={4} align="start">
          {pages.map((page) => {
            const isCurrent = page.id === activePageId
            const { requirements } = resolvePageRequirements(
              project,
              uiPages,
              page,
            )
            const src = buildMobileFrameUrl(
              prototypeId,
              page.id,
              liveRunId,
              revisionTick,
              wireframeMode,
            )
            return (
              <ClickableCard
                key={page.id}
                label={`打开 ${page.id} ${page.title}`}
                padding={4}
                elevation={isCurrent ? 'med' : 'low'}
                xstyle={isCurrent ? gridStyles.cardActive : undefined}
                onClick={() => onSelectPage(page.id)}
              >
                <VStack gap={3}>
                  <HStack hAlign="between" vAlign="center" gap={2}>
                    <HStack gap={1} vAlign="center">
                      <Token size="sm" label={page.id} />
                      <Token size="sm" label={page.module} />
                    </HStack>
                    {requirements.length > 0 && (
                      <Text type="supporting" hasTabularNumbers>
                        {requirements.length} 项功能
                      </Text>
                    )}
                  </HStack>

                  <IPhoneFrame size="grid" width={SCREEN_W} height={SCREEN_H}>
                    <iframe
                      title={`${page.id} ${page.title}`}
                      src={src}
                      loading="lazy"
                      {...stylex.props(gridStyles.scaledIframe)}
                    />
                  </IPhoneFrame>

                  <Text type="body" weight="semibold" maxLines={1}>
                    {page.title}
                  </Text>
                </VStack>
              </ClickableCard>
            )
          })}
        </Grid>
      </VStack>
    </ScrollableArea>
  )
}
