import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  deleteProjectRequirement,
  draftGrowthCandidate,
  updateProjectRequirement,
} from '../../../api/batch1'
import {
  aiEstimateRequirement,
  createGreenfieldRequirement,
  ESTIMATE_EDIT_PERMISSION,
  type ProjectDetail,
  type ProjectRequirement,
  useHasPermission,
} from '../../../api/client'
import { channelEndpointName, type PageChannel } from '../pageListModel'
import { ESTIMATE_ROLES, estimateRoleLabel, formatHours } from '../projectMeta'

export type ProjectRequirements = {
  includedRequirements: ProjectRequirement[]
  editingReq: ProjectRequirement | null
  editName: string
  setEditName: (value: string) => void
  editPriority: string
  setEditPriority: (value: string) => void
  editHours: Record<string, string>
  setEditHour: (roleKey: string, value: string) => void
  editTotalHours: number
  editSubmitting: boolean
  openEditRequirement: (requirement: ProjectRequirement) => void
  closeEditRequirement: () => void
  saveEdit: () => void
  deletingReqId: string | null
  deleteRequirement: (requirement: ProjectRequirement) => void
  promotingReqId: string | null
  promoteSuccessName: string | null
  /** 关闭「已提报至资产入库待审」提示。 */
  dismissPromoteSuccess: () => void
  promoteRequirement: (requirement: ProjectRequirement) => void
  /** 手工维护工时需要 estimate.edit（商务组长/评审负责人与系统管理员）。 */
  canEditEstimate: boolean
  estimatingReqId: string | null
  estimateRequirement: (requirement: { id: string }) => void
  addReqOpen: boolean
  setAddReqOpen: (open: boolean) => void
  addReqName: string
  setAddReqName: (value: string) => void
  addReqModulePath: string
  setAddReqModulePath: (value: string) => void
  addReqTerminal: string
  setAddReqTerminal: (value: string) => void
  addReqDescription: string
  setAddReqDescription: (value: string) => void
  addReqPriority: string
  setAddReqPriority: (value: string) => void
  addReqSubmitting: boolean
  addReqError: boolean
  addReqErrorMessage: string
  openAddReqDialog: () => void
  openAddReqForPage: (page: {
    module: string
    name: string
    channel: PageChannel
  }) => void
  submitAddRequirement: () => void
}

export function useProjectRequirements({
  project,
  setActionError,
  onRequirementAdded,
}: {
  project: ProjectDetail
  setActionError: (message: string | null) => void
  onRequirementAdded: () => void
}): ProjectRequirements {
  const queryClient = useQueryClient()
  const canEditEstimate = useHasPermission(ESTIMATE_EDIT_PERMISSION)
  const [editingReq, setEditingReq] = useState<ProjectRequirement | null>(null)
  const [editName, setEditName] = useState('')
  const [editPriority, setEditPriority] = useState('P1')
  const [editHours, setEditHours] = useState<Record<string, string>>({})
  const [deletingReqId, setDeletingReqId] = useState<string | null>(null)
  const [promotingReqId, setPromotingReqId] = useState<string | null>(null)
  const [promoteSuccessName, setPromoteSuccessName] = useState<string | null>(
    null,
  )
  const [estimatingReqId, setEstimatingReqId] = useState<string | null>(null)
  const [addReqOpen, setAddReqOpen] = useState(false)
  const [addReqName, setAddReqName] = useState('')
  const [addReqModulePath, setAddReqModulePath] = useState('')
  const [addReqTerminal, setAddReqTerminal] = useState('')
  const [addReqDescription, setAddReqDescription] = useState('')
  const [addReqPriority, setAddReqPriority] = useState('P1')
  const [addReqPageName, setAddReqPageName] = useState('')

  const includedRequirements = useMemo(
    () => project.requirements.filter((row) => row.status === 'included'),
    [project.requirements],
  )

  const invalidateProject = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['project', project.id] }),
      queryClient.invalidateQueries({ queryKey: ['projects'] }),
      queryClient.invalidateQueries({
        queryKey: ['scope-closure-review', project.id],
      }),
      queryClient.invalidateQueries({
        queryKey: ['scope-readiness', project.id],
      }),
    ])

  const openEditRequirement = (req: ProjectRequirement) => {
    const hoursMap: Record<string, string> = {}
    for (const roleKey of ESTIMATE_ROLES) {
      hoursMap[roleKey] = String(req.estimate?.[roleKey] ?? 0)
    }
    setEditName(req.name)
    setEditPriority(req.priority || 'P1')
    setEditHours(hoursMap)
    setEditingReq(req)
    setActionError(null)
  }

  const editTotalHours = ESTIMATE_ROLES.reduce((sum, roleKey) => {
    const parsed = Number(editHours[roleKey] ?? 0)
    return sum + (Number.isFinite(parsed) && parsed >= 0 ? parsed : 0)
  }, 0)

  const editReqMutation = useMutation({
    mutationFn: async () => {
      if (!editingReq) return
      const patch: {
        name: string
        priority: string
        estimate?: Record<string, number>
      } = {
        name: editName.trim(),
        priority: editPriority,
      }
      // 没有工时权限就不带 estimate，避免把只改名称的保存打成 403。
      if (canEditEstimate) {
        const estimate: Record<string, number> = {}
        for (const roleKey of ESTIMATE_ROLES) {
          const parsed = Number(editHours[roleKey] ?? 0)
          if (!Number.isFinite(parsed) || parsed < 0) {
            throw new Error(`${estimateRoleLabel(roleKey)}工时必须为非负数字`)
          }
          estimate[roleKey] = parsed
        }
        patch.estimate = estimate
      }
      await updateProjectRequirement(project.id, editingReq.id, patch)
    },
    onSuccess: async () => {
      setEditingReq(null)
      await invalidateProject()
    },
    onError: (error) => {
      setActionError(error instanceof Error ? error.message : '修改需求失败')
    },
  })

  const deleteReqMutation = useMutation({
    mutationFn: (req: ProjectRequirement) =>
      deleteProjectRequirement(project.id, req.id),
    onMutate: (req) => {
      setDeletingReqId(req.id)
      setActionError(null)
    },
    onSuccess: async () => {
      setDeletingReqId(null)
      await invalidateProject()
    },
    onError: (error) => {
      setDeletingReqId(null)
      setActionError(error instanceof Error ? error.message : '移除需求失败')
    },
  })

  const promoteReqMutation = useMutation({
    mutationFn: (req: ProjectRequirement) => {
      const roleHoursText = ESTIMATE_ROLES.map(
        (key) => `${estimateRoleLabel(key)}${req.estimate?.[key] ?? 0}h`,
      ).join('、')
      const acceptanceTexts = (req.acceptance_overrides ?? [])
        .map((item) => {
          if (typeof item === 'string') return item.trim()
          if (item && typeof item === 'object') {
            const row = item as Record<string, unknown>
            return [row.scenario, row.given, row.when, row.then]
              .map((part) => (typeof part === 'string' ? part.trim() : ''))
              .filter(Boolean)
              .join('：')
          }
          return ''
        })
        .filter(Boolean)
      const rawText = [
        `功能名称：${req.name}`,
        req.custom_module_path || req.module_path
          ? `所属模块：${req.custom_module_path || req.module_path}`
          : '',
        req.terminal ? `适用终端：${req.terminal}` : '',
        req.role ? `主要角色：${req.role}` : '',
        req.description ? `功能说明：${req.description}` : '',
        acceptanceTexts.length > 0
          ? `已确认验收标准：\n${acceptanceTexts.map((line, i) => `${i + 1}. ${line}`).join('\n')}`
          : '',
        `五岗位工时：${roleHoursText}（合计 ${formatHours(req.estimate_total)}）`,
      ]
        .filter(Boolean)
        .join('\n')
      return draftGrowthCandidate({
        raw_text: rawText,
        project_id: project.id,
      })
    },
    onMutate: (req) => {
      setPromotingReqId(req.id)
      setPromoteSuccessName(null)
      setActionError(null)
    },
    onSuccess: async (_data, req) => {
      setPromotingReqId(null)
      setPromoteSuccessName(req.name)
      await queryClient.invalidateQueries({ queryKey: ['candidates'] })
    },
    onError: (error) => {
      setPromotingReqId(null)
      setActionError(
        error instanceof Error ? error.message : '提报入库待审失败',
      )
    },
  })

  // 共创工时不在新增草稿时立即计算，留空等逻辑完善并通过闭环审查后统一评估。
  const estimateMutation = useMutation({
    mutationFn: (req: { id: string }) =>
      aiEstimateRequirement(project.id, req.id),
    onMutate: (req) => {
      setEstimatingReqId(req.id)
      setActionError(null)
    },
    onSuccess: async () => {
      setEstimatingReqId(null)
      await invalidateProject()
    },
    onError: (error) => {
      setEstimatingReqId(null)
      setActionError(
        `${error instanceof Error ? error.message : 'AI 生成工时失败'}，工时待审查评估，可在需求详情中重试`,
      )
    },
  })

  const createGreenfieldMutation = useMutation({
    mutationFn: () => {
      const code = `GF-${Date.now().toString().slice(-6)}`
      return createGreenfieldRequirement(project.id, {
        code,
        name: addReqName.trim(),
        custom_module_path: addReqModulePath.trim() || undefined,
        page_name: addReqPageName.trim() || undefined,
        description: addReqDescription.trim() || undefined,
        priority: addReqPriority,
        terminal: addReqTerminal.trim() || undefined,
      })
    },
    onSuccess: async () => {
      setAddReqOpen(false)
      setAddReqName('')
      setAddReqModulePath('')
      setAddReqPageName('')
      setAddReqTerminal('')
      setAddReqDescription('')
      setAddReqPriority('P1')
      onRequirementAdded()
      await invalidateProject()
    },
    onError: (error) => {
      setActionError(error instanceof Error ? error.message : '新增需求失败')
    },
  })

  const openAddReqDialog = () => {
    createGreenfieldMutation.reset()
    setActionError(null)
    setAddReqName('')
    setAddReqModulePath('')
    setAddReqPageName('')
    setAddReqTerminal('')
    setAddReqDescription('')
    setAddReqPriority('P1')
    setAddReqOpen(true)
  }

  const openAddReqForPage = (page: {
    module: string
    name: string
    channel: PageChannel
  }) => {
    createGreenfieldMutation.reset()
    setActionError(null)
    setAddReqName('')
    setAddReqModulePath(page.module)
    setAddReqPageName(page.name)
    setAddReqTerminal(channelEndpointName(page.channel))
    setAddReqDescription('')
    setAddReqPriority('P1')
    setAddReqOpen(true)
  }

  const handleAddReqOpenChange = (open: boolean) => {
    if (open) createGreenfieldMutation.reset()
    setAddReqOpen(open)
  }

  return {
    includedRequirements,
    editingReq,
    editName,
    setEditName,
    editPriority,
    setEditPriority,
    editHours,
    setEditHour: (roleKey, value) =>
      setEditHours((previous) => ({ ...previous, [roleKey]: value })),
    editTotalHours,
    editSubmitting: editReqMutation.isPending,
    openEditRequirement,
    closeEditRequirement: () => setEditingReq(null),
    saveEdit: () => editReqMutation.mutate(),
    deletingReqId,
    deleteRequirement: (req) => deleteReqMutation.mutate(req),
    promotingReqId,
    promoteSuccessName,
    dismissPromoteSuccess: () => setPromoteSuccessName(null),
    promoteRequirement: (req) => promoteReqMutation.mutate(req),
    canEditEstimate,
    estimatingReqId,
    estimateRequirement: (req) => estimateMutation.mutate(req),
    addReqOpen,
    setAddReqOpen: handleAddReqOpenChange,
    addReqName,
    setAddReqName,
    addReqModulePath,
    setAddReqModulePath,
    addReqTerminal,
    setAddReqTerminal,
    addReqDescription,
    setAddReqDescription,
    addReqPriority,
    setAddReqPriority,
    addReqSubmitting: createGreenfieldMutation.isPending,
    addReqError: createGreenfieldMutation.isError,
    addReqErrorMessage:
      createGreenfieldMutation.error instanceof Error
        ? createGreenfieldMutation.error.message
        : '请检查填写内容后重试',
    openAddReqDialog,
    openAddReqForPage,
    submitAddRequirement: () => createGreenfieldMutation.mutate(),
  }
}
