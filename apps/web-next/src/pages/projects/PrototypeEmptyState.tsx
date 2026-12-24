import {
  Button,
  Card,
  HStack,
  Icon,
  StatusDot,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Link } from '@astryxdesign/core/Link'
import { SparklesIcon } from '@heroicons/react/24/outline'
import { navigate, projectHref } from '../../shell/router'
import {
  PrototypeAgentConfigStrip,
  PrototypeGeneratePanel,
} from './PrototypeGeneratePanel'
import { channelEndpointName } from './pageListModel'
import type { ProtoAgentSummaryItem } from './projectPrototypeModel'
import { protoStyles } from './projectPrototypeStyles'
import { ScopeReadinessGateBanner } from './scope-review/ScopeReadinessGateBanner'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationActions } from './usePrototypeGenerationActions'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeStageState } from './usePrototypeStage'

type Props = {
  demoMode: boolean
  canConfigureAi: boolean
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
  actions: PrototypeGenerationActions
  protoAgentSummary: ProtoAgentSummaryItem[]
}

export function PrototypeEmptyState({
  demoMode,
  canConfigureAi,
  core,
  directory,
  generation,
  stage,
  actions,
  protoAgentSummary,
}: Props) {
  const {
    project,
    busy,
    readiness,
    scopeReady,
    lockedPageSet,
    emptyPlannerOpen,
    setEmptyPlannerOpen,
    setDirectFromPagesHighlight,
  } = core
  const { selectedPages, backendOnlyRequirements } = directory
  const { phase } = generation
  const { triggerGenerateFromPageList } = actions
  const gateBlocked = !demoMode && !scopeReady

  return (
    <VStack gap={4} xstyle={protoStyles.emptyScrollArea}>
      {!demoMode && (
        <ScopeReadinessGateBanner
          projectId={project.id}
          readiness={readiness}
          sceneLabel="规划或生成页面原型"
        />
      )}
      <VStack
        gap={0}
        hAlign="center"
        vAlign="center"
        xstyle={protoStyles.emptyCenterBox}
      >
        <VStack gap={0} xstyle={protoStyles.emptyCardLimit}>
          {selectedPages.length > 0 ? (
            <VStack gap={4} hAlign="center">
              <EmptyState
                title="当前项目尚未生成可点击原型"
                description={
                  backendOnlyRequirements.length > 0
                    ? `已同步 ${selectedPages.length} 个待画页面，跳过 ${backendOnlyRequirements.length} 项纯后台能力。`
                    : `已同步 ${selectedPages.length} 个待画页面。`
                }
                actions={
                  <HStack gap={2} wrap="wrap" hAlign="center">
                    <Button
                      label={`按页面清单直接生成原型 (${selectedPages.length} 页)`}
                      variant="secondary"
                      icon={<Icon icon={SparklesIcon} size="sm" />}
                      isLoading={busy && phase === 'generating'}
                      isDisabled={
                        busy || project.revision_locked || gateBlocked
                      }
                      onClick={triggerGenerateFromPageList}
                    />
                    <Button
                      label="调整页面清单"
                      variant="ghost"
                      isDisabled={busy}
                      onClick={() => navigate(projectHref(project.id, 'scope'))}
                    />
                    <Button
                      label={emptyPlannerOpen ? '收起手动规划' : '手动规划页面'}
                      variant="ghost"
                      isDisabled={
                        busy || project.revision_locked || gateBlocked
                      }
                      onClick={() => {
                        setDirectFromPagesHighlight(false)
                        setEmptyPlannerOpen((open) => !open)
                      }}
                    />
                  </HStack>
                }
              />
              <Divider />
              <VStack gap={2} hAlign="center">
                <Text type="supporting">
                  待生成页面（共 {selectedPages.length} 页）
                </Text>
                <HStack gap={2} wrap="wrap" hAlign="center">
                  {selectedPages.map((page) => {
                    const isLocked =
                      lockedPageSet.has(page.pageCode) ||
                      lockedPageSet.has(page.id)
                    return (
                      <HStack key={page.id} gap={1} vAlign="center">
                        <Token
                          size="sm"
                          label={`${page.pageCode} ${page.name} · ${channelEndpointName(page.channel)}`}
                        />
                        {isLocked && (
                          <HStack gap={1} vAlign="center">
                            <StatusDot variant="warning" label="已锁" />
                            <Text type="supporting">已锁</Text>
                          </HStack>
                        )}
                      </HStack>
                    )
                  })}
                </HStack>
              </VStack>
              <PrototypeAgentConfigStrip
                demoMode={demoMode}
                canConfigureAi={canConfigureAi}
                protoAgentSummary={protoAgentSummary}
              />
            </VStack>
          ) : (
            <EmptyState
              title="当前项目尚未生成可点击原型"
              description="从页面清单选择页面，或手动规划。"
              actions={
                <HStack gap={2} wrap="wrap" hAlign="center">
                  <Button
                    label={emptyPlannerOpen ? '收起规划表单' : '手动规划页面'}
                    variant="secondary"
                    icon={<Icon icon={SparklesIcon} size="sm" />}
                    isDisabled={busy || project.revision_locked || gateBlocked}
                    onClick={() => {
                      setDirectFromPagesHighlight(false)
                      setEmptyPlannerOpen((open) => !open)
                    }}
                  />
                  <Link href={projectHref(project.id, 'scope')} isStandalone>
                    前往功能清单
                  </Link>
                </HStack>
              }
            />
          )}
        </VStack>
      </VStack>

      {emptyPlannerOpen && (
        <Card padding={4}>
          <PrototypeGeneratePanel
            project={project}
            demoMode={demoMode}
            canConfigureAi={canConfigureAi}
            core={core}
            directory={directory}
            generation={generation}
            stage={stage}
            actions={actions}
            protoAgentSummary={protoAgentSummary}
          />
        </Card>
      )}
    </VStack>
  )
}
