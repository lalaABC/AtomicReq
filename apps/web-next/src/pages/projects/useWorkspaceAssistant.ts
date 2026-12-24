import type { ChatComposerInputHandle } from '@astryxdesign/core/Chat'
import { type QueryClient, useQuery } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { listProjectMemory, type ProjectDetail } from '../../api/client'
import { agentReviewQueueKey } from '../../api/queryKeys'
import { useAssemblyRuns } from './agent-panel/useAssemblyRuns'
import { useCandidateReview } from './agent-panel/useCandidateReview'
import { useChatComposer } from './agent-panel/useChatComposer'
import { useConfirmationQuestions } from './agent-panel/useConfirmationQuestions'
import { useProjectRequirements } from './agent-panel/useProjectRequirements'

/** 工作台左栏对话/候选/追问与项目记忆的数据与状态。 */
export function useWorkspaceAssistant({
  project,
  userId,
  queryClient,
  setActionError,
}: {
  project: ProjectDetail
  userId: string
  queryClient: QueryClient
  setActionError: (message: string | null) => void
}) {
  // —— 对话/候选/追问状态提升到工作台层：左栏与右侧清单共用同一份真实状态。——
  const composerInputRef = useRef<ChatComposerInputHandle | null>(null)
  const runs = useAssemblyRuns({ project, setActionError })
  const composer = useChatComposer({
    project,
    userId,
    setActionError,
    composerInputRef,
    runsQuery: runs.runsQuery,
    onRunSubmitted: (runId) => {
      runs.resetOlderRuns()
      runs.setSelectedRunId(runId)
      void queryClient.invalidateQueries({
        queryKey: agentReviewQueueKey(project.id),
      })
      void queryClient.invalidateQueries({
        queryKey: ['project-flows', project.id],
      })
    },
  })
  const confirmation = useConfirmationQuestions({ project })
  // 顶栏「项目记忆」徽标数据：生效条数 + 待确认 AI 提议数（红点）。
  const memorySummaryQuery = useQuery({
    queryKey: ['project-memory', project.id, 'summary'],
    queryFn: () => listProjectMemory(project.id, { status: 'all' }),
    select: (data) => data.stats,
  })
  const activeMemoryCount = memorySummaryQuery.data?.total_active ?? 0
  const pendingMemoryCount = memorySummaryQuery.data?.pending_count ?? 0
  const [memoryDrawerOpen, setMemoryDrawerOpen] = useState(false)
  const requirements = useProjectRequirements({
    project,
    setActionError,
    onRequirementAdded: () => undefined,
  })
  const review = useCandidateReview({
    project,
    includedRequirements: requirements.includedRequirements,
    selectedRunId: runs.selectedRun?.id ?? null,
    setActionError,
  })

  return {
    composerInputRef,
    runs,
    composer,
    confirmation,
    activeMemoryCount,
    pendingMemoryCount,
    memoryDrawerOpen,
    setMemoryDrawerOpen,
    requirements,
    review,
  }
}
