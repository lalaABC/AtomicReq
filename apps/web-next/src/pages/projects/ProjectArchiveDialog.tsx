import { Button, HStack, Text, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { isArchivedStage } from './projectsPageModel'
import type { useProjectArchiveDialog } from './useProjectArchiveDialog'

type Props = {
  state: ReturnType<typeof useProjectArchiveDialog>
  onClose: () => void
}

export function ProjectArchiveDialog({ state, onClose }: Props) {
  const { archiveTarget, archiveMutation } = state

  return (
    <Dialog
      isOpen={Boolean(archiveTarget)}
      onOpenChange={(open) => {
        if (!open) {
          onClose()
        }
      }}
      purpose="info"
      width="min(32rem, 92vw)"
      padding={4}
    >
      <VStack gap={0}>
        <DialogHeader
          title={
            archiveTarget && isArchivedStage(archiveTarget.stage)
              ? '恢复已归档项目'
              : '归档售前项目'
          }
          subtitle={
            archiveTarget ? `${archiveTarget.code} · ${archiveTarget.name}` : ''
          }
          onOpenChange={(open) => {
            if (!open) {
              onClose()
            }
          }}
        />
        <VStack gap={3} padding={4}>
          {archiveMutation.isError && (
            <Banner
              status="error"
              title="状态更新失败"
              description={
                archiveMutation.error instanceof Error
                  ? archiveMutation.error.message
                  : '请稍后重试'
              }
            />
          )}
          <Text type="body">
            {archiveTarget && isArchivedStage(archiveTarget.stage)
              ? '确认恢复为活跃项目？'
              : '确认归档？可在「已归档」随时恢复。'}
          </Text>
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="ghost"
            onClick={() => {
              onClose()
            }}
          />
          <Button
            label={
              archiveTarget && isArchivedStage(archiveTarget.stage)
                ? '确认恢复'
                : '确认归档'
            }
            variant="primary"
            isLoading={archiveMutation.isPending}
            onClick={() => {
              if (archiveTarget) archiveMutation.mutate(archiveTarget)
            }}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
