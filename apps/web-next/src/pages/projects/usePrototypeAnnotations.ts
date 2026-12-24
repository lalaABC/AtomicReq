import { useMutation } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import {
  deletePrototypeAnnotation,
  lockPrototypePage,
  openPrototypePreview,
  type ProjectDetail,
  type PrototypeAnnotation,
  revisePrototypePage,
  unlockPrototypePage,
  updatePrototypeAnnotation,
  writePrototypePageField,
} from '../../api/client'
import { isPageLockedError } from './projectPrototypeModel'
import type { PrototypeDirectoryState } from './usePrototypeDirectory'
import type { PrototypeCoreState } from './usePrototypePanelCore'
import type { PrototypeStageState } from './usePrototypeStage'

export function usePrototypeAnnotations(
  project: ProjectDetail,
  core: PrototypeCoreState,
  directory: PrototypeDirectoryState,
  stage: PrototypeStageState,
) {
  const {
    activePrototype,
    cache,
    annotationsQuery,
    refreshDocument,
    detailQuery,
    setError,
    setLockBlockedMessage,
    setNotice,
    setBusy,
    setLockingPageId,
    drawerTab,
    pendingRevise,
    setPendingRevise,
  } = core
  const { selectedPageId } = directory
  const { setViewerBaseUrl, setRevisionTick } = stage

  // 局部修改表单（自然语言意见 + 结构化字段反写）
  const [reviseInstruction, setReviseInstruction] = useState('')
  const [reviseSelector, setReviseSelector] = useState('')
  const [reviseAnnotationId, setReviseAnnotationId] = useState('')
  const [rowId, setRowId] = useState('')
  const [fieldName, setFieldName] = useState('')
  const [fieldNote, setFieldNote] = useState('')
  const [required, setRequired] = useState('yes')

  // 离开局部修改表单或换页即丢弃关联批注，避免提交时把无关批注标成已解决
  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖变化本身就是触发条件
  useEffect(() => {
    setReviseAnnotationId('')
  }, [drawerTab, selectedPageId])

  const pageAnnotations = useMemo<PrototypeAnnotation[]>(() => {
    const all = annotationsQuery.data?.annotations ?? []
    if (!selectedPageId) return all
    return all.filter((item) => item.pageId === selectedPageId)
  }, [annotationsQuery.data?.annotations, selectedPageId])

  const openAnnotationCount = useMemo(
    () => pageAnnotations.filter((item) => item.status !== 'resolved').length,
    [pageAnnotations],
  )

  const toggleLockMutation = useMutation({
    mutationFn: async (params: { targetPageId: string; locked: boolean }) => {
      if (!activePrototype) throw new Error('当前项目尚无原型实例')
      setLockingPageId(params.targetPageId)
      return params.locked
        ? unlockPrototypePage(activePrototype.id, params.targetPageId)
        : lockPrototypePage(activePrototype.id, params.targetPageId)
    },
    onSuccess: async (updated, vars) => {
      cache.setQueryData(['prototype-detail', updated.id], updated)
      await cache.invalidateQueries({
        queryKey: ['project-prototypes', project.id],
      })
      setLockBlockedMessage(null)
      setError(null)
      setNotice(
        vars.locked
          ? `已解除页面 ${vars.targetPageId} 的人工精修锁，现可重新生成或重绘`
          : `已为页面 ${vars.targetPageId} 开启人工精修锁，批量重绘将自动保护不被覆盖`,
      )
    },
    onError: (cause) => {
      setError(cause instanceof Error ? cause.message : '更新人工精修锁失败')
    },
    onSettled: () => {
      setLockingPageId(null)
    },
  })

  const resolveAnnotationMutation = useMutation({
    mutationFn: async (params: { id: string; status: 'open' | 'resolved' }) => {
      if (!activePrototype) throw new Error('当前项目尚无原型实例')
      return updatePrototypeAnnotation(activePrototype.id, params.id, {
        status: params.status,
      })
    },
    onSuccess: () => {
      refreshDocument()
      void annotationsQuery.refetch()
    },
    onError: (cause) => {
      setError(cause instanceof Error ? cause.message : '更新批注状态失败')
    },
  })

  const deleteAnnotationMutation = useMutation({
    mutationFn: async (id: string) => {
      if (!activePrototype) throw new Error('当前项目尚无原型实例')
      return deletePrototypeAnnotation(activePrototype.id, id)
    },
    onSuccess: () => {
      refreshDocument()
      void annotationsQuery.refetch()
      setNotice('已删除该条批注')
    },
    onError: (cause) => {
      setError(cause instanceof Error ? cause.message : '删除批注失败')
    },
  })

  const includedRows = project.requirements.filter(
    (row) => row.status === 'included',
  )
  const selectedRow = rowId || includedRows[0]?.id || ''

  // 确认弹窗后执行局部修改（支持已锁页面自动临时解锁 -> 修改 -> 自动加精修锁）
  const executeConfirmedRevise = async () => {
    if (!pendingRevise || !activePrototype || project.revision_locked) return
    const task = pendingRevise
    setPendingRevise(null)
    setBusy(true)
    setError(null)
    setNotice('')
    try {
      if (task.isLocked) {
        await unlockPrototypePage(activePrototype.id, task.pageId)
      }
      if (task.kind === 'instruction') {
        await revisePrototypePage(activePrototype.id, {
          pageId: task.pageId,
          scope: task.selector ? 'region' : 'page',
          selector: task.selector || undefined,
          instruction: task.instruction,
          annotationIds: task.annotationId ? [task.annotationId] : undefined,
        })
        refreshDocument()
        await lockPrototypePage(activePrototype.id, task.pageId)
        await detailQuery.refetch()
        await annotationsQuery.refetch()
        const preview = await openPrototypePreview(activePrototype.id)
        setViewerBaseUrl(preview.viewerUrl)
        setRevisionTick((t) => t + 1)
        setReviseInstruction('')
        setReviseSelector('')
        setReviseAnnotationId('')
        setNotice(
          `页面 ${task.pageTitle} 已完成 AI 局部修改，并自动开启精修锁防止被覆盖`,
        )
      } else {
        const result = await writePrototypePageField(
          activePrototype.id,
          task.pageId,
          {
            requirementId: task.requirementId,
            name: task.fieldName,
            description: task.fieldNote,
            required: task.required,
          },
        )
        await lockPrototypePage(activePrototype.id, task.pageId)
        await cache.invalidateQueries({ queryKey: ['project', project.id] })
        await detailQuery.refetch()
        const preview = await openPrototypePreview(activePrototype.id)
        setViewerBaseUrl(preview.viewerUrl)
        setRevisionTick(result.revision)
        setFieldName('')
        setFieldNote('')
        setNotice(
          `页面第 ${result.revision} 版已更新并同步反写至方案清单（已自动加精修锁）`,
        )
      }
    } catch (cause) {
      if (isPageLockedError(cause)) {
        setLockBlockedMessage(
          cause instanceof Error
            ? cause.message
            : '目标页面已启用人工精修锁，请先解锁再微调。',
        )
      } else {
        setError(cause instanceof Error ? cause.message : '局部修改失败')
      }
    } finally {
      setBusy(false)
    }
  }

  return {
    reviseInstruction,
    setReviseInstruction,
    reviseSelector,
    setReviseSelector,
    reviseAnnotationId,
    setReviseAnnotationId,
    rowId,
    setRowId,
    fieldName,
    setFieldName,
    fieldNote,
    setFieldNote,
    required,
    setRequired,
    includedRows,
    selectedRow,
    pageAnnotations,
    openAnnotationCount,
    toggleLockMutation,
    resolveAnnotationMutation,
    deleteAnnotationMutation,
    executeConfirmedRevise,
  }
}

export type PrototypeAnnotationsState = ReturnType<
  typeof usePrototypeAnnotations
>
