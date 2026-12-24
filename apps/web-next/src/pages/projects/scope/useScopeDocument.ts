import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  type ExportAudience,
  fetchScopeExportPreview,
  type GenerationRequest,
  generateScopeDocument,
} from './scopeApi'

export function useScopeDocument(
  projectId: string,
  audience: ExportAudience,
  demoMode: boolean,
) {
  const cache = useQueryClient()
  const [versionId, setVersionId] = useState<string>()
  const prefix = ['project', projectId, 'scope-export-preview']
  const query = useQuery({
    queryKey: [...prefix, audience, versionId ?? 'latest'],
    queryFn: () => fetchScopeExportPreview(projectId, audience, versionId),
    staleTime: 0,
    refetchOnMount: 'always',
    refetchInterval: ({ state }) =>
      !versionId && state.data?.generation.status === 'generating'
        ? 2500
        : false,
  })
  const generation = useMutation({
    mutationFn: (input: GenerationRequest) =>
      generateScopeDocument(projectId, input),
    onSettled: () =>
      Promise.all([
        cache.invalidateQueries({ queryKey: prefix }),
        cache.invalidateQueries({ queryKey: ['project-artifacts', projectId] }),
      ]),
  })
  const preview = query.data
  const current =
    !versionId &&
    !generation.isPending &&
    !query.isError &&
    !query.isFetching &&
    preview?.generation.status === 'ready'
  const canShare = current && Boolean(preview?.views.document?.copy_text)
  const selectVersion = (id?: string) => {
    generation.reset()
    setVersionId(id)
  }
  return {
    query,
    preview,
    generation,
    versionId,
    selectVersion,
    canShare,
    demoMode,
  }
}

export type ScopeDocumentState = ReturnType<typeof useScopeDocument>
