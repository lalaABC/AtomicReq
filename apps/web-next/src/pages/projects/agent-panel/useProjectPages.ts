import { useMemo, useRef, useState } from 'react'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import { navigate, projectHref } from '../../../shell/router'
import {
  type CustomPageDraft,
  deriveProjectPages,
  type FeatureLayer,
  loadStoredPageListState,
  markDirectProtoFromPages,
  normalizeStoredPageListState,
  type PageChannel,
  type ProjectPageEntry,
  removeCustomPageState,
  type StoredPageListState,
  saveStoredPageListState,
  setFeatureLayerState,
  setFeaturePageState,
} from '../pageListModel'

export type ProjectPages = {
  uiPages: ProjectPageEntry[]
  backendOnlyRequirements: ProjectRequirement[]
  /** 当前生效的本机状态（人工改端 / 改层 / 改页面 / 跳过页面），统一树直接读它。 */
  storedState: StoredPageListState
  togglePagePrototypeInclusion: (pageId: string) => void
  createPage: (draft: CustomPageDraft) => void
  renameCustomPage: (pageId: string, nextName: string) => void
  deleteCustomPage: (pageId: string) => void
  setPageChannel: (identityKey: string, channel: PageChannel) => void
  /** 人工纠偏实现层：功能 id（需求 id 或候选 id）→ 层。 */
  setFeatureLayer: (
    featureId: string,
    layer: Exclude<FeatureLayer, 'unknown'>,
  ) => void
  /** 人工纠偏所属页面：功能 id → 页面名；空串表示撤销纠偏。 */
  setFeaturePage: (featureId: string, pageName: string) => void
  generateProto: () => void
}

export function useProjectPages(project: ProjectDetail): ProjectPages {
  const [pageListRecord, setPageListRecord] = useState<{
    projectId: string
    state: ReturnType<typeof loadStoredPageListState>
  }>(() => ({
    projectId: project.id,
    state: loadStoredPageListState(project.id),
  }))
  // 用 ref 保存最新记录，让持久化留在 setState updater 之外：
  // updater 可能被 React 重复调用，不能承担写 localStorage 的副作用。
  const pageListRef = useRef(pageListRecord)
  const pageListState = useMemo(
    () =>
      pageListRecord.projectId === project.id
        ? pageListRecord.state
        : loadStoredPageListState(project.id),
    [pageListRecord, project.id],
  )

  const { uiPages, backendOnlyRequirements } = useMemo(
    () => deriveProjectPages(project, pageListState),
    [project, pageListState],
  )

  const includedPrototypePagesCount = useMemo(
    () => uiPages.filter((page) => page.includeInPrototype).length,
    [uiPages],
  )

  const updatePageListState = (
    updater: (
      prev: ReturnType<typeof loadStoredPageListState>,
    ) => ReturnType<typeof loadStoredPageListState>,
  ) => {
    const current = pageListRef.current
    const base =
      current.projectId === project.id
        ? current.state
        : loadStoredPageListState(project.id)
    // 首次明确页面规划操作前，先把旧 positional ID 转为稳定页面 ID。
    const normalized = normalizeStoredPageListState(project, base)
    const next = updater(normalized)
    const record = { projectId: project.id, state: next }
    pageListRef.current = record
    setPageListRecord(record)
    saveStoredPageListState(project.id, next)
  }

  const togglePagePrototypeInclusion = (pageId: string) => {
    updatePageListState((prev) => {
      const exists = prev.excludedPageIds.includes(pageId)
      return {
        ...prev,
        excludedPageIds: exists
          ? prev.excludedPageIds.filter((id) => id !== pageId)
          : [...prev.excludedPageIds, pageId],
      }
    })
  }

  const deleteCustomPage = (pageId: string) => {
    updatePageListState((prev) => removeCustomPageState(prev, pageId))
  }

  const renameCustomPage = (pageId: string, nextName: string) => {
    const trimmed = nextName.trim()
    if (!trimmed) return
    updatePageListState((prev) => ({
      ...prev,
      customPages: prev.customPages.map((page) =>
        page.id === pageId ? { ...page, name: trimmed } : page,
      ),
    }))
  }

  // 人工改端：记在 identityKey 上，改端不会让已有的跳过/纳入选择失效。
  const setPageChannel = (identityKey: string, channel: PageChannel) => {
    updatePageListState((prev) => ({
      ...prev,
      channelOverrides: { ...prev.channelOverrides, [identityKey]: channel },
    }))
  }

  const setFeatureLayer = (
    featureId: string,
    layer: Exclude<FeatureLayer, 'unknown'>,
  ) => {
    updatePageListState((prev) => setFeatureLayerState(prev, featureId, layer))
  }

  const setFeaturePage = (featureId: string, pageName: string) => {
    updatePageListState((prev) =>
      setFeaturePageState(prev, featureId, pageName),
    )
  }

  const generateProto = () => {
    if (includedPrototypePagesCount === 0) return
    markDirectProtoFromPages(project.id)
    navigate(projectHref(project.id, 'proto'))
  }

  return {
    uiPages,
    backendOnlyRequirements,
    storedState: pageListState,
    togglePagePrototypeInclusion,
    createPage: (draft) =>
      updatePageListState((prev) => ({
        ...prev,
        customPages: [...prev.customPages, draft],
      })),
    renameCustomPage,
    deleteCustomPage,
    setPageChannel,
    setFeatureLayer,
    setFeaturePage,
    generateProto,
  }
}
