import { useQueryClient } from '@tanstack/react-query'
import {
  type UpdateProjectRequirementInput,
  updateProjectRequirement,
} from '../../api/batch1'
import {
  createGreenfieldRequirement,
  type ProjectDetail,
  type ProjectRequirement,
} from '../../api/client'
import { projectKey } from '../../api/queryKeys'
import { replaceModuleL1Path, replaceModuleL2Block } from './scopeExcelModel'
import type {
  EditingState,
  MindmapTreeActions,
} from './scopeMindmapCanvasShared'
import {
  buildCreatedModulePath,
  channelToCreateTarget,
  type MindmapMode,
} from './scopeMindmapModel'

type UseMindmapCommitParams = {
  project: ProjectDetail
  mode: MindmapMode
  treeActions?: MindmapTreeActions
  selectedNodeIdRef: { current: string }
  onSelectedNodeIdChange: (id: string) => void
}

/** 把行内编辑器提交的新增 / 重命名落库，并同步 React Query 项目缓存。 */
export function useMindmapCommit({
  project,
  mode,
  treeActions,
  selectedNodeIdRef,
  onSelectedNodeIdChange,
}: UseMindmapCommitParams) {
  const queryClient = useQueryClient()

  const focusNodeId = (nextId: string) => {
    selectedNodeIdRef.current = nextId
    onSelectedNodeIdChange(nextId)
  }

  const syncProjectQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: projectKey(project.id) }),
      queryClient.invalidateQueries({ queryKey: ['projects'] }),
      queryClient.invalidateQueries({
        queryKey: ['scope-closure-review', project.id],
      }),
      queryClient.invalidateQueries({
        queryKey: ['scope-readiness', project.id],
      }),
    ])
  }

  const batchPatchRequirements = async (
    updates: Array<{
      requirementId: string
      patch: UpdateProjectRequirementInput
    }>,
  ) => {
    if (updates.length === 0) return
    if (treeActions) {
      await treeActions.batchUpdateRequirements(updates)
      await queryClient.invalidateQueries({ queryKey: ['projects'] })
      return
    }
    await Promise.all(
      updates.map((item) =>
        updateProjectRequirement(project.id, item.requirementId, item.patch),
      ),
    )
    await syncProjectQueries()
  }

  const commitCreate = async (
    activeEditing: Extract<EditingState, { mode: 'create' }>,
    trimmed: string,
  ) => {
    if (activeEditing.createKind === 'page' && treeActions) {
      const ch =
        activeEditing.channel && activeEditing.channel !== 'backend'
          ? activeEditing.channel
          : 'admin'
      const moduleName = activeEditing.useInputAsModule
        ? trimmed
        : activeEditing.moduleName || '核心业务模块'
      const customId = `custom_page_${Date.now()}`
      treeActions.createPage({
        id: customId,
        name: trimmed,
        channel: ch,
        module: moduleName,
      })
      focusNodeId(
        mode === 'page'
          ? `ch:${ch}::page:${customId}`
          : `mod:${moduleName}::page:${ch}::${customId}`,
      )
      return
    }

    const { terminal, layer } = channelToCreateTarget(activeEditing.channel)
    const customModulePath = buildCreatedModulePath(
      activeEditing.moduleName,
      activeEditing.blockName,
    )
    const pageName =
      layer === 'backend' ? undefined : activeEditing.pageName || undefined

    // 工时由 AI 异步补齐，新增时不传默认假工时，避免非管理员角色触发 403 拦截。
    const created = await createGreenfieldRequirement(project.id, {
      code: `GF-${Date.now().toString().slice(-6)}`,
      name: trimmed,
      custom_module_path: customModulePath,
      page_name: pageName,
      terminal,
      layer,
      priority: 'P1',
    })

    const optimisticReq: ProjectRequirement = {
      id: created.id,
      code: created.code,
      name: created.name,
      atom_id: null,
      atom_code: null,
      atom_name: null,
      module_path: null,
      atom_version_id: null,
      semver: null,
      origin: 'greenfield',
      custom_module_path: customModulePath ?? null,
      description: created.description ?? null,
      derived_variant_id: null,
      variant_config: {},
      status: created.status || 'included',
      priority: 'P1',
      role: null,
      terminal: terminal ?? null,
      project_rules: [],
      customer_scope: [],
      customer_name: created.name,
      exclusions: [],
      estimate: created.estimate ?? {},
      estimate_total: Number(
        (created as { estimate_total?: number }).estimate_total ?? 0,
      ),
      auto_added: false,
      source: 'manual',
      layer: layer ?? 'frontend',
      page_name: pageName ?? null,
      backend_dependencies: [],
      acceptance_overrides: [],
    }

    // 立即同步写回项目缓存，避免切回功能清单表格瞬间还未完成 refetch 导致看不到新行。
    queryClient.setQueryData<ProjectDetail>(projectKey(project.id), (prev) => {
      if (!prev) return prev
      if (prev.requirements.some((r) => r.id === created.id)) return prev
      const nextReqs = [...prev.requirements, optimisticReq]
      return {
        ...prev,
        requirements: nextReqs,
        requirement_count: prev.requirement_count + 1,
        included_count: prev.included_count + 1,
      }
    })

    focusNodeId(`feat:req:${created.id}`)
    await syncProjectQueries()
  }

  const commitRename = async (
    activeEditing: Extract<EditingState, { mode: 'rename' }>,
    trimmed: string,
  ) => {
    if (
      activeEditing.targetKind === 'module' ||
      activeEditing.targetKind === 'backendModule'
    ) {
      await batchPatchRequirements(
        activeEditing.affectedRequirements.map((req) => ({
          requirementId: req.id,
          patch: {
            custom_module_path: replaceModuleL1Path(
              req.custom_module_path || req.module_path,
              trimmed,
            ),
          },
        })),
      )
      focusNodeId(
        activeEditing.targetKind === 'backendModule' && activeEditing.channel
          ? `ch:${activeEditing.channel}::bmod:${trimmed}`
          : `mod:${trimmed}`,
      )
      return
    }

    if (activeEditing.targetKind === 'block') {
      await batchPatchRequirements(
        activeEditing.affectedRequirements.map((req) => ({
          requirementId: req.id,
          patch: {
            custom_module_path: replaceModuleL2Block(
              req.custom_module_path || req.module_path,
              activeEditing.moduleName ?? '核心业务模块',
              trimmed,
            ),
          },
        })),
      )
      focusNodeId(
        activeEditing.targetNodeId.replace(
          `::blk:${activeEditing.originalName}`,
          `::blk:${trimmed}`,
        ),
      )
      return
    }

    if (activeEditing.targetKind === 'page') {
      if (activeEditing.pageInfo?.isCustom && treeActions) {
        treeActions.renameCustomPage(activeEditing.pageInfo.id, trimmed)
      }
      await batchPatchRequirements(
        activeEditing.affectedRequirements.map((req) => ({
          requirementId: req.id,
          patch: { page_name: trimmed },
        })),
      )
      const ch = activeEditing.channel ?? 'admin'
      const pageKey = activeEditing.pageInfo?.identityKey ?? trimmed
      const mod = activeEditing.moduleName || '核心业务模块'
      focusNodeId(
        mode === 'page'
          ? `ch:${ch}::page:${pageKey}`
          : `mod:${mod}::page:${ch}::${pageKey}`,
      )
      return
    }

    if (activeEditing.requirement) {
      if (treeActions) {
        await treeActions.updateRequirement(activeEditing.requirement.id, {
          name: trimmed,
        })
        await queryClient.invalidateQueries({ queryKey: ['projects'] })
      } else {
        await updateProjectRequirement(
          project.id,
          activeEditing.requirement.id,
          { name: trimmed },
        )
        await syncProjectQueries()
      }
      focusNodeId(`feat:req:${activeEditing.requirement.id}`)
    }
  }

  return { commitCreate, commitRename }
}
