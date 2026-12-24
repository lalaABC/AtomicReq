import {
  HStack,
  StatusDot,
  type TableColumn,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import {
  computeRoi,
  hasDraft,
  originalHoursOf,
  promotionMeta,
  resolvePromotionType,
  reuseFactorOf,
} from './helpers'
import type { ExtendedCandidateItem } from './types'

export function buildHistoryColumns(): TableColumn<ExtendedCandidateItem>[] {
  return [
    {
      key: 'name',
      header: '资产名称与归类',
      width: proportional(2.2, { minWidth: 200 }),
      renderCell: (item) => {
        const draft = hasDraft(item) ? item.draft : null
        const meta = promotionMeta(resolvePromotionType(item))
        return (
          <VStack gap={1}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Text type="body" weight="semibold" maxLines={1}>
                {draft?.name || item.statement || '未命名资产'}
              </Text>
              <Token size="sm" label={meta.label} />
            </HStack>
            <Text type="supporting" maxLines={1}>
              {draft?.statement || item.statement || item.raw_text}
            </Text>
          </VStack>
        )
      },
    },
    {
      key: 'module',
      header: '入库落点',
      width: proportional(1.1, { minWidth: 120 }),
      renderCell: (item) => (
        <Text type="body" color="secondary" maxLines={1}>
          {item.module_path || '未分类'}
        </Text>
      ),
    },
    {
      key: 'roi',
      header: '实评 / 预计节省',
      width: pixel(152),
      align: 'end',
      renderCell: (item) => {
        const itemRoi = computeRoi(originalHoursOf(item), reuseFactorOf(item))
        return (
          <VStack gap={1} hAlign="end">
            <Text type="body" weight="semibold" hasTabularNumbers>
              {itemRoi.originalHours.toFixed(1)} h
            </Text>
            <Text type="supporting" hasTabularNumbers>
              省 {itemRoi.savedHours.toFixed(1)} h ({itemRoi.efficiencyPct}%)
            </Text>
          </VStack>
        )
      },
    },
    {
      key: 'result',
      header: '审核结论',
      width: pixel(104),
      renderCell: (item) =>
        item.review_status === 'accepted' ? (
          <HStack gap={1} vAlign="center">
            <StatusDot variant="success" label="已批准入库" />
            <Text type="supporting">已批准入库</Text>
          </HStack>
        ) : (
          <HStack gap={1} vAlign="center">
            <StatusDot variant="neutral" label="已忽略归档" />
            <Text type="supporting">已忽略归档</Text>
          </HStack>
        ),
    },
    {
      key: 'created_at',
      header: '记录时间',
      width: pixel(156),
      align: 'end',
      renderCell: (item) => (
        <Text type="supporting" hasTabularNumbers>
          {item.created_at
            ? new Date(item.created_at).toLocaleString('zh-CN', {
                hour12: false,
              })
            : '—'}
        </Text>
      ),
    },
  ]
}
