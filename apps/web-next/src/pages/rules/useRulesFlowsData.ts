import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import {
  getProcess,
  type IndustrySolutionSummary,
  listIndustrySolutions,
  listProcesses,
  listRules,
} from '../../api/client'
import type { ActiveTab } from './ruleFlowsShared'
import { extractParamRows } from './ruleParams'

type Params = {
  activeTab: ActiveTab
  keyword: string
  selectedRuleId: string | null
  selectedProcessId: string | null
}

export function useRulesFlowsData({
  activeTab,
  keyword,
  selectedRuleId,
  selectedProcessId,
}: Params) {
  const rulesQuery = useQuery({
    queryKey: ['rules-library'],
    queryFn: () => listRules(),
  })

  const processesQuery = useQuery({
    queryKey: ['processes-library'],
    queryFn: () => listProcesses(),
  })

  const solutionsQuery = useQuery({
    queryKey: ['industry-solutions'],
    queryFn: () => listIndustrySolutions(),
  })

  const solutions = useMemo(
    () => solutionsQuery.data ?? [],
    [solutionsQuery.data],
  )

  const solutionsByRuleId = useMemo(() => {
    const map = new Map<string, IndustrySolutionSummary[]>()
    for (const sol of solutions) {
      for (const rId of sol.rule_ids ?? []) {
        const list = map.get(rId) ?? []
        list.push(sol)
        map.set(rId, list)
      }
    }
    return map
  }, [solutions])

  const solutionsByFlowId = useMemo(() => {
    const map = new Map<string, IndustrySolutionSummary[]>()
    for (const sol of solutions) {
      for (const fId of sol.flow_ids ?? []) {
        const list = map.get(fId) ?? []
        list.push(sol)
        map.set(fId, list)
      }
    }
    return map
  }, [solutions])

  const filteredRules = useMemo(() => {
    const q = keyword.trim().toLowerCase()
    const rows = rulesQuery.data ?? []
    if (!q) return rows
    return rows.filter((item) =>
      [item.code, item.name, item.rule_type, item.statement, item.description]
        .filter(Boolean)
        .some((val) => String(val).toLowerCase().includes(q)),
    )
  }, [rulesQuery.data, keyword])

  const filteredProcesses = useMemo(() => {
    const q = keyword.trim().toLowerCase()
    const rows = processesQuery.data ?? []
    if (!q) return rows
    return rows.filter((item) =>
      [item.code, item.name, item.description, item.scope]
        .filter(Boolean)
        .some((val) => String(val).toLowerCase().includes(q)),
    )
  }, [processesQuery.data, keyword])

  const activeRule = useMemo(() => {
    if (!filteredRules.length) return null
    if (selectedRuleId) {
      const found = filteredRules.find((item) => item.id === selectedRuleId)
      if (found) return found
    }
    return filteredRules[0]
  }, [filteredRules, selectedRuleId])

  const activeRuleParamRows = useMemo(
    () => (activeRule ? extractParamRows(activeRule) : []),
    [activeRule],
  )

  const activeProcess = useMemo(() => {
    if (!filteredProcesses.length) return null
    if (selectedProcessId) {
      const found = filteredProcesses.find(
        (item) => item.id === selectedProcessId,
      )
      if (found) return found
    }
    return filteredProcesses[0]
  }, [filteredProcesses, selectedProcessId])

  const activeProcessId = activeProcess?.id ?? null

  const processDetailQuery = useQuery({
    queryKey: ['process-detail', activeProcessId],
    queryFn: () => getProcess(activeProcessId as string),
    enabled: activeTab === 'flows' && Boolean(activeProcessId),
  })
  const activeProcessDetail = processDetailQuery.data ?? activeProcess
  return {
    rulesQuery,
    processesQuery,
    solutions,
    solutionsByRuleId,
    solutionsByFlowId,
    filteredRules,
    filteredProcesses,
    activeRule,
    activeRuleParamRows,
    activeProcess,
    processDetailQuery,
    activeProcessDetail,
  }
}
