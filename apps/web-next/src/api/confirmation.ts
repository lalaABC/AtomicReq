import { useQuery } from '@tanstack/react-query'
import { request } from './http'

export type ConfirmationQuestionOption = {
  label: string
  value: string
  impact?: string | null
}

export type ConfirmationQuestionKind =
  | 'single'
  | 'multi'
  | 'endpoints'
  | 'tech_stack'
  | 'confirm'
  | 'number'
  | 'text'
  | 'fields'
  | 'table'

export type ConfirmationQuestionField = {
  label: string
  value?: string
}

export type ConfirmationQuestionState = {
  run_id: string
  index: number
  question: string
  why?: string | null
  options?: ConfirmationQuestionOption[]
  kind?: ConfirmationQuestionKind | null
  answer: string | null
  required: boolean
  unit?: string
  columns?: string[]
  rows?: string[][]
  fields?: ConfirmationQuestionField[]
}

type ConfirmationState = {
  questions: ConfirmationQuestionState[]
  unresolved_count: number | null
  first_unresolved: Pick<ConfirmationQuestionState, 'run_id' | 'index'> | null
  confirmation_evidence: 'recorded' | 'missing' | 'unknown'
  recovery_action?: 'reopen_revision' | 'reject_for_revision'
  live_unresolved_count?: number
}

export function useConfirmationState(projectId: string) {
  return useQuery({
    // 与数组口径的 ['confirmation', projectId] 分开：同一 key 下数据形状必须唯一
    queryKey: ['confirmation-state', projectId],
    queryFn: () =>
      request<ConfirmationState>(
        `/projects/${projectId}/confirmation-questions/state`,
      ),
  })
}
