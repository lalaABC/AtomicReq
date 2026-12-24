import { request } from '../../api/client'
import type { ProjectStage } from './projectMeta'

export type StageFilter = 'active' | ProjectStage

export const STAGE_TABS: Array<{ value: StageFilter; label: string }> = [
  { value: 'active', label: '全部活跃项目' },
  { value: 'lead', label: '需求沟通' },
  { value: 'scoping', label: '方案确认' },
  { value: 'prototyping', label: '原型预览' },
  { value: 'review', label: '待工时评审' },
  { value: 'approved', label: '已批准锁版' },
  { value: 'archived', label: '已归档' },
]

export const PAGE_SIZE_OPTIONS = [20, 50, 100]

export function updateProjectArchiveApi(
  projectId: string,
  archived: boolean,
): Promise<{ id: string; stage: string; status: string }> {
  return request(`/projects/${encodeURIComponent(projectId)}`, {
    method: 'PATCH',
    body: JSON.stringify(
      archived
        ? { stage: 'archived', status: 'archived' }
        : { stage: 'scoping', status: 'active' },
    ),
  })
}

export function isArchivedStage(stage: string): boolean {
  return stage === 'archived' || stage === 'archive'
}
