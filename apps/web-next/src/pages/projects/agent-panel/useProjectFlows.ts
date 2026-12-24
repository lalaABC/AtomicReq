import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  confirmProjectFlow,
  createProjectFlow,
  deleteProjectFlow,
  listProjectFlows,
  type ProjectFlowItem,
  type ProjectFlowStep,
} from '../../../api/client'

export type ProjectFlows = {
  flows: ProjectFlowItem[]
  isPending: boolean
  isError: boolean
  errorMessage: string
  saving: boolean
  createFlow: (payload: {
    title: string
    steps: ProjectFlowStep[]
    related_requirement_codes?: string[]
  }) => Promise<void>
  confirmFlow: (flowId: string) => Promise<void>
  deleteFlow: (flowId: string) => Promise<void>
  refetch: () => void
}

/** 项目级流程：AI 落草稿，人工确认后才生效；刷新页面后仍在。 */
export function useProjectFlows({
  projectId,
  setActionError,
}: {
  projectId: string
  setActionError: (message: string | null) => void
}): ProjectFlows {
  const queryClient = useQueryClient()
  const queryKey = ['project-flows', projectId]
  const flowsQuery = useQuery({
    queryKey,
    queryFn: () => listProjectFlows(projectId),
  })

  const invalidate = async () => {
    await queryClient.invalidateQueries({ queryKey })
  }

  const createMutation = useMutation({
    mutationFn: (payload: {
      title: string
      steps: ProjectFlowStep[]
      related_requirement_codes?: string[]
    }) => createProjectFlow(projectId, payload),
    onMutate: () => setActionError(null),
    onSuccess: invalidate,
    onError: (error) =>
      setActionError(error instanceof Error ? error.message : '流程保存失败'),
  })

  const confirmMutation = useMutation({
    mutationFn: (flowId: string) => confirmProjectFlow(projectId, flowId),
    onMutate: () => setActionError(null),
    onSuccess: invalidate,
    onError: (error) =>
      setActionError(error instanceof Error ? error.message : '流程确认失败'),
  })

  const deleteMutation = useMutation({
    mutationFn: (flowId: string) => deleteProjectFlow(projectId, flowId),
    onMutate: () => setActionError(null),
    onSuccess: invalidate,
    onError: (error) =>
      setActionError(error instanceof Error ? error.message : '流程删除失败'),
  })

  return {
    flows: flowsQuery.data ?? [],
    isPending: flowsQuery.isPending,
    isError: flowsQuery.isError,
    errorMessage:
      flowsQuery.error instanceof Error
        ? flowsQuery.error.message
        : '请稍后重试',
    saving:
      createMutation.isPending ||
      confirmMutation.isPending ||
      deleteMutation.isPending,
    createFlow: async (payload) => {
      await createMutation.mutateAsync(payload)
    },
    confirmFlow: async (flowId) => {
      await confirmMutation.mutateAsync(flowId)
    },
    deleteFlow: async (flowId) => {
      await deleteMutation.mutateAsync(flowId)
    },
    refetch: () => {
      void flowsQuery.refetch()
    },
  }
}
