import { Button, Card, HStack, Icon, Text, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Link } from '@astryxdesign/core/Link'
import {
  ArrowTopRightOnSquareIcon,
  CheckCircleIcon,
} from '@heroicons/react/24/outline'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState } from 'react'
import {
  acceptCandidate,
  type CandidateReviewItem,
  listCandidateReviews,
} from '../../api/ai'
import { request } from '../../api/client'
import { projectKey, reviewsKey } from '../../api/queryKeys'
import { candidatesHref } from '../../shell/router'

type GrowthDraftLike = {
  code?: string
  name?: string
  statement?: string
  module_path?: string
  domain?: string | null
  sanitized_text?: string
  estimate?: Record<string, number>
  acceptance?: unknown
  confidence?: number
  reply?: string
  questions?: string[]
  model?: string
  promotion_type?: string
  source_review_id?: string
}

type ReviewBrief = {
  id: string
  version: number
  status: string
}

function acceptanceStrings(raw: unknown): string[] {
  if (!Array.isArray(raw)) return []
  return raw
    .map((entry) =>
      typeof entry === 'string'
        ? entry
        : entry && typeof entry === 'object' && 'scenario' in entry
          ? String((entry as { scenario?: unknown }).scenario ?? '')
          : '',
    )
    .filter(Boolean)
}

function sourceReviewIdOf(item: CandidateReviewItem): string | null {
  const draft = (item.draft ?? {}) as GrowthDraftLike
  return typeof draft.source_review_id === 'string'
    ? draft.source_review_id
    : null
}

/**
 * 批准后快捷入库：候选是否待入库由后端数据决定（最新已批准评审抽出的候选），
 * 所以 pm/admin 重新打开项目也看得到；reviewer 只保留「前往资产入库待审」入口。
 */
export function PromotionQuickApprove({
  projectId,
  canQuickApprove,
}: {
  projectId: string
  /** 只有 pm/admin 能当场一键入库；其余有权限者只看入口。 */
  canQuickApprove: boolean
}) {
  const queryClient = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const [doneIds, setDoneIds] = useState<string[]>([])
  const [promotedNotice, setPromotedNotice] = useState(0)
  const doneItemsById = useRef(new Map<string, CandidateReviewItem>())

  const reviewsQuery = useQuery({
    queryKey: reviewsKey(projectId),
    queryFn: () =>
      request<ReviewBrief[]>(
        `/projects/${encodeURIComponent(projectId)}/reviews`,
      ),
  })
  // 评审历史按 version 倒序，第一条 approved 即本次批准。
  const latestApprovedId =
    reviewsQuery.data?.find((item) => item.status === 'approved')?.id ?? null

  const pendingQuery = useQuery({
    queryKey: ['candidates', 'promotion-pending', projectId],
    queryFn: listCandidateReviews,
    enabled: Boolean(latestApprovedId),
  })

  const items = (pendingQuery.data?.items ?? []).filter(
    (item) =>
      item.project_id === projectId &&
      sourceReviewIdOf(item) === latestApprovedId,
  )
  // 已入库项从「待审队列」接口消失，回执要在本地留一份才不会被刷新冲掉。
  const doneItems = useMemo(
    () =>
      doneIds
        .map((id) => doneItemsById.current.get(id))
        .filter((item): item is CandidateReviewItem => Boolean(item)),
    [doneIds],
  )
  const pendingItems = items.filter((item) => !doneIds.includes(item.id))
  const visibleCount = pendingItems.length + doneItems.length
  const allDone = pendingItems.length === 0 && doneItems.length > 0

  const accept = useMutation({
    mutationFn: (item: CandidateReviewItem) => {
      const draft = (item.draft ?? {}) as GrowthDraftLike
      return acceptCandidate(item.id, {
        code: draft.code ?? `STD-${item.id.slice(-6).toUpperCase()}`,
        name: draft.name ?? item.statement ?? '新标准资产',
        module_path: draft.module_path ?? item.module_path ?? '未分类',
        domain: draft.domain ?? null,
        statement: draft.statement ?? item.statement ?? item.raw_text,
        estimate: draft.estimate ?? {},
        acceptance: acceptanceStrings(draft.acceptance),
      })
    },
    onSuccess: async (_result, item) => {
      setError(null)
      doneItemsById.current.set(item.id, item)
      setDoneIds((ids) => [...ids, item.id])
      setPromotedNotice((count) => count + 1)
      await Promise.all(
        [['candidate-reviews'], ['candidates'], projectKey(projectId)].map(
          (key) => queryClient.invalidateQueries({ queryKey: key }),
        ),
      )
    },
    onError: (cause) =>
      setError(
        cause instanceof Error
          ? cause.message
          : '入库失败，请到「资产入库待审」处理',
      ),
  })

  if (!latestApprovedId || visibleCount === 0) return null

  return (
    <Card padding={3} variant="muted">
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="body" weight="semibold">
            {allDone
              ? `批准后抽取的可复用资产（已入库 ${doneItems.length} 项）`
              : `批准后抽取的可复用资产（${pendingItems.length} 项待入库）`}
          </Text>
          <Link href={candidatesHref()} isStandalone>
            <HStack gap={1} vAlign="center">
              前往资产入库待审
              <Icon icon={ArrowTopRightOnSquareIcon} size="sm" />
            </HStack>
          </Link>
        </HStack>
        {promotedNotice > 0 && (
          <Banner
            status="success"
            title={`已入库 ${promotedNotice} 项`}
            description="已写入公司标准资产库，可在「资产入库待审」查看流水。"
            isDismissable
            onDismiss={() => setPromotedNotice(0)}
          />
        )}
        {error && (
          <Banner
            status="error"
            title="入库失败"
            description={error}
            isDismissable
            onDismiss={() => setError(null)}
          />
        )}
        {doneItems.map((item) => {
          const draft = (item.draft ?? {}) as GrowthDraftLike
          return (
            <HStack
              key={item.id}
              hAlign="between"
              vAlign="center"
              gap={2}
              wrap="wrap"
            >
              <Text type="body" maxLines={1}>
                {draft.name || item.statement || item.raw_text}
              </Text>
              <HStack gap={1} vAlign="center">
                <Icon icon={CheckCircleIcon} size="sm" color="success" />
                <Text type="supporting">已入库</Text>
              </HStack>
            </HStack>
          )
        })}
        {pendingItems.map((item) => {
          const draft = (item.draft ?? {}) as GrowthDraftLike
          return (
            <HStack
              key={item.id}
              hAlign="between"
              vAlign="center"
              gap={2}
              wrap="wrap"
            >
              <Text type="body" maxLines={1}>
                {draft.name || item.statement || item.raw_text}
              </Text>
              {canQuickApprove ? (
                <Button
                  label="当场一键入库"
                  variant="secondary"
                  size="sm"
                  isLoading={accept.isPending}
                  isDisabled={accept.isPending}
                  onClick={() => accept.mutate(item)}
                />
              ) : (
                <Text type="supporting">请商务或管理员确认入库</Text>
              )}
            </HStack>
          )
        })}
      </VStack>
    </Card>
  )
}
