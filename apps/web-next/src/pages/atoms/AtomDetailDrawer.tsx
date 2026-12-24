import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  Divider,
  HStack,
  Icon,
  Spinner,
  StatusDot,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { Layout, LayoutContent } from '@astryxdesign/core/Layout'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { PencilSquareIcon } from '@heroicons/react/24/outline'
import { useQuery } from '@tanstack/react-query'
import {
  type AtomLineageReference,
  getAtomLineage,
  request,
} from '../../api/client'
import { ListRow, ListRows, PropertyBlock, Section } from '../../shared/ui'
import { type StatusVariant, statusOf } from './atomMeta'

type DetailAtomData = {
  id: string
  code: string
  name: string
  aliases: string[]
  module_path: string
  reuse_scope?: string
  status: string
  quality_score: number
  usage_count: number
  current_version: {
    id: string
    semver: string
    status: string
    statement: string
    estimate?: Record<string, number>
  } | null
  scope?: Record<string, unknown>
  content?: Record<string, unknown>
  rules: string[]
  exclusions: string[]
  acceptance_criteria: Array<{
    id: string
    seq: number
    scenario: string
    given?: string
    when?: string
    then?: string
    category?: string
  }>
  variant_options: Array<{
    id: string
    key: string
    name: string
    type: string
    default_value: unknown
    estimate_delta: Record<string, number>
  }>
}

type LineageRow = AtomLineageReference & Record<string, unknown>

function statusDotVariant(
  variant: StatusVariant,
): 'success' | 'warning' | 'accent' | 'neutral' {
  if (variant === 'success' || variant === 'warning' || variant === 'neutral') {
    return variant
  }
  return 'accent'
}

const ROLE_LABELS: Array<{ key: string; alias: string; label: string }> = [
  { key: 'product', alias: 'pm', label: '产品' },
  { key: 'design', alias: 'ui', label: '设计' },
  { key: 'frontend', alias: 'fe', label: '前端' },
  { key: 'backend', alias: 'be', label: '后端' },
  { key: 'test', alias: 'qa', label: '测试' },
]

const LINEAGE_COLUMNS: TableColumn<LineageRow>[] = [
  {
    key: 'name',
    header: '模块变体',
    width: proportional(2, { minWidth: 160 }),
    renderCell: (row) => (
      <VStack gap={4}>
        <Text type="body" weight="semibold" maxLines={1}>
          {row.name}
        </Text>
        <Text type="code">{row.code}</Text>
      </VStack>
    ),
  },
  {
    key: 'feature_group',
    header: '二级功能分组',
    width: proportional(1.2, { minWidth: 110 }),
    renderCell: (row) => (
      <Text type="body" color="secondary" maxLines={1}>
        {row.feature_group || '未分组'}
      </Text>
    ),
  },
  {
    key: 'requirement_mode',
    header: '装配策略',
    width: pixel(84),
    renderCell: (row) => (
      <Token
        size="sm"
        label={row.requirement_mode === 'required' ? '必选' : '可选'}
      />
    ),
  },
]

function extractTechStacks(
  content: Record<string, unknown> | undefined,
): string[] {
  const raw = content?.tech_stacks
  if (!Array.isArray(raw)) return []
  return raw.filter(
    (item): item is string =>
      typeof item === 'string' && item.trim().length > 0,
  )
}

function resolveRoleHours(estimate: Record<string, number> | undefined): {
  items: Array<{ label: string; hours: number }>
  totalHours: number
} {
  const items = ROLE_LABELS.map((role) => {
    const val = estimate?.[role.key] ?? estimate?.[role.alias] ?? 0
    const hours = typeof val === 'number' && Number.isFinite(val) ? val : 0
    return { label: role.label, hours }
  })
  const totalHours =
    Math.round(items.reduce((sum, item) => sum + item.hours, 0) * 100) / 100
  return { items, totalHours }
}

type Props = {
  atomId: string | null
  onClose: () => void
  onEdit?: (atomId: string) => void
}

export function AtomDetailDrawer({ atomId, onClose, onEdit }: Props) {
  const detail = useQuery({
    queryKey: ['atom', atomId],
    queryFn: () =>
      request<DetailAtomData>(`/atoms/${encodeURIComponent(atomId as string)}`),
    enabled: Boolean(atomId),
  })

  const lineageQuery = useQuery({
    queryKey: ['atom-lineage', atomId],
    queryFn: () => getAtomLineage(atomId as string),
    enabled: Boolean(atomId),
  })

  const data = detail.data
  const status = data ? statusOf(data.status) : null
  const techStacks = extractTechStacks(data?.content)
  const effort = resolveRoleHours(data?.current_version?.estimate)
  const lineage = lineageQuery.data
  const lineageRows: LineageRow[] = (lineage?.module_variants ?? []).map(
    (item) => ({
      ...item,
    }),
  )

  const close = () => onClose()

  return (
    <Drawer
      isOpen={Boolean(atomId)}
      onOpenChange={(open) => {
        if (!open) close()
      }}
      label="标准功能详情"
      width={620}
    >
      <Layout
        header={
          <DrawerHeader
            title={data?.name ?? '标准功能详情'}
            onOpenChange={(open) => {
              if (!open) close()
            }}
          />
        }
        content={
          <LayoutContent>
            {detail.isLoading ? (
              <HStack hAlign="center" padding={6}>
                <Spinner label="加载中…" />
              </HStack>
            ) : detail.error ? (
              <Text type="supporting">
                加载失败：
                {detail.error instanceof Error
                  ? detail.error.message
                  : '请稍后重试'}
              </Text>
            ) : data ? (
              <VStack gap={4}>
                <HStack gap={2} vAlign="center" hAlign="between" wrap="wrap">
                  <HStack gap={2} vAlign="center" wrap="wrap">
                    <Text type="code">{data.code}</Text>
                    {status && (
                      <HStack gap={1} vAlign="center">
                        <StatusDot
                          variant={statusDotVariant(status.variant)}
                          label={status.label}
                        />
                        <Text type="supporting">{status.label}</Text>
                      </HStack>
                    )}
                    <Text type="supporting">
                      {data.module_path || '未分类'}
                    </Text>
                  </HStack>
                  {onEdit && (
                    <Button
                      label="编辑 / 派生新版本"
                      variant="primary"
                      size="sm"
                      icon={<Icon icon={PencilSquareIcon} size="sm" />}
                      onClick={() => onEdit(data.id)}
                    />
                  )}
                </HStack>

                <Section title="功能说明">
                  <Text type="body">
                    {data.current_version?.statement || '—'}
                  </Text>
                </Section>

                <PropertyBlock
                  items={[
                    {
                      label: '版本',
                      value: data.current_version?.semver ?? '—',
                    },
                    {
                      label: '完整度',
                      value: Number.isFinite(data.quality_score)
                        ? data.quality_score.toFixed(0)
                        : '—',
                    },
                    { label: '项目引用', value: data.usage_count },
                    {
                      label: '直接复用工时',
                      value: `${effort.totalHours.toFixed(1)}h · ${(effort.totalHours / 8).toFixed(2)}d`,
                    },
                  ]}
                />

                <PropertyBlock
                  items={effort.items.map((item) => ({
                    label: item.label,
                    value: `${item.hours.toFixed(1)}h`,
                  }))}
                />

                {techStacks.length > 0 && (
                  <HStack gap={2} wrap="wrap" vAlign="center">
                    {techStacks.map((stack) => (
                      <Token key={stack} size="sm" label={stack} />
                    ))}
                  </HStack>
                )}

                <Divider />

                {/* 双向血缘：被哪些功能模块变体引用 */}
                <VStack gap={2}>
                  <HStack hAlign="between" vAlign="center">
                    <Text type="label" weight="semibold">
                      被引用模块变体
                    </Text>
                    {lineage && (
                      <Text type="supporting" hasTabularNumbers>
                        {lineage.reference_count} 个模块变体
                      </Text>
                    )}
                  </HStack>
                  {lineageQuery.isLoading ? (
                    <Text type="supporting">正在查询引用血缘…</Text>
                  ) : lineageQuery.error ? (
                    <Text type="supporting">
                      引用血缘加载失败：
                      {lineageQuery.error instanceof Error
                        ? lineageQuery.error.message
                        : '请稍后重试'}
                    </Text>
                  ) : lineageRows.length > 0 ? (
                    <Table<LineageRow>
                      data={lineageRows}
                      columns={LINEAGE_COLUMNS}
                      idKey="item_id"
                      density="compact"
                      textOverflow="truncate"
                    />
                  ) : (
                    <Text type="supporting">暂未被任何功能模块变体引用</Text>
                  )}
                </VStack>

                <Divider />

                <VStack gap={1}>
                  <Text type="label" weight="semibold">
                    业务规则
                  </Text>
                  {data.rules?.length ? (
                    data.rules.map((rule, index) => (
                      <Text
                        // biome-ignore lint/suspicious/noArrayIndexKey: 只读静态列表无重排无内部状态，规则内容可能重复，下标参与 key 保证唯一
                        key={`${rule}-${index}`}
                        type="body"
                        color="secondary"
                      >
                        · {rule}
                      </Text>
                    ))
                  ) : (
                    <Text type="supporting">暂无规则</Text>
                  )}
                </VStack>

                <VStack gap={2}>
                  <Text type="label" weight="semibold">
                    验收标准
                  </Text>
                  {data.acceptance_criteria?.length ? (
                    <ListRows>
                      {data.acceptance_criteria.map((item) => (
                        <ListRow key={item.id} gap={1}>
                          <Text type="body" weight="semibold">
                            {item.seq}. {item.scenario}
                          </Text>
                          <Text type="supporting">
                            {item.given ? `前提：${item.given}　` : ''}
                            {item.when ? `动作：${item.when}　` : ''}
                            {item.then ? `预期：${item.then}` : ''}
                          </Text>
                        </ListRow>
                      ))}
                    </ListRows>
                  ) : (
                    <Text type="supporting">暂无验收标准</Text>
                  )}
                </VStack>

                <VStack gap={1}>
                  <Text type="label" weight="semibold">
                    配置变体
                  </Text>
                  {data.variant_options?.length ? (
                    data.variant_options.map((variant) => (
                      <HStack key={variant.id} gap={2} vAlign="center">
                        <Text type="code">{variant.key}</Text>
                        <Text type="supporting">
                          {variant.name} · {variant.type}
                        </Text>
                      </HStack>
                    ))
                  ) : (
                    <Text type="supporting">暂无变体</Text>
                  )}
                </VStack>
              </VStack>
            ) : null}
          </LayoutContent>
        }
      />
    </Drawer>
  )
}
