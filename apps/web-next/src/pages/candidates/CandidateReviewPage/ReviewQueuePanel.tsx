import {
  Card,
  Divider,
  HStack,
  List,
  ListItem,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import {
  computeRoi,
  hasDraft,
  originalHoursOf,
  promotionMeta,
  resolvePromotionType,
  reuseFactorOf,
} from './helpers'
import { reviewStyles } from './styles'
import type { ExtendedCandidateItem } from './types'

export function ReviewQueuePanel({
  pendingItems,
  activeItem,
  onSelect,
}: {
  pendingItems: ExtendedCandidateItem[]
  activeItem: ExtendedCandidateItem
  onSelect: (id: string) => void
}) {
  return (
    <Card padding={0}>
      <VStack gap={0}>
        <HStack
          hAlign="between"
          vAlign="center"
          paddingInline={3}
          paddingBlock={2}
        >
          <Text type="body" weight="semibold">
            待审队列目录
          </Text>
          <Text type="supporting" hasTabularNumbers>
            共 {pendingItems.length} 项
          </Text>
        </HStack>
        <Divider />
        <VStack gap={0} xstyle={reviewStyles.queueScroll}>
          <List density="compact">
            {pendingItems.map((item) => {
              const draft = hasDraft(item) ? item.draft : null
              const itemType = resolvePromotionType(item)
              const meta = promotionMeta(itemType)
              const isCurrent = activeItem.id === item.id
              const itemRoi = computeRoi(
                originalHoursOf(item),
                reuseFactorOf(item),
              )
              return (
                <ListItem
                  key={item.id}
                  label={draft?.name || item.statement || '待人工命名'}
                  description={`${itemRoi.originalHours.toFixed(1)} h · 省 ${itemRoi.savedHours.toFixed(1)} h`}
                  isSelected={isCurrent}
                  xstyle={[isCurrent && reviewStyles.queueRowActive]}
                  endContent={<Token size="sm" label={meta.label} />}
                  onClick={() => onSelect(item.id)}
                />
              )
            })}
          </List>
        </VStack>
      </VStack>
    </Card>
  )
}
