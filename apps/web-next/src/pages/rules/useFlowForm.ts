import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  aiDraftProcess,
  type BusinessProcessItem,
  createProcess,
  getProcess,
  type IndustrySolutionSummary,
  request,
} from '../../api/client'
import {
  draftFlowSteps,
  matchSolutionIds,
  nextCode,
  parseFlowFromPrompt,
  syncSolutionsMembership,
} from './ruleFlowsDraft'
import type {
  AiTurnNote,
  AssetStatusValue,
  ScopeValue,
  StepDraftRow,
  StepTypeValue,
} from './ruleFlowsShared'

type Params = {
  processes: BusinessProcessItem[]
  solutions: IndustrySolutionSummary[]
  solutionsByFlowId: Map<string, IndustrySolutionSummary[]>
  setSelectedProcessId: (id: string | null) => void
  setNotice: (notice: string | null) => void
}

export function useFlowForm({
  processes,
  solutions,
  solutionsByFlowId,
  setSelectedProcessId,
  setNotice,
}: Params) {
  const queryClient = useQueryClient()
  const [flowDialogOpen, setFlowDialogOpen] = useState(false)
  const [editingProcessId, setEditingProcessId] = useState<string | null>(null)
  const [loadingEditProcess, setLoadingEditProcess] = useState(false)
  const [flowFormExpanded, setFlowFormExpanded] = useState(false)
  const [flowAiPrompt, setFlowAiPrompt] = useState('')
  const [flowAiHistory, setFlowAiHistory] = useState<AiTurnNote[]>([])
  const [flowCode, setFlowCode] = useState('')
  const [flowName, setFlowName] = useState('')
  const [flowScope, setFlowScope] = useState<ScopeValue>('universal')
  const [flowStatus, setFlowStatus] = useState<AssetStatusValue>('active')
  const [flowDesc, setFlowDesc] = useState('')
  const [flowSla, setFlowSla] = useState('')
  const [flowSteps, setFlowSteps] = useState<StepDraftRow[]>([])
  const [flowSolutionIds, setFlowSolutionIds] = useState<string[]>([])

  const saveProcessMutation = useMutation({
    mutationFn: async () => {
      const normalizedSteps = flowSteps
        .filter((row) => row.stepKey.trim())
        .map((row, index) => ({
          seq: index + 1,
          step_key: row.stepKey.trim(),
          step_type: row.stepType,
          role: row.role.trim() || null,
          condition: row.condition.trim() || null,
          reject_branch: row.rejectBranch.trim() || null,
          optional: false,
        }))

      const saved = editingProcessId
        ? await request<BusinessProcessItem>(
            `/processes/${encodeURIComponent(editingProcessId)}`,
            {
              method: 'PATCH',
              body: JSON.stringify({
                name: flowName.trim(),
                scope: flowScope,
                status: flowStatus,
                description: flowDesc.trim() || null,
                sla_policy: flowSla.trim() || null,
                steps: normalizedSteps,
              }),
            },
          )
        : await createProcess({
            code: flowCode.trim(),
            name: flowName.trim(),
            scope: flowScope,
            description: flowDesc.trim() || null,
            sla_policy: flowSla.trim() || null,
            status: flowStatus,
            version: '1.0.0',
            steps: normalizedSteps,
          })

      await syncSolutionsMembership(
        solutions,
        'flow_ids',
        saved.id,
        flowSolutionIds,
      )
      return saved
    },
    onSuccess: async (saved) => {
      const wasEdit = Boolean(editingProcessId)
      setFlowDialogOpen(false)
      setEditingProcessId(null)
      setSelectedProcessId(saved.id)
      setNotice(
        `${wasEdit ? '已更新' : '已新增'}通用业务流程 ${saved.code} · ${saved.name}`,
      )
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['processes-library'] }),
        queryClient.invalidateQueries({
          queryKey: ['process-detail', saved.id],
        }),
        queryClient.invalidateQueries({ queryKey: ['industry-solutions'] }),
      ])
    },
  })

  const flowDraftMutation = useMutation({
    mutationFn: (prompt: string) => aiDraftProcess(prompt),
    onSuccess: (draft) => {
      const steps = draftFlowSteps(draft)
      setFlowName(draft.name)
      setFlowDesc(draft.description || '')
      setFlowSla(draft.sla_policy || '')
      setFlowScope(draft.scope)
      if (steps.length) setFlowSteps(steps)
      const matched = matchSolutionIds(
        draft.description || draft.name,
        solutions,
      )
      if (matched.length) {
        setFlowSolutionIds((prev) => Array.from(new Set([...prev, ...matched])))
      }
      setFlowAiHistory((prev) => [
        ...prev,
        {
          id: `ai-f-${Date.now()}`,
          prompt: draft.description || draft.name,
          summary: `已起草流程「${draft.name}」，共生成 ${steps.length} 个流转节点${draft.sla_policy ? `，SLA：${draft.sla_policy}` : ''}，并自动填入表单。草案编码 ${draft.code}。`,
        },
      ])
      setFlowAiPrompt('')
    },
  })

  const openCreateFlow = () => {
    setEditingProcessId(null)
    setFlowFormExpanded(false)
    setFlowAiPrompt('')
    setFlowAiHistory([])
    setFlowCode(nextCode('FL', processes.length))
    setFlowName('')
    setFlowScope('universal')
    setFlowStatus('active')
    setFlowDesc('')
    setFlowSla('')
    setFlowSteps([
      {
        id: `s-${Date.now()}-1`,
        stepKey: 'submit',
        stepType: 'requirement',
        role: '申请人',
        condition: '发起申请',
        rejectBranch: '',
      },
      {
        id: `s-${Date.now()}-2`,
        stepKey: 'approve',
        stepType: 'approval',
        role: '审批负责人',
        condition: '人工复核并签核',
        rejectBranch: '驳回至发起人',
      },
    ])
    setFlowSolutionIds([])
    saveProcessMutation.reset()
    setFlowDialogOpen(true)
  }

  const openEditFlow = async (item: BusinessProcessItem) => {
    setEditingProcessId(item.id)
    setFlowFormExpanded(true)
    setFlowAiPrompt('')
    setFlowAiHistory([])
    setFlowCode(item.code)
    setFlowName(item.name)
    setFlowScope((item.scope as ScopeValue) || 'universal')
    setFlowStatus((item.status as AssetStatusValue) || 'active')
    setFlowDesc(item.description || '')
    setFlowSla(item.sla_policy || '')
    setFlowSolutionIds(
      (solutionsByFlowId.get(item.id) ?? []).map((sol) => sol.id),
    )
    saveProcessMutation.reset()
    setFlowDialogOpen(true)

    setLoadingEditProcess(true)
    try {
      const detail = await getProcess(item.id)
      setFlowDesc(detail.description || '')
      setFlowSla(detail.sla_policy || '')
      const loadedSteps = (detail.steps ?? []).map((step, idx) => ({
        id: step.id || `s-${idx + 1}`,
        stepKey: step.step_key,
        stepType: (step.step_type as StepTypeValue) || 'requirement',
        role: step.role || '',
        condition: step.condition || '',
        rejectBranch: step.reject_branch || '',
      }))
      setFlowSteps(
        loadedSteps.length
          ? loadedSteps
          : [
              {
                id: `s-${Date.now()}-1`,
                stepKey: 'submit',
                stepType: 'requirement',
                role: '申请人',
                condition: '发起申请',
                rejectBranch: '',
              },
            ],
      )
    } finally {
      setLoadingEditProcess(false)
    }
  }

  const handleFlowAiExtract = () => {
    if (!flowAiPrompt.trim()) return
    const result = parseFlowFromPrompt(flowAiPrompt, solutions)
    setFlowName(result.name)
    setFlowDesc(result.description)
    setFlowSla(result.slaPolicy)
    setFlowSteps(result.steps)
    if (result.matchedSolutionIds.length) {
      setFlowSolutionIds((prev) =>
        Array.from(new Set([...prev, ...result.matchedSolutionIds])),
      )
    }
    setFlowAiHistory((prev) => [
      ...prev,
      {
        id: `ai-f-${Date.now()}`,
        prompt: flowAiPrompt.trim(),
        summary: result.summary,
      },
    ])
    setFlowAiPrompt('')
  }

  const flowFormReady = Boolean(
    flowCode.trim() &&
      flowName.trim() &&
      flowSteps.some((step) => step.stepKey.trim()),
  )
  return {
    flowDialogOpen,
    setFlowDialogOpen,
    editingProcessId,
    loadingEditProcess,
    flowFormExpanded,
    setFlowFormExpanded,
    flowAiPrompt,
    setFlowAiPrompt,
    flowAiHistory,
    flowCode,
    setFlowCode,
    flowName,
    setFlowName,
    flowScope,
    setFlowScope,
    flowStatus,
    setFlowStatus,
    flowDesc,
    setFlowDesc,
    flowSla,
    setFlowSla,
    flowSteps,
    setFlowSteps,
    flowSolutionIds,
    setFlowSolutionIds,
    saveProcessMutation,
    flowDraftMutation,
    flowFormReady,
    openCreateFlow,
    openEditFlow,
    handleFlowAiExtract,
  }
}

export type FlowFormController = ReturnType<typeof useFlowForm>
