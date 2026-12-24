import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  type AssetStatus,
  addModuleVariantItem,
  type CowStrategy,
  createModuleVariant,
  deleteModuleVariant,
  type EditFeatureCowInput,
  editFeatureCow,
  getAtomLineage,
  getModuleVariant,
  getModuleVariantLineage,
  listModuleVariants,
  type ModuleVariantDetail,
  type ModuleVariantItemDetail,
  type RequirementMode,
  removeModuleVariantItem,
  searchAtoms,
} from '../../../api/client'
import type { ModuleDetailTab } from './constants'
import type { EstimateDraft } from './helpers'
import {
  draftToEstimate,
  estimateToDraft,
  formatDays,
  formatHours,
  nextVariantCode,
  sumDraftHours,
} from './helpers'

export function useModuleWorkspace() {
  const queryClient = useQueryClient()
  const [keyword, setKeyword] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [selectedVariantId, setSelectedVariantId] = useState<string | null>(
    null,
  )
  const [detailTab, setDetailTab] = useState<ModuleDetailTab>('features')
  const [notice, setNotice] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  // Create module variant dialog
  const [createOpen, setCreateOpen] = useState(false)
  const [newCode, setNewCode] = useState('')
  const [newName, setNewName] = useState('')
  const [newDiffNote, setNewDiffNote] = useState('')
  const [newTechStack, setNewTechStack] = useState<string[]>([
    'React / TypeScript',
    'PostgreSQL',
  ])
  const [newStatus, setNewStatus] = useState<AssetStatus>('draft')

  // Add item to module variant dialog
  const [addItemOpen, setAddItemOpen] = useState(false)
  const [atomSearchText, setAtomSearchText] = useState('')
  const [selectedAtomId, setSelectedAtomId] = useState('')
  const [newItemGroup, setNewItemGroup] = useState('核心功能')
  const [newItemMode, setNewItemMode] = useState<RequirementMode>('required')

  // COW in-place edit drawer state
  const [editingItem, setEditingItem] =
    useState<ModuleVariantItemDetail | null>(null)
  const [cowStrategy, setCowStrategy] = useState<CowStrategy>('fork_variant')
  const [cowNewCode, setCowNewCode] = useState('')
  const [cowName, setCowName] = useState('')
  const [cowStatement, setCowStatement] = useState('')
  const [cowFeatureGroup, setCowFeatureGroup] = useState('')
  const [cowRequirementMode, setCowRequirementMode] =
    useState<RequirementMode>('required')
  const [cowEstimate, setCowEstimate] = useState<EstimateDraft>(() =>
    estimateToDraft(null),
  )
  const [cowClearOverride, setCowClearOverride] = useState(false)

  const variantsQuery = useQuery({
    queryKey: ['module-variants'],
    queryFn: () => listModuleVariants(),
  })

  const variants = useMemo(() => variantsQuery.data ?? [], [variantsQuery.data])

  const activeVariantCount = useMemo(
    () => variants.filter((item) => item.status === 'active').length,
    [variants],
  )

  const filteredVariants = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return variants.filter((item) => {
      if (statusFilter !== 'all' && item.status !== statusFilter) return false
      if (!kw) return true
      return (
        item.code.toLowerCase().includes(kw) ||
        item.name.toLowerCase().includes(kw) ||
        (item.diff_note ?? '').toLowerCase().includes(kw)
      )
    })
  }, [variants, keyword, statusFilter])

  const activeVariantId =
    selectedVariantId && variants.some((v) => v.id === selectedVariantId)
      ? selectedVariantId
      : (filteredVariants[0]?.id ?? null)

  const detailQuery = useQuery({
    queryKey: ['module-variant', activeVariantId],
    queryFn: () => getModuleVariant(activeVariantId as string),
    enabled: Boolean(activeVariantId),
  })

  const variantLineageQuery = useQuery({
    queryKey: ['module-variant-lineage', activeVariantId],
    queryFn: () => getModuleVariantLineage(activeVariantId as string),
    enabled: Boolean(activeVariantId),
  })

  const atomLineageQuery = useQuery({
    queryKey: ['atom-lineage', editingItem?.atom_id],
    queryFn: () => getAtomLineage(editingItem?.atom_id ?? ''),
    enabled: Boolean(editingItem?.atom_id),
  })

  const atomSearchQuery = useQuery({
    queryKey: ['module-add-atom-search', atomSearchText],
    queryFn: () =>
      searchAtoms({
        q: atomSearchText.trim(),
        includeDrafts: true,
        limit: 30,
        offset: 0,
      }),
    enabled: addItemOpen,
  })

  const createVariantMutation = useMutation({
    mutationFn: () =>
      createModuleVariant({
        code: newCode.trim().toUpperCase(),
        name: newName.trim(),
        diff_note: newDiffNote.trim() || null,
        tech_stack: newTechStack,
        status: newStatus,
      }),
    onSuccess: async (created) => {
      setCreateOpen(false)
      setSelectedVariantId(created.id)
      setDetailTab('features')
      setNotice(`已新建功能模块变体 ${created.code} · ${created.name}`)
      setActionError(null)
      await queryClient.invalidateQueries({ queryKey: ['module-variants'] })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '新建模块变体失败')
    },
  })

  const deleteVariantMutation = useMutation({
    mutationFn: (variantId: string) => deleteModuleVariant(variantId),
    onSuccess: async (_res, deletedId) => {
      if (selectedVariantId === deletedId) setSelectedVariantId(null)
      setNotice('已删除功能模块变体')
      setActionError(null)
      queryClient.removeQueries({ queryKey: ['module-variant', deletedId] })
      queryClient.removeQueries({
        queryKey: ['module-variant-lineage', deletedId],
      })
      await queryClient.invalidateQueries({ queryKey: ['module-variants'] })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '删除模块变体失败')
    },
  })

  const addItemMutation = useMutation({
    mutationFn: () =>
      addModuleVariantItem(activeVariantId as string, {
        atom_id: selectedAtomId,
        feature_group: newItemGroup.trim() || '核心功能',
        requirement_mode: newItemMode,
        sort_order: (detailQuery.data?.items.length ?? 0) + 1,
      }),
    onSuccess: async (res) => {
      setAddItemOpen(false)
      setSelectedAtomId('')
      setNotice(
        `已向模块变体 ${res.variant.code} 添加标准功能，模块总工时更新为 ${formatHours(res.variant.total_hours)}`,
      )
      setActionError(null)
      queryClient.setQueryData(['module-variant', res.variant.id], res.variant)
      await queryClient.invalidateQueries({ queryKey: ['module-variants'] })
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '添加标准功能失败')
    },
  })

  const removeItemMutation = useMutation({
    mutationFn: (itemId: string) =>
      removeModuleVariantItem(activeVariantId as string, itemId),
    onSuccess: async (res) => {
      setNotice(
        `已从模块变体移除该标准功能，模块总工时更新为 ${formatHours(res.variant.total_hours)}`,
      )
      setActionError(null)
      queryClient.setQueryData(['module-variant', res.variant.id], res.variant)
      await queryClient.invalidateQueries({ queryKey: ['module-variants'] })
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '移除标准功能失败')
    },
  })

  const cowMutation = useMutation({
    mutationFn: () => {
      if (!editingItem || !activeVariantId) {
        throw new Error('未选中待编辑的标准功能项')
      }
      const estimate = draftToEstimate(cowEstimate)
      const payload: EditFeatureCowInput = {
        strategy: cowStrategy,
        feature_group: cowFeatureGroup.trim() || editingItem.feature_group,
        requirement_mode: cowRequirementMode,
      }
      if (cowStrategy === 'fork_variant') {
        if (cowNewCode.trim())
          payload.new_code = cowNewCode.trim().toUpperCase()
        payload.name = cowName.trim() || editingItem.atom_name
        payload.statement = cowStatement
        payload.estimate = estimate
      } else if (cowStrategy === 'update_master') {
        payload.name = cowName.trim() || editingItem.atom_name
        payload.statement = cowStatement
        payload.estimate = estimate
      } else {
        if (cowClearOverride) {
          payload.clear_local_estimate_override = true
        } else {
          payload.local_estimate_override = estimate
        }
      }
      return editFeatureCow(activeVariantId, editingItem.id, payload)
    },
    onSuccess: async (result) => {
      const strategyText =
        result.strategy === 'fork_variant'
          ? `已派生标准功能新变体 ${result.atom_code}（v${result.semver}）并替换本行，未影响其他引用模块`
          : result.strategy === 'update_master'
            ? `已升级标准功能母版 ${result.atom_code} 至 v${result.semver}，同步更新 ${result.affected_module_variant_ids.length} 个引用模块（未篡改已锁版项目快照）`
            : `已保存本模块局部覆盖（未修改标准功能库母版 ${result.atom_code}）`
      setNotice(
        `${strategyText}；模块总工时已重算为 ${formatHours(result.variant.total_hours)}（${formatDays(result.variant.total_days)}）`,
      )
      setActionError(null)
      setEditingItem(null)
      queryClient.setQueryData(
        ['module-variant', result.variant.id],
        result.variant,
      )
      await queryClient.invalidateQueries({ queryKey: ['module-variants'] })
      await queryClient.invalidateQueries({ queryKey: ['atom-lineage'] })
      await queryClient.invalidateQueries({ queryKey: ['industry-solutions'] })
      await queryClient.invalidateQueries({ queryKey: ['industry-solution'] })
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : '原地编辑提交失败')
    },
  })

  const openCreateDialog = () => {
    setNewCode(nextVariantCode(variants.length))
    setNewName('')
    setNewDiffNote('')
    setNewTechStack(['React / TypeScript', 'PostgreSQL'])
    setNewStatus('draft')
    setActionError(null)
    setCreateOpen(true)
  }

  const openCowDrawer = (item: ModuleVariantItemDetail) => {
    setEditingItem(item)
    setCowStrategy('fork_variant')
    setCowNewCode('')
    setCowName(item.atom_name)
    setCowStatement(item.statement || '')
    setCowFeatureGroup(item.feature_group)
    setCowRequirementMode(item.requirement_mode)
    setCowEstimate(estimateToDraft(item.effective_estimate))
    setCowClearOverride(false)
    setActionError(null)
  }

  const openAddItemDialog = (detail: ModuleVariantDetail) => {
    setAtomSearchText('')
    setSelectedAtomId('')
    setNewItemGroup(detail.groups[0]?.feature_group || '核心功能')
    setNewItemMode('required')
    setActionError(null)
    setAddItemOpen(true)
  }

  const toggleTechStack = (tech: string) => {
    setNewTechStack((prev) =>
      prev.includes(tech)
        ? prev.filter((item) => item !== tech)
        : [...prev, tech],
    )
  }

  const detail = detailQuery.data
  const lineage = variantLineageQuery.data
  const atomLineage = atomLineageQuery.data
  const draftTotalHours = sumDraftHours(cowEstimate)

  return {
    variantsQuery,
    variants,
    activeVariantCount,
    filteredVariants,
    keyword,
    setKeyword,
    statusFilter,
    setStatusFilter,
    activeVariantId,
    setSelectedVariantId,
    detailQuery,
    variantLineageQuery,
    atomLineageQuery,
    atomSearchQuery,
    createVariantMutation,
    deleteVariantMutation,
    addItemMutation,
    removeItemMutation,
    cowMutation,
    detailTab,
    setDetailTab,
    notice,
    setNotice,
    actionError,
    setActionError,
    createOpen,
    setCreateOpen,
    newCode,
    setNewCode,
    newName,
    setNewName,
    newDiffNote,
    setNewDiffNote,
    newTechStack,
    newStatus,
    setNewStatus,
    addItemOpen,
    setAddItemOpen,
    atomSearchText,
    setAtomSearchText,
    selectedAtomId,
    setSelectedAtomId,
    newItemGroup,
    setNewItemGroup,
    newItemMode,
    setNewItemMode,
    editingItem,
    setEditingItem,
    cowStrategy,
    setCowStrategy,
    cowNewCode,
    setCowNewCode,
    cowName,
    setCowName,
    cowStatement,
    setCowStatement,
    cowFeatureGroup,
    setCowFeatureGroup,
    cowRequirementMode,
    setCowRequirementMode,
    cowEstimate,
    setCowEstimate,
    cowClearOverride,
    setCowClearOverride,
    openCreateDialog,
    openCowDrawer,
    openAddItemDialog,
    toggleTechStack,
    detail,
    lineage,
    atomLineage,
    draftTotalHours,
  }
}
