import {
  Button,
  HStack,
  Icon,
  StackItem,
  StatusDot,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { Link } from '@astryxdesign/core/Link'
import { SparklesIcon } from '@heroicons/react/24/outline'
import type { ProjectDetail } from '../../api/client'
import { MarkdownEditor } from '../../shared/ui'
import { directoryHref, navigate, projectHref } from '../../shell/router'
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
  project: ProjectDetail
  demoMode: boolean
  canConfigureAi: boolean
  core: PrototypeCoreState
  directory: PrototypeDirectoryState
  generation: PrototypeGenerationState
  stage: PrototypeStageState
  actions: PrototypeGenerationActions
  protoAgentSummary: ProtoAgentSummaryItem[]
}

export function PrototypeAgentConfigStrip({
  demoMode,
  canConfigureAi,
  protoAgentSummary,
}: {
  demoMode: boolean
  canConfigureAi: boolean
  protoAgentSummary: ProtoAgentSummaryItem[]
}) {
  if (demoMode || protoAgentSummary.length === 0) return null
  return (
    <VStack gap={1} padding={2} xstyle={protoStyles.summaryBox}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <Text type="supporting" weight="semibold">
          各端模型与思考强度
        </Text>
        {canConfigureAi && (
          <Button
            label="智能体中心调整"
            size="sm"
            variant="ghost"
            onClick={() => navigate(directoryHref('ai'))}
          />
        )}
      </HStack>
      <HStack gap={1} wrap="wrap">
        {protoAgentSummary.map((item) => (
          <Token
            key={item.id}
            size="sm"
            label={`${item.label}：${item.model} · 思考 ${item.thinkingLevel}`}
          />
        ))}
      </HStack>
    </VStack>
  )
}

export function PrototypeGeneratePanel({
  project,
  demoMode,
  canConfigureAi,
  core,
  directory,
  generation,
  actions,
  protoAgentSummary,
}: Props) {
  const { busy, lockedPageSet, readiness, scopeReady } = core
  const gateBlocked = !demoMode && !scopeReady
  const { selectedPages, backendOnlyRequirements } = directory
  const {
    prompt,
    setPrompt,
    pageListExtraPromptOpen,
    setPageListExtraPromptOpen,
    pageListExtraPrompt,
    setPageListExtraPrompt,
    phase,
    pages,
    sharedComponents,
    endpointLabels,
  } = generation
  const { directFromPagesHighlight } = core
  const { triggerGenerateFromPageList, triggerGenerateFromPlan, plan } = actions

  return (
    <VStack gap={3}>
      {!demoMode && (
        <ScopeReadinessGateBanner
          projectId={project.id}
          readiness={readiness}
          sceneLabel="规划或生成页面原型"
        />
      )}
      <PrototypeAgentConfigStrip
        demoMode={demoMode}
        canConfigureAi={canConfigureAi}
        protoAgentSummary={protoAgentSummary}
      />
      {directFromPagesHighlight && selectedPages.length > 0 && (
        <Banner
          status="info"
          title={`已同步页面清单中 ${selectedPages.length} 个待画页面`}
        />
      )}

      {/* 方式一：按页面清单直接生成 */}
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="body" weight="semibold">
            方式一：按页面清单直接生成
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {selectedPages.length} 页
          </Text>
        </HStack>

        {selectedPages.length > 0 ? (
          <>
            <Text type="supporting">
              已同步功能清单中 {selectedPages.length} 个待画页面
              {backendOnlyRequirements.length > 0
                ? `（自动跳过 ${backendOnlyRequirements.length} 项纯后台能力）`
                : ''}
              。
            </Text>
            <VStack gap={1} xstyle={protoStyles.pageListScroll}>
              {selectedPages.map((page) => {
                const isLocked =
                  lockedPageSet.has(page.pageCode) || lockedPageSet.has(page.id)
                return (
                  <HStack
                    key={page.id}
                    hAlign="between"
                    vAlign="center"
                    gap={2}
                    paddingInline={2}
                    paddingBlock={1}
                    xstyle={protoStyles.compactListRow}
                  >
                    <HStack
                      gap={1}
                      vAlign="center"
                      style={{ minWidth: 0, flex: 1 }}
                    >
                      <StackItem size="static">
                        <Token size="sm" label={page.pageCode} />
                      </StackItem>
                      <Text type="supporting" weight="medium" maxLines={1}>
                        {page.name}
                      </Text>
                    </HStack>
                    <HStack gap={1} vAlign="center" wrap="wrap">
                      <Token
                        size="sm"
                        label={channelEndpointName(page.channel)}
                      />
                      {isLocked && (
                        <HStack gap={1} vAlign="center">
                          <StatusDot variant="warning" label="已锁" />
                          <Text type="supporting">已锁</Text>
                        </HStack>
                      )}
                    </HStack>
                  </HStack>
                )
              })}
            </VStack>
            <VStack gap={2}>
              <HStack hAlign="end">
                <Button
                  label={
                    pageListExtraPromptOpen
                      ? '收起本次附加要求'
                      : '+ 本次附加要求（选填）'
                  }
                  size="sm"
                  variant="ghost"
                  isDisabled={busy}
                  onClick={() => setPageListExtraPromptOpen((open) => !open)}
                />
              </HStack>
              {pageListExtraPromptOpen && (
                <MarkdownEditor
                  label="本次生成附加要求（选填）"
                  value={pageListExtraPrompt}
                  onChange={setPageListExtraPrompt}
                  rows={4}
                  minHeight="7rem"
                  placeholder="例如：管理端列表采用高信息密度工作台，强调顶部预警统计区与批量审核按钮。"
                  isDisabled={busy}
                />
              )}
              <Button
                label={
                  busy && phase === 'generating'
                    ? '正在直接生成原型…'
                    : `跳过规划，直接生成 ${selectedPages.length} 页`
                }
                variant="primary"
                size="sm"
                width="100%"
                icon={<Icon icon={SparklesIcon} size="sm" />}
                isLoading={busy && phase === 'generating'}
                isDisabled={busy || project.revision_locked || gateBlocked}
                onClick={triggerGenerateFromPageList}
              />
              <Link href={projectHref(project.id, 'scope')} isStandalone>
                调整页面清单
              </Link>
            </VStack>
          </>
        ) : (
          <VStack gap={2}>
            <Text type="supporting">暂无待绘制页面，可前往页面清单整理。</Text>
            <Link href={projectHref(project.id, 'scope')} isStandalone>
              前往功能清单
            </Link>
          </VStack>
        )}
      </VStack>

      <Divider />

      {/* 方式二：自定义描述重新规划 */}
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="body" weight="semibold">
            方式二：自定义描述重新规划
          </Text>
          <Token size="sm" label="按需兜底" />
        </HStack>

        <MarkdownEditor
          label="生成范围说明"
          description="已带入本项目纳入需求，可微调后重新规划。"
          value={prompt}
          onChange={setPrompt}
          rows={6}
          minHeight="10rem"
          resetKey={project.id}
          isDisabled={busy}
        />

        <Text type="supporting">
          规划端：{endpointLabels} ·{' '}
          {pages.length ? `${pages.length} 页` : '待规划'}
        </Text>

        <Button
          label={phase === 'planning' ? '规划中…' : '第一步：生成页面规划'}
          variant="secondary"
          size="sm"
          width="100%"
          isLoading={busy && phase === 'planning'}
          isDisabled={
            !prompt.trim() || busy || project.revision_locked || gateBlocked
          }
          onClick={() => void plan()}
        />

        {pages.length > 0 && (
          <VStack gap={2} padding={2} xstyle={protoStyles.summaryBox}>
            <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
              <Text type="supporting" weight="semibold">
                第二步：确认生成范围
              </Text>
              <Text type="supporting" hasTabularNumbers>
                {pages.length} 页
              </Text>
            </HStack>
            <HStack gap={1} wrap="wrap">
              {pages.map((page) => {
                const isLocked = lockedPageSet.has(page.id)
                return (
                  <HStack key={page.id} gap={1} vAlign="center">
                    <Token
                      size="sm"
                      label={`${page.id} ${page.name || page.title || page.module || ''}`.trim()}
                    />
                    {isLocked && (
                      <>
                        <StatusDot variant="warning" label="已锁" />
                        <Text type="supporting">已锁</Text>
                      </>
                    )}
                  </HStack>
                )
              })}
            </HStack>
            {sharedComponents.length > 0 && (
              <VStack gap={1}>
                <Text type="supporting" weight="semibold">
                  跨页共用组件（{sharedComponents.length}）
                </Text>
                <HStack gap={1} wrap="wrap">
                  {sharedComponents.map((comp) => (
                    <Token
                      key={comp.id}
                      size="sm"
                      label={
                        comp.usedBy && comp.usedBy.length > 0
                          ? `${comp.name} · ${comp.usedBy.join('/')}`
                          : comp.name
                      }
                    />
                  ))}
                </HStack>
              </VStack>
            )}
            <Button
              label={
                phase === 'generating' ? '正在生成页面…' : '确认范围并开始生成'
              }
              variant="primary"
              size="sm"
              width="100%"
              isLoading={busy && phase === 'generating'}
              isDisabled={
                busy ||
                project.revision_locked ||
                phase === 'generating' ||
                gateBlocked
              }
              onClick={triggerGenerateFromPlan}
            />
          </VStack>
        )}

        {pages.length === 0 && phase === 'planned' && (
          <Banner
            status="warning"
            title="规划未返回页面清单"
            description="调整需求描述后重新规划。"
            endContent={
              <Button
                label="直接按当前方案生成"
                variant="secondary"
                size="sm"
                isDisabled={busy || project.revision_locked || gateBlocked}
                onClick={triggerGenerateFromPlan}
              />
            }
          />
        )}
      </VStack>
    </VStack>
  )
}
