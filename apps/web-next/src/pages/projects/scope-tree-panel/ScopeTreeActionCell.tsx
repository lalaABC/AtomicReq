import { Button, HStack, Icon, Selector, Text } from '@astryxdesign/core'
import type { DropdownMenuOption } from '@astryxdesign/core/DropdownMenu'
import { IconButton } from '@astryxdesign/core/IconButton'
import { MoreMenu } from '@astryxdesign/core/MoreMenu'
import {
  ArrowUpTrayIcon,
  PencilSquareIcon,
  TrashIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import type { ReactNode } from 'react'
import type { AssemblyCandidate } from '../../../api/client'
import { isPromotableRequirement } from '../agent-panel/helpers'
import type { PageChannel } from '../pageListModel'
import type { ScopeFeatureRow, ScopeNode } from '../scopeTreeModel'
import { CHANNEL_OPTIONS, LAYER_OPTIONS } from './constants'
import type {
  ScopeTreeCorrections,
  ScopeTreePlanning,
  ScopeTreeRequirementActions,
  ScopeTreeReview,
} from './types'

type Props = {
  node: ScopeNode
  locked: boolean
  demoMode: boolean
  corrections?: ScopeTreeCorrections
  planning?: ScopeTreePlanning
  review?: ScopeTreeReview
  requirementActions?: ScopeTreeRequirementActions
  onOpenRequirement: (id: string) => void
  openPageDialog: (row: ScopeFeatureRow) => void
  onRejectCandidate: (candidate: AssemblyCandidate) => void
}

export function ScopeTreeActionCell({
  node,
  locked,
  demoMode,
  corrections,
  planning,
  review,
  requirementActions,
  onOpenRequirement,
  openPageDialog,
  onRejectCandidate,
}: Props) {
  const renderPageActions = (node: ScopeNode): ReactNode => {
    const page = node.page
    if (!page) return null
    return (
      <HStack gap={1} vAlign="center" hAlign="end" wrap="nowrap" width="100%">
        {corrections && !demoMode && (
          <Selector
            label={`所属端：${page.name}`}
            isLabelHidden
            size="sm"
            variant="secondary"
            width={104}
            value={page.channel}
            onChange={(val) =>
              corrections.onChangePageChannel(
                page.identityKey,
                val as PageChannel,
              )
            }
            options={CHANNEL_OPTIONS}
          />
        )}
        {planning && (
          <Button
            label={page.includeInPrototype ? '不画图' : '画原型'}
            aria-label={
              page.includeInPrototype
                ? `跳过：${page.name}`
                : `纳入：${page.name}`
            }
            size="sm"
            variant="ghost"
            style={{ flexShrink: 0 }}
            tooltip={
              page.includeInPrototype
                ? '已标记纳入原型绘制，点击改为不画图'
                : '已标记跳过画图，点击纳入原型绘制'
            }
            onClick={() => planning.onTogglePrototypeInclusion(page.id)}
          />
        )}
        {planning && (
          <Button
            label="+ 功能"
            aria-label={`加功能：${page.name}`}
            size="sm"
            variant="ghost"
            isDisabled={locked}
            style={{ flexShrink: 0 }}
            tooltip={
              locked
                ? '项目已锁版，无法新增功能'
                : `在「${page.name}」下新增功能`
            }
            onClick={() =>
              planning.onAddRequirementForPage({
                module: page.moduleName,
                name: page.name,
                channel: page.channel,
              })
            }
          />
        )}
        {planning && page.isCustom && (
          <IconButton
            label={`删除空自定义页面「${page.name}」`}
            size="sm"
            variant="ghost"
            isDisabled={node.featureCount > 0}
            tooltip={
              node.featureCount > 0
                ? '该页面已挂载功能，无法删除'
                : '删除空自定义页面'
            }
            style={{ flexShrink: 0 }}
            icon={<Icon icon={TrashIcon} size="sm" />}
            onClick={() => planning.onDeleteCustomPage(page.id)}
          />
        )}
      </HStack>
    )
  }

  const renderFeatureActions = (row: ScopeFeatureRow): ReactNode => {
    if (row.status === 'draft') {
      const cand = row.candidate
      if (!review || !cand) {
        return <Text type="supporting">待确认草稿</Text>
      }
      const busy = locked || review.reviewingId === cand.id
      const missing = row.missingSlots
      const approve = () =>
        review.onDirectApprove
          ? review.onDirectApprove(cand)
          : review.onReview(cand, 'approve')
      return (
        <HStack gap={1} vAlign="center" hAlign="end" wrap="nowrap" width="100%">
          <Button
            label={busy ? '处理中' : '加入'}
            variant="secondary"
            size="sm"
            isDisabled={busy}
            tooltip={
              missing.includes('atom_instance')
                ? '直接按库外共创项加入清单'
                : '直接加入项目清单'
            }
            onClick={approve}
          />
          {missing.length > 0 && (
            <Button
              label="补充"
              variant="ghost"
              size="sm"
              isDisabled={busy}
              tooltip="补充可选字段后再加入清单"
              onClick={() => review.onSupplement(cand)}
            />
          )}
          <IconButton
            label="跳过该草稿"
            tooltip="跳过该草稿（可勾选记入本期不做的范围红线）"
            variant="ghost"
            size="sm"
            icon={<Icon icon={XMarkIcon} size="sm" />}
            isDisabled={busy}
            onClick={() => onRejectCandidate(cand)}
          />
        </HStack>
      )
    }

    const req = row.requirement
    if (!req) return null
    const correcting = corrections?.correctingId === req.id
    const items: DropdownMenuOption[] = []
    if (corrections) {
      items.push({
        type: 'section',
        title: '改实现层（人工纠偏）',
        items: LAYER_OPTIONS.map((option) => ({
          id: `layer-${option.value}`,
          label:
            row.layer === option.value
              ? `${option.label}（当前）`
              : option.label,
          isDisabled: locked || correcting,
          onClick: () => corrections.onChangeFeatureLayer(row, option.value),
        })),
      })
      items.push({
        id: 'change-page',
        label: '改所属页面…',
        icon: <Icon icon={PencilSquareIcon} size="sm" />,
        isDisabled: locked || correcting,
        onClick: () => openPageDialog(row),
      })
    }
    if (requirementActions) {
      const busyDelete = locked || requirementActions.deletingId === req.id
      const busyPromote = requirementActions.promotingId === req.id
      items.push({
        id: 'edit-requirement',
        label: '修改需求',
        icon: <Icon icon={PencilSquareIcon} size="sm" />,
        isDisabled: locked,
        onClick: () => requirementActions.onEdit(req),
      })
      if (isPromotableRequirement(req) && requirementActions.onPromote) {
        const onPromote = requirementActions.onPromote
        items.push({
          id: 'promote-requirement',
          label: busyPromote ? '提报中…' : '提报入库待审',
          icon: <Icon icon={ArrowUpTrayIcon} size="sm" />,
          isDisabled: busyPromote,
          onClick: () => onPromote(req),
        })
      }
      items.push({ type: 'divider' })
      items.push({
        id: 'delete-requirement',
        label: busyDelete ? '移除中…' : '从清单移除',
        icon: <Icon icon={TrashIcon} size="sm" />,
        isDisabled: busyDelete,
        variant: 'destructive',
        onClick: () => requirementActions.onDelete(req),
      })
    }

    return (
      <HStack gap={1} vAlign="center" hAlign="end" wrap="nowrap" width="100%">
        <Button
          label="详情"
          aria-label={`详情：${row.name}`}
          size="sm"
          variant="secondary"
          style={{ flexShrink: 0 }}
          tooltip={`查看需求详情：${row.name}`}
          onClick={() => onOpenRequirement(req.id)}
        />
        {items.length > 0 && (
          <MoreMenu
            label="需求操作"
            size="sm"
            placement="below"
            alignment="end"
            items={items}
          />
        )}
      </HStack>
    )
  }

  if (node.kind === 'page') return renderPageActions(node)
  if (node.kind === 'feature' && node.feature) {
    return renderFeatureActions(node.feature)
  }
  return null
}
