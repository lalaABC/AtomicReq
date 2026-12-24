import {
  Button,
  HStack,
  Spinner,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { DropdownMenu } from '@astryxdesign/core/DropdownMenu'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { useState } from 'react'
import { navigate, projectHref } from '../../../shell/router'
import { formatDateTime } from '../projectMeta'
import { BlockerActions } from './DocumentBlockerActions'
import { useDocumentProgressStream } from './useDocumentProgressStream'
import type { ScopeDocumentState } from './useScopeDocument'

function GenerationActions({ state }: { state: ScopeDocumentState }) {
  const { preview, generation, query } = state
  const [confirmationHash, setConfirmationHash] = useState<string>()
  const [extraOpen, setExtraOpen] = useState(false)
  const [extraInstruction, setExtraInstruction] = useState('')
  if (!preview) return null
  const {
    status,
    phase,
    can_generate,
    can_finalize,
    has_prototype,
    source_hash,
  } = preview.generation
  const busy = generation.isPending || query.isFetching
  const retryFinal = status === 'failed' && phase === 'final' && can_finalize
  const draftLabel =
    status === 'failed' && !retryFinal
      ? '重试生成初稿'
      : status === 'stale' || status === 'ready' || retryFinal
        ? '重新生成初稿'
        : has_prototype
          ? '生成初稿'
          : '按清单生成初稿'
  const confirmationLabel = has_prototype ? '确认原型走查' : '确认需求范围'
  const trimmedExtra = extraInstruction.trim() || undefined

  return (
    <VStack gap={2}>
      <HStack gap={2} wrap="wrap" vAlign="center">
        {(can_generate || can_finalize) && (
          <Button
            size="sm"
            label={extraOpen ? '收起写作要求' : '附加写作要求'}
            variant="ghost"
            isDisabled={busy}
            onClick={() => setExtraOpen((on) => !on)}
          />
        )}
        {can_generate && (
          <Button
            size="sm"
            label={draftLabel}
            variant={can_finalize ? 'secondary' : 'primary'}
            isDisabled={busy}
            onClick={() =>
              generation.mutate({
                phase: 'draft',
                confirmed: false,
                ...(trimmedExtra ? { extra_instruction: trimmedExtra } : {}),
              })
            }
          />
        )}
        {can_finalize && (
          <Button
            size="sm"
            label={retryFinal ? '重试生成正式版' : '生成正式版'}
            variant="primary"
            isDisabled={busy || !source_hash}
            onClick={() => setConfirmationHash(source_hash)}
          />
        )}
        {confirmationHash && (
          <Dialog
            isOpen
            purpose="info"
            padding={4}
            onOpenChange={(open) => {
              if (!open) setConfirmationHash(undefined)
            }}
          >
            <VStack gap={3}>
              <DialogHeader
                title={confirmationLabel}
                onOpenChange={() => setConfirmationHash(undefined)}
              />
              <Text type="body">
                {has_prototype
                  ? '请确认已完成原型走查，相关修改已同步到需求清单。'
                  : '请确认已核对本期需求范围，本次直接按清单生成文档。'}
                AI 将生成客户交付版和内部评审版，保留历史版本。
              </Text>
              <HStack hAlign="end" gap={2} wrap="wrap">
                <Button
                  size="sm"
                  label="返回核对"
                  variant="ghost"
                  onClick={() => setConfirmationHash(undefined)}
                />
                <Button
                  size="sm"
                  label="确认并生成正式版"
                  variant="primary"
                  isDisabled={
                    busy || source_hash !== confirmationHash || !can_finalize
                  }
                  onClick={() => {
                    generation.mutate({
                      phase: 'final',
                      confirmed: true,
                      source_hash: confirmationHash,
                      ...(trimmedExtra
                        ? { extra_instruction: trimmedExtra }
                        : {}),
                    })
                    setConfirmationHash(undefined)
                  }}
                />
              </HStack>
              {(!can_finalize || source_hash !== confirmationHash) && (
                <Text type="body">资料已变更，请返回重新核对。</Text>
              )}
            </VStack>
          </Dialog>
        )}
      </HStack>
      {extraOpen && (
        <TextInput
          label="本次写作附加要求（仅本次生成生效）"
          value={extraInstruction}
          onChange={setExtraInstruction}
          placeholder="例如：重点写清冷链验收口径，客户版更精炼"
          isDisabled={busy}
        />
      )}
    </VStack>
  )
}

export function DocumentGenerationControls({
  state,
}: {
  state: ScopeDocumentState
}) {
  const { demoMode, query, versionId, preview, selectVersion, generation } =
    state
  const streamActive =
    !demoMode &&
    !versionId &&
    (generation.isPending || preview?.generation.status === 'generating')
  const progress = useDocumentProgressStream(
    preview?.project.id ?? '',
    streamActive,
  )
  const back =
    versionId && !demoMode ? (
      <Button
        label="返回当前版本"
        size="sm"
        variant="secondary"
        onClick={() => selectVersion()}
      />
    ) : null
  if (query.isError) {
    return (
      <Banner
        status="error"
        title="文档预览加载失败"
        description={demoMode ? '请稍后重试。' : query.error.message}
        endContent={
          back ?? (
            <Button
              label="重试"
              size="sm"
              variant="secondary"
              onClick={() => void query.refetch()}
            />
          )
        }
      />
    )
  }
  if (
    !preview ||
    (demoMode && query.isFetching && preview.generation.status !== 'generating')
  ) {
    return <Spinner label="正在读取文档…" />
  }
  const {
    status,
    phase,
    message,
    blocker_kind,
    has_conflicts,
    created_at,
    can_generate,
    can_finalize,
    history,
    version_id,
    has_prototype,
  } = preview.generation
  const resolvedBlockerKind =
    blocker_kind ?? (has_conflicts ? 'conflicts' : null)
  if (demoMode) {
    return state.canShare ? null : <EmptyState title="暂无可展示的客户文档" />
  }
  if (versionId) {
    return (
      <Banner
        status="info"
        title="正在查看历史版本"
        description={`${formatDateTime(created_at)} · ${phase === 'final' ? '正式版' : '初稿'}，仅供对照。`}
        endContent={back}
      />
    )
  }

  const versions = history.filter(
    (v) => v.id !== version_id || status !== 'ready',
  )
  const historyMenu = versions.length > 0 && (
    <DropdownMenu
      placement="below"
      alignment="end"
      button={{ label: '历史版本', size: 'sm', variant: 'ghost' }}
      items={versions.map((v) => ({
        id: v.id,
        label: `${formatDateTime(v.created_at)} · ${v.phase === 'final' ? '正式版' : '初稿'}`,
        onClick: () => selectVersion(v.id),
      }))}
    />
  )
  const generating = generation.isPending || status === 'generating'
  const customerMsg = progress?.audiences.customer?.message
  const internalMsg = progress?.audiences.internal?.message
  const empty = status === 'empty' && !generating
  const hasScope = preview.project.included_count > 0
  const actions = <GenerationActions state={state} />
  return (
    <VStack gap={2}>
      {generation.isError && !generating && (
        <Banner
          status="error"
          title="文档生成请求未完成"
          description={generation.error.message}
          isDismissable
          onDismiss={() => generation.reset()}
        />
      )}
      {empty ? (
        <EmptyState
          title={hasScope ? '尚未生成需求文档' : '先确定本期功能范围'}
          description={
            message ||
            (hasScope
              ? '生成原型后，AI 会结合需求清单撰写初稿。无需原型的项目可以直接按清单生成。'
              : '在功能清单中纳入需要交付的功能后，即可生成需求文档。')
          }
          actions={
            <HStack gap={2} wrap="wrap">
              {hasScope &&
                !has_prototype &&
                !preview.project.revision_locked && (
                  <Button
                    size="sm"
                    variant="secondary"
                    label="查看页面原型"
                    onClick={() =>
                      navigate(projectHref(preview.project.id, 'proto'))
                    }
                  />
                )}
              {!hasScope && (
                <Button
                  size="sm"
                  variant="primary"
                  label="查看功能清单"
                  onClick={() => navigate(projectHref(preview.project.id))}
                />
              )}
              {hasScope && (can_generate || can_finalize) && actions}
              {historyMenu}
            </HStack>
          }
        />
      ) : (
        <HStack vAlign="center" gap={2} wrap="wrap">
          {generating ? (
            <VStack gap={1}>
              <Spinner label="AI 正在撰写客户交付版和内部评审版，离开页面后仍会继续…" />
              {(customerMsg || internalMsg) && (
                <VStack gap={0}>
                  {customerMsg && <Text type="supporting">{customerMsg}</Text>}
                  {internalMsg && <Text type="supporting">{internalMsg}</Text>}
                </VStack>
              )}
            </VStack>
          ) : status === 'ready' ? (
            <Text type="supporting">
              {phase === 'final' ? '正式版' : '初稿'} ·{' '}
              {formatDateTime(created_at)} ·{' '}
              {has_prototype ? '需求清单与原型' : '需求清单'}
            </Text>
          ) : (
            <Text type="body" weight="semibold">
              {status === 'failed' ? '文档生成失败' : '文档已过期'}
            </Text>
          )}
          <StackItem size="fill" />
          {historyMenu}
          {!generating && (can_generate || can_finalize) && actions}
        </HStack>
      )}
      {generating && preview.views.document && (
        <Banner
          status="info"
          title="新版后台撰写中，下方保留上一版本仅供对照"
          description="两版并发撰写完成后会自动刷新；对照态不可直接导出。"
        />
      )}
      {status === 'ready' &&
        !generating &&
        phase === 'draft' &&
        !can_finalize &&
        message && (
          <Banner
            status="info"
            title="正式版生成前请核对"
            description={message}
            endContent={
              <BlockerActions
                projectId={preview.project.id}
                blockerKind={resolvedBlockerKind}
                hasPrototype={has_prototype}
                hasDocument={Boolean(preview.views.document)}
              />
            }
          />
        )}
      {!empty && !generating && (status === 'failed' || status === 'stale') && (
        <Banner
          status={status === 'failed' ? 'error' : 'warning'}
          title={
            message ||
            (status === 'failed'
              ? '本次未能生成文档，请重试。'
              : '需求或原型已变更，请重新生成文档。')
          }
          description={
            preview.views.document
              ? '下方是上次生成的文档，仅供对照。'
              : undefined
          }
        />
      )}
    </VStack>
  )
}
