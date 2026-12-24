import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  bindSolutionModule,
  deleteIndustrySolution,
  type IndustrySolutionDetail,
  request,
  unbindSolutionModule,
  updateSolutionDisabledAtoms,
} from '../../api/client'
import { formatDays, formatHours } from './solutionsShared'

export function useSolutionMutations(params: {
  activeSolutionId: string | null
  boundModuleCount: number
  selectedSolutionId: string | null
  setSelectedSolutionId: (value: string | null) => void
  setBindOpen: (value: boolean) => void
  setBindVariantId: (value: string) => void
  setNotice: (value: string | null) => void
  setActionError: (value: string | null) => void
}) {
  const {
    activeSolutionId,
    boundModuleCount,
    selectedSolutionId,
    setSelectedSolutionId,
    setBindOpen,
    setBindVariantId,
    setNotice,
    setActionError,
  } = params
  const queryClient = useQueryClient()

  const deleteSolutionMutation = useMutation({
    mutationFn: (solutionId: string) => deleteIndustrySolution(solutionId),
    onSuccess: async (_res, deletedId) => {
      if (selectedSolutionId === deletedId) setSelectedSolutionId(null)
      setNotice('已删除行业方案')
      setActionError(null)
      queryClient.removeQueries({ queryKey: ['industry-solution', deletedId] })
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
      await queryClient.invalidateQueries({
        queryKey: ['module-variant-lineage'],
      })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '删除行业方案失败')
    },
  })

  const bindMutation = useMutation({
    mutationFn: (moduleVariantId: string) =>
      bindSolutionModule(
        activeSolutionId as string,
        moduleVariantId,
        boundModuleCount + 1,
      ),
    onSuccess: async (updated) => {
      setBindOpen(false)
      setBindVariantId('')
      setNotice(
        `已为方案 ${updated.code} 装配模块变体，当前有效总工时 ${formatHours(updated.total_hours)}（${formatDays(updated.total_days)}）`,
      )
      setActionError(null)
      queryClient.setQueryData(['industry-solution', updated.id], updated)
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
      await queryClient.invalidateQueries({
        queryKey: ['module-variant-lineage'],
      })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '装配模块变体失败')
    },
  })

  const unbindMutation = useMutation({
    mutationFn: (moduleVariantId: string) =>
      unbindSolutionModule(activeSolutionId as string, moduleVariantId),
    onSuccess: async (updated) => {
      setNotice(
        `已从方案 ${updated.code} 解绑模块变体，当前有效总工时 ${formatHours(updated.total_hours)}`,
      )
      setActionError(null)
      queryClient.setQueryData(['industry-solution', updated.id], updated)
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
      await queryClient.invalidateQueries({
        queryKey: ['module-variant-lineage'],
      })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '解绑模块变体失败')
    },
  })

  const toggleAtomMutation = useMutation({
    mutationFn: (params: { atomCode: string; disabled: boolean }) =>
      updateSolutionDisabledAtoms(activeSolutionId as string, {
        atom_code: params.atomCode,
        disabled: params.disabled,
      }),
    onSuccess: async (updated, vars) => {
      setNotice(
        `方案 ${updated.code} 已${vars.disabled ? '关闭' : '启用'}可选功能 ${vars.atomCode}，有效总工时已重算为 ${formatHours(updated.total_hours)}（${formatDays(updated.total_days)}）`,
      )
      setActionError(null)
      queryClient.setQueryData(['industry-solution', updated.id], updated)
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
    },
    onError: (err) => {
      setActionError(
        err instanceof Error ? err.message : '切换方案可选功能失败',
      )
    },
  })

  const updateRuleFlowMutation = useMutation({
    mutationFn: (params: {
      ruleIds: string[]
      flowIds: string[]
      label: string
    }) =>
      request<IndustrySolutionDetail>(
        `/industry-solutions/${encodeURIComponent(activeSolutionId as string)}`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            rule_ids: params.ruleIds,
            flow_ids: params.flowIds,
          }),
        },
      ),
    onSuccess: async (updated, vars) => {
      setNotice(`方案 ${updated.code} 已更新挂载配置：${vars.label}`)
      setActionError(null)
      queryClient.setQueryData(['industry-solution', updated.id], updated)
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
    },
    onError: (err) => {
      setActionError(
        err instanceof Error ? err.message : '保存关联业务规则与业务流程失败',
      )
    },
  })

  return {
    deleteSolutionMutation,
    bindMutation,
    unbindMutation,
    toggleAtomMutation,
    updateRuleFlowMutation,
  }
}
