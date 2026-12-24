import { useEffect, useMemo, useRef, useState } from 'react'
import type { ProjectDetail } from '../../api/client'
import {
  consumeDirectProtoFromPages,
  deriveProjectPages,
} from './pageListModel'
import {
  CHANNEL_GROUPS,
  detectChannel,
  type PageDirectoryItem,
} from './projectPrototypeModel'
import type { PrototypeGenerationState } from './usePrototypeGenerationState'
import type { PrototypeCoreState } from './usePrototypePanelCore'

export function usePrototypeDirectory(
  project: ProjectDetail,
  core: PrototypeCoreState,
  generation: PrototypeGenerationState,
) {
  const {
    detailQuery,
    lockedPageSet,
    setDrawerTab,
    setEmptyPlannerOpen,
    setDirectFromPagesHighlight,
  } = core
  const { pages, liveDirectorySeed } = generation
  const [activePageId, setActivePageId] = useState('')
  const pendingDirectOpenRef = useRef(false)

  const { uiPages, backendOnlyRequirements } = useMemo(
    () => deriveProjectPages(project),
    [project],
  )
  const selectedPages = useMemo(
    () => uiPages.filter((page) => page.includeInPrototype),
    [uiPages],
  )
  const selectedLockedIds = useMemo(
    () =>
      selectedPages
        .filter(
          (page) =>
            lockedPageSet.has(page.pageCode) || lockedPageSet.has(page.id),
        )
        .map((page) => page.pageCode),
    [selectedPages, lockedPageSet],
  )

  useEffect(() => {
    if (selectedPages.length > 0 && consumeDirectProtoFromPages(project.id)) {
      pendingDirectOpenRef.current = true
    }
    if (!pendingDirectOpenRef.current) return
    const timer = window.setTimeout(() => {
      pendingDirectOpenRef.current = false
      setDirectFromPagesHighlight(true)
      setDrawerTab('generate')
      setEmptyPlannerOpen(true)
    }, 0)
    return () => window.clearTimeout(timer)
  }, [
    project.id,
    selectedPages.length,
    setDirectFromPagesHighlight,
    setDrawerTab,
    setEmptyPlannerOpen,
  ])

  const directoryItems = useMemo<PageDirectoryItem[]>(() => {
    const byId = new Map<string, PageDirectoryItem>()
    for (const route of detailQuery.data?.routes ?? []) {
      const ch = detectChannel(route.id, route.channel)
      byId.set(route.id, {
        id: route.id,
        title: route.title || route.id,
        module: route.module || '通用模块',
        channel: ch.channel,
        channelLabel: ch.label,
        locked: lockedPageSet.has(route.id),
      })
    }
    for (const seed of liveDirectorySeed) {
      if (!byId.has(seed.id)) {
        byId.set(seed.id, {
          ...seed,
          locked: lockedPageSet.has(seed.id),
        })
      }
    }
    for (const page of pages) {
      if (!byId.has(page.id)) {
        const ch = detectChannel(page.id)
        byId.set(page.id, {
          id: page.id,
          title: page.title || page.name || page.id,
          module: page.module || '规划页面',
          channel: ch.channel,
          channelLabel: ch.label,
          locked: lockedPageSet.has(page.id),
        })
      }
    }
    return Array.from(byId.values())
  }, [detailQuery.data?.routes, liveDirectorySeed, pages, lockedPageSet])

  const groupedDirectory = useMemo(
    () =>
      CHANNEL_GROUPS.map((group) => ({
        ...group,
        items: directoryItems.filter((item) => item.channel === group.channel),
      })).filter((group) => group.items.length > 0),
    [directoryItems],
  )

  const pendingMissingPages = useMemo(() => {
    if (selectedPages.length === 0) return []
    const existingKeys = new Set<string>()
    for (const item of directoryItems) {
      existingKeys.add(item.id.trim().toLowerCase())
      existingKeys.add(item.title.trim().toLowerCase())
    }
    return selectedPages.filter(
      (page) =>
        !existingKeys.has(page.pageCode.trim().toLowerCase()) &&
        !existingKeys.has(page.id.trim().toLowerCase()) &&
        !existingKeys.has(page.name.trim().toLowerCase()),
    )
  }, [selectedPages, directoryItems])

  const selectedPageId =
    activePageId && directoryItems.some((item) => item.id === activePageId)
      ? activePageId
      : directoryItems[0]?.id || ''

  const selectedPageItem = useMemo(
    () => directoryItems.find((item) => item.id === selectedPageId) ?? null,
    [directoryItems, selectedPageId],
  )

  const mobileDirectoryItems = useMemo(
    () => directoryItems.filter((item) => item.channel === 'mobile'),
    [directoryItems],
  )

  // 按当前选中页面的端类型自动匹配桌面/手机预览尺寸
  const viewportMode: 'desktop' | 'mobile' =
    selectedPageItem?.channel === 'mobile' ? 'mobile' : 'desktop'

  return {
    activePageId,
    setActivePageId,
    uiPages,
    backendOnlyRequirements,
    selectedPages,
    selectedLockedIds,
    directoryItems,
    groupedDirectory,
    pendingMissingPages,
    selectedPageId,
    selectedPageItem,
    mobileDirectoryItems,
    viewportMode,
  }
}

export type PrototypeDirectoryState = ReturnType<typeof usePrototypeDirectory>
