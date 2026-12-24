import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { listProjects } from '../../api/client'
import { STAGE_TABS, type StageFilter } from './projectsPageModel'

export function useProjectListQuery(
  initialQuery: string,
  initialStage: string | undefined,
  reviewQueueMode: boolean,
) {
  const resolvedInitialStage: StageFilter =
    reviewQueueMode || initialStage === 'review'
      ? 'review'
      : initialStage &&
          STAGE_TABS.some((tab) => tab.value === (initialStage as StageFilter))
        ? (initialStage as StageFilter)
        : 'active'
  const [stageFilter, setStageFilter] =
    useState<StageFilter>(resolvedInitialStage)
  const [keyword, setKeyword] = useState(initialQuery)
  const [debouncedKeyword, setDebouncedKeyword] = useState(initialQuery.trim())
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedKeyword(keyword.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [keyword])

  const projects = useQuery({
    queryKey: [
      'projects',
      'list',
      stageFilter,
      debouncedKeyword,
      page,
      pageSize,
    ],
    queryFn: () =>
      listProjects({
        q: debouncedKeyword || undefined,
        stage: stageFilter === 'active' ? undefined : stageFilter,
        limit: pageSize,
        offset: (page - 1) * pageSize,
        includeArchived: stageFilter === 'archived',
      }),
    placeholderData: (previous) => previous,
    staleTime: 15_000,
  })

  const clearFilters = () => {
    setStageFilter('active')
    setKeyword('')
    setPage(1)
  }

  return {
    stageFilter,
    setStageFilter,
    keyword,
    setKeyword,
    page,
    setPage,
    pageSize,
    setPageSize,
    projects,
    clearFilters,
  }
}
