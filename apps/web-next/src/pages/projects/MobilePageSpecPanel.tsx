import {
  Button,
  Heading,
  HStack,
  StackItem,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Card } from '@astryxdesign/core/Card'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { List, ListItem } from '@astryxdesign/core/List'
import { ScrollableArea } from '@astryxdesign/core/ScrollableArea'
import { Section } from '@astryxdesign/core/Section'
import * as stylex from '@stylexjs/stylex'
import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { listProjectFlows, type ProjectDetail } from '../../api/client'
import {
  extractStringList,
  type MobilePageSpecTarget,
  matchRelatedFlows,
  requirementDisplayName,
  requirementSummary,
  resolvePageRequirements,
  splitScopeTagsAndNotes,
} from './mobilePageSpecModel'
import type { ProjectPageEntry } from './pageListModel'

const specStyles = stylex.create({
  panelRoot: {
    width: {
      default: '390px',
      '@media (max-width: 1280px)': '340px',
      '@media (max-width: 1080px)': '100%',
    },
    flexShrink: 0,
    height: {
      default: '100%',
      '@media (max-width: 1080px)': 'auto',
    },
    minHeight: 0,
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
  },
  headerSection: {
    flexShrink: 0,
  },
  scrollBody: {
    flex: 1,
    minHeight: 0,
  },
})

interface Props {
  project: ProjectDetail
  uiPages: ProjectPageEntry[]
  activePage: MobilePageSpecTarget | null
  demoMode?: boolean
  onCollapse?: () => void
}

export function MobilePageSpecPanel({
  project,
  uiPages,
  activePage,
  demoMode = false,
  onCollapse,
}: Props) {
  const flowsQuery = useQuery({
    queryKey: ['project-flows', project.id],
    queryFn: () => listProjectFlows(project.id),
    enabled: Boolean(project.id),
    staleTime: 60_000,
  })

  const { matchedPage, requirements: pageRequirements } = useMemo(
    () => resolvePageRequirements(project, uiPages, activePage),
    [project, uiPages, activePage],
  )

  const relatedFlows = useMemo(
    () => matchRelatedFlows(flowsQuery.data ?? [], pageRequirements),
    [flowsQuery.data, pageRequirements],
  )

  const pageRules = useMemo(() => {
    const rules: string[] = []
    for (const req of pageRequirements) {
      for (const item of extractStringList(req.project_rules)) {
        if (!rules.includes(item)) rules.push(item)
      }
    }
    return rules
  }, [pageRequirements])

  const acceptanceItems = useMemo(() => {
    const points: string[] = []
    for (const req of pageRequirements) {
      for (const item of extractStringList(req.acceptance_overrides)) {
        if (!points.includes(item)) points.push(item)
      }
    }
    return points
  }, [pageRequirements])

  const displayTitle = activePage?.title || matchedPage?.name || '当前页面'
  const displayCode = activePage?.id || matchedPage?.pageCode || ''
  const displayModule = activePage?.module || matchedPage?.module || ''
  const pageIntro = matchedPage?.description?.trim() || ''

  return (
    <Section
      variant="section"
      dividers={['start']}
      padding={0}
      xstyle={specStyles.panelRoot}
    >
      <Section
        variant="transparent"
        dividers={['bottom']}
        padding={4}
        xstyle={specStyles.headerSection}
      >
        <VStack gap={2}>
          <HStack hAlign="between" vAlign="center" gap={2}>
            <HStack gap={1} vAlign="center" wrap="wrap">
              {displayCode && <Token size="sm" label={displayCode} />}
              {displayModule && <Token size="sm" label={displayModule} />}
            </HStack>
            {onCollapse && (
              <StackItem size="static">
                <Button
                  label="收起"
                  size="sm"
                  variant="ghost"
                  onClick={onCollapse}
                />
              </StackItem>
            )}
          </HStack>
          <Heading level={4} maxLines={2}>
            {displayTitle}
          </Heading>
          {pageIntro && <Text type="supporting">{pageIntro}</Text>}
        </VStack>
      </Section>

      <ScrollableArea
        label="页面说明"
        padding={4}
        xstyle={specStyles.scrollBody}
      >
        <VStack gap={4}>
          <VStack gap={2}>
            <Text type="supporting" weight="semibold">
              功能点 ({pageRequirements.length})
            </Text>

            {pageRequirements.length > 0 ? (
              <VStack gap={3}>
                {pageRequirements.map((req, index) => {
                  const desc = requirementSummary(req)
                  const { shortTags, scopeNotes } = splitScopeTagsAndNotes(
                    req,
                    desc,
                  )
                  const backendDeps = !demoMode
                    ? (req.backend_dependencies ?? []).filter(Boolean)
                    : []
                  return (
                    <Card key={req.id} variant="muted" padding={3}>
                      <VStack gap={2}>
                        <HStack hAlign="between" vAlign="start" gap={2}>
                          <Text type="body" weight="semibold">
                            {index + 1}. {requirementDisplayName(req, demoMode)}
                          </Text>
                          {!demoMode && req.code && (
                            <StackItem size="static">
                              <Token size="sm" label={req.code} />
                            </StackItem>
                          )}
                        </HStack>
                        {desc && <Text type="supporting">{desc}</Text>}
                        {scopeNotes.length > 0 && (
                          <List density="compact">
                            {scopeNotes.map((note) => (
                              <ListItem
                                key={note}
                                label={<Text type="supporting">{note}</Text>}
                              />
                            ))}
                          </List>
                        )}
                        {shortTags.length > 0 && (
                          <HStack gap={1} wrap="wrap">
                            {shortTags.map((tag) => (
                              <Token key={tag} size="sm" label={tag} />
                            ))}
                          </HStack>
                        )}
                        {backendDeps.length > 0 && (
                          <Text type="supporting">
                            依赖后台能力：{backendDeps.join('、')}
                          </Text>
                        )}
                      </VStack>
                    </Card>
                  )
                })}
              </VStack>
            ) : matchedPage && matchedPage.featureNames.length > 0 ? (
              <List density="compact">
                {matchedPage.featureNames.map((feat, index) => (
                  <ListItem key={feat} label={`${index + 1}. ${feat}`} />
                ))}
              </List>
            ) : (
              <EmptyState title="暂无关联功能点" />
            )}
          </VStack>

          {pageRules.length > 0 && (
            <>
              <Divider />
              <VStack gap={2}>
                <Text type="supporting" weight="semibold">
                  业务规则 ({pageRules.length})
                </Text>
                <List density="compact">
                  {pageRules.map((rule) => (
                    <ListItem
                      key={rule}
                      label={<Text type="supporting">{rule}</Text>}
                    />
                  ))}
                </List>
              </VStack>
            </>
          )}

          {relatedFlows.length > 0 && (
            <>
              <Divider />
              <VStack gap={2}>
                <Text type="supporting" weight="semibold">
                  关联流程 ({relatedFlows.length})
                </Text>
                <VStack gap={2}>
                  {relatedFlows.map((flow) => (
                    <Card key={flow.id} variant="muted" padding={3}>
                      <VStack gap={1}>
                        <Text type="body" weight="semibold">
                          {flow.title}
                        </Text>
                        <Text type="supporting">
                          {(flow.steps ?? [])
                            .map((s) => s.label)
                            .filter(Boolean)
                            .join(' → ')}
                        </Text>
                      </VStack>
                    </Card>
                  ))}
                </VStack>
              </VStack>
            </>
          )}

          {acceptanceItems.length > 0 && (
            <>
              <Divider />
              <VStack gap={2}>
                <Text type="supporting" weight="semibold">
                  验收要点 ({acceptanceItems.length})
                </Text>
                <List density="compact">
                  {acceptanceItems.map((point) => (
                    <ListItem
                      key={point}
                      label={<Text type="supporting">✓ {point}</Text>}
                    />
                  ))}
                </List>
              </VStack>
            </>
          )}
        </VStack>
      </ScrollableArea>
    </Section>
  )
}
