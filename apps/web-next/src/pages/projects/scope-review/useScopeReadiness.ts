import { useQuery } from '@tanstack/react-query'
import { fetchScopeReadiness } from '../../../api/scopeReadiness'

export function useScopeReadiness(projectId: string, enabled = true) {
  return useQuery({
    queryKey: ['scope-readiness', projectId],
    queryFn: ({ signal }) => fetchScopeReadiness(projectId, signal),
    enabled,
    staleTime: 0,
    refetchOnMount: 'always',
  })
}
