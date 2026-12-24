import {
  Card,
  ClickableCard,
  EmptyState,
  HStack,
  Selector,
  Spinner,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import type { ModuleVariantSummary } from '../../../api/client'
import { STATUS_OPTIONS } from './constants'
import { formatDays, formatHours } from './helpers'
import { StatusLabel } from './StatusLabel'
import { moduleStyles } from './styles'

export function ModuleVariantSidebar({
  variantsQuery,
  variants,
  filteredVariants,
  keyword,
  setKeyword,
  statusFilter,
  setStatusFilter,
  activeVariantId,
  setSelectedVariantId,
}: {
  variantsQuery: { isPending: boolean }
  variants: ModuleVariantSummary[]
  filteredVariants: ModuleVariantSummary[]
  keyword: string
  setKeyword: (value: string) => void
  statusFilter: string
  setStatusFilter: (value: string) => void
  activeVariantId: string | null
  setSelectedVariantId: (id: string) => void
}) {
  return (
    <Card padding={3}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center">
          <Text type="body" weight="semibold">
            模块变体目录
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {filteredVariants.length} / {variants.length}
          </Text>
        </HStack>

        <VStack gap={2}>
          <TextInput
            label="搜索模块变体"
            isLabelHidden
            value={keyword}
            onChange={setKeyword}
            placeholder="按编码、名称或差异说明搜索…"
            startIcon={MagnifyingGlassIcon}
            hasClear
          />
          <Selector
            label="状态筛选"
            isLabelHidden
            value={statusFilter}
            onChange={setStatusFilter}
            options={STATUS_OPTIONS}
          />
        </VStack>

        <Divider />

        {variantsQuery.isPending ? (
          <HStack hAlign="center" padding={4}>
            <Spinner label="正在加载功能模块库…" />
          </HStack>
        ) : filteredVariants.length === 0 ? (
          <EmptyState
            title="暂无匹配的模块变体"
            description="调整筛选条件，或新建模块变体"
          />
        ) : (
          <VStack gap={2} xstyle={moduleStyles.sidebarScroll}>
            {filteredVariants.map((row) => {
              const isActive = row.id === activeVariantId
              return (
                <ClickableCard
                  key={row.id}
                  label={`查看模块变体 ${row.name}`}
                  variant={isActive ? 'blue' : 'muted'}
                  elevation={isActive ? 'low' : 'none'}
                  padding={3}
                  onClick={() => setSelectedVariantId(row.id)}
                >
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      style={{ flexWrap: 'nowrap' }}
                    >
                      <StackItem size="fill" style={{ minWidth: 0 }}>
                        <Text type="body" weight="semibold" maxLines={1}>
                          {row.name}
                        </Text>
                      </StackItem>
                      <StackItem style={{ flexShrink: 0 }}>
                        <StatusLabel status={row.status} />
                      </StackItem>
                    </HStack>
                    <HStack gap={4} vAlign="center" wrap="wrap">
                      <Text type="code">{row.code}</Text>
                      {row.diff_note && (
                        <Text type="supporting" maxLines={1}>
                          {row.diff_note}
                        </Text>
                      )}
                    </HStack>
                    <HStack hAlign="between" vAlign="center" gap={2}>
                      <Text type="supporting" hasTabularNumbers>
                        {row.item_count} 项功能
                      </Text>
                      <Text
                        type="supporting"
                        weight="semibold"
                        hasTabularNumbers
                      >
                        {formatHours(row.total_hours)} /{' '}
                        {formatDays(row.total_days)}
                      </Text>
                    </HStack>
                  </VStack>
                </ClickableCard>
              )
            })}
          </VStack>
        )}
      </VStack>
    </Card>
  )
}
