import type { TableColumn } from '@astryxdesign/core'
import { Button, HStack, Text } from '@astryxdesign/core'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { SearchHit } from '../../api/client'
import { qualityVariant, type StatusVariant, statusOf } from './atomMeta'

function statusDotVariant(
  variant: StatusVariant,
): 'success' | 'warning' | 'accent' | 'neutral' {
  if (variant === 'success' || variant === 'warning' || variant === 'neutral') {
    return variant
  }
  return 'accent'
}

export function makeAtomColumns(
  onOpen: (atomId: string) => void,
): TableColumn<SearchHit>[] {
  return [
    {
      key: 'code',
      header: '编号',
      width: pixel(184),
      renderCell: (item) => <Text type="code">{item.code}</Text>,
    },
    {
      key: 'name',
      header: '名称',
      width: proportional(2, { minWidth: 180 }),
      renderCell: (item) => (
        <Text type="body" weight="semibold" maxLines={1}>
          {item.name}
        </Text>
      ),
    },
    {
      key: 'module_path',
      header: '模块',
      width: proportional(1.2, { minWidth: 110 }),
      renderCell: (item) => (
        <Text type="body" color="secondary" maxLines={1}>
          {item.module_path || '未分类'}
        </Text>
      ),
    },
    {
      key: 'status',
      header: '状态',
      width: pixel(88),
      renderCell: (item) => {
        const status = statusOf(item.status)
        return (
          <HStack gap={1} vAlign="center">
            <StatusDot
              variant={statusDotVariant(status.variant)}
              label={status.label}
            />
            <Text type="supporting">{status.label}</Text>
          </HStack>
        )
      },
    },
    {
      key: 'semver',
      header: '版本',
      width: pixel(80),
      renderCell: (item) => (
        <Text type="code">
          {item.semver}
          {item.version_count > 1 ? ` +${item.version_count - 1}` : ''}
        </Text>
      ),
    },
    {
      key: 'terminals',
      header: '终端',
      width: pixel(120),
      renderCell: (item) => {
        if (!item.terminals?.length) return <Text type="supporting">—</Text>
        const shown = item.terminals.slice(0, 2).join('、')
        return (
          <Text type="body" color="secondary" maxLines={1}>
            {item.terminals.length > 2
              ? `${shown} +${item.terminals.length - 2}`
              : shown}
          </Text>
        )
      },
    },
    {
      key: 'quality_score',
      header: '完整度',
      width: pixel(84),
      renderCell: (item) => (
        <HStack gap={1} vAlign="center">
          <StatusDot
            variant={qualityVariant(item.quality_score)}
            label={`质量分 ${item.quality_score}`}
          />
          <Text type="body" hasTabularNumbers color="secondary">
            {Math.round(item.quality_score)}
          </Text>
        </HStack>
      ),
    },
    {
      key: 'estimate_total',
      header: '工时',
      width: pixel(68),
      align: 'end',
      renderCell: (item) => (
        <Text type="body" hasTabularNumbers>
          {item.estimate_total ?? '—'}
        </Text>
      ),
    },
    {
      key: 'usage_count',
      header: '引用',
      width: pixel(60),
      align: 'end',
      renderCell: (item) => (
        <Text type="body" hasTabularNumbers color="secondary">
          {item.usage_count}
        </Text>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(96),
      align: 'end',
      resizable: false,
      renderCell: (item) => (
        <Button
          label="查看"
          variant="secondary"
          size="sm"
          style={{ flexShrink: 0 }}
          onClick={() => onOpen(item.atom_id)}
        />
      ),
    },
  ]
}
