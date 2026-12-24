import { VStack } from '@astryxdesign/core'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import type { ProjectDetail } from '../../api/client'
import { ConfirmationPanel } from './ConfirmationPanel'

/**
 * 顶栏「待确认 N」抽屉：复用工作台同一个 ConfirmationPanel，
 * 不另造一套问答卡，避免两处口径漂移。
 */
export function ProjectConfirmationDrawer({
  project,
  isOpen,
  onOpenChange,
}: {
  project: ProjectDetail
  isOpen: boolean
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Drawer
      label="客户确认话术"
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      width="min(42rem, 96vw)"
      padding={0}
    >
      <VStack gap={0}>
        <DrawerHeader
          title="客户确认话术（待确认项）"
          subtitle="复制话术向客户确认，或按行业常规默认收起"
          onOpenChange={onOpenChange}
        />
        <VStack gap={3} padding={4} isScrollable>
          <ConfirmationPanel project={project} />
        </VStack>
      </VStack>
    </Drawer>
  )
}
