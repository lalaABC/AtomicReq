import { VStack } from '@astryxdesign/core'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import type { ProjectDetail } from '../../api/client'
import { ProjectMemoryPanel } from './ProjectMemoryPanel'

/**
 * 顶栏「项目记忆」抽屉：复用工作台同一个 ProjectMemoryPanel，
 * 避免两处口径漂移；锁版项目内所有写操作禁用。
 */
export function ProjectMemoryDrawer({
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
      label="项目记忆"
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      width="min(56rem, 96vw)"
      padding={0}
    >
      <VStack gap={0}>
        <DrawerHeader
          title="项目记忆（范围红线 · 决策 · 豁免）"
          subtitle="项目唯一的事实与范围红线账本：AI 装配、原型、估时与质检都严守这里的口径"
          onOpenChange={onOpenChange}
        />
        <VStack gap={3} padding={4} isScrollable>
          <ProjectMemoryPanel
            projectId={project.id}
            revisionLocked={project.revision_locked}
          />
        </VStack>
      </VStack>
    </Drawer>
  )
}
