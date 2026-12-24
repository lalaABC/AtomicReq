import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  type AssemblyCandidate,
  type AssemblyRun,
  getAssemblyRun,
  listAssemblyRuns,
  type ProjectDetail,
} from '../../../api/client'
import { PAGE_SIZE } from './constants'

export type AssemblyRuns = {
  runs: AssemblyRun[]
  selectedRun: AssemblyRun | undefined
  selectedRunId: string | null
  setSelectedRunId: (value: string | null) => void
  candidates: AssemblyCandidate[]
  hasMore: boolean
  loadingOlder: boolean
  runsQuery: {
    isPending: boolean
    isSuccess: boolean
    isError: boolean
    isFetching: boolean
    error: unknown
    data: AssemblyRun[] | undefined
    refetch: () => unknown
  }
  selectedRunQuery: {
    isPending: boolean
    isError: boolean
    error: unknown
    refetch: () => unknown
  }
  loadOlder: () => Promise<void>
  resetOlderRuns: () => void
}

export function useAssemblyRuns({
  project,
  setActionError,
}: {
  project: ProjectDetail
  setActionError: (message: string | null) => void
}): AssemblyRuns {
  const [olderRuns, setOlderRuns] = useState<AssemblyRun[]>([])
  const [hasMoreOlder, setHasMoreOlder] = useState(true)
  const [loadingOlder, setLoadingOlder] = useState(false)
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null)

  const runsQuery = useQuery({
    queryKey: ['assembly-runs', project.id],
    queryFn: () => listAssemblyRuns(project.id, PAGE_SIZE, 0),
  })
  const latestRuns = useMemo(() => runsQuery.data ?? [], [runsQuery.data])
  const runs = useMemo(
    () => [...latestRuns, ...olderRuns],
    [latestRuns, olderRuns],
  )
  const selectedRun = runs.find((run) => run.id === selectedRunId) ?? runs[0]
  const hasMore =
    runs.length > 0 &&
    (olderRuns.length === 0 ? latestRuns.length === PAGE_SIZE : hasMoreOlder)
  const activeRunId = selectedRun?.id ?? null
  const selectedRunQuery = useQuery({
    queryKey: ['assembly-run', activeRunId],
    queryFn: () => {
      if (!activeRunId) {
        throw new Error('尚未选择轮次')
      }
      return getAssemblyRun(activeRunId)
    },
    enabled: Boolean(activeRunId),
  })
  const candidates = selectedRunQuery.data?.candidates ?? []

  const loadOlder = async () => {
    if (loadingOlder || !hasMore) return
    setLoadingOlder(true)
    try {
      const page = await listAssemblyRuns(project.id, PAGE_SIZE, runs.length)
      setOlderRuns((previous) => [...previous, ...page])
      setHasMoreOlder(page.length === PAGE_SIZE)
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : '更早记录加载失败',
      )
    } finally {
      setLoadingOlder(false)
    }
  }

  return {
    runs,
    selectedRun,
    selectedRunId,
    setSelectedRunId,
    candidates,
    hasMore,
    loadingOlder,
    runsQuery,
    selectedRunQuery,
    loadOlder,
    resetOlderRuns: () => {
      setOlderRuns([])
      setHasMoreOlder(true)
    },
  }
}
