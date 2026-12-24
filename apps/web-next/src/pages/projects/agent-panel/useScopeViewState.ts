import { useState } from 'react'

export type ScopeViewState = {
  flowTitle: string
  setFlowTitle: (value: string) => void
  flowSteps: string
  setFlowSteps: (value: string) => void
  flowExceptions: string
  setFlowExceptions: (value: string) => void
  ruleName: string
  setRuleName: (value: string) => void
  ruleStatement: string
  setRuleStatement: (value: string) => void
}

/**
 * 流程与规则表单的输入状态。
 *
 * 清单的搜索与筛选由 ScopeTreePanel 自持：统一树同时管页面、功能与后端能力，
 * 筛选维度比旧的「功能清单」多，交给组件自己收敛更省心。
 */
export function useScopeViewState(): ScopeViewState {
  const [flowTitle, setFlowTitle] = useState('')
  const [flowSteps, setFlowSteps] = useState('')
  const [flowExceptions, setFlowExceptions] = useState('')
  const [ruleName, setRuleName] = useState('')
  const [ruleStatement, setRuleStatement] = useState('')

  return {
    flowTitle,
    setFlowTitle,
    flowSteps,
    setFlowSteps,
    flowExceptions,
    setFlowExceptions,
    ruleName,
    setRuleName,
    ruleStatement,
    setRuleStatement,
  }
}
