import {
  Button,
  HStack,
  Icon,
  SegmentedControl,
  SegmentedControlItem,
  Selector,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import {
  MagnifyingGlassIcon,
  PlusIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import type { Dispatch, SetStateAction } from 'react'
import { formatHours } from '../projectMeta'
import type { ScopeTreeFilters } from '../scopeTreeModel'
import { CHANNEL_OPTIONS } from './constants'
import { treeStyles } from './styles'
import type { ScopeTreeSummary } from './summary'
import type { ScopeTreePlanning } from './types'

type Props = {
  filters: ScopeTreeFilters
  setFilters: Dispatch<SetStateAction<ScopeTreeFilters>>
  visible: ScopeTreeSummary
  active: boolean
  demoMode: boolean
  hideOrigin: boolean
  viewMode: 'excel' | 'tree'
  onViewModeChange: (mode: 'excel' | 'tree') => void
  onExpandAll: () => void
  onCollapseAll: () => void
  planning?: ScopeTreePlanning
  onAddPage: () => void
}

export function ScopeTreeFilterBar({
  filters,
  setFilters,
  visible,
  active,
  demoMode,
  hideOrigin,
  viewMode,
  onViewModeChange,
  onExpandAll,
  onCollapseAll,
  planning,
  onAddPage,
}: Props) {
  return (
    <VStack gap={2}>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <StackItem size="fill" xstyle={treeStyles.searchGrow}>
          <TextInput
            label="搜索清单"
            isLabelHidden
            size="sm"
            width="100%"
            value={filters.keyword ?? ''}
            onChange={(value) =>
              setFilters((prev) => ({ ...prev, keyword: value ?? '' }))
            }
            placeholder="搜功能名、编号、页面或模块…"
            startIcon={MagnifyingGlassIcon}
            hasClear
          />
        </StackItem>
        <Selector
          label="清单状态筛选"
          isLabelHidden
          size="sm"
          variant="secondary"
          width={116}
          value={filters.status ?? 'all'}
          onChange={(val) =>
            setFilters((prev) => ({
              ...prev,
              status: val as ScopeTreeFilters['status'],
            }))
          }
          options={
            demoMode
              ? [
                  { value: 'all', label: '状态：全部' },
                  { value: 'confirmed', label: '状态：已确认' },
                ]
              : [
                  { value: 'all', label: '状态：全部' },
                  { value: 'draft', label: '状态：待确认' },
                  { value: 'confirmed', label: '状态：已确认' },
                ]
          }
        />
        <Selector
          label="业务端筛选"
          isLabelHidden
          size="sm"
          variant="secondary"
          width={116}
          value={filters.channel ?? 'all'}
          onChange={(val) =>
            setFilters((prev) => ({
              ...prev,
              channel: val as ScopeTreeFilters['channel'],
            }))
          }
          options={[
            { value: 'all', label: '端：全部' },
            ...CHANNEL_OPTIONS.map((option) => ({
              value: option.value,
              label: `端：${option.label}`,
            })),
          ]}
        />
        {!hideOrigin && (
          <Selector
            label="清单来源筛选"
            isLabelHidden
            size="sm"
            variant="secondary"
            width={124}
            value={filters.origin ?? 'all'}
            onChange={(val) =>
              setFilters((prev) => ({
                ...prev,
                origin: val as ScopeTreeFilters['origin'],
              }))
            }
            options={[
              { value: 'all', label: '来源：全部' },
              { value: 'standard', label: '来源：标准复用' },
              { value: 'variant', label: '来源：功能变体' },
              { value: 'greenfield', label: '来源：库外共创' },
            ]}
          />
        )}
      </HStack>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <Text type="supporting" hasTabularNumbers>
          已纳入 {visible.confirmed} 项功能 ·{' '}
          {formatHours(visible.confirmedHours)}
          {!demoMode && visible.drafts > 0
            ? `（另有 ${visible.drafts} 项待确认草稿）`
            : ''}
        </Text>
        <HStack gap={1} vAlign="center" wrap="nowrap">
          {active && (
            <Button
              label="清空筛选"
              size="sm"
              variant="ghost"
              onClick={() =>
                setFilters({
                  keyword: '',
                  status: 'all',
                  origin: 'all',
                  channel: 'all',
                  layer: 'all',
                })
              }
            />
          )}
          {viewMode === 'tree' && (
            <>
              <Button
                label="展开"
                size="sm"
                variant="ghost"
                tooltip="展开全部层级"
                onClick={onExpandAll}
              />
              <Button
                label="收起"
                size="sm"
                variant="ghost"
                tooltip="收起全部层级"
                onClick={onCollapseAll}
              />
            </>
          )}
          <SegmentedControl
            label="清单展示模式"
            size="sm"
            value={viewMode}
            onChange={(val) => onViewModeChange(val as 'excel' | 'tree')}
          >
            <SegmentedControlItem value="excel" label="明细表" />
            <SegmentedControlItem value="tree" label="树形" />
          </SegmentedControl>
          {planning && (
            <Button
              label="新增页"
              size="sm"
              variant="ghost"
              icon={<Icon icon={PlusIcon} size="sm" />}
              onClick={onAddPage}
            />
          )}
          {planning && (
            <Button
              label="生成原型"
              size="sm"
              variant="secondary"
              icon={<Icon icon={SparklesIcon} size="sm" />}
              isDisabled={
                planning.includedPrototypePagesCount === 0 ||
                planning.scopeReady === false
              }
              tooltip={
                planning.includedPrototypePagesCount === 0
                  ? '请先在页面清单中标记至少一个需要绘制的页面'
                  : planning.scopeReady === false
                    ? planning.scopeGateMessage ||
                      '请先完成逻辑闭环审查与共创工时评估'
                    : `按完整页面清单生成原型（已纳入 ${planning.includedPrototypePagesCount} 个页面）`
              }
              onClick={planning.onGeneratePrototype}
            />
          )}
        </HStack>
      </HStack>
    </VStack>
  )
}
