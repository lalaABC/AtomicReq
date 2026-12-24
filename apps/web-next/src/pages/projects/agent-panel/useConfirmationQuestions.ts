import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import { type ProjectDetail, request } from '../../../api/client'
import { refreshConfirmationViews } from '../scope/confirmationCache'
import type { ConfirmationQuestionState } from './constants'
import { buildQuestionAnswerBody } from './questionCards'

export type ConfirmationQuestions = {
  data: ConfirmationQuestionState[]
  questionStateMap: Map<string, ConfirmationQuestionState>
  pendingConfirmCount: number
  quickAnswer: (runId: string, index: number, answer: string) => Promise<void>
  quickAnswerPending: boolean
}

const EMPTY_CONFIRMATIONS: ConfirmationQuestionState[] = []

export function useConfirmationQuestions({
  project,
}: {
  project: ProjectDetail
}): ConfirmationQuestions {
  const queryClient = useQueryClient()

  const confirmationQuery = useQuery({
    queryKey: ['confirmation', project.id],
    queryFn: () =>
      request<ConfirmationQuestionState[]>(
        `/projects/${project.id}/confirmation-questions`,
      ),
  })

  const data = confirmationQuery.data ?? EMPTY_CONFIRMATIONS
  // Map 身份只在确认题数据变化时更新，消息项 memo 依赖它保持稳定
  const questionStateMap = useMemo(
    () => new Map(data.map((item) => [`${item.run_id}/${item.index}`, item])),
    [data],
  )

  const quickAnswerMutation = useMutation({
    mutationFn: ({
      runId,
      index,
      answer,
    }: {
      runId: string
      index: number
      answer: string | null
    }) =>
      request(
        `/projects/${project.id}/confirmation-questions/${runId}/${index}`,
        {
          method: 'PATCH',
          body: JSON.stringify(buildQuestionAnswerBody(answer)),
        },
      ),
    // 乐观写入：点击即当作已答（右栏和消息内题卡同时前进）；失败整体回滚。
    onMutate: async ({ runId, index, answer }) => {
      const queryKey = ['confirmation', project.id]
      await queryClient.cancelQueries({ queryKey })
      const previous =
        queryClient.getQueryData<ConfirmationQuestionState[]>(queryKey)
      if (previous) {
        queryClient.setQueryData<ConfirmationQuestionState[]>(
          queryKey,
          previous.map((item) =>
            item.run_id === runId && item.index === index
              ? {
                  ...item,
                  required: false,
                  answer: answer ?? item.answer,
                }
              : item,
          ),
        )
      }
      return { previous }
    },
    onError: (_error, _variables, context) => {
      if (context?.previous) {
        queryClient.setQueryData(['confirmation', project.id], context.previous)
      }
    },
    onSuccess: async () => {
      await refreshConfirmationViews(queryClient, project.id)
    },
  })

  const pendingConfirmCount = Array.from(questionStateMap.values()).filter(
    (item) => item.required && !item.answer,
  ).length

  return {
    data,
    questionStateMap,
    pendingConfirmCount,
    quickAnswer: async (runId, index, answer) => {
      await quickAnswerMutation.mutateAsync({ runId, index, answer })
    },
    quickAnswerPending: quickAnswerMutation.isPending,
  }
}
