import {
  Button,
  Card,
  Heading,
  HStack,
  Icon,
  StackItem,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { Markdown } from '@astryxdesign/core/Markdown'
import { createMarkdownHeadingLinks } from '@astryxdesign/core/Markdown/plugins'
import { useOutlineFromMarkdown } from '@astryxdesign/core/Outline'
import { spacingVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useMemo,
  useState,
} from 'react'
import { scopeTableLayout } from './markdownTableLayout'
import type { ScopeExportPreview } from './scopeApi'

const documentOutlineStyles = stylex.create({
  root: {
    maxHeight: 'min(60vh, 40rem)',
    overflowY: 'auto',
  },
  item: {
    paddingInlineStart: spacingVars['--spacing-3'],
  },
  level3: {
    paddingInlineStart: spacingVars['--spacing-7'],
  },
  level4: {
    paddingInlineStart: spacingVars['--spacing-9'],
  },
  level5: {
    paddingInlineStart: spacingVars['--spacing-11'],
  },
})
function outlineItemStyle(level: number) {
  switch (level) {
    case 3:
      return documentOutlineStyles.level3
    case 4:
      return documentOutlineStyles.level4
    case 5:
    case 6:
      return documentOutlineStyles.level5
    default:
      return documentOutlineStyles.item
  }
}

function DocumentOutline({
  items,
  scrollContainerRef,
}: {
  items: ReturnType<typeof useOutlineFromMarkdown>
  scrollContainerRef?: RefObject<HTMLElement | null>
}) {
  const [activeId, setActiveId] = useState(items[0]?.id)

  useEffect(() => {
    const scrollRoot = scrollContainerRef?.current
    if (!scrollRoot || items.length === 0) return

    const updateActiveHeading = () => {
      const activationLine = scrollRoot.getBoundingClientRect().top + 24
      let nextActiveId = items[0]?.id
      for (const item of items) {
        const heading = document.getElementById(item.id)
        if (!heading) continue
        if (heading.getBoundingClientRect().top <= activationLine) {
          nextActiveId = item.id
        } else {
          break
        }
      }
      if (
        scrollRoot.scrollTop + scrollRoot.clientHeight >=
        scrollRoot.scrollHeight - 2
      ) {
        nextActiveId = items.at(-1)?.id ?? nextActiveId
      }
      if (nextActiveId) setActiveId(nextActiveId)
    }

    updateActiveHeading()
    scrollRoot.addEventListener('scroll', updateActiveHeading, {
      passive: true,
    })
    return () => scrollRoot.removeEventListener('scroll', updateActiveHeading)
  }, [items, scrollContainerRef])

  return (
    <VStack
      as="nav"
      aria-label="文档目录"
      gap={0}
      isScrollable
      xstyle={documentOutlineStyles.root}
    >
      {items.map((item) => (
        <Button
          key={item.id}
          label={item.label}
          size="sm"
          width="100%"
          variant="ghost"
          aria-current={activeId === item.id ? 'location' : undefined}
          endContent={
            activeId === item.id ? (
              <Icon icon="check" size="sm" aria-hidden="true" />
            ) : undefined
          }
          xstyle={outlineItemStyle(item.level)}
          onClick={() => {
            const heading = document.getElementById(item.id)
            if (heading) {
              heading.scrollIntoView({ behavior: 'smooth', block: 'start' })
              setActiveId(item.id)
            }
          }}
        />
      ))}
    </VStack>
  )
}

function DocumentMarkdownHeading({
  level,
  id,
  children,
}: {
  level: 1 | 2 | 3 | 4 | 5 | 6
  id?: string
  children: ReactNode
}) {
  const visualLevel = level === 3 ? 2 : level === 4 ? 3 : level === 5 ? 4 : 5

  return (
    <Heading level={visualLevel} accessibilityLevel={level} id={id}>
      {children}
    </Heading>
  )
}

export function ScopeDocumentView({
  preview,
  scrollContainerRef,
  showSummary,
}: {
  preview: ScopeExportPreview
  scrollContainerRef?: RefObject<HTMLElement | null>
  showSummary: boolean
}) {
  const markdown = preview.views.document?.copy_text ?? ''
  const project = preview.project
  const [narrow, setNarrow] = useState(false)
  const [outlineOpen, setOutlineOpen] = useState(false)
  useEffect(() => {
    const container = scrollContainerRef?.current
    if (!container) return
    const resize = () => setNarrow(container.clientWidth < 960)
    const observer = new ResizeObserver(resize)
    observer.observe(container)
    resize()
    return () => observer.disconnect()
  }, [scrollContainerRef])
  const markdownRootId = `scope-document-${project.id}`
  const markdownPlugins = useMemo(
    () => [
      createMarkdownHeadingLinks({ headingIdPrefix: markdownRootId }),
      scopeTableLayout,
    ],
    [markdownRootId],
  )
  const parsedOutlineItems = useOutlineFromMarkdown(markdown, {
    plugins: markdownPlugins,
  })
  const outlineItems = useMemo(
    () => parsedOutlineItems.filter((item) => item.level > 1),
    [parsedOutlineItems],
  )

  return (
    <HStack gap={3} vAlign="start" wrap="wrap">
      <StackItem
        size="static"
        style={{
          width: narrow ? '100%' : 'min(14rem, 100%)',
          position: narrow ? 'static' : 'sticky',
          top: 0,
          alignSelf: 'flex-start',
        }}
      >
        {narrow && (
          <Button
            size="sm"
            variant="ghost"
            label={outlineOpen ? '收起目录' : '展开目录'}
            aria-expanded={outlineOpen}
            onClick={() => setOutlineOpen(!outlineOpen)}
          />
        )}
        {(!narrow || outlineOpen) && (
          <Card padding={3}>
            <VStack gap={2}>
              <Text type="body" weight="semibold">
                文档目录
              </Text>
              <DocumentOutline
                items={outlineItems}
                scrollContainerRef={scrollContainerRef}
              />
              {showSummary && (
                <>
                  <Divider />
                  <Text type="supporting">
                    本期纳入 {project.included_count} 项 · 本期不做{' '}
                    {project.excluded_count} 项
                  </Text>
                  <Text type="supporting">总工时（1 人天 = 8 小时）</Text>
                  <Text type="body" weight="semibold" hasTabularNumbers>
                    {project.total_hours.toFixed(2)} h /{' '}
                    {project.total_days.toFixed(2)} 人天
                  </Text>
                </>
              )}
            </VStack>
          </Card>
        )}
      </StackItem>
      <StackItem size="fill" style={{ minWidth: 0, flexBasis: 0 }}>
        <Card padding={4}>
          <Markdown
            id={markdownRootId}
            plugins={markdownPlugins}
            headingLevelStart={3}
            contentWidth="100%"
            components={{ heading: DocumentMarkdownHeading }}
          >
            {markdown}
          </Markdown>
        </Card>
      </StackItem>
    </HStack>
  )
}
