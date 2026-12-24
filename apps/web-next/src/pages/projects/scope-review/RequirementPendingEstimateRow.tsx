import { Button, HStack, Text } from '@astryxdesign/core'

export function RequirementPendingEstimateRow({
  closurePassed,
  isLocked,
  isPending,
  onEstimate,
}: {
  closurePassed: boolean
  isLocked: boolean
  isPending: boolean
  onEstimate: () => void
}) {
  return (
    <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
      <Text type="supporting">
        {closurePassed
          ? '逻辑已闭环，可点击单独生成或重试工时'
          : '工时待审查评估：将在闭环审查通过后统一生成'}
      </Text>
      {closurePassed && (
        <Button
          label="AI 评估工时"
          variant="secondary"
          size="sm"
          isLoading={isPending}
          isDisabled={isLocked || isPending}
          onClick={onEstimate}
        />
      )}
    </HStack>
  )
}
