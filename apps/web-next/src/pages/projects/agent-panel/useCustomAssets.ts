import { useEffect, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import type { CustomRuleItem } from './constants'

export type CustomAssets = {
  customRules: CustomRuleItem[]
  removeCustomRule: (id: string) => void
  saveCustomRule: (rule: CustomRuleItem, andSubmit: boolean) => void
  submitCustomRule: (rule: CustomRuleItem) => void
}

/**
 * 会话内的自定义业务规则草稿。
 * 流程已改为项目级实体（见 useProjectFlows），不再放浏览器会话存储。
 */
export function useCustomAssets({
  project,
  userId,
  submit,
}: {
  project: ProjectDetail
  userId: string
  submit: (raw?: string, initialKey?: string) => Promise<void>
}): CustomAssets {
  const [customRules, setCustomRules] = useState<CustomRuleItem[]>(() => {
    try {
      const raw = sessionStorage.getItem(
        `atomicreq_custom_rules:${userId}:${project.id}`,
      )
      return raw ? (JSON.parse(raw) as CustomRuleItem[]) : []
    } catch {
      return []
    }
  })

  useEffect(() => {
    if (customRules.length > 0) {
      sessionStorage.setItem(
        `atomicreq_custom_rules:${userId}:${project.id}`,
        JSON.stringify(customRules),
      )
    } else {
      sessionStorage.removeItem(
        `atomicreq_custom_rules:${userId}:${project.id}`,
      )
    }
  }, [customRules, project.id, userId])

  const submitRulePrompt = (rule: CustomRuleItem) => {
    void submit(
      `请将以下项目业务规则补充纳入本项目方案并关联对应功能：\n规则名称：${rule.name}\n规则说明：${rule.statement}`,
    )
  }

  return {
    customRules,
    removeCustomRule: (id) =>
      setCustomRules((prev) => prev.filter((item) => item.id !== id)),
    saveCustomRule: (rule, andSubmit) => {
      setCustomRules((prev) => [rule, ...prev])
      if (andSubmit) submitRulePrompt(rule)
    },
    submitCustomRule: submitRulePrompt,
  }
}
