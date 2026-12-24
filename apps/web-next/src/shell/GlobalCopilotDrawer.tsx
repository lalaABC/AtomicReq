import {
  Button,
  Card,
  ClickableCard,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  LayoutFooter,
  Spinner,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { Token } from '@astryxdesign/core/Token'
import { SparklesIcon } from '@heroicons/react/24/outline'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  type AssetCopilotReference,
  chatAssetCopilot,
  draftGrowthCandidate,
  getAssetCopilotSummary,
} from '../api/ai'
import {
  atomsHref,
  candidatesHref,
  modulesHref,
  navigate,
  rulesHref,
  solutionsHref,
} from './router'

type CopilotTurn = {
  id: string
  role: 'user' | 'assistant'
  text: string
  model?: string
  references?: AssetCopilotReference[]
  draftSeed?: string | null
}

const REF_HREF: Record<string, () => string> = {
  solution: solutionsHref,
  module_variant: modulesHref,
  atom: atomsHref,
  rule: rulesHref,
  process: rulesHref,
}

const REF_LABEL: Record<string, string> = {
  solution: '行业方案',
  module_variant: '模块变体',
  atom: '标准功能',
  rule: '通用规则',
  process: '业务流程',
}

const QUICK_PROMPTS = [
  {
    title: '盘点四库覆盖与待审积压',
    prompt:
      '请基于当前四库盘点和待入库审核状态，指出最值得优先治理或补充的短板。',
  },
  {
    title: '检查规则与流程库查漏补缺',
    prompt:
      '帮我核对当前库里通用规则和业务流程还缺哪些常见企业治理校验或审批节点？',
  },
  {
    title: '沉淀一条新标准资产草案',
    prompt:
      '我想新增一个「企业微信与短信双通道消息通知重试」的通用能力，库里有没有重复？没有的话请帮我整理一段可入库的标准功能草案描述。',
  },
]

/**
 * 资产维护 AI 助手抽屉（仅限管理员及具备资产维护权限成员使用）：
 * 直连真实资产维护智能体，基于租户四库真实数据问答、查重并可一键转入待审台。
 */
export function GlobalCopilotDrawer({
  isOpen,
  onClose,
  activeSection,
  canReviewCandidates,
}: {
  isOpen: boolean
  onClose: () => void
  activeSection: string
  canReviewCandidates: boolean
}) {
  const queryClient = useQueryClient()
  const [message, setMessage] = useState('')
  const [turns, setTurns] = useState<CopilotTurn[]>([])
  const [draftNotice, setDraftNotice] = useState<string | null>(null)

  const summaryQuery = useQuery({
    queryKey: ['asset-copilot-summary'],
    queryFn: getAssetCopilotSummary,
    enabled: isOpen,
  })

  const chatMutation = useMutation({
    mutationFn: async (text: string) => {
      const history = turns
        .slice(-6)
        .map((t) => ({ role: t.role, text: t.text }))
      return chatAssetCopilot({
        message: text,
        history,
        section: activeSection,
      })
    },
    onSuccess: (res) => {
      setTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: res.reply,
          model: res.model,
          references: res.references,
          draftSeed: res.draft_seed ?? null,
        },
      ])
    },
  })

  const draftMutation = useMutation({
    mutationFn: (seed: string) => draftGrowthCandidate(seed),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['candidate-reviews'] })
      await queryClient.invalidateQueries({
        queryKey: ['asset-copilot-summary'],
      })
      setDraftNotice('已生成脱敏入库候选草案，可前往「入库待审」复核入库。')
    },
  })

  const send = (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || chatMutation.isPending) return
    setDraftNotice(null)
    setMessage('')
    setTurns((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: trimmed },
    ])
    chatMutation.mutate(trimmed)
  }

  const go = (href: string) => {
    navigate(href)
    onClose()
  }

  const stats = summaryQuery.data?.summary

  return (
    <Drawer
      isOpen={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      label="资产维护助手"
      width={460}
    >
      <Layout
        height="fill"
        header={
          <DrawerHeader
            title="资产维护助手"
            subtitle="围绕行业方案、模块变体、标准功能与规则流程库查重补漏"
            onOpenChange={(open) => {
              if (!open) onClose()
            }}
          />
        }
        content={
          <LayoutContent>
            <VStack gap={3} padding={4}>
              {/* 四库实时库存条 */}
              <Card variant="muted" padding={3}>
                {summaryQuery.isPending ? (
                  <HStack gap={2} vAlign="center">
                    <Spinner size="sm" label="正在盘点四库资产…" />
                  </HStack>
                ) : summaryQuery.isError ? (
                  <Text type="supporting">暂未能读取四库汇总统计。</Text>
                ) : (
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      wrap="wrap"
                      gap={2}
                    >
                      <Text type="supporting" hasTabularNumbers>
                        {`方案 ${stats?.solution_count ?? 0} · 模块 ${stats?.variant_count ?? 0} · 功能 ${stats?.atom_count ?? 0} · 规则/流程 ${(stats?.rule_count ?? 0) + (stats?.process_count ?? 0)}`}
                      </Text>
                      {canReviewCandidates &&
                        (stats?.pending_candidate_count ?? 0) > 0 && (
                          <Button
                            size="sm"
                            variant="secondary"
                            label={`入库待审 ${stats?.pending_candidate_count}`}
                            onClick={() => go(candidatesHref())}
                          />
                        )}
                    </HStack>
                  </VStack>
                )}
              </Card>

              {draftNotice && (
                <Banner
                  status="success"
                  title={draftNotice}
                  onDismiss={() => setDraftNotice(null)}
                  endContent={
                    <Button
                      size="sm"
                      variant="secondary"
                      label="去入库待审"
                      onClick={() => go(candidatesHref())}
                    />
                  }
                />
              )}

              {turns.length === 0 && (
                <VStack gap={2}>
                  <Text type="supporting">常用治理提问</Text>
                  {QUICK_PROMPTS.map((item) => (
                    <ClickableCard
                      key={item.title}
                      label={item.title}
                      padding={3}
                      variant="muted"
                      onClick={() => send(item.prompt)}
                    >
                      <HStack
                        hAlign="between"
                        vAlign="center"
                        gap={2}
                        wrap="nowrap"
                      >
                        <VStack gap={0}>
                          <Text type="body" weight="semibold">
                            {item.title}
                          </Text>
                          <Text type="supporting" maxLines={2}>
                            {item.prompt}
                          </Text>
                        </VStack>
                        <Icon icon={SparklesIcon} size="sm" color="secondary" />
                      </HStack>
                    </ClickableCard>
                  ))}
                </VStack>
              )}

              <VStack gap={2}>
                {turns.map((turn) => (
                  <Card
                    key={turn.id}
                    padding={3}
                    variant={turn.role === 'user' ? 'default' : 'muted'}
                  >
                    <VStack gap={2}>
                      <HStack hAlign="between" vAlign="center" gap={2}>
                        <Text type="supporting" weight="semibold">
                          {turn.role === 'user' ? '我' : '资产维护助手'}
                        </Text>
                        {turn.model && <Text type="code">{turn.model}</Text>}
                      </HStack>
                      <Text type="body" wordBreak="break-word">
                        {turn.text}
                      </Text>

                      {turn.references && turn.references.length > 0 && (
                        <>
                          <Divider />
                          <VStack gap={1}>
                            <Text type="supporting">命中的库内真实资产</Text>
                            <HStack gap={2} wrap="wrap">
                              {turn.references.map((ref) => {
                                const getHref = REF_HREF[ref.type] || atomsHref
                                return (
                                  <ClickableCard
                                    key={`${ref.type}:${ref.code}`}
                                    label={`前往 ${ref.name}`}
                                    padding={3}
                                    variant="default"
                                    onClick={() => go(getHref())}
                                  >
                                    <HStack gap={1} vAlign="center">
                                      <Token
                                        size="sm"
                                        label={REF_LABEL[ref.type] || ref.type}
                                      />
                                      <Text type="code">{ref.code}</Text>
                                      <Text type="supporting">{ref.name}</Text>
                                    </HStack>
                                  </ClickableCard>
                                )
                              })}
                            </HStack>
                          </VStack>
                        </>
                      )}

                      {turn.draftSeed && canReviewCandidates && (
                        <HStack
                          hAlign="between"
                          vAlign="center"
                          gap={2}
                          wrap="wrap"
                        >
                          <Badge variant="info" label="可沉淀标准草案" />
                          <Button
                            size="sm"
                            variant="primary"
                            label={
                              draftMutation.isPending
                                ? '正在生成草案…'
                                : '转为入库待审草案'
                            }
                            isLoading={draftMutation.isPending}
                            onClick={() => {
                              if (turn.draftSeed) {
                                draftMutation.mutate(turn.draftSeed)
                              }
                            }}
                          />
                        </HStack>
                      )}
                    </VStack>
                  </Card>
                ))}
                {chatMutation.isPending && (
                  <Card variant="muted" padding={3}>
                    <Spinner size="sm" label="正在检索四库并思考建议…" />
                  </Card>
                )}
                {chatMutation.isError && (
                  <Banner
                    status="error"
                    title="资产维护助手响应失败"
                    description={
                      chatMutation.error instanceof Error
                        ? chatMutation.error.message
                        : '请检查智能体中心模型配置'
                    }
                  />
                )}
                {draftMutation.isError && (
                  <Banner
                    status="error"
                    title="生成入库草案失败"
                    description={
                      draftMutation.error instanceof Error
                        ? draftMutation.error.message
                        : '请稍后重试'
                    }
                  />
                )}
              </VStack>
            </VStack>
          </LayoutContent>
        }
        footer={
          <LayoutFooter padding={3}>
            <HStack gap={2} vAlign="end" wrap="nowrap">
              <StackItem size="fill" style={{ minWidth: 0 }}>
                <TextInput
                  label="向资产维护助手提问"
                  isLabelHidden
                  width="100%"
                  value={message}
                  onChange={setMessage}
                  placeholder="输入查重、补漏或新建标准资产想法…"
                  onKeyDown={(event) => {
                    if (event.nativeEvent.isComposing || event.keyCode === 229)
                      return
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      send(message)
                    }
                  }}
                />
              </StackItem>
              {/* 按钮外层包 static 避免被 100% 宽输入框挤扁成"发.." */}
              <StackItem size="static" style={{ flexShrink: 0 }}>
                <Button
                  label="发送"
                  variant="primary"
                  size="sm"
                  isDisabled={chatMutation.isPending || !message.trim()}
                  onClick={() => send(message)}
                />
              </StackItem>
            </HStack>
          </LayoutFooter>
        }
      />
    </Drawer>
  )
}
