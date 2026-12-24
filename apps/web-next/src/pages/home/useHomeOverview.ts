import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { listStartupSolutions } from '../../api/batch1'
import {
  getProject,
  getQuestionSummary,
  listProjects,
  pendingCandidateReviews,
} from '../../api/client'
import { ESTIMATE_ROLES } from '../projects/projectMeta'
import {
  isActiveCommStage,
  isReviewStage,
  type RecentFilter,
} from './homeHelpers'

export function useHomeOverview({
  userId,
  allowCreate,
  allowReviewCandidates,
  recentFilter,
}: {
  userId: string
  allowCreate: boolean
  allowReviewCandidates: boolean
  recentFilter: RecentFilter
}) {
  const projects = useQuery({
    queryKey: ['home-projects'],
    queryFn: () =>
      listProjects({ limit: 50, offset: 0, includeArchived: false }),
    staleTime: 15_000,
  })
  // 与侧栏徽标、待审工作台共用同一队列缓存，避免三处计数不一致。
  const candidates = useQuery({
    ...pendingCandidateReviews(userId),
    enabled: allowReviewCandidates,
    staleTime: 15_000,
  })
  const questionSummary = useQuery({
    queryKey: ['home-questions'],
    queryFn: getQuestionSummary,
    staleTime: 15_000,
  })
  const startupSolutions = useQuery({
    queryKey: ['startup-solutions'],
    queryFn: listStartupSolutions,
    enabled: allowCreate,
    staleTime: 30_000,
  })

  const rows = projects.data?.items ?? []
  const counts = projects.data?.counts ?? {}
  const pendingCandidates = candidates.data?.total ?? 0
  const pendingReviewProjects = useMemo(
    () => rows.filter((row) => isReviewStage(row.stage)),
    [rows],
  )
  const pendingReviewTotal = (counts.review ?? 0) + (counts.pending_review ?? 0)
  const recentIncluded = rows.reduce((sum, row) => sum + row.included_count, 0)
  const recentStandard = rows.reduce((sum, row) => sum + row.standard_count, 0)
  const meaningful = rows.filter((row) => row.requirement_count > 0)
  const focusRows = meaningful.length ? meaningful : rows

  const filteredRecentPool = useMemo(() => {
    if (recentFilter === 'active_comm') {
      return focusRows.filter((row) => isActiveCommStage(row.stage))
    }
    if (recentFilter === 'review_locked') {
      return focusRows.filter(
        (row) => isReviewStage(row.stage) || row.stage === 'approved',
      )
    }
    return focusRows
  }, [focusRows, recentFilter])

  const featured =
    filteredRecentPool.find((row) => isReviewStage(row.stage)) ??
    filteredRecentPool.find((row) => isActiveCommStage(row.stage)) ??
    filteredRecentPool[0]
  const others = (
    featured
      ? filteredRecentPool.filter((row) => row.id !== featured.id)
      : filteredRecentPool
  ).slice(0, 4)

  const reviewProject = pendingReviewProjects[0]
  const confirmProject = rows.find(
    (row) => questionSummary.data?.by_project?.[row.id],
  )
  const agentProject = focusRows.find((row) => isActiveCommStage(row.stage))

  const featuredDetail = useQuery({
    queryKey: ['home-featured-detail', featured?.id],
    queryFn: () => getProject(featured!.id),
    enabled: Boolean(featured?.id),
    staleTime: 30_000,
  })
  const roleTotals = featuredDetail.data?.totals ?? {}
  const roleTotal = ESTIMATE_ROLES.reduce(
    (sum, roleKey) => sum + Number(roleTotals[roleKey] ?? 0),
    0,
  )

  const activeCount = projects.data?.total ?? 0
  const stageCount = (keys: string[]) =>
    keys.reduce((sum, key) => sum + (counts[key] ?? 0), 0)
  const todoVisibleCount = [
    pendingReviewProjects.length > 0,
    confirmProject,
    allowCreate && agentProject,
    allowReviewCandidates && pendingCandidates > 0,
  ].filter(Boolean).length

  return {
    projects,
    candidates,
    questionSummary,
    startupSolutions,
    rows,
    pendingCandidates,
    pendingReviewProjects,
    pendingReviewTotal,
    recentIncluded,
    recentStandard,
    focusRows,
    filteredRecentPool,
    featured,
    others,
    reviewProject,
    confirmProject,
    agentProject,
    roleTotals,
    roleTotal,
    activeCount,
    stageCount,
    todoVisibleCount,
  }
}
