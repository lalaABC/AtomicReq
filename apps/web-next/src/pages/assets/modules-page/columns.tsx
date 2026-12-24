import type { TableColumn } from '@astryxdesign/core'
import { Badge, Button, HStack, Text, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type {
  ModuleVariantItemDetail,
  ModuleVariantLineageReference,
} from '../../../api/client'
import { formatHours } from './helpers'
import { StatusLabel } from './StatusLabel'

export function buildItemColumns({
  onEdit,
  onRemove,
  removeDisabled,
}: {
  onEdit: (item: ModuleVariantItemDetail) => void
  onRemove: (itemId: string) => void
  removeDisabled: boolean
}): TableColumn<ModuleVariantItemDetail>[] {
  return [
    {
      key: 'atom_code',
      header: '功能编码',
      width: pixel(120),
      renderCell: (item) => <Text type="code">{item.atom_code}</Text>,
    },
    {
      key: 'atom_name',
      header: '三级标准功能',
      width: proportional(2, { minWidth: 148 }),
      renderCell: (item) => (
        <VStack gap={4}>
          <HStack gap={4} vAlign="center" wrap="wrap">
            <Text type="body" weight="semibold" maxLines={1}>
              {item.atom_name}
            </Text>
            {item.local_estimate_override && (
              <Badge variant="warning" label="局部工时覆盖" />
            )}
          </HStack>
          {item.statement && (
            <Text type="supporting" maxLines={1}>
              {item.statement}
            </Text>
          )}
        </VStack>
      ),
    },
    {
      key: 'atom_semver',
      header: '版本',
      width: pixel(64),
      renderCell: (item) => (
        <Text type="code">
          {item.atom_semver ? `v${item.atom_semver}` : '—'}
        </Text>
      ),
    },
    {
      key: 'requirement_mode',
      header: '策略',
      width: pixel(60),
      renderCell: (item) => (
        <Text type="supporting">
          {item.requirement_mode === 'required' ? '必选' : '可选'}
        </Text>
      ),
    },
    {
      key: 'shared_module_count',
      header: '引用模块',
      width: pixel(82),
      renderCell: (item) => (
        <Text type="supporting" hasTabularNumbers>
          {`${item.shared_module_count} 个模块`}
        </Text>
      ),
    },
    {
      key: 'effective_total_hours',
      header: '有效工时',
      width: pixel(72),
      align: 'end',
      renderCell: (item) => (
        <Text type="body" weight="semibold" hasTabularNumbers>
          {formatHours(item.effective_total_hours)}
        </Text>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(148),
      align: 'end',
      renderCell: (item) => (
        <HStack
          gap={1}
          hAlign="end"
          vAlign="center"
          style={{ flexWrap: 'nowrap' }}
        >
          <Button
            label="原地编辑"
            variant="secondary"
            size="sm"
            style={{ flexShrink: 0 }}
            onClick={() => onEdit(item)}
          />
          <Button
            label="移除"
            variant="ghost"
            size="sm"
            style={{ flexShrink: 0 }}
            isDisabled={removeDisabled}
            onClick={() => onRemove(item.id)}
          />
        </HStack>
      ),
    },
  ]
}

export function buildLineageColumns(): TableColumn<ModuleVariantLineageReference>[] {
  return [
    {
      key: 'code',
      header: '方案编码',
      width: pixel(140),
      renderCell: (ref) => <Text type="code">{ref.code}</Text>,
    },
    {
      key: 'name',
      header: '行业方案名称',
      width: proportional(2, { minWidth: 180 }),
      renderCell: (ref) => (
        <Text type="body" weight="semibold" maxLines={1}>
          {ref.name}
        </Text>
      ),
    },
    {
      key: 'industry_name',
      header: '行业分类',
      width: pixel(160),
      renderCell: (ref) => <Text type="supporting">{ref.industry_name}</Text>,
    },
    {
      key: 'status',
      header: '状态',
      width: pixel(96),
      renderCell: (ref) => <StatusLabel status={ref.status} />,
    },
  ]
}
