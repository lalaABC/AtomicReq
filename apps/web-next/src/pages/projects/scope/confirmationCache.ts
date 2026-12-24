import type { QueryClient } from '@tanstack/react-query'

export function refreshConfirmationViews(
  cache: QueryClient,
  projectId: string,
) {
  return Promise.all([
    cache.invalidateQueries({ queryKey: ['confirmation', projectId] }),
    cache.invalidateQueries({ queryKey: ['confirmation-state', projectId] }),
    cache.invalidateQueries({ queryKey: ['home-questions'] }),
    cache.invalidateQueries({
      queryKey: ['project', projectId, 'scope-export-preview'],
    }),
    cache.invalidateQueries({ queryKey: ['scope-closure-review', projectId] }),
    cache.invalidateQueries({ queryKey: ['scope-readiness', projectId] }),
  ])
}
