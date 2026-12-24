import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import type { ProjectListItem } from '../../api/client'
import { isArchivedStage, updateProjectArchiveApi } from './projectsPageModel'

export function useProjectArchiveDialog(
  setNotice: (notice: string | null) => void,
) {
  const queryClient = useQueryClient()
  const [archiveTarget, setArchiveTarget] = useState<ProjectListItem | null>(
    null,
  )

  const archiveMutation = useMutation({
    mutationFn: (target: ProjectListItem) =>
      updateProjectArchiveApi(target.id, !isArchivedStage(target.stage)),
    onSuccess: async (_res, target) => {
      const wasArchived = isArchivedStage(target.stage)
      setArchiveTarget(null)
      setNotice(
        wasArchived
          ? `已恢复项目「${target.name}」至活跃状态`
          : `已归档项目「${target.name}」，可在「已归档」标签页随时查看或恢复`,
      )
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['projects'] }),
        queryClient.invalidateQueries({ queryKey: ['home-projects'] }),
      ])
    },
  })

  return { archiveTarget, setArchiveTarget, archiveMutation }
}
