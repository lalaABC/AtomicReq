import { Button, HStack, Icon } from '@astryxdesign/core'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { Toolbar } from '@astryxdesign/core/Toolbar'
import { ArchiveBoxIcon, PlusIcon } from '@heroicons/react/24/outline'
import {
  ScopeClosureReviewView,
  type useScopeClosureReview,
} from '../scope-review/ScopeClosureReview'
import type { ScopeCategory } from './ScopeFeaturesView'

export function ScopeFeaturesToolbar({
  category,
  onCategoryChange,
  featureCount,
  flowCount,
  ruleCount,
  demoMode,
  revisionLocked,
  onAddRequirement,
  excludedCount,
  onOpenRecycle,
  closureSession,
}: {
  category: ScopeCategory
  onCategoryChange: (value: ScopeCategory) => void
  featureCount: number
  flowCount: number
  ruleCount: number
  demoMode: boolean
  revisionLocked: boolean
  onAddRequirement?: () => void
  excludedCount: number
  onOpenRecycle: () => void
  closureSession: ReturnType<typeof useScopeClosureReview>
}) {
  return (
    <Toolbar
      label="功能清单工具条"
      size="sm"
      gap={2}
      startContent={
        <SegmentedControl
          label="清单分类"
          size="sm"
          value={category}
          onChange={(value) => onCategoryChange(value as ScopeCategory)}
        >
          <SegmentedControlItem
            value="features"
            label={`页面与功能 (${featureCount})`}
          />
          <SegmentedControlItem
            value="flows"
            label={`业务流程 (${flowCount})`}
          />
          <SegmentedControlItem
            value="rules"
            label={`业务规则 (${ruleCount})`}
          />
          {!demoMode && <SegmentedControlItem value="hours" label="工时核算" />}
        </SegmentedControl>
      }
      endContent={
        <HStack gap={1} vAlign="center" wrap="nowrap">
          {!demoMode && onAddRequirement && (
            <Button
              label="手动加一条"
              variant="ghost"
              size="sm"
              icon={<Icon icon={PlusIcon} size="sm" />}
              isDisabled={revisionLocked}
              tooltip="新增一条库外共创需求"
              onClick={onAddRequirement}
            />
          )}
          {!demoMode && excludedCount > 0 && (
            <Button
              label={`回收区 (${excludedCount})`}
              variant="ghost"
              size="sm"
              icon={<Icon icon={ArchiveBoxIcon} size="sm" />}
              onClick={onOpenRecycle}
            />
          )}
          {!demoMode && <ScopeClosureReviewView session={closureSession} />}
        </HStack>
      }
    />
  )
}
