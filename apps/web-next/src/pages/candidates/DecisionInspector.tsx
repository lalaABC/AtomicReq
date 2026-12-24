import {
  Button,
  Card,
  Heading,
  HStack,
  Icon,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { IconButton } from '@astryxdesign/core/IconButton'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ArrowPathIcon } from '@heroicons/react/24/outline'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  ApiError,
  type CandidateAcceptance,
  type CandidateReviewItem,
  correctCandidateDecision,
  type DecisionDetail,
  getCandidateDecision,
} from '../../api/client'
import { AtomDetailDrawer } from '../atoms/AtomDetailDrawer'
import { statusOf } from '../atoms/atomMeta'
import { roleLabel } from '../projects/projectMeta'
import { CandidateReviewEditor } from './CandidateReviewEditor'

export const decisionLabel = (status: string | null) =>
  status === 'accepted' ? '已采纳' : status === 'rejected' ? '已驳回' : '未记录'
const effectLabel = {
  archive_draft: '归档关联草稿，保留版本和审计历史',
  restore_draft: '恢复原资产草稿，沿用相同资产和版本',
  create_draft: '用下方核对的字段创建一份资产草稿',
}
const recordedEffect = {
  create_draft: '已创建资产草稿',
  archive_draft: '已归档关联草稿',
  restore_draft: '已恢复原资产草稿',
}
export const candidateName = (item: CandidateReviewItem) =>
  item.draft.name || item.statement || item.raw_text

export function DecisionInspector({
  id,
  userId,
  onBack,
}: {
  id: string
  userId: string
  onBack: () => void
}) {
  const cache = useQueryClient()
  const key = ['candidate-decision', userId, id]
  const detail = useQuery({
    queryKey: key,
    queryFn: () => getCandidateDecision(id),
    refetchOnMount: 'always',
    retry: false,
  })
  const accessLost =
    detail.error instanceof ApiError &&
    [401, 403, 404].includes(detail.error.status)
  const current = accessLost ? undefined : detail.data
  const action = current?.available_actions[0]
  const [reviewedVersion, setReviewedVersion] = useState<string | null>(null)
  const [reason, setReason] = useState('')
  const [codeError, setCodeError] = useState('')
  const [openAsset, setOpenAsset] = useState<string | null>(null)
  const [notice, setNotice] = useState<{
    status: 'warning' | 'success' | 'error'
    text: string
  } | null>(null)
  const correction = useMutation({
    retry: false,
    mutationFn: (draft?: CandidateAcceptance) => {
      if (!action || !reviewedVersion || reviewedVersion !== current?.version)
        throw new Error('请重新核对当前裁决')
      return correctCandidateDecision(
        id,
        reviewedVersion,
        reason,
        action,
        draft,
      )
    },
    onSuccess: (updated) => {
      cache.setQueryData(key, updated)
      void cache.invalidateQueries({
        queryKey: ['candidate-decisions', userId],
      })
      if (updated.asset)
        void cache.invalidateQueries({ queryKey: ['atom', updated.asset.id] })
      setReason('')
      setReviewedVersion(null)
      setNotice({ status: 'success', text: '更正已记录。' })
    },
    onError: async (error) => {
      if (error instanceof ApiError) {
        if ([401, 403, 404].includes(error.status)) {
          setReviewedVersion(null)
          setNotice(null)
          await detail.refetch()
          return
        }
        if (error.code === 'ATOM_CODE_EXISTS' && error.status === 409) {
          setCodeError('该编码已被占用，请改码后重新确认更正。')
          return
        }
        if (
          error.status === 422 &&
          error.validation.length &&
          error.validation.every(
            ({ loc }) =>
              Array.isArray(loc) &&
              loc.join('.') === 'body.create_draft.draft.code',
          )
        ) {
          setCodeError('资产编码格式无效，请修改后重新确认更正。')
          return
        }
        if (
          error.status === 409 &&
          error.details?.next_action === 'refresh_decision'
        ) {
          setReviewedVersion(null)
          setNotice({ status: 'warning', text: error.message })
          await detail.refetch()
          return
        }
      }
      setNotice({
        status: 'error',
        text: `${error.message}。请重读裁决核对结果。`,
      })
      setReviewedVersion(null)
    },
  })
  const busy = correction.isPending
  const editing =
    !!action && reviewedVersion !== null && reviewedVersion === current?.version
  const canSubmit =
    !!reason.trim() && !detail.isError && !detail.isFetching && !busy
  return (
    <VStack gap={3}>
      <HStack gap={2}>
        <Button
          label="返回已裁决记录"
          size="sm"
          variant="ghost"
          isDisabled={busy}
          onClick={onBack}
        />
        <IconButton
          label="重读裁决"
          tooltip="重新读取这条裁决"
          size="sm"
          variant="ghost"
          isDisabled={busy}
          isLoading={detail.isFetching}
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          onClick={() => void detail.refetch()}
        />
      </HStack>
      {notice && <Banner status={notice.status} title={notice.text} />}
      {detail.isError && (
        <Banner
          status="error"
          title="裁决详情读取失败"
          description={detail.error.message}
        />
      )}
      {!current ? (
        !detail.isError && <Text type="supporting">正在读取裁决…</Text>
      ) : (
        <>
          <Heading level={3} weight="semibold">
            {candidateName(current.candidate)}
          </Heading>
          <Text type="body">
            当前裁决 · {decisionLabel(current.candidate.review_status)}
          </Text>
          {current.candidate.raw_text !== candidateName(current.candidate) && (
            <Text type="supporting">{current.candidate.raw_text}</Text>
          )}
          {current.asset ? (
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Text type="body">
                关联资产 · {current.asset.code} · {current.asset.name} ·{' '}
                {statusOf(current.asset.status).label}
              </Text>
              <Button
                label="查看关联资产"
                size="sm"
                onClick={() => setOpenAsset(current.asset?.id ?? null)}
              />
            </HStack>
          ) : (
            <Text type="supporting">暂无可查看的关联资产</Text>
          )}
          <DecisionHistory detail={current} onOpenAsset={setOpenAsset} />
          {current.blockers.map((blocker) => (
            <Banner key={blocker} status="warning" title={blocker} />
          ))}
          {action && !editing && (
            <HStack>
              <Button
                label="人工更正"
                isDisabled={detail.isError || detail.isFetching}
                onClick={() => {
                  setReviewedVersion(current.version)
                  setNotice(null)
                  setCodeError('')
                }}
              />
            </HStack>
          )}
          {action && editing && (
            <Card padding={4}>
              <VStack gap={3}>
                <Text type="body" weight="semibold">
                  更正为{decisionLabel(action.target_status)} ·{' '}
                  {effectLabel[action.asset_effect]}
                </Text>
                <TextArea
                  label="更正理由"
                  description="必填，最多 2000 字。理由与本次身份一同记入历史。"
                  maxLength={2000}
                  value={reason}
                  rows={2}
                  isDisabled={busy}
                  onChange={setReason}
                />
                {action.asset_effect === 'create_draft' ? (
                  <CandidateReviewEditor
                    item={current.candidate}
                    confirmLabel="确认更正并创建草稿"
                    busy={busy}
                    canSubmit={canSubmit}
                    codeError={codeError}
                    onCodeChange={() => setCodeError('')}
                    onCancel={() => setReviewedVersion(null)}
                    onConfirm={(draft) => correction.mutate(draft)}
                  />
                ) : (
                  <HStack gap={2}>
                    <Button
                      label="取消更正"
                      isDisabled={busy}
                      onClick={() => setReviewedVersion(null)}
                    />
                    <Button
                      label={
                        action.asset_effect === 'archive_draft'
                          ? '确认更正并归档草稿'
                          : '确认更正并恢复草稿'
                      }
                      variant="primary"
                      isLoading={busy}
                      isDisabled={!canSubmit}
                      onClick={() => correction.mutate(undefined)}
                    />
                  </HStack>
                )}
              </VStack>
            </Card>
          )}
          {openAsset && (
            <AtomDetailDrawer
              atomId={openAsset}
              onClose={() => setOpenAsset(null)}
            />
          )}
        </>
      )}
    </VStack>
  )
}

function DecisionHistory({
  detail,
  onOpenAsset,
}: {
  detail: DecisionDetail
  onOpenAsset: (id: string) => void
}) {
  return (
    <VStack gap={2}>
      <Text type="body" weight="semibold">
        裁决历史
      </Text>
      {detail.history.length === 0 && (
        <Text type="supporting">无可核验的裁决审计</Text>
      )}
      {detail.history.map((event) => (
        <VStack gap={1} key={event.id}>
          <Text type="body">
            {event.action === 'corrected'
              ? `人工更正 · ${decisionLabel(event.from_status)} → ${decisionLabel(event.to_status)}`
              : `裁决记录 · ${decisionLabel(event.to_status)}`}
          </Text>
          <Text type="supporting">
            {new Date(event.at).toLocaleString('zh-CN')} ·{' '}
            {event.actor_name || event.actor_id} · {roleLabel(event.role)}
          </Text>
          {event.asset_effect && (
            <Text type="supporting">{recordedEffect[event.asset_effect]}</Text>
          )}
          {event.atom_id && event.atom_id !== detail.asset?.id && (
            <HStack>
              <Button
                size="sm"
                label="查看本条记录关联的资产"
                onClick={() => event.atom_id && onOpenAsset(event.atom_id)}
              />
            </HStack>
          )}
          {event.reason && <Text type="body">{event.reason}</Text>}
        </VStack>
      ))}
      {detail.recorded_note &&
        !detail.history.some(
          (event) => event.reason === detail.recorded_note,
        ) && <Text type="body">历史备注 · {detail.recorded_note}</Text>}
    </VStack>
  )
}
