import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { pendingCandidateReviews } from '../../../api/client'
import {
  computeRoi,
  deriveSolutionRows,
  extractAcceptanceStrings,
  hasDraft,
  listAllCandidates,
  normalizeRoleEstimate,
  originalHoursOf,
  promotionMeta,
  resolvePromotionType,
  reuseFactorOf,
  sumRoleEstimate,
} from './helpers'
import type {
  ActiveTab,
  DetailSubTab,
  ExtendedCandidateItem,
  PromotionTypeKey,
  RoleKey,
  SolutionFeatureRow,
} from './types'

export function useCandidateReviewState(userId: string) {
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState<ActiveTab>('pending')
  const [detailTab, setDetailTab] = useState<DetailSubTab>('estimate')
  const [note, setNote] = useState<string | null>(null)
  const [activeId, setActiveId] = useState<string | null>(null)

  // Editable overrides keyed by active candidate id
  const [editedForId, setEditedForId] = useState<string | null>(null)
  const [reuseFactorOverride, setReuseFactorOverride] = useState<number | null>(
    null,
  )
  const [roleEstimateOverride, setRoleEstimateOverride] = useState<Record<
    RoleKey,
    number
  > | null>(null)
  const [statementOverride, setStatementOverride] = useState<string | null>(
    null,
  )
  const [solutionRowsOverride, setSolutionRowsOverride] = useState<
    SolutionFeatureRow[] | null
  >(null)

  // Reclassify dialog state
  const [reclassifyOpen, setReclassifyOpen] = useState(false)
  const [editPromotionType, setEditPromotionType] =
    useState<PromotionTypeKey>('standard_feature')
  const [editCode, setEditCode] = useState('')
  const [editName, setEditName] = useState('')
  const [editModulePath, setEditModulePath] = useState('')
  const [editDomain, setEditDomain] = useState('')

  // AI one-sentence assist state
  const [aiAssistPrompt, setAiAssistPrompt] = useState('')
  const [aiAssistReply, setAiAssistReply] = useState<string | null>(null)

  // AI 就地微调状态：只改当前待审项，不新建草案
  const [aiTweakPrompt, setAiTweakPrompt] = useState('')
  const [aiTweakReply, setAiTweakReply] = useState<string | null>(null)

  // Standalone new draft dialog state
  const [newDraftOpen, setNewDraftOpen] = useState(false)
  const [rawText, setRawText] = useState('')
  // 与首页、侧栏徽标共用同一队列缓存；入页强制重读，避免漏读最新裁决。
  const queue = pendingCandidateReviews(userId)
  const pendingQuery = useQuery({
    queryKey: queue.queryKey,
    queryFn: () =>
      queue.queryFn() as Promise<{
        total: number
        items: ExtendedCandidateItem[]
      }>,
    refetchOnMount: 'always',
  })

  const allQuery = useQuery({
    queryKey: ['candidate-reviews-history'],
    queryFn: listAllCandidates,
  })

  const pendingItems = useMemo(
    () => pendingQuery.data?.items ?? [],
    [pendingQuery.data],
  )

  const historyItems = useMemo(
    () =>
      (allQuery.data?.items ?? []).filter(
        (item) => item.review_status !== 'pending',
      ),
    [allQuery.data],
  )

  const activeItem = useMemo(() => {
    if (!pendingItems.length) return null
    if (activeId) {
      const found = pendingItems.find((item) => item.id === activeId)
      if (found) return found
    }
    return pendingItems[0]
  }, [pendingItems, activeId])
  const isSameEdited = Boolean(activeItem && editedForId === activeItem.id)

  // 服务端状态机给出的可发起裁决动作；缺失时按待审默认放行。
  const activeActions = activeItem?.available_actions ?? ['accept', 'reject']

  const reuseFactor =
    isSameEdited && reuseFactorOverride !== null
      ? reuseFactorOverride
      : activeItem
        ? reuseFactorOf(activeItem)
        : 0.32

  const roleEstimate = useMemo(() => {
    if (isSameEdited && roleEstimateOverride !== null) {
      return roleEstimateOverride
    }
    if (!activeItem) {
      return { product: 0, design: 0, frontend: 0, backend: 0, test: 0 }
    }
    const draft = hasDraft(activeItem) ? activeItem.draft : null
    return normalizeRoleEstimate(draft?.estimate)
  }, [isSameEdited, roleEstimateOverride, activeItem])

  const statementDraft =
    isSameEdited && statementOverride !== null
      ? statementOverride
      : activeItem
        ? (hasDraft(activeItem) ? activeItem.draft.statement : '') ||
          activeItem.statement ||
          activeItem.raw_text ||
          ''
        : ''

  const solutionRows = useMemo(() => {
    if (isSameEdited && solutionRowsOverride !== null) {
      return solutionRowsOverride
    }
    return activeItem ? deriveSolutionRows(activeItem) : []
  }, [isSameEdited, solutionRowsOverride, activeItem])

  const ensureEditScope = () => {
    if (!activeItem) return
    if (editedForId !== activeItem.id) {
      setEditedForId(activeItem.id)
      setReuseFactorOverride(null)
      setRoleEstimateOverride(null)
      setStatementOverride(null)
      setSolutionRowsOverride(null)
    }
  }

  const setReuseFactor = (val: number) => {
    ensureEditScope()
    setReuseFactorOverride(val)
  }

  const setRoleEstimate = (
    updater:
      | Record<RoleKey, number>
      | ((prev: Record<RoleKey, number>) => Record<RoleKey, number>),
  ) => {
    ensureEditScope()
    const next = typeof updater === 'function' ? updater(roleEstimate) : updater
    setRoleEstimateOverride(next)
  }

  const setStatementDraft = (val: string) => {
    ensureEditScope()
    setStatementOverride(val)
  }

  const setSolutionRows = (
    updater:
      | SolutionFeatureRow[]
      | ((prev: SolutionFeatureRow[]) => SolutionFeatureRow[]),
  ) => {
    ensureEditScope()
    const next = typeof updater === 'function' ? updater(solutionRows) : updater
    setSolutionRowsOverride(next)
  }

  const activePromotionType = activeItem
    ? resolvePromotionType(activeItem)
    : 'standard_feature'

  const showSolutionTable = useMemo(() => {
    if (!activeItem) return false
    if (activePromotionType === 'solution_package') return true
    if (hasDraft(activeItem)) {
      const f = activeItem.draft.features
      const it = activeItem.draft.items
      if (
        (Array.isArray(f) && f.length > 1) ||
        (Array.isArray(it) && it.length > 1)
      ) {
        return true
      }
    }
    return false
  }, [activeItem, activePromotionType])

  const effectiveOriginalHours = useMemo(() => {
    if (!activeItem) return 0
    if (showSolutionTable) {
      return Number(
        solutionRows
          .filter((row) => row.included)
          .reduce(
            (sum, row) => sum + (Number.isFinite(row.hours) ? row.hours : 0),
            0,
          )
          .toFixed(1),
      )
    }
    const roleSum = sumRoleEstimate(roleEstimate)
    return roleSum > 0 ? roleSum : originalHoursOf(activeItem)
  }, [activeItem, showSolutionTable, solutionRows, roleEstimate])

  const roiSummary = useMemo(
    () => computeRoi(effectiveOriginalHours, reuseFactor),
    [effectiveOriginalHours, reuseFactor],
  )
  const advanceToNext = (finishedId: string) => {
    const idx = pendingItems.findIndex((item) => item.id === finishedId)
    const remaining = pendingItems.filter((item) => item.id !== finishedId)
    if (!remaining.length) {
      setActiveId(null)
      return
    }
    const nextItem = remaining[Math.min(Math.max(idx, 0), remaining.length - 1)]
    setActiveId(nextItem.id)
  }

  const refreshQueries = async () => {
    await Promise.all([
      // 前缀匹配同时刷新首页、侧栏徽标与待审工作台共用的队列缓存。
      queryClient.invalidateQueries({ queryKey: ['candidate-reviews'] }),
      queryClient.invalidateQueries({
        queryKey: ['candidate-reviews-history'],
      }),
    ])
  }

  const openReclassifyDialog = () => {
    if (!activeItem) return
    const draft = hasDraft(activeItem) ? activeItem.draft : null
    setEditPromotionType(activePromotionType)
    setEditCode(draft?.code || `STD-${activeItem.id.slice(-6).toUpperCase()}`)
    setEditName(draft?.name || activeItem.statement || '')
    setEditModulePath(activeItem.module_path || draft?.module_path || '未分类')
    setEditDomain(draft?.domain || '')
    setReclassifyOpen(true)
  }
  const updateRoleValue = (role: RoleKey, raw: string) => {
    const parsed = Number(raw)
    const safe = Number.isFinite(parsed) && parsed >= 0 ? parsed : 0
    setRoleEstimate((prev) => ({ ...prev, [role]: safe }))
  }

  const syncSolutionRowHoursToEstimate = (rows: SolutionFeatureRow[]) => {
    const includedTotal = rows
      .filter((r) => r.included)
      .reduce((sum, r) => sum + (Number.isFinite(r.hours) ? r.hours : 0), 0)
    if (includedTotal <= 0) return
    const currentSum = sumRoleEstimate(roleEstimate)
    if (currentSum <= 0) {
      setRoleEstimate({
        product: Number((includedTotal * 0.15).toFixed(1)),
        design: Number((includedTotal * 0.1).toFixed(1)),
        frontend: Number((includedTotal * 0.3).toFixed(1)),
        backend: Number((includedTotal * 0.3).toFixed(1)),
        test: Number((includedTotal * 0.15).toFixed(1)),
      })
      return
    }
    const ratio = includedTotal / currentSum
    setRoleEstimate({
      product: Number((roleEstimate.product * ratio).toFixed(1)),
      design: Number((roleEstimate.design * ratio).toFixed(1)),
      frontend: Number((roleEstimate.frontend * ratio).toFixed(1)),
      backend: Number((roleEstimate.backend * ratio).toFixed(1)),
      test: Number((roleEstimate.test * ratio).toFixed(1)),
    })
  }
  const activeDraft =
    activeItem && hasDraft(activeItem) ? activeItem.draft : null
  const activePromotionMeta = promotionMeta(activePromotionType)
  const acceptanceList = extractAcceptanceStrings(activeDraft?.acceptance)

  return {
    activeTab,
    setActiveTab,
    detailTab,
    setDetailTab,
    note,
    setNote,
    activeId,
    setActiveId,
    editedForId,
    setEditedForId,
    reclassifyOpen,
    setReclassifyOpen,
    editPromotionType,
    setEditPromotionType,
    editCode,
    setEditCode,
    editName,
    setEditName,
    editModulePath,
    setEditModulePath,
    editDomain,
    setEditDomain,
    aiAssistPrompt,
    setAiAssistPrompt,
    aiAssistReply,
    setAiAssistReply,
    aiTweakPrompt,
    setAiTweakPrompt,
    aiTweakReply,
    setAiTweakReply,
    newDraftOpen,
    setNewDraftOpen,
    rawText,
    setRawText,
    pendingQuery,
    allQuery,
    pendingItems,
    historyItems,
    activeItem,
    activeActions,
    reuseFactor,
    roleEstimate,
    statementDraft,
    solutionRows,
    setReuseFactor,
    setRoleEstimate,
    setStatementDraft,
    setSolutionRows,
    activePromotionType,
    showSolutionTable,
    effectiveOriginalHours,
    roiSummary,
    advanceToNext,
    refreshQueries,
    openReclassifyDialog,
    updateRoleValue,
    syncSolutionRowHoursToEstimate,
    activeDraft,
    activePromotionMeta,
    acceptanceList,
  }
}

export type CandidateReviewState = ReturnType<typeof useCandidateReviewState>
