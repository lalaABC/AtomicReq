import {
  Button,
  Heading,
  HStack,
  Icon,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { TrashIcon } from '@heroicons/react/24/outline'
import type { IndustrySolutionDetail } from '../../api/client'
import { PropertyBlock } from '../../shared/ui'
import { StatusLabel } from './StatusLabel'
import {
  extractTechStackList,
  formatDays,
  formatHours,
  ROLE_LABELS,
  type SolutionDetailTab,
} from './solutionsShared'
import type { useSolutionMutations } from './useSolutionMutations'

export function SolutionDetailOverview(props: {
  detail: IndustrySolutionDetail
  detailTab: SolutionDetailTab
  setDetailTab: (tab: SolutionDetailTab) => void
  boundRuleFlowCount: number
  deleteSolutionMutation: ReturnType<
    typeof useSolutionMutations
  >['deleteSolutionMutation']
}) {
  const {
    detail,
    detailTab,
    setDetailTab,
    boundRuleFlowCount,
    deleteSolutionMutation,
  } = props

  return (
    <VStack gap={4}>
      {/* 顶部紧凑概览条 */}
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="start" wrap="wrap" gap={3}>
          <VStack gap={1}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Heading level={3}>{detail.name}</Heading>
              <Text type="code">{detail.code}</Text>
              <Text type="supporting">{detail.industry_name}</Text>
              <StatusLabel status={detail.status} />
            </HStack>
            <Text type="supporting">
              {detail.description || '成套售前基线方案'}
            </Text>
          </VStack>
          <Button
            label="删除方案"
            variant="ghost"
            size="sm"
            icon={<Icon icon={TrashIcon} size="sm" />}
            isLoading={deleteSolutionMutation.isPending}
            isDisabled={deleteSolutionMutation.isPending}
            onClick={() => deleteSolutionMutation.mutate(detail.id)}
          />
        </HStack>

        <VStack gap={3}>
          <PropertyBlock
            items={[
              {
                label: '有效总工时',
                value: `${formatHours(detail.total_hours)} / ${formatDays(detail.total_days)}`,
              },
              {
                label: '装配模块',
                value: `${detail.module_count} 个`,
              },
              {
                label: '功能裁剪',
                value: `${detail.active_item_count} 启用 / ${detail.disabled_item_count} 裁剪`,
              },
              ...ROLE_LABELS.map((role) => ({
                label: role.label,
                value: formatHours(detail.role_hours?.[role.key]),
              })),
            ]}
          />
          {(Boolean(detail.terminals?.length) ||
            extractTechStackList(detail.tech_stack).length > 0) && (
            <HStack gap={3} wrap="wrap" vAlign="center">
              {detail.terminals?.length ? (
                <HStack gap={1} wrap="wrap" vAlign="center">
                  {detail.terminals.map((terminal) => (
                    <Token key={terminal} size="sm" label={terminal} />
                  ))}
                </HStack>
              ) : null}
              {extractTechStackList(detail.tech_stack).length > 0 && (
                <HStack gap={1} wrap="wrap" vAlign="center">
                  {extractTechStackList(detail.tech_stack).map((tech) => (
                    <Token key={tech} size="sm" label={tech} />
                  ))}
                </HStack>
              )}
            </HStack>
          )}
        </VStack>
      </VStack>

      {/* 2 个清爽子页签 */}
      <TabList
        value={detailTab}
        onChange={(value) => setDetailTab(value as SolutionDetailTab)}
        size="md"
        isFullBleed
      >
        <Tab
          value="modules"
          label="装配模块与功能裁剪"
          endContent={
            <Text type="supporting" hasTabularNumbers>
              {detail.modules.length}
            </Text>
          }
        />
        <Tab
          value="rules_flows"
          label="关联规则（RL）与流程（FL）"
          endContent={
            <Text type="supporting" hasTabularNumbers>
              {boundRuleFlowCount}
            </Text>
          }
        />
      </TabList>
    </VStack>
  )
}
