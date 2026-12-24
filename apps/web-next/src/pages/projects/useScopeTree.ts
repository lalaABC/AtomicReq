import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import {
  type UpdateProjectRequirementInput,
  updateProjectRequirement,
} from '../../api/batch1'
import type { AssemblyCandidate, ProjectDetail } from '../../api/client'
import { useProjectPages } from './agent-panel/useProjectPages'
import type {
  CustomPageDraft,
  FeatureLayer,
  PageChannel,
} from './pageListModel'
import {
  buildScopeTree,
  type ScopeFeatureRow,
  type ScopeNode,
  type ScopeTreeTotals,
} from './scopeTreeModel'

export const NO_CANDIDATES: readonly AssemblyCandidate[] = []

export type ScopeTreeActions = {
  setPageChannel: (identityKey: string, channel: PageChannel) => void
  togglePagePrototypeInclusion: (pageId: string) => void
  createPage: (draft: CustomPageDraft) => void
  renameCustomPage: (pageId: string, nextName: string) => void
  deleteCustomPage: (pageId: string) => void
  generateProto: () => void
  /** 人工纠偏实现层：本机立即生效，已纳入需求同时写回服务端。 */
  setFeatureLayer: (
    row: ScopeFeatureRow,
    layer: Exclude<FeatureLayer, 'unknown'>,
  ) => void
  /** 人工纠偏所属页面：本机立即生效，已纳入需求同时写回服务端。 */
  setFeaturePage: (row: ScopeFeatureRow, pageName: string) => void
  /** 行内编辑需求字段（名称、描述、模块路径、工时）并刷新项目详情。 */
  updateRequirement: (
    requirementId: string,
    patch: UpdateProjectRequirementInput,
  ) => Promise<void>
  /** 批量更新多个需求后统一刷新一次项目详情，避免合并单元格改名连续重刷。 */
  batchUpdateRequirements: (
    updates: Array<{
      requirementId: string
      patch: UpdateProjectRequirementInput
    }>,
  ) => Promise<void>
}

export type ScopeTree = {
  nodes: ScopeNode[]
  totals: ScopeTreeTotals
  actions: ScopeTreeActions
  correctingId: string | null
  correctionError: string | null
}

function featureKeyOf(row: ScopeFeatureRow): string {
  return row.requirement?.id ?? row.candidate?.id ?? row.rowId
}

/**
 * 统一方案清单树的状态与动作。
 *
 * 人工纠偏（改端 / 改层 / 改页面）先写本机状态让界面立刻响应，已纳入的需求再同步
 * 写回服务端，避免换设备或清缓存后纠偏丢失；草稿还没有需求行，纠偏只留在本机，
 * 因此界面上不对草稿开放纠偏，避免采纳时静默丢掉。
 */
export function useScopeTree({
  project,
  pendingCandidates,
  demoMode = false,
}: {
  project: ProjectDetail
  pendingCandidates?: readonly AssemblyCandidate[] | null
  demoMode?: boolean
}): ScopeTree {
  const pages = useProjectPages(project)
  const queryClient = useQueryClient()
  const pending = pendingCandidates ?? NO_CANDIDATES

  const tree = useMemo(
    () =>
      buildScopeTree({
        project,
        pendingCandidates: pending,
        stored: pages.storedState,
        demoMode,
      }),
    [project, pending, pages.storedState, demoMode],
  )

  const correction = useMutation({
    mutationFn: (input: {
      requirementId: string
      patch: { layer?: 'frontend' | 'backend' | 'both'; page_name?: string }
    }) =>
      updateProjectRequirement(project.id, input.requirementId, input.patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['project', project.id],
      })
    },
  })

  const setFeatureLayer = (
    row: ScopeFeatureRow,
    layer: Exclude<FeatureLayer, 'unknown'>,
  ) => {
    pages.setFeatureLayer(featureKeyOf(row), layer)
    const requirementId = row.requirement?.id
    if (requirementId) correction.mutate({ requirementId, patch: { layer } })
  }

  const setFeaturePage = (row: ScopeFeatureRow, pageName: string) => {
    const trimmed = pageName.trim()
    pages.setFeaturePage(featureKeyOf(row), trimmed)
    const requirementId = row.requirement?.id
    if (requirementId && trimmed) {
      correction.mutate({ requirementId, patch: { page_name: trimmed } })
    }
  }

  const updateRequirement = async (
    requirementId: string,
    patch: UpdateProjectRequirementInput,
  ) => {
    await updateProjectRequirement(project.id, requirementId, patch)
    await queryClient.invalidateQueries({
      queryKey: ['project', project.id],
    })
    if (patch.page_name !== undefined) {
      pages.setFeaturePage(requirementId, '')
    }
  }

  const batchUpdateRequirements = async (
    updates: Array<{
      requirementId: string
      patch: UpdateProjectRequirementInput
    }>,
  ) => {
    if (updates.length === 0) return
    await Promise.all(
      updates.map((item) =>
        updateProjectRequirement(project.id, item.requirementId, item.patch),
      ),
    )
    await queryClient.invalidateQueries({
      queryKey: ['project', project.id],
    })
    for (const item of updates) {
      if (item.patch.page_name !== undefined) {
        pages.setFeaturePage(item.requirementId, '')
      }
    }
  }

  return {
    nodes: tree.nodes,
    totals: tree.totals,
    actions: {
      setPageChannel: pages.setPageChannel,
      togglePagePrototypeInclusion: pages.togglePagePrototypeInclusion,
      createPage: pages.createPage,
      renameCustomPage: pages.renameCustomPage,
      deleteCustomPage: pages.deleteCustomPage,
      generateProto: pages.generateProto,
      setFeatureLayer,
      setFeaturePage,
      updateRequirement,
      batchUpdateRequirements,
    },
    correctingId: correction.isPending
      ? (correction.variables?.requirementId ?? null)
      : null,
    correctionError: correction.isError
      ? correction.error instanceof Error
        ? correction.error.message
        : '纠偏保存失败，请稍后重试'
      : null,
  }
}
