import { Button, Divider, HStack, Spinner, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Selector } from '@astryxdesign/core/Selector'
import type { ModuleVariantSummary } from '../../api/client'
import { formatHours } from './solutionsShared'
import type { useSolutionMutations } from './useSolutionMutations'

export function BindModuleDialog(props: {
  bindOpen: boolean
  setBindOpen: (value: boolean) => void
  bindVariantId: string
  setBindVariantId: (value: string) => void
  moduleVariantsQuery: { isPending: boolean }
  availableVariants: ModuleVariantSummary[]
  bindMutation: ReturnType<typeof useSolutionMutations>['bindMutation']
}) {
  const {
    bindOpen,
    setBindOpen,
    bindVariantId,
    setBindVariantId,
    moduleVariantsQuery,
    availableVariants,
    bindMutation,
  } = props

  return (
    <Dialog
      isOpen={bindOpen}
      onOpenChange={setBindOpen}
      purpose="info"
      width="min(40rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title="装配功能模块变体"
          subtitle="从模块库选择变体加入本方案"
          onOpenChange={setBindOpen}
        />
        <VStack gap={3} padding={4}>
          {moduleVariantsQuery.isPending ? (
            <HStack hAlign="center" padding={4}>
              <Spinner label="正在加载可用模块变体…" />
            </HStack>
          ) : availableVariants.length === 0 ? (
            <Banner
              status="info"
              title="没有更多可装配的模块变体"
              description="已全部装配，或先去模块库新建"
            />
          ) : (
            <Selector
              label="选择功能模块变体"
              value={bindVariantId}
              onChange={setBindVariantId}
              options={availableVariants.map((variant) => ({
                value: variant.id,
                label: `${variant.code} · ${variant.name}（${variant.item_count} 项 / ${formatHours(variant.total_hours)}）`,
              }))}
            />
          )}
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setBindOpen(false)}
          />
          <Button
            label="确认装配"
            variant="primary"
            isLoading={bindMutation.isPending}
            isDisabled={!bindVariantId}
            onClick={() => bindMutation.mutate(bindVariantId)}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
