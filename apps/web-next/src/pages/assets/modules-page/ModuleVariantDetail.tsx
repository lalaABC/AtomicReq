import {
  Button,
  Card,
  EmptyState,
  Heading,
  HStack,
  Icon,
  Spinner,
  Tab,
  TabList,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { PlusIcon, TrashIcon } from '@heroicons/react/24/outline'
import type {
  ModuleVariantDetail as ModuleVariantDetailData,
  ModuleVariantItemDetail,
  ModuleVariantLineage,
} from '../../../api/client'
import { PropertyBlock } from '../../../shared/ui'
import { buildItemColumns, buildLineageColumns } from './columns'
import { type ModuleDetailTab, ROLE_FIELDS } from './constants'
import { extractTechStackList, formatDays, formatHours } from './helpers'
import { StatusLabel } from './StatusLabel'

export function ModuleVariantDetail({
  detailQuery,
  detail,
  detailTab,
  setDetailTab,
  lineage,
  variantLineageQuery,
  deletePending,
  onDelete,
  onOpenAddItem,
  onEditItem,
  onRemoveItem,
  removePending,
}: {
  detailQuery: { isPending: boolean; isError: boolean; error: unknown }
  detail: ModuleVariantDetailData | undefined
  detailTab: ModuleDetailTab
  setDetailTab: (tab: ModuleDetailTab) => void
  lineage: ModuleVariantLineage | undefined
  variantLineageQuery: { isPending: boolean }
  deletePending: boolean
  onDelete: (variantId: string) => void
  onOpenAddItem: (detail: ModuleVariantDetailData) => void
  onEditItem: (item: ModuleVariantItemDetail) => void
  onRemoveItem: (itemId: string) => void
  removePending: boolean
}) {
  const itemColumns = buildItemColumns({
    onEdit: onEditItem,
    onRemove: onRemoveItem,
    removeDisabled: removePending,
  })
  const lineageColumns = buildLineageColumns()

  return (
    <Card padding={4}>
      {detailQuery.isPending ? (
        <HStack hAlign="center" padding={6}>
          <Spinner label="正在加载模块变体装配清单…" />
        </HStack>
      ) : detailQuery.isError ? (
        <Banner
          status="error"
          title="模块变体详情读取失败"
          description={
            detailQuery.error instanceof Error
              ? detailQuery.error.message
              : '请稍后重试'
          }
        />
      ) : detail ? (
        <VStack gap={4}>
          {/* 顶部紧凑概览条 */}
          <VStack gap={3}>
            <HStack hAlign="between" vAlign="start" wrap="wrap" gap={3}>
              <VStack gap={1}>
                <HStack gap={2} vAlign="center" wrap="wrap">
                  <Heading level={3}>{detail.name}</Heading>
                  <Text type="code">{detail.code}</Text>
                  <StatusLabel status={detail.status} />
                </HStack>
                <Text type="supporting">
                  {detail.diff_note || '标准功能模块装配变体'}
                </Text>
              </VStack>
              <Button
                label="删除变体"
                variant="ghost"
                size="sm"
                icon={<Icon icon={TrashIcon} size="sm" />}
                isLoading={deletePending}
                isDisabled={deletePending}
                onClick={() => onDelete(detail.id)}
              />
            </HStack>

            <VStack gap={3}>
              <PropertyBlock
                items={[
                  {
                    label: '模块复用总工时',
                    value: `${formatHours(detail.total_hours)} / ${formatDays(detail.total_days)}`,
                  },
                  {
                    label: '装配标准功能',
                    value: `${detail.item_count} 项`,
                  },
                  ...ROLE_FIELDS.map((role) => ({
                    label: role.label.replace(' (h)', ''),
                    value: formatHours(detail.role_hours?.[role.key]),
                  })),
                ]}
              />
              {extractTechStackList(detail.tech_stack).length > 0 && (
                <HStack gap={1} wrap="wrap" vAlign="center">
                  {extractTechStackList(detail.tech_stack).map((tech) => (
                    <Token key={tech} size="sm" label={tech} />
                  ))}
                </HStack>
              )}
            </VStack>
          </VStack>

          {/* 2 个清爽子页签 */}
          <TabList
            value={detailTab}
            onChange={(value) => setDetailTab(value as ModuleDetailTab)}
            size="md"
            isFullBleed
          >
            <Tab
              value="features"
              label="三级功能清单"
              endContent={
                <Text type="supporting" hasTabularNumbers>
                  {detail.item_count}
                </Text>
              }
            />
            <Tab
              value="lineage"
              label="被引用行业方案血缘"
              endContent={
                <Text type="supporting" hasTabularNumbers>
                  {lineage?.reference_count ?? 0}
                </Text>
              }
            />
          </TabList>

          {/* Tab 1：三级功能清单 */}
          {detailTab === 'features' && (
            <VStack gap={3}>
              <HStack hAlign="end" vAlign="center" wrap="wrap" gap={2}>
                <Button
                  label="添加标准功能"
                  variant="secondary"
                  size="sm"
                  icon={<Icon icon={PlusIcon} size="sm" />}
                  onClick={() => onOpenAddItem(detail)}
                />
              </HStack>

              {detail.groups.length === 0 ? (
                <EmptyState
                  title="该模块变体尚未装配标准功能"
                  description="点「添加标准功能」从标准功能库装配"
                />
              ) : (
                detail.groups.map((group) => (
                  <VStack key={group.feature_group} gap={2}>
                    <HStack hAlign="between" vAlign="center">
                      <HStack gap={2} vAlign="center" wrap="wrap">
                        <Text type="label" weight="semibold">
                          二级功能分组：{group.feature_group}
                        </Text>
                        <Text type="supporting" hasTabularNumbers>
                          {`${group.item_count} 项`}
                        </Text>
                      </HStack>
                      <Text type="supporting" hasTabularNumbers>
                        分组工时 {formatHours(group.total_hours)}
                      </Text>
                    </HStack>
                    <Table
                      data={group.items}
                      columns={itemColumns}
                      idKey="id"
                      density="compact"
                    />
                  </VStack>
                ))
              )}
            </VStack>
          )}

          {/* Tab 2：被引用行业方案血缘 */}
          {detailTab === 'lineage' && (
            <VStack gap={3}>
              <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
                <Text type="supporting">修改本模块将影响下列行业方案</Text>
                <Text type="supporting" hasTabularNumbers>
                  {`共 ${lineage?.reference_count ?? 0} 个行业方案引用`}
                </Text>
              </HStack>

              {variantLineageQuery.isPending ? (
                <HStack hAlign="center" padding={4}>
                  <Spinner label="正在检索行业方案引用关系…" />
                </HStack>
              ) : lineage && lineage.industry_solutions.length > 0 ? (
                <Table
                  data={lineage.industry_solutions}
                  columns={lineageColumns}
                  idKey="solution_id"
                  density="compact"
                />
              ) : (
                <EmptyState
                  title="暂未被任何行业方案引用"
                  description="尚未被任何行业方案引用"
                />
              )}
            </VStack>
          )}
        </VStack>
      ) : null}
    </Card>
  )
}
