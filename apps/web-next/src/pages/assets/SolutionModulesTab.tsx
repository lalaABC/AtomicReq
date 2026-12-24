import {
  Button,
  Card,
  ClickableCard,
  EmptyState,
  HStack,
  Icon,
  Table,
  type TableColumn,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Switch } from '@astryxdesign/core/Switch'
import { pixel, proportional } from '@astryxdesign/core/Table'
import {
  ChevronDownIcon,
  ChevronRightIcon,
  PlusIcon,
} from '@heroicons/react/24/outline'
import type {
  BoundSolutionModule,
  IndustrySolutionDetail,
  ModuleVariantItemDetail,
} from '../../api/client'
import { formatDays, formatHours } from './solutionsShared'
import type { useSolutionMutations } from './useSolutionMutations'

export function SolutionModulesTab(props: {
  detail: IndustrySolutionDetail
  setBindVariantId: (value: string) => void
  setActionError: (value: string | null) => void
  setBindOpen: (value: boolean) => void
  isModuleExpanded: (moduleVariantId: string) => boolean
  toggleModuleExpanded: (moduleVariantId: string) => void
  unbindMutation: ReturnType<typeof useSolutionMutations>['unbindMutation']
  toggleAtomMutation: ReturnType<
    typeof useSolutionMutations
  >['toggleAtomMutation']
}) {
  const {
    detail,
    setBindVariantId,
    setActionError,
    setBindOpen,
    isModuleExpanded,
    toggleModuleExpanded,
    unbindMutation,
    toggleAtomMutation,
  } = props

  const itemColumns: TableColumn<ModuleVariantItemDetail>[] = [
    {
      key: 'atom_code',
      header: '功能编码',
      width: pixel(168),
      renderCell: (item) => <Text type="code">{item.atom_code}</Text>,
    },
    {
      key: 'atom_name',
      header: '三级标准功能',
      width: proportional(2, { minWidth: 180 }),
      renderCell: (item) => (
        <VStack gap={4}>
          <Text
            type="body"
            weight={item.disabled_in_solution ? undefined : 'semibold'}
            color={item.disabled_in_solution ? 'secondary' : 'primary'}
            maxLines={1}
          >
            {item.atom_name}
          </Text>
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
      width: pixel(76),
      renderCell: (item) => (
        <Text type="code">
          {item.atom_semver ? `v${item.atom_semver}` : '—'}
        </Text>
      ),
    },
    {
      key: 'requirement_mode',
      header: '策略',
      width: pixel(84),
      renderCell: (item) => (
        <Text type="supporting">
          {item.requirement_mode === 'required' ? '必选' : '可选'}
        </Text>
      ),
    },
    {
      key: 'effective_total_hours',
      header: '有效工时',
      width: pixel(110),
      align: 'end',
      renderCell: (item) => (
        <Text
          type="body"
          hasTabularNumbers
          color={item.disabled_in_solution ? 'secondary' : 'primary'}
        >
          {item.disabled_in_solution
            ? `0.0h（原 ${formatHours(item.effective_total_hours)}）`
            : formatHours(item.effective_total_hours)}
        </Text>
      ),
    },
    {
      key: 'solution_switch',
      header: '本方案开关',
      width: pixel(140),
      renderCell: (item) =>
        item.requirement_mode === 'required' ? (
          <Text type="supporting">必选不可关闭</Text>
        ) : (
          <Switch
            label={item.disabled_in_solution ? '已关闭' : '已启用'}
            value={!item.disabled_in_solution}
            isDisabled={toggleAtomMutation.isPending}
            onChange={(checked) =>
              toggleAtomMutation.mutate({
                atomCode: item.atom_code,
                disabled: !checked,
              })
            }
          />
        ),
    },
  ]

  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <Text type="supporting">裁剪仅写入本方案，不改模块库</Text>
        <Button
          label="装配模块变体"
          variant="secondary"
          size="sm"
          icon={<Icon icon={PlusIcon} size="sm" />}
          onClick={() => {
            setBindVariantId('')
            setActionError(null)
            setBindOpen(true)
          }}
        />
      </HStack>

      {detail.modules.length === 0 ? (
        <EmptyState
          title="当前方案尚未装配功能模块变体"
          description="点「装配模块变体」从模块库引入"
        />
      ) : (
        detail.modules.map((mod: BoundSolutionModule) => {
          const expanded = isModuleExpanded(mod.module_variant_id)
          return (
            <Card key={mod.binding_id} variant="muted" padding={3}>
              <VStack gap={3}>
                <ClickableCard
                  label={`${expanded ? '收起' : '展开'} ${mod.name}`}
                  variant="default"
                  padding={3}
                  onClick={() => toggleModuleExpanded(mod.module_variant_id)}
                >
                  <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Icon
                        icon={expanded ? ChevronDownIcon : ChevronRightIcon}
                        size="sm"
                        color="secondary"
                      />
                      <Text type="code">{mod.code}</Text>
                      <Text type="body" weight="semibold">
                        {mod.name}
                      </Text>
                      <Text
                        type="supporting"
                        weight="semibold"
                        hasTabularNumbers
                      >
                        {`${formatHours(mod.total_hours)} / ${formatDays(mod.total_days)}`}
                      </Text>
                      {mod.base_total_hours !== mod.total_hours && (
                        <Text type="supporting" hasTabularNumbers>
                          母版原工时 {formatHours(mod.base_total_hours)}
                        </Text>
                      )}
                    </HStack>
                    <Button
                      label="解绑模块"
                      variant="ghost"
                      size="sm"
                      isDisabled={unbindMutation.isPending}
                      onClick={() =>
                        unbindMutation.mutate(mod.module_variant_id)
                      }
                    />
                  </HStack>
                </ClickableCard>

                {mod.diff_note && (
                  <Text type="supporting">{mod.diff_note}</Text>
                )}

                {expanded &&
                  (mod.groups.length === 0 ? (
                    <Text type="supporting">该模块暂未装配标准功能</Text>
                  ) : (
                    <VStack gap={3}>
                      {mod.groups.map((group) => (
                        <VStack
                          key={`${mod.module_variant_id}-${group.feature_group}`}
                          gap={2}
                        >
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
                              分组有效工时 {formatHours(group.total_hours)}
                            </Text>
                          </HStack>
                          <Table
                            data={group.items}
                            columns={itemColumns}
                            idKey="id"
                            density="compact"
                          />
                        </VStack>
                      ))}
                    </VStack>
                  ))}
              </VStack>
            </Card>
          )
        })
      )}
    </VStack>
  )
}
