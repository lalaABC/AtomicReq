import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  aiDraftRule,
  type BusinessRuleItem,
  createRule,
  type IndustrySolutionSummary,
  request,
} from '../../api/client'
import {
  draftParamRows,
  matchSolutionIds,
  nextCode,
  parseRuleFromPrompt,
  syncSolutionsMembership,
  toParamDraftRows,
} from './ruleFlowsDraft'
import {
  type AiTurnNote,
  type AssetStatusValue,
  draftRuleType,
  type ParamDraftRow,
  ruleTypeLabel,
  type ScopeValue,
  type SeverityValue,
  scopeLabel,
} from './ruleFlowsShared'
import { extractParamSchemaFields, mergeParamSchemaField } from './ruleParams'

type Params = {
  rules: BusinessRuleItem[]
  solutions: IndustrySolutionSummary[]
  solutionsByRuleId: Map<string, IndustrySolutionSummary[]>
  setSelectedRuleId: (id: string | null) => void
  setNotice: (notice: string | null) => void
}

export function useRuleForm({
  rules,
  solutions,
  solutionsByRuleId,
  setSelectedRuleId,
  setNotice,
}: Params) {
  const queryClient = useQueryClient()
  const [ruleDialogOpen, setRuleDialogOpen] = useState(false)
  const [editingRuleId, setEditingRuleId] = useState<string | null>(null)
  const [ruleFormExpanded, setRuleFormExpanded] = useState(false)
  const [ruleAiPrompt, setRuleAiPrompt] = useState('')
  const [ruleAiHistory, setRuleAiHistory] = useState<AiTurnNote[]>([])
  const [ruleCode, setRuleCode] = useState('')
  const [ruleName, setRuleName] = useState('')
  const [ruleType, setRuleType] = useState('validation')
  const [ruleScope, setRuleScope] = useState<ScopeValue>('universal')
  const [ruleSeverity, setRuleSeverity] = useState<SeverityValue>('warning')
  const [ruleStatus, setRuleStatus] = useState<AssetStatusValue>('active')
  const [ruleStatement, setRuleStatement] = useState('')
  const [ruleParams, setRuleParams] = useState<ParamDraftRow[]>([
    { id: 'p-1', key: 'threshold', value: '100', unit: '默认阈值' },
  ])
  const [ruleSolutionIds, setRuleSolutionIds] = useState<string[]>([])

  const saveRuleMutation = useMutation({
    mutationFn: async () => {
      const defaultParams: Record<string, unknown> = {}
      const parameterSchema: Record<string, unknown> = {}
      const editingRule = editingRuleId
        ? rules.find((item) => item.id === editingRuleId)
        : undefined
      const editingFields = editingRule
        ? extractParamSchemaFields(editingRule.parameter_schema ?? {})
        : {}
      for (const row of ruleParams) {
        const cleanKey = row.key.trim()
        if (!cleanKey) continue
        const trimmedVal = row.value.trim()
        const numVal = Number(trimmedVal)
        defaultParams[cleanKey] =
          trimmedVal !== '' && !Number.isNaN(numVal) ? numVal : trimmedVal
        // 保留原 JSON Schema 的 type/enum/minimum 等约束，只覆盖说明文字，
        // 避免编辑后把结构化参数退化成仅 description 的扁平字段。
        const merged = mergeParamSchemaField(
          editingFields[cleanKey],
          row.unit.trim(),
        )
        if (merged) parameterSchema[cleanKey] = merged
      }

      const saved = editingRuleId
        ? await request<BusinessRuleItem>(
            `/rules/${encodeURIComponent(editingRuleId)}`,
            {
              method: 'PATCH',
              body: JSON.stringify({
                name: ruleName.trim(),
                rule_type: ruleType,
                scope: ruleScope,
                severity: ruleSeverity,
                status: ruleStatus,
                statement: ruleStatement.trim(),
                default_params: defaultParams,
                parameter_schema: parameterSchema,
              }),
            },
          )
        : await createRule({
            code: ruleCode.trim(),
            name: ruleName.trim(),
            rule_type: ruleType,
            scope: ruleScope,
            severity: ruleSeverity,
            statement: ruleStatement.trim(),
            default_params: defaultParams,
            parameter_schema: parameterSchema,
            status: ruleStatus,
            version: '1.0.0',
          })

      await syncSolutionsMembership(
        solutions,
        'rule_ids',
        saved.id,
        ruleSolutionIds,
      )
      return saved
    },
    onSuccess: async (saved) => {
      const wasEdit = Boolean(editingRuleId)
      setRuleDialogOpen(false)
      setEditingRuleId(null)
      setSelectedRuleId(saved.id)
      setNotice(
        `${wasEdit ? '已更新' : '已新增'}通用业务规则 ${saved.code} · ${saved.name}`,
      )
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['rules-library'] }),
        queryClient.invalidateQueries({ queryKey: ['industry-solutions'] }),
      ])
    },
  })

  const ruleDraftMutation = useMutation({
    mutationFn: (prompt: string) => aiDraftRule(prompt),
    onSuccess: (draft) => {
      const rows = draftParamRows(draft)
      setRuleName(draft.name)
      setRuleType(draftRuleType(draft.rule_type))
      setRuleScope(draft.scope)
      setRuleStatement(draft.statement)
      if (rows.length) setRuleParams(rows)
      const matched = matchSolutionIds(draft.statement, solutions)
      if (matched.length) {
        setRuleSolutionIds((prev) => Array.from(new Set([...prev, ...matched])))
      }
      setRuleAiHistory((prev) => [
        ...prev,
        {
          id: `ai-r-${Date.now()}`,
          prompt: draft.statement,
          summary: `已起草规则「${draft.name}」（${ruleTypeLabel(draftRuleType(draft.rule_type))} / ${scopeLabel(draft.scope)}），识别 ${rows.length} 项可调参数并自动填入表单。草案编码 ${draft.code}。`,
        },
      ])
      setRuleAiPrompt('')
    },
  })

  const openCreateRule = () => {
    setEditingRuleId(null)
    setRuleFormExpanded(false)
    setRuleAiPrompt('')
    setRuleAiHistory([])
    setRuleCode(nextCode('RL', rules.length))
    setRuleName('')
    setRuleType('validation')
    setRuleScope('universal')
    setRuleSeverity('warning')
    setRuleStatus('active')
    setRuleStatement('')
    setRuleParams([
      { id: `p-${Date.now()}`, key: 'threshold', value: '100', unit: '阈值' },
    ])
    setRuleSolutionIds([])
    saveRuleMutation.reset()
    setRuleDialogOpen(true)
  }

  const openEditRule = (rule: BusinessRuleItem) => {
    setEditingRuleId(rule.id)
    setRuleFormExpanded(true)
    setRuleAiPrompt('')
    setRuleAiHistory([])
    setRuleCode(rule.code)
    setRuleName(rule.name)
    setRuleType(rule.rule_type || 'validation')
    setRuleScope((rule.scope as ScopeValue) || 'universal')
    setRuleSeverity((rule.severity as SeverityValue) || 'warning')
    setRuleStatus((rule.status as AssetStatusValue) || 'active')
    setRuleStatement(rule.statement || '')
    setRuleParams(toParamDraftRows(rule))
    setRuleSolutionIds(
      (solutionsByRuleId.get(rule.id) ?? []).map((sol) => sol.id),
    )
    saveRuleMutation.reset()
    setRuleDialogOpen(true)
  }

  const handleRuleAiExtract = () => {
    if (!ruleAiPrompt.trim()) return
    const result = parseRuleFromPrompt(ruleAiPrompt, solutions)
    setRuleName(result.name)
    setRuleType(result.ruleType)
    setRuleSeverity(result.severity)
    setRuleStatement(result.statement)
    setRuleParams(result.params)
    if (result.matchedSolutionIds.length) {
      setRuleSolutionIds((prev) =>
        Array.from(new Set([...prev, ...result.matchedSolutionIds])),
      )
    }
    setRuleAiHistory((prev) => [
      ...prev,
      {
        id: `ai-r-${Date.now()}`,
        prompt: ruleAiPrompt.trim(),
        summary: result.summary,
      },
    ])
    setRuleAiPrompt('')
  }

  const ruleFormReady = Boolean(
    ruleCode.trim() && ruleName.trim() && ruleStatement.trim(),
  )
  return {
    ruleDialogOpen,
    setRuleDialogOpen,
    editingRuleId,
    ruleFormExpanded,
    setRuleFormExpanded,
    ruleAiPrompt,
    setRuleAiPrompt,
    ruleAiHistory,
    ruleCode,
    setRuleCode,
    ruleName,
    setRuleName,
    ruleType,
    setRuleType,
    ruleScope,
    setRuleScope,
    ruleSeverity,
    setRuleSeverity,
    ruleStatus,
    setRuleStatus,
    ruleStatement,
    setRuleStatement,
    ruleParams,
    setRuleParams,
    ruleSolutionIds,
    setRuleSolutionIds,
    saveRuleMutation,
    ruleDraftMutation,
    ruleFormReady,
    openCreateRule,
    openEditRule,
    handleRuleAiExtract,
  }
}

export type RuleFormController = ReturnType<typeof useRuleForm>
