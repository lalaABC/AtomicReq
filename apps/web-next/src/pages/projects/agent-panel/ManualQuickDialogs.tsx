import {
  Badge,
  Button,
  Card,
  ClickableCard,
  HStack,
  Icon,
  Spinner,
  StatusDot,
  Text,
  TextArea,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Selector } from '@astryxdesign/core/Selector'
import { Token } from '@astryxdesign/core/Token'
import { CheckIcon, ClipboardDocumentIcon } from '@heroicons/react/24/outline'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { type SearchHit, searchAtoms, type UserInfo } from '../../../api/client'
import { canViewAssets } from '../../../auth/permissions'
import { formatHours } from '../projectMeta'
import { MANUAL_ACTIONS, MANUAL_OBJECTS } from './constants'

export function ManualEntryDialog({
  isOpen,
  text,
  action,
  object,
  fields,
  constraints,
  submitting,
  locked,
  onOpenChange,
  onActionChange,
  onObjectChange,
  onFieldsChange,
  onConstraintsChange,
  onSubmit,
}: {
  isOpen: boolean
  text: string
  action: string
  object: string
  fields: string
  constraints: string
  submitting: boolean
  locked: boolean
  onOpenChange: (open: boolean) => void
  onActionChange: (value: string) => void
  onObjectChange: (value: string) => void
  onFieldsChange: (value: string) => void
  onConstraintsChange: (value: string) => void
  onSubmit: () => void
}) {
  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width="min(34rem, 94vw)"
      maxHeight="min(90dvh, 48rem)"
      padding={4}
    >
      <VStack gap={0}>
        <DialogHeader
          title="手工指定业务动作与对象"
          subtitle="原句会完整保留，不猜测意图。"
          onOpenChange={onOpenChange}
        />
        <VStack
          gap={3}
          paddingInline={4}
          paddingBlock={3}
          isScrollable
          style={{
            maxHeight: 'min(60dvh, 34rem)',
            scrollbarGutter: 'stable',
          }}
        >
          <VStack gap={2}>
            <Text type="supporting">保留的客户原话</Text>
            <Text type="body" maxLines={4}>
              {text}
            </Text>
          </VStack>
          <Selector
            label="业务动作"
            options={MANUAL_ACTIONS}
            value={action}
            onChange={onActionChange}
            width="100%"
          />
          <Selector
            label="业务对象"
            options={MANUAL_OBJECTS}
            value={object}
            onChange={onObjectChange}
            width="100%"
          />
          <TextInput
            label={
              action === 'view_list'
                ? '列表展示内容（选填）'
                : '涉及字段（选填）'
            }
            value={fields}
            onChange={onFieldsChange}
            placeholder="例如：订单号、状态（可不填）"
            description="已写明的字段自动提取，补充未识别项。"
          />
          <TextInput
            label="业务条件/约束（选填）"
            value={constraints}
            onChange={onConstraintsChange}
            placeholder="例如：满15箱派专车；每天16点截单"
            description="写入项目行，可随时核对。"
          />
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap" padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => onOpenChange(false)}
          />
          <Button
            label="生成候选"
            variant="primary"
            isLoading={submitting}
            isDisabled={locked || !text.trim()}
            onClick={onSubmit}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}

export function AtomPickerDialog({
  isOpen,
  sending,
  locked,
  onOpenChange,
  onPick,
}: {
  isOpen: boolean
  sending: boolean
  locked: boolean
  onOpenChange: (open: boolean) => void
  onPick: (hit: SearchHit) => void
}) {
  const [keyword, setKeyword] = useState('')
  const [selectedAtomHit, setSelectedAtomHit] = useState<SearchHit | null>(null)

  const handleOpenChange = (open: boolean) => {
    if (!open) setSelectedAtomHit(null)
    onOpenChange(open)
  }

  const queryClient = useQueryClient()
  const sessionUser = queryClient.getQueryData<UserInfo>(['session'])
  const allowAssets = canViewAssets(sessionUser)
  const atomSearchQuery = useQuery({
    queryKey: ['agent-atom-search', keyword.trim()],
    queryFn: () =>
      searchAtoms({
        q: keyword.trim(),
        includeDrafts: true,
        limit: 20,
        offset: 0,
      }),
    enabled: isOpen && allowAssets,
  })
  const atomHits = atomSearchQuery.data?.items ?? []

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={handleOpenChange}
      purpose="info"
      width="min(46rem, 94vw)"
      maxHeight="min(90dvh, 50rem)"
      padding={4}
    >
      <VStack gap={3}>
        <DialogHeader
          title="@ 搜标准功能库"
          subtitle="检索标准功能库，选中后填入输入框。"
          onOpenChange={handleOpenChange}
        />
        <TextInput
          label="检索标准功能"
          value={keyword}
          onChange={setKeyword}
          placeholder="输入功能名称、编码（如 ATM-*）或业务关键词实时检索…"
        />
        <VStack
          gap={2}
          isScrollable
          style={{
            maxHeight: 'min(48dvh, 26rem)',
            scrollbarGutter: 'stable',
          }}
        >
          {atomSearchQuery.isPending ? (
            <HStack hAlign="center" padding={4}>
              <Spinner label="正在检索公司标准功能库…" />
            </HStack>
          ) : atomSearchQuery.isError ? (
            <Banner
              status="error"
              title="标准功能库检索失败"
              description={
                atomSearchQuery.error instanceof Error
                  ? atomSearchQuery.error.message
                  : '请稍后重试'
              }
            />
          ) : atomHits.length === 0 ? (
            <EmptyState
              title="未找到匹配的标准功能"
              description="更换关键词，或按库外共创项新增。"
            />
          ) : (
            atomHits.map((hit) => {
              const isSelected = selectedAtomHit?.atom_id === hit.atom_id
              return (
                <ClickableCard
                  key={hit.atom_id}
                  label={`查看 ${hit.name} 详情`}
                  padding={3}
                  variant={isSelected ? 'blue' : 'muted'}
                  onClick={() => setSelectedAtomHit(hit)}
                >
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      wrap="wrap"
                    >
                      <HStack gap={1} vAlign="center" wrap="wrap">
                        <Text type="body" weight="semibold">
                          {hit.name}
                        </Text>
                        <Token size="sm" label={hit.code} />
                        <HStack gap={1} vAlign="center">
                          <StatusDot
                            variant={
                              hit.status === 'published' ? 'success' : 'neutral'
                            }
                            label={
                              hit.status === 'published' ? '已发布' : '草稿'
                            }
                          />
                          <Text type="supporting">
                            {hit.status === 'published' ? '已发布' : '草稿'}
                          </Text>
                        </HStack>
                      </HStack>
                      <Text type="supporting" hasTabularNumbers>
                        {hit.estimate_total != null
                          ? formatHours(hit.estimate_total)
                          : '待评估'}
                      </Text>
                    </HStack>
                    {hit.module_path && (
                      <Text type="supporting">{hit.module_path}</Text>
                    )}
                    {hit.statement && (
                      <Text type="body" maxLines={2}>
                        {hit.statement}
                      </Text>
                    )}
                    <HStack hAlign="end" gap={2} wrap="wrap">
                      <Button
                        label="填入输入框让 AI 装配"
                        size="sm"
                        variant="primary"
                        isDisabled={sending || locked}
                        onClick={() => {
                          onPick(hit)
                          handleOpenChange(false)
                        }}
                      />
                    </HStack>
                  </VStack>
                </ClickableCard>
              )
            })
          )}
        </VStack>
        {selectedAtomHit && (
          <Card padding={3} variant="muted">
            <VStack gap={2}>
              <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                <Text type="body" weight="semibold">
                  已选：{selectedAtomHit.name}（{selectedAtomHit.code}）
                </Text>
                <Button
                  label="填入输入框让 AI 装配"
                  size="sm"
                  variant="primary"
                  isDisabled={sending || locked}
                  onClick={() => {
                    onPick(selectedAtomHit)
                    handleOpenChange(false)
                  }}
                />
              </HStack>
              <Text type="supporting">
                {selectedAtomHit.statement || '暂无详细功能描述'}
              </Text>
            </VStack>
          </Card>
        )}
        <Divider />
        <HStack hAlign="end" gap={2}>
          <Button
            label="关闭"
            variant="ghost"
            onClick={() => handleOpenChange(false)}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}

export function ScriptDialog({
  isOpen,
  draft,
  copied,
  pendingConfirmCount,
  greenfieldCount,
  onOpenChange,
  onDraftChange,
  onCopy,
}: {
  isOpen: boolean
  draft: string
  copied: boolean
  pendingConfirmCount: number
  greenfieldCount: number
  onOpenChange: (open: boolean) => void
  onDraftChange: (value: string) => void
  onCopy: () => void
}) {
  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="info"
      width="min(42rem, 94vw)"
      maxHeight="min(90dvh, 48rem)"
      padding={4}
    >
      <VStack gap={3}>
        <DialogHeader
          title="汇总客户确认话术"
          subtitle="汇总未确认问题与库外共创项，可直接复制。"
          onOpenChange={onOpenChange}
        />
        <HStack gap={2} vAlign="center" wrap="wrap">
          {pendingConfirmCount > 0 ? (
            <Badge
              variant="warning"
              label={`待确认问题 ${pendingConfirmCount} 项`}
            />
          ) : (
            <HStack gap={1} vAlign="center">
              <StatusDot variant="success" label="待确认问题 0 项" />
              <Text type="supporting" hasTabularNumbers>
                待确认问题 0 项
              </Text>
            </HStack>
          )}
          <Text type="supporting" hasTabularNumbers>
            库外共创项 {greenfieldCount} 项
          </Text>
        </HStack>
        <TextArea
          label="完整客户微信话术（可微调后复制）"
          value={draft}
          onChange={onDraftChange}
          rows={12}
        />
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button
            label="关闭"
            variant="ghost"
            onClick={() => onOpenChange(false)}
          />
          <Button
            label={copied ? '已复制全部话术' : '一键复制全部话术'}
            variant="primary"
            icon={
              <Icon
                icon={copied ? CheckIcon : ClipboardDocumentIcon}
                size="sm"
              />
            }
            isDisabled={!draft.trim()}
            onClick={onCopy}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
