import { useCallback, useMemo, useState } from 'react'
import {
  ApiError,
  approvePrototypeRun,
  cancelPrototypeRun,
  createProjectPrototype,
  createPrototypeRun,
  executePrototypeRun,
  openPrototypePreview,
  type ProjectDetail,
  type ProjectPrototype,
  unlockPrototypePage,
} from '../../api/client'
import {
  buildGeneratePayloadFromPages,
  type ProjectPageEntry,
} from './pageListModel'
import {
  isPageLockedError,
  type PendingGenerateAction,
} from './projectPrototypeModel'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeRunEventsState } from './usePrototypeRunEvents'
import type { PrototypeStageState } from './usePrototypeStage'

export function usePrototypeGenerationActions(
  project: ProjectDetail,
  core: PrototypeCoreState,
  directory: PrototypeDirectoryState,
  generation: PrototypeGenerationState,
  stage: PrototypeStageState,
  events: PrototypeRunEventsState,
) {
  const {
    setPrototype,
    activePrototype,
    prototypes,
    detailQuery,
    runsQuery,
    busy,
    setBusy,
    setError,
    setNotice,
    setLockBlockedMessage,
    remoteRunningRun,
    lockedPageSet,
    setPendingGenerate,
  } = core
  const { selectedPages, selectedLockedIds, uiPages } = directory
  const { viewerBaseUrl, setMobileViewMode } = stage
  const {
    prompt,
    pages,
    endpoints,
    planRun,
    failedPagesMeta,
    streamAbortRef,
    executingRunIdRef,
    liveProtoIdRef,
    livePreviewUrlRef,
    setPages,
    setSharedComponents,
    setEndpoints,
    setPhase,
    setGenTargetCount,
    setWrittenPages,
    setLiveRunId,
    setPageGenStatus,
    setFailedPagesMeta,
    setLiveDirectorySeed,
    setPlanRun,
  } = generation
  const { handleEvent, finalizeGeneratedPrototype, failedPagesForRetry } =
    events

  const [cancellingRun, setCancellingRun] = useState(false)
  const handleStopGeneration = useCallback(async () => {
    if (!activePrototype || cancellingRun) return
    setCancellingRun(true)
    streamAbortRef.current?.abort()
    try {
      await cancelPrototypeRun(
        activePrototype.id,
        executingRunIdRef.current ?? remoteRunningRun?.id ?? 'active',
      )
      setError(null)
      setNotice('已停止原型生成，可随时重新生成。')
      await Promise.all([
        runsQuery.refetch(),
        detailQuery.refetch(),
        prototypes.refetch(),
      ])
    } catch (err) {
      setError(
        err instanceof Error ? err.message : '结束任务失败，请稍后重试。',
      )
    } finally {
      setCancellingRun(false)
    }
  }, [
    activePrototype,
    cancellingRun,
    remoteRunningRun?.id,
    runsQuery,
    detailQuery,
    prototypes,
    streamAbortRef,
    executingRunIdRef,
    setError,
    setNotice,
  ])

  const plannedLockedIds = useMemo(
    () => pages.filter((p) => lockedPageSet.has(p.id)).map((p) => p.id),
    [pages, lockedPageSet],
  )

  const ensurePrototype = async (): Promise<ProjectPrototype> => {
    if (activePrototype) return activePrototype
    const name = `${project.code}-原型-${new Date().toISOString().slice(11, 19)}`
    const created = await createProjectPrototype(project.id, name)
    setPrototype(created)
    return created
  }

  const plan = async () => {
    setBusy(true)
    setError(null)
    setPages([])
    setSharedComponents([])
    setEndpoints([])
    setPhase('planning')
    try {
      const target = await ensurePrototype()
      const run = await createPrototypeRun(target.id, 'plan', prompt.trim())
      setPlanRun(run)
      await executePrototypeRun(target.id, run.id, handleEvent)
      setPhase('planned')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '原型规划失败')
      setPhase('idle')
    } finally {
      setBusy(false)
    }
  }

  const handleGenerateError = (
    cause: unknown,
    fallbackPhase: 'planned' | 'ready' | 'idle',
  ) => {
    if (cause instanceof DOMException && cause.name === 'AbortError') {
      setPhase(fallbackPhase)
      return
    }
    if (isPageLockedError(cause)) {
      setError(null)
      setLockBlockedMessage(
        cause instanceof Error
          ? `${cause.message}。系统已拦截覆盖，请先解锁对应页面或选择仅刷新未锁页面。`
          : '重绘范围包含已加人工精修锁的页面，请先解锁再重绘。',
      )
    } else {
      const message =
        cause instanceof ApiError
          ? cause.message
          : cause instanceof Error
            ? cause.message
            : '原型生成失败'
      setError(message)
    }
    setPhase(fallbackPhase)
  }

  const runGenerationPayload = async (
    action: PendingGenerateAction,
    mode: 'skipLocked' | 'overwriteAll',
  ) => {
    setPendingGenerate(null)
    const targetPageIds =
      mode === 'skipLocked'
        ? action.pageIds.filter((id) => !lockedPageSet.has(id))
        : action.pageIds

    if (targetPageIds.length === 0) {
      setNotice('本次范围内所有页面均已加精修锁，已保留原页未覆盖')
      return
    }

    setBusy(true)
    setError(null)
    setLockBlockedMessage(null)
    setFailedPagesMeta(null)
    setWrittenPages([])
    setLiveRunId(null)
    setLiveDirectorySeed([])
    setPageGenStatus({})
    setSharedComponents([])
    setGenTargetCount(targetPageIds.length)
    setMobileViewMode('single')
    setPhase('generating')
    const controller = new AbortController()
    streamAbortRef.current = controller
    let preservePartialStatus = false
    try {
      const target = await ensurePrototype()
      liveProtoIdRef.current = target.id
      try {
        const preview = await openPrototypePreview(target.id)
        livePreviewUrlRef.current = preview.viewerUrl
      } catch {
        livePreviewUrlRef.current = null
      }
      if (mode === 'overwriteAll' && action.lockedIds.length > 0) {
        for (const lockedId of action.lockedIds) {
          await unlockPrototypePage(target.id, lockedId)
        }
      }
      if (action.kind === 'plan' && planRun) {
        await approvePrototypeRun(
          target.id,
          planRun.id,
          targetPageIds,
          action.endpoints,
        )
      }
      const run = await createPrototypeRun(target.id, 'generate', action.prompt)
      executingRunIdRef.current = run.id
      await approvePrototypeRun(
        target.id,
        run.id,
        targetPageIds,
        action.endpoints,
      )
      setFailedPagesMeta({
        pageIds: [],
        prompt: action.prompt,
        endpoints: action.endpoints,
      })
      await executePrototypeRun(
        target.id,
        run.id,
        handleEvent,
        controller.signal,
      )
      await finalizeGeneratedPrototype(target.id, action.noticePrefix)
    } catch (cause) {
      preservePartialStatus = true
      handleGenerateError(
        cause,
        action.kind === 'plan' ? 'planned' : viewerBaseUrl ? 'ready' : 'idle',
      )
      void runsQuery.refetch()
      void detailQuery.refetch()
    } finally {
      if (streamAbortRef.current === controller) {
        streamAbortRef.current = null
      }
      executingRunIdRef.current = null
      setLiveRunId(null)
      setLiveDirectorySeed([])
      if (!preservePartialStatus) {
        setPageGenStatus({})
      }
      liveProtoIdRef.current = null
      livePreviewUrlRef.current = null
      setBusy(false)
      setGenTargetCount(0)
    }
  }

  const triggerGenerateFromPlan = () => {
    if (!activePrototype || !planRun) return
    const pageIds = pages.map((page) => page.id)
    const action: PendingGenerateAction = {
      kind: 'plan',
      pageIds,
      endpoints,
      prompt: [
        prompt.trim(),
        '已确认的页面：',
        ...pages.map(
          (page) =>
            `${page.id} ${page.name || page.title || ''} ${page.module || ''}`,
        ),
      ].join('\n'),
      lockedIds: plannedLockedIds,
      noticePrefix: '原型已生成',
    }
    if (plannedLockedIds.length > 0) {
      setPendingGenerate(action)
    } else {
      void runGenerationPayload(action, 'overwriteAll')
    }
  }

  const triggerGenerateFromPageList = () => {
    if (selectedPages.length === 0 || project.revision_locked || busy) return
    const payload = buildGeneratePayloadFromPages(
      project,
      uiPages,
      generation.pageListExtraPrompt,
    )
    const action: PendingGenerateAction = {
      kind: 'pageList',
      pageIds: payload.pageIds,
      endpoints: payload.endpoints,
      prompt: payload.prompt,
      lockedIds: selectedLockedIds,
      noticePrefix: '已按页面清单直接生成',
    }
    if (selectedLockedIds.length > 0) {
      setPendingGenerate(action)
    } else {
      void runGenerationPayload(action, 'overwriteAll')
    }
  }

  const triggerGenerateSinglePage = (page: ProjectPageEntry) => {
    if (project.revision_locked || busy) return
    const payload = buildGeneratePayloadFromPages(project, [
      { ...page, includeInPrototype: true },
    ])
    const isLocked =
      lockedPageSet.has(page.pageCode) || lockedPageSet.has(page.id)
    const action: PendingGenerateAction = {
      kind: 'single',
      pageIds: payload.pageIds,
      endpoints: payload.endpoints,
      prompt: payload.prompt,
      lockedIds: isLocked ? [page.pageCode] : [],
      noticePrefix: `已补画页面 ${page.name}，当前共`,
    }
    if (isLocked) {
      setPendingGenerate(action)
    } else {
      void runGenerationPayload(action, 'overwriteAll')
    }
  }

  const retryFailedPages = () => {
    if (failedPagesForRetry.length === 0 || busy || project.revision_locked)
      return
    const latestRun = runsQuery.data?.items?.[0]
    const rawPlanPrompt =
      typeof latestRun?.plan?.prompt === 'string' ? latestRun.plan.prompt : ''
    const fallbackPrompt =
      failedPagesMeta?.prompt ||
      rawPlanPrompt ||
      (selectedPages.length > 0
        ? buildGeneratePayloadFromPages(project, uiPages).prompt
        : prompt.trim())
    const ep = failedPagesMeta?.endpoints?.length
      ? failedPagesMeta.endpoints
      : Array.isArray(latestRun?.plan?.approvedEndpoints)
        ? (latestRun.plan.approvedEndpoints as string[])
        : endpoints
    const lockedIds = failedPagesForRetry.filter((id) => lockedPageSet.has(id))
    const action: PendingGenerateAction = {
      kind: 'pageList',
      pageIds: failedPagesForRetry,
      endpoints: ep,
      prompt: fallbackPrompt,
      lockedIds,
      noticePrefix: '已补画失败页面，当前共',
    }
    if (lockedIds.length > 0) {
      setPendingGenerate(action)
    } else {
      void runGenerationPayload(action, 'overwriteAll')
    }
  }

  return {
    cancellingRun,
    handleStopGeneration,
    plannedLockedIds,
    ensurePrototype,
    plan,
    handleGenerateError,
    runGenerationPayload,
    triggerGenerateFromPlan,
    triggerGenerateFromPageList,
    triggerGenerateSinglePage,
    retryFailedPages,
  }
}

export type PrototypeGenerationActions = ReturnType<
  typeof usePrototypeGenerationActions
>
