import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  getProjectPrototype,
  listProjectPrototypes,
  listPrototypeAnnotations,
  listPrototypeRuns,
  type ProjectDetail,
  type ProjectPrototype,
} from '../../api/client'
import { getAiConfig } from '../../api/governanceAi'
import {
  fetchPrototypeZipBlob,
  type PendingGenerateAction,
  type PendingReviseAction,
} from './projectPrototypeModel'
import { useScopeReadiness } from './scope-review/useScopeReadiness'

export function usePrototypePanelCore(
  project: ProjectDetail,
  demoMode: boolean,
) {
  const cache = useQueryClient()
  const refreshDocument = useCallback(() => {
    void cache.invalidateQueries({
      queryKey: ['project', project.id, 'scope-export-preview'],
    })
  }, [cache, project.id])
  const prototypes = useQuery({
    queryKey: ['project-prototypes', project.id],
    queryFn: () => listProjectPrototypes(project.id),
  })
  const aiConfigQuery = useQuery({
    queryKey: ['ai-config'],
    queryFn: getAiConfig,
    staleTime: 60_000,
    enabled: !demoMode,
  })
  const readinessQuery = useScopeReadiness(project.id, !demoMode)
  const scopeReady = demoMode || Boolean(readinessQuery.data?.ready)
  const [prototype, setPrototype] = useState<ProjectPrototype | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lockBlockedMessage, setLockBlockedMessage] = useState<string | null>(
    null,
  )
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [lockingPageId, setLockingPageId] = useState<string | null>(null)

  // 抽屉与弹窗状态（默认收起，舞台最大化）
  const [drawerTab, setDrawerTab] = useState<
    'annotations' | 'revise' | 'generate' | null
  >(null)
  const [emptyPlannerOpen, setEmptyPlannerOpen] = useState(false)
  const [directFromPagesHighlight, setDirectFromPagesHighlight] =
    useState(false)
  const [zipDialogOpen, setZipDialogOpen] = useState(false)
  const [pendingGenerate, setPendingGenerate] =
    useState<PendingGenerateAction | null>(null)
  const [pendingRevise, setPendingRevise] =
    useState<PendingReviseAction | null>(null)
  const [downloadingZip, setDownloadingZip] = useState(false)

  const activePrototype = prototype ?? prototypes.data?.items[0] ?? null
  const detailQuery = useQuery({
    queryKey: ['prototype-detail', activePrototype?.id],
    queryFn: () => getProjectPrototype(activePrototype?.id ?? ''),
    enabled: Boolean(activePrototype),
  })

  const annotationsQuery = useQuery({
    queryKey: ['prototype-annotations', activePrototype?.id],
    queryFn: () => listPrototypeAnnotations(activePrototype?.id ?? ''),
    enabled: Boolean(activePrototype),
  })

  const runsQuery = useQuery({
    queryKey: ['prototype-runs', activePrototype?.id],
    queryFn: () => listPrototypeRuns(activePrototype?.id ?? '', 5),
    enabled: Boolean(activePrototype),
    refetchInterval: (query) => {
      if (busy) return false
      const hasRunning = query.state.data?.items.some(
        (r) => r.status === 'running',
      )
      return hasRunning || activePrototype?.status === 'generating'
        ? 3000
        : false
    },
  })

  const remoteRunningRun = useMemo(() => {
    if (busy) return null
    return runsQuery.data?.items.find((r) => r.status === 'running') ?? null
  }, [busy, runsQuery.data?.items])

  const hasRemoteRunning =
    !busy &&
    (Boolean(remoteRunningRun) || activePrototype?.status === 'generating')

  const wasRemoteRunningRef = useRef(false)
  useEffect(() => {
    if (wasRemoteRunningRef.current && !hasRemoteRunning && activePrototype) {
      void prototypes.refetch()
      void detailQuery.refetch()
      void annotationsQuery.refetch()
    }
    wasRemoteRunningRef.current = hasRemoteRunning
  }, [
    hasRemoteRunning,
    activePrototype,
    prototypes,
    detailQuery,
    annotationsQuery,
  ])

  const lockedPages = useMemo(
    () =>
      detailQuery.data?.lockedPages ??
      detailQuery.data?.locked_pages ??
      activePrototype?.lockedPages ??
      activePrototype?.locked_pages ??
      [],
    [detailQuery.data, activePrototype],
  )
  const lockedPageSet = useMemo(() => new Set(lockedPages), [lockedPages])

  const handleDownloadZip = async () => {
    if (!activePrototype) return
    setZipDialogOpen(false)
    setDownloadingZip(true)
    setError(null)
    try {
      const filename = await fetchPrototypeZipBlob(
        activePrototype.id,
        `${project.code || activePrototype.id}-prototype.zip`,
      )
      setNotice(`离线原型包已开始下载：${filename}`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '离线原型 ZIP 下载失败')
    } finally {
      setDownloadingZip(false)
    }
  }

  return {
    project,
    cache,
    refreshDocument,
    prototypes,
    aiConfigQuery,
    readiness: readinessQuery.data,
    scopeReady,
    prototype,
    setPrototype,
    activePrototype,
    detailQuery,
    annotationsQuery,
    runsQuery,
    remoteRunningRun,
    hasRemoteRunning,
    lockedPages,
    lockedPageSet,
    error,
    setError,
    lockBlockedMessage,
    setLockBlockedMessage,
    notice,
    setNotice,
    busy,
    setBusy,
    lockingPageId,
    setLockingPageId,
    drawerTab,
    setDrawerTab,
    emptyPlannerOpen,
    setEmptyPlannerOpen,
    directFromPagesHighlight,
    setDirectFromPagesHighlight,
    zipDialogOpen,
    setZipDialogOpen,
    pendingGenerate,
    setPendingGenerate,
    pendingRevise,
    setPendingRevise,
    downloadingZip,
    setDownloadingZip,
    handleDownloadZip,
  }
}

export type PrototypeCoreState = ReturnType<typeof usePrototypePanelCore>
