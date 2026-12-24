import { useEffect, useMemo, useRef } from 'react'
import {
  getProjectPrototype,
  openPrototypePreview,
  type PrototypeAgentEvent,
  type PrototypeStagingPage,
  subscribePrototypeRunEvents,
} from '../../api/client'
import {
  detectChannel,
  extractEventPageId,
  type PageBrief,
  type PageDirectoryItem,
  type PageGenStatus,
  type SharedComponentBrief,
} from './projectPrototypeModel'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeStageState } from './usePrototypeStage'

export function usePrototypeRunEvents(
  core: PrototypeCoreState,
  directory: PrototypeDirectoryState,
  generation: PrototypeGenerationState,
  stage: PrototypeStageState,
) {
  const {
    prototypes,
    detailQuery,
    runsQuery,
    refreshDocument,
    busy,
    hasRemoteRunning,
    remoteRunningRun,
    setError,
    setNotice,
    setDrawerTab,
    setEmptyPlannerOpen,
    setDirectFromPagesHighlight,
    activePrototype,
  } = core
  const { setActivePageId } = directory
  const {
    prompt,
    endpoints,
    setPages,
    setSharedComponents,
    setEndpoints,
    setGenTargetCount,
    setWrittenPages,
    setLiveRunId,
    setPageGenStatus,
    setFailedPagesMeta,
    failedPagesMeta,
    setLiveDirectorySeed,
    liveProtoIdRef,
    livePreviewUrlRef,
    executingRunIdRef,
    hasFormalRoutesRef,
    setPhase,
  } = generation
  const {
    postToStage,
    currentPageRef,
    lockedPageSetRef,
    setViewerBaseUrl,
    setRevisionTick,
  } = stage

  const finalizeGeneratedPrototype = async (
    prototypeId: string,
    noticePrefix: string,
  ) => {
    const detail = await getProjectPrototype(prototypeId)
    if (!detail.routes.length || detail.pageCount < 1) {
      throw new Error(
        '生成结束但没有可预览页面，已保留原有有效版本，请重试或调整规划范围。',
      )
    }
    const preview = await openPrototypePreview(prototypeId)
    setLiveRunId(null)
    setLiveDirectorySeed([])
    setPageGenStatus({})
    setViewerBaseUrl(preview.viewerUrl)
    setRevisionTick((t) => t + 1)
    setPhase('ready')
    setEmptyPlannerOpen(false)
    setDirectFromPagesHighlight(false)
    setDrawerTab(null)
    setNotice(`${noticePrefix} ${detail.routes.length} 个可点击页面`)
    refreshDocument()
    await prototypes.refetch()
    await detailQuery.refetch()
    await runsQuery.refetch()
  }

  const handleEvent = (event: PrototypeAgentEvent) => {
    if (event.type === 'error') {
      setError(event.error || '原型执行失败')
    }
    if (event.type === 'staging_ready') {
      const dataObj =
        event.data && typeof event.data === 'object'
          ? (event.data as Record<string, unknown>)
          : null
      const runId = String(event.runId ?? dataObj?.runId ?? '').trim()
      const rawPages = Array.isArray(event.pages)
        ? event.pages
        : Array.isArray(dataObj?.pages)
          ? (dataObj.pages as PrototypeStagingPage[])
          : []
      const seedItems: PageDirectoryItem[] = rawPages
        .filter(
          (item): item is PrototypeStagingPage =>
            Boolean(item) &&
            typeof item === 'object' &&
            typeof item.id === 'string' &&
            item.id.trim().length > 0,
        )
        .map((item) => {
          const id = item.id.trim()
          const ch = detectChannel(id, item.channel)
          return {
            id,
            title: (item.title || id).trim(),
            module: (item.module || '规划页面').trim(),
            channel: ch.channel,
            channelLabel: ch.label,
            locked: lockedPageSetRef.current.has(id),
          }
        })

      if (runId) {
        setLiveRunId(runId)
      }
      if (seedItems.length > 0) {
        const queuedMap: Record<string, PageGenStatus> = {}
        for (const item of seedItems) {
          queuedMap[item.id] = 'queued'
        }
        setPageGenStatus(queuedMap)
        if (!hasFormalRoutesRef.current) {
          setLiveDirectorySeed(seedItems)
        }
        if (!currentPageRef.current || !hasFormalRoutesRef.current) {
          setActivePageId(seedItems[0].id)
          currentPageRef.current = seedItems[0].id
        }
      }
      setEmptyPlannerOpen(false)
      setDirectFromPagesHighlight(false)
      setDrawerTab((cur) => (cur === 'generate' ? null : cur))

      const protoId = liveProtoIdRef.current
      if (livePreviewUrlRef.current) {
        setViewerBaseUrl(livePreviewUrlRef.current)
      } else if (protoId) {
        void openPrototypePreview(protoId)
          .then((preview) => {
            livePreviewUrlRef.current = preview.viewerUrl
            setViewerBaseUrl(preview.viewerUrl)
          })
          .catch(() => {
            setViewerBaseUrl(`/prototype-viewer/${protoId}`)
          })
      }
    }
    if (event.type === 'page_started') {
      const pageId = extractEventPageId(event)
      if (pageId) {
        setPageGenStatus((prev) => ({ ...prev, [pageId]: 'generating' }))
      }
    }
    if (event.type === 'page_failed') {
      const pageId = extractEventPageId(event)
      if (pageId) {
        setPageGenStatus((prev) => ({ ...prev, [pageId]: 'failed' }))
      }
    }
    if (
      event.type === 'partial_failed' &&
      event.data &&
      typeof event.data === 'object'
    ) {
      const payload = event.data as { failedPages?: unknown }
      if (Array.isArray(payload.failedPages)) {
        const ids = payload.failedPages
          .map((x) => String(x).trim())
          .filter(Boolean)
        if (ids.length > 0) {
          setPageGenStatus((prev) => {
            const next = { ...prev }
            for (const pid of ids) next[pid] = 'failed'
            return next
          })
        }
      }
    }
    if (event.type === 'error') {
      const dataObj =
        event.data && typeof event.data === 'object'
          ? (event.data as { partialSaved?: boolean; failedPages?: unknown })
          : null
      if (dataObj?.partialSaved && Array.isArray(dataObj.failedPages)) {
        const ids = dataObj.failedPages
          .map((x) => String(x).trim())
          .filter(Boolean)
        if (ids.length > 0) {
          setFailedPagesMeta((prev) => ({
            pageIds: ids,
            prompt: prev?.prompt || prompt.trim(),
            endpoints: prev?.endpoints || endpoints,
          }))
        }
      }
      setError(event.error || '原型执行失败')
    }
    if (event.type === 'done') {
      if (typeof event.code === 'number' && event.code !== 0) {
        setLiveRunId(null)
        setLiveDirectorySeed([])
        const dataObj =
          event.data && typeof event.data === 'object'
            ? (event.data as { partialSaved?: boolean; failedPages?: unknown })
            : null
        if (dataObj?.partialSaved) {
          const ids = Array.isArray(dataObj.failedPages)
            ? dataObj.failedPages.map((x) => String(x).trim()).filter(Boolean)
            : []
          if (ids.length > 0) {
            setFailedPagesMeta((prev) => ({
              pageIds: ids,
              prompt: prev?.prompt || prompt.trim(),
              endpoints: prev?.endpoints || endpoints,
            }))
          }
          void prototypes.refetch()
          void detailQuery.refetch()
          void runsQuery.refetch()
        }
        setError(event.error || `原型生成进程退出码 ${event.code}`)
      }
    }
    if (event.type === 'pages' && Array.isArray(event.data)) {
      setPages(event.data as PageBrief[])
    }
    if (
      event.type === 'shared_components' &&
      event.data &&
      typeof event.data === 'object'
    ) {
      const payload = event.data as { components?: SharedComponentBrief[] }
      if (Array.isArray(payload.components)) {
        setSharedComponents(payload.components)
      }
    }
    if (
      event.type === 'page_written' &&
      event.data &&
      typeof event.data === 'object'
    ) {
      const item = event.data as {
        id?: string
        title?: string
        total?: number
      }
      const pageId = extractEventPageId(event)
      if (pageId) {
        const pageTitle = item.title || pageId
        setWrittenPages((prev) =>
          prev.some((p) => p.id === pageId)
            ? prev
            : [...prev, { id: pageId, title: pageTitle }],
        )
        setPageGenStatus((prev) => ({ ...prev, [pageId]: 'ready' }))
        // 若用户正停留在刚刚落盘的这一页，立即无感热刷新为真实高保真页，不打断浏览其他页
        if (currentPageRef.current === pageId) {
          postToStage({
            source: 'proto-shell-host',
            type: 'reload-page',
            pageId,
          })
        }
      }
      if (typeof item.total === 'number' && item.total > 0) {
        setGenTargetCount(item.total)
      }
    }
    if (event.type === 'plan' && event.data && typeof event.data === 'object') {
      const planData = event.data as Record<string, unknown>
      const rawEndpoints = Array.isArray(planData.endpoints)
        ? planData.endpoints
        : []
      setEndpoints(
        rawEndpoints
          .filter(
            (item): item is Record<string, unknown> =>
              Boolean(item) && typeof item === 'object',
          )
          .filter((item) => item.needed === true)
          .map((item) => String(item.id)),
      )
    }
  }
  const latestTrace = useMemo(() => {
    const runs = runsQuery.data?.items ?? []
    const withTrace = runs.find((r) => Boolean(r.executionTrace))
    return withTrace?.executionTrace ?? null
  }, [runsQuery.data?.items])

  const failedPagesForRetry = useMemo(() => {
    if (failedPagesMeta && failedPagesMeta.pageIds.length > 0) {
      return failedPagesMeta.pageIds
    }
    const latestRun = runsQuery.data?.items?.[0]
    if (
      latestRun?.status === 'failed' &&
      Array.isArray(latestRun.plan?.failedPages) &&
      latestRun.plan.failedPages.length > 0
    ) {
      return latestRun.plan.failedPages.map((x) => String(x)).filter(Boolean)
    }
    return []
  }, [failedPagesMeta, runsQuery.data?.items])

  const handleEventRef = useRef(handleEvent)
  handleEventRef.current = handleEvent
  const finalizeGeneratedRef = useRef(finalizeGeneratedPrototype)
  finalizeGeneratedRef.current = finalizeGeneratedPrototype
  const refetchRemoteRunRef = useRef(() => {
    void prototypes.refetch()
    void detailQuery.refetch()
    void runsQuery.refetch()
  })
  refetchRemoteRunRef.current = () => {
    void prototypes.refetch()
    void detailQuery.refetch()
    void runsQuery.refetch()
  }

  const remoteProtoId = activePrototype?.id ?? null
  const remoteRunId = remoteRunningRun?.id ?? null
  const remoteTargetCount = Array.isArray(remoteRunningRun?.plan?.approvedPages)
    ? remoteRunningRun.plan.approvedPages.length
    : 0

  // 切出项目后再回来，若后端仍有同一 running 任务，自动重连 /events 恢复实时逐页进度
  useEffect(() => {
    if (busy || !hasRemoteRunning || !remoteProtoId || !remoteRunId) {
      return
    }
    const controller = new AbortController()
    liveProtoIdRef.current = remoteProtoId
    executingRunIdRef.current = remoteRunId
    setLiveRunId(remoteRunId)
    setWrittenPages([])
    setGenTargetCount(remoteTargetCount)
    void subscribePrototypeRunEvents(
      remoteProtoId,
      remoteRunId,
      (ev) => handleEventRef.current(ev),
      controller.signal,
    )
      .then(async () => {
        if (!controller.signal.aborted) {
          await finalizeGeneratedRef.current(remoteProtoId, '原型已生成')
        }
      })
      .catch((cause) => {
        if (controller.signal.aborted) return
        setError(cause instanceof Error ? cause.message : '原型生成未完成')
        refetchRemoteRunRef.current()
      })
    return () => {
      controller.abort()
    }
  }, [
    busy,
    hasRemoteRunning,
    remoteProtoId,
    remoteRunId,
    remoteTargetCount,
    liveProtoIdRef,
    executingRunIdRef,
    setLiveRunId,
    setWrittenPages,
    setGenTargetCount,
    setError,
  ])

  return {
    handleEvent,
    finalizeGeneratedPrototype,
    latestTrace,
    failedPagesForRetry,
  }
}

export type PrototypeRunEventsState = ReturnType<typeof usePrototypeRunEvents>
