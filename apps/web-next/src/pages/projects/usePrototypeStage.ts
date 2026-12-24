import { useCallback, useEffect, useRef, useState } from 'react'
import {
  createPrototypeAnnotation,
  openPrototypePreview,
} from '../../api/client'
import {
  MAX_RENEW_RETRIES,
  RENEW_RETRY_BACKOFF_MS,
  RENEW_RETRY_WINDOW_MS,
} from './projectPrototypeModel'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'

export function usePrototypeStage(
  core: PrototypeCoreState,
  directory: PrototypeDirectoryState,
  generation: PrototypeGenerationState,
) {
  const {
    activePrototype,
    detailQuery,
    annotationsQuery,
    refreshDocument,
    setDrawerTab,
    setNotice,
    setError,
    setBusy,
    lockedPageSet,
  } = core
  const { selectedPageId, directoryItems, setActivePageId } = directory
  const { liveRunId, hasFormalRoutesRef, setPhase } = generation

  const [viewerBaseUrl, setViewerBaseUrl] = useState<string | null>(null)
  const [revisionTick, setRevisionTick] = useState(0)
  const [annotateMode, setAnnotateMode] = useState(false)
  const [presentMode, setPresentMode] = useState(false)
  const [mobileSpecOpen, setMobileSpecOpen] = useState(true)
  const [mobileViewMode, setMobileViewMode] = useState<'single' | 'grid'>(
    'single',
  )
  const [copiedLink, setCopiedLink] = useState(false)
  const copyTimerRef = useRef<number | null>(null)
  const pageSwitchTimerRef = useRef<number | null>(null)
  const renewTimerRef = useRef<number | null>(null)
  // 预览会话过期自动续签：记录连续过期次数与上次时间，cookie 异常时不再无限重建画布
  const renewRetryRef = useRef({ count: 0, at: 0 })
  // 画布 iframe 未就绪时待发的消息，onLoad 后补发（消除加载窗口期丢消息）
  const stageReadyRef = useRef(false)
  const pendingStageMessagesRef = useRef<Record<string, unknown>[]>([])
  // 画布 iframe 只在 viewer 就绪 / 刷新 / 演示切换（frameEpoch）时整载；
  // 日常切页走 postMessage 局部切换。ref 快照由渲染后的同步 effect 更新。
  const [frameSrc, setFrameSrc] = useState<string | null>(null)
  const [frameEpoch, setFrameEpoch] = useState(0)
  const [pageSwitching, setPageSwitching] = useState(false)
  const currentPageRef = useRef('')
  const chromeModeRef = useRef({ annotate: false, present: false })
  const lockedPageSetRef = useRef<Set<string>>(new Set())
  const autoOpenedIdRef = useRef<string | null>(null)
  const stageIframeRef = useRef<HTMLIFrameElement | null>(null)

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current)
      }
      if (pageSwitchTimerRef.current !== null) {
        window.clearTimeout(pageSwitchTimerRef.current)
      }
      if (renewTimerRef.current !== null) {
        window.clearTimeout(renewTimerRef.current)
      }
    }
  }, [])

  useEffect(() => {
    if (!presentMode && !annotateMode) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (presentMode) {
        setPresentMode(false)
        setFrameEpoch((e) => e + 1)
      }
      // 焦点在工作台（不在 iframe 内）时按 Esc 也要退出打点
      if (annotateMode) setAnnotateMode(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [presentMode, annotateMode])

  // 发消息给画布 iframe；未就绪时按 type 去重暂存，onLoad 时补发
  const postToStage = useCallback((message: Record<string, unknown>) => {
    const win = stageIframeRef.current?.contentWindow
    if (!win || !stageReadyRef.current) {
      const queue = pendingStageMessagesRef.current
      pendingStageMessagesRef.current = [
        ...queue.filter((item) => item.type !== message.type),
        message,
      ]
      return
    }
    win.postMessage(message, '*')
  }, [])

  // 已有就绪原型时自动拉起预览会话，首屏直接展示画布
  useEffect(() => {
    if (
      !activePrototype ||
      autoOpenedIdRef.current === activePrototype.id ||
      viewerBaseUrl
    ) {
      return
    }
    const hasPages =
      (activePrototype.pageCount ?? 0) > 0 ||
      (detailQuery.data?.routes?.length ?? 0) > 0 ||
      activePrototype.status === 'ready'
    if (!hasPages) return

    autoOpenedIdRef.current = activePrototype.id
    void openPrototypePreview(activePrototype.id)
      .then((preview) => {
        setViewerBaseUrl(preview.viewerUrl)
        setPhase('ready')
      })
      .catch(() => {
        autoOpenedIdRef.current = null
      })
  }, [
    activePrototype,
    detailQuery.data?.routes?.length,
    viewerBaseUrl,
    setPhase,
  ])

  // 监听沙箱 iframe 内置 annotate.js 上报的打点批注消息（兼容 event.origin === 'null'）
  useEffect(() => {
    if (!activePrototype) return
    const onMessage = (event: MessageEvent) => {
      const data = event.data as Record<string, unknown> | null
      if (!data || typeof data !== 'object') return
      // 壳内切页回报：目录高亮跟随（不改 frameSrc，避免 iframe 重载循环）
      if (data.source === 'proto-shell' && data.type === 'page-navigate') {
        const navId = String(data.pageId || '').trim()
        if (navId) {
          setActivePageId(navId)
        }
        return
      }
      // 后台壳内按 Esc：退出纯净演示
      if (data.source === 'proto-shell' && data.type === 'present-exit') {
        if (chromeModeRef.current.present) {
          setPresentMode(false)
          setFrameEpoch((e) => e + 1)
        }
        return
      }
      // 预览会话过期：兜底页上报后静默续签并重建画布。
      // 连续过期（cookie 带不上等）最多续签 2 次且逐次退避，超限直接报错，不再无限重建。
      if (data.source === 'proto-fallback' && data.type === 'preview-expired') {
        const retry = renewRetryRef.current
        const now = Date.now()
        retry.count =
          now - retry.at < RENEW_RETRY_WINDOW_MS ? retry.count + 1 : 1
        retry.at = now
        if (retry.count > MAX_RENEW_RETRIES) {
          setError('预览会话已失效，请刷新页面重新打开预览')
          return
        }
        if (renewTimerRef.current !== null) {
          window.clearTimeout(renewTimerRef.current)
        }
        renewTimerRef.current = window.setTimeout(() => {
          renewTimerRef.current = null
          void openPrototypePreview(activePrototype.id)
            .then((preview) => {
              setViewerBaseUrl(preview.viewerUrl)
              setFrameEpoch((e) => e + 1)
            })
            .catch(() => setError('预览会话已失效，请刷新页面重新打开预览'))
        }, retry.count * RENEW_RETRY_BACKOFF_MS)
        return
      }
      if (data.source !== 'proto-annotate') return
      // annotate.js 内部取消打点（setEnabled(false)）时同步工作台开关
      if (data.type === 'state' && data.enabled === false) {
        setAnnotateMode(false)
        return
      }
      if (data.type === 'added') {
        const pageId = String(data.pageId || selectedPageId || '').trim()
        const selector = String(data.selector || 'body').trim()
        const note = String(data.note || '').trim()
        if (!pageId || pageId.length > 40 || selector.length > 2000) return
        const rect =
          data.rect && typeof data.rect === 'object'
            ? (data.rect as Record<string, number>)
            : {}
        void createPrototypeAnnotation(activePrototype.id, {
          page_id: pageId,
          selector,
          rect,
          note: note || '（待补充说明）',
        })
          .then(() => {
            refreshDocument()
            void annotationsQuery.refetch()
            setNotice(`已在页面 ${pageId} 新增批注`)
            setDrawerTab('annotations')
          })
          .catch((cause) => {
            setError(
              cause instanceof Error ? cause.message : '保存画布批注失败',
            )
          })
      }
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [
    activePrototype,
    selectedPageId,
    annotationsQuery,
    refreshDocument,
    setActivePageId,
    setDrawerTab,
    setError,
    setNotice,
  ])

  // 同步标注模式开关到预览壳（兼容无同源沙箱内层 iframe）
  useEffect(() => {
    if (presentMode) return
    postToStage({
      source: 'proto-annotate-host',
      type: annotateMode ? 'enable' : 'disable',
    })
  }, [annotateMode, presentMode, postToStage])

  // 每次渲染后同步最新快照（不在 render 期间写 ref），供 frameSrc 重建与流式事件回调读取
  useEffect(() => {
    currentPageRef.current = selectedPageId
    chromeModeRef.current = { annotate: annotateMode, present: presentMode }
    hasFormalRoutesRef.current = (detailQuery.data?.routes?.length ?? 0) > 0
    lockedPageSetRef.current = lockedPageSet
  })
  // biome-ignore lint/correctness/useExhaustiveDependencies: frameEpoch 是手动触发画布整载重建的信号，不在 effect 体内读取
  useEffect(() => {
    const params = new URLSearchParams()
    if (currentPageRef.current) params.set('page', currentPageRef.current)
    // 仅工作台嵌入态传 embed=1（隐藏 viewer 自带侧栏与外层手机框）；
    // 纯净演示态不传 embed=1，让移动端保留 375×812 手机框居中展示而不被拉成宽屏平板
    if (!chromeModeRef.current.present) {
      params.set('embed', '1')
    }
    if (liveRunId) params.set('run_id', liveRunId)
    if (chromeModeRef.current.annotate && !chromeModeRef.current.present) {
      params.set('annotate', '1')
    }
    if (revisionTick > 0) params.set('rev', String(revisionTick))
    const query = params.toString()
    const next = viewerBaseUrl
      ? `${viewerBaseUrl}${viewerBaseUrl.includes('?') ? '&' : '?'}${query}`
      : null
    // 画布即将整载（地址变化触发导航 / frameEpoch 变化触发 key 重挂载）：旧画布不再收消息
    stageReadyRef.current = false
    if (next !== frameSrc) {
      // 地址变了：待发队列由新地址参数（page/annotate）接管
      pendingStageMessagesRef.current = []
    }
    setFrameSrc(next)
  }, [viewerBaseUrl, liveRunId, revisionTick, frameEpoch])

  const selectPage = (item: { id: string }) => {
    const leavingGrid = mobileViewMode === 'grid'
    setActivePageId(item.id)
    currentPageRef.current = item.id
    if (leavingGrid) {
      setMobileViewMode('single')
      setFrameEpoch((e) => e + 1)
      return
    }
    setPageSwitching(true)
    if (pageSwitchTimerRef.current !== null) {
      window.clearTimeout(pageSwitchTimerRef.current)
    }
    pageSwitchTimerRef.current = window.setTimeout(() => {
      setPageSwitching(false)
    }, 650)
    // 已加载的预览壳内局部切页（无整页重载白屏）；未加载时由 frameSrc 首载定位
    postToStage({
      source: 'proto-shell-host',
      type: 'navigate',
      pageId: item.id,
    })
  }

  const openPageFromGrid = (pageId: string) => {
    const target = directoryItems.find((item) => item.id === pageId)
    if (target) {
      selectPage(target)
      return
    }
    setActivePageId(pageId)
    currentPageRef.current = pageId
    setMobileViewMode('single')
    setFrameEpoch((e) => e + 1)
  }

  const refreshPreview = async () => {
    if (!activePrototype) return
    setBusy(true)
    setError(null)
    try {
      const preview = await openPrototypePreview(activePrototype.id)
      setViewerBaseUrl(preview.viewerUrl)
      setRevisionTick((t) => t + 1)
      await detailQuery.refetch()
      await annotationsQuery.refetch()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '打开原型预览失败')
    } finally {
      setBusy(false)
    }
  }

  const handleCopyDemoLink = async () => {
    if (!frameSrc) return
    const cleanUrl = new URL(frameSrc, window.location.origin)
    cleanUrl.searchParams.delete('annotate')
    cleanUrl.searchParams.delete('embed')
    try {
      await navigator.clipboard.writeText(cleanUrl.toString())
      setCopiedLink(true)
      setNotice(
        '已复制本机预览链接（仅当前登录会话有效；发给外部客户请下载离线 ZIP）',
      )
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current)
      }
      copyTimerRef.current = window.setTimeout(() => {
        setCopiedLink(false)
      }, 2500)
    } catch {
      setError('无法访问剪贴板，请使用「新窗演示」打开后复制地址栏链接')
    }
  }

  return {
    viewerBaseUrl,
    setViewerBaseUrl,
    revisionTick,
    setRevisionTick,
    annotateMode,
    setAnnotateMode,
    presentMode,
    setPresentMode,
    mobileSpecOpen,
    setMobileSpecOpen,
    mobileViewMode,
    setMobileViewMode,
    copiedLink,
    copyTimerRef,
    pageSwitchTimerRef,
    renewTimerRef,
    renewRetryRef,
    stageReadyRef,
    pendingStageMessagesRef,
    currentPageRef,
    chromeModeRef,
    lockedPageSetRef,
    autoOpenedIdRef,
    stageIframeRef,
    frameSrc,
    setFrameSrc,
    frameEpoch,
    setFrameEpoch,
    pageSwitching,
    postToStage,
    selectPage,
    openPageFromGrid,
    refreshPreview,
    handleCopyDemoLink,
  }
}

export type PrototypeStageState = ReturnType<typeof usePrototypeStage>
