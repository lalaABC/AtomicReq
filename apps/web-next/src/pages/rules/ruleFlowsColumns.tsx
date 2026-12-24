import type { TableColumn } from '@astryxdesign/core'
import { Text, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { BusinessProcessStep } from '../../api/client'
import { stepTypeLabel } from './ruleFlowsShared'
import type { ParamDisplayRow } from './ruleParams'

export const paramDetailColumns: TableColumn<ParamDisplayRow>[] = [
  {
    key: 'key',
    header: '参数名称',
    width: proportional(1.2, { minWidth: 120 }),
    renderCell: (row) => <Text type="code">{row.key}</Text>,
  },
  {
    key: 'value',
    header: '默认值',
    width: proportional(0.9, { minWidth: 140 }),
    renderCell: (row) =>
      row.value ? (
        <Text type="body" weight="semibold" hasTabularNumbers maxLines={1}>
          {row.value}
        </Text>
      ) : null,
  },
  {
    key: 'meta',
    header: '说明 / 约束范围',
    width: proportional(1.6, { minWidth: 160 }),
    renderCell: (row) =>
      row.meta ? (
        <Text type="supporting" maxLines={1}>
          {row.meta}
        </Text>
      ) : null,
  },
]

export const stepDetailColumns: TableColumn<BusinessProcessStep>[] = [
  {
    key: 'seq',
    header: '序号',
    width: pixel(60),
    renderCell: (row) => (
      <Text type="body" weight="semibold" hasTabularNumbers>
        {row.seq}
      </Text>
    ),
  },
  {
    key: 'step_key',
    header: '步骤标识',
    width: pixel(130),
    renderCell: (row) => <Text type="code">{row.step_key}</Text>,
  },
  {
    key: 'step_type',
    header: '节点类型',
    width: pixel(116),
    renderCell: (row) => (
      <Text type="supporting">{stepTypeLabel(row.step_type)}</Text>
    ),
  },
  {
    key: 'role',
    header: '执行角色',
    width: pixel(110),
    renderCell: (row) => <Text type="body">{row.role || '未指定'}</Text>,
  },
  {
    key: 'condition',
    header: '流转条件与驳回分支',
    width: proportional(1.8, { minWidth: 160 }),
    renderCell: (row) => (
      <VStack gap={1}>
        <Text type="body" maxLines={2}>
          {row.condition || '默认顺序流转'}
        </Text>
        {row.reject_branch && (
          <Text type="supporting" maxLines={1}>
            驳回分支：{row.reject_branch}
          </Text>
        )}
      </VStack>
    ),
  },
]
