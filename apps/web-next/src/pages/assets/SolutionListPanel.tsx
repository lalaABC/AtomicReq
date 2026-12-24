import {
  Card,
  ClickableCard,
  Divider,
  EmptyState,
  HStack,
  Spinner,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Selector } from '@astryxdesign/core/Selector'
import { MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import type { IndustrySolutionSummary } from '../../api/client'
import { StatusLabel } from './StatusLabel'
import {
  formatDays,
  formatHours,
  STATUS_OPTIONS,
  solutionStyles,
} from './solutionsShared'

export function SolutionListPanel(props: {
  keyword: string
  setKeyword: (value: string) => void
  industryFilter: string
  setIndustryFilter: (value: string) => void
  statusFilter: string
  setStatusFilter: (value: string) => void
  industryOptions: Array<{ value: string; label: string }>
  solutionsQuery: { isPending: boolean }
  filteredSolutions: IndustrySolutionSummary[]
  solutionCount: number
  activeSolutionId: string | null
  setSelectedSolutionId: (value: string | null) => void
}) {
  const {
    keyword,
    setKeyword,
    industryFilter,
    setIndustryFilter,
    statusFilter,
    setStatusFilter,
    industryOptions,
    solutionsQuery,
    filteredSolutions,
    solutionCount,
    activeSolutionId,
    setSelectedSolutionId,
  } = props

  return (
    <Card padding={3}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center">
          <Text type="body" weight="semibold">
            方案目录
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {filteredSolutions.length} / {solutionCount}
          </Text>
        </HStack>

        <VStack gap={2}>
          <TextInput
            label="搜索行业方案"
            isLabelHidden
            value={keyword}
            onChange={setKeyword}
            placeholder="按编码、名称或行业搜索…"
            startIcon={MagnifyingGlassIcon}
            hasClear
          />
          <HStack gap={2}>
            <StackItem size="fill">
              <Selector
                label="行业分类"
                isLabelHidden
                value={industryFilter}
                onChange={setIndustryFilter}
                options={industryOptions}
              />
            </StackItem>
            <StackItem size="fill">
              <Selector
                label="状态筛选"
                isLabelHidden
                value={statusFilter}
                onChange={setStatusFilter}
                options={STATUS_OPTIONS}
              />
            </StackItem>
          </HStack>
        </VStack>

        <Divider />

        {solutionsQuery.isPending ? (
          <HStack hAlign="center" padding={4}>
            <Spinner label="正在加载行业方案库…" />
          </HStack>
        ) : filteredSolutions.length === 0 ? (
          <EmptyState
            title="暂无匹配的行业方案"
            description="调整筛选条件，或新建行业方案"
          />
        ) : (
          <VStack gap={2} xstyle={solutionStyles.sidebarScroll}>
            {filteredSolutions.map((row) => {
              const isActive = row.id === activeSolutionId
              return (
                <ClickableCard
                  key={row.id}
                  label={`查看方案 ${row.name}`}
                  variant={isActive ? 'blue' : 'muted'}
                  elevation={isActive ? 'low' : 'none'}
                  padding={3}
                  onClick={() => setSelectedSolutionId(row.id)}
                >
                  <VStack gap={3}>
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
                      <Text type="supporting">{row.industry_name}</Text>
                    </HStack>
                    <HStack hAlign="between" vAlign="center" gap={2}>
                      <Text type="supporting" hasTabularNumbers>
                        {row.module_count} 个模块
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
