import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { request } from '../../../api/client'
import { CODE_RE, ROLE_FIELDS, SEMVER_RE } from './constants'
import { parseHours } from './helpers'
import type {
  AcceptanceDraft,
  FullAtomDetail,
  FullAtomVersion,
  ReuseScope,
  RoleKey,
  RuleDraft,
} from './types'

type SaveArgs = {
  isEdit: boolean
  atomId: string | null
  existing?: FullAtomDetail
  isEditingDraft: boolean
  currentVersion: FullAtomVersion | null
  code: string
  name: string
  statement: string
  semver: string
  modulePath: string
  reuseScope: ReuseScope
  estimate: Record<RoleKey, string>
  rules: RuleDraft[]
  acceptance: AcceptanceDraft[]
  terminals: string[]
  roles: string[]
  techStacks: string[]
  onSaved: (atomId: string) => void
}

export function useAtomEditorSave({
  isEdit,
  atomId,
  existing,
  isEditingDraft,
  currentVersion,
  code,
  name,
  statement,
  semver,
  modulePath,
  reuseScope,
  estimate,
  rules,
  acceptance,
  terminals,
  roles,
  techStacks,
  onSaved,
}: SaveArgs) {
  const [formError, setFormError] = useState<string | null>(null)
  const [submitIntent, setSubmitIntent] = useState<'draft' | 'publish' | null>(
    null,
  )

  const saveMutation = useMutation({
    mutationFn: async (publish: boolean) => {
      const trimmedCode = code.trim().toUpperCase()
      const trimmedName = name.trim()
      const trimmedStatement = statement.trim()
      const trimmedSemver = semver.trim()
      const trimmedModulePath = modulePath.trim() || '未分类'

      if (!isEdit && !CODE_RE.test(trimmedCode)) {
        throw new Error('标准功能编码需为 2-64 位字母、数字、-、_ 或 .')
      }
      if (!trimmedName) {
        throw new Error('请填写标准功能名称')
      }
      if (!trimmedStatement) {
        throw new Error('请填写功能说明')
      }
      if ((!isEdit || !isEditingDraft) && !SEMVER_RE.test(trimmedSemver)) {
        throw new Error('版本号格式需为语义化版本，例如 0.1.0 或 1.1.0')
      }

      const estimatePayload: Record<RoleKey, number> = {
        product: 0,
        design: 0,
        frontend: 0,
        backend: 0,
        test: 0,
      }
      for (const field of ROLE_FIELDS) {
        const parsed = parseHours(estimate[field.key])
        if (parsed === null) {
          throw new Error(`${field.label} 必须为非负数字`)
        }
        estimatePayload[field.key] = parsed
      }

      const cleanedRules = rules
        .map((item) => item.text.trim())
        .filter((item) => item.length > 0)

      const cleanedAcceptance = acceptance
        .filter(
          (item) =>
            item.scenario.trim() ||
            item.given.trim() ||
            item.when.trim() ||
            item.then.trim(),
        )
        .map((item, index) => ({
          seq: index + 1,
          category: item.category,
          scenario: item.scenario.trim() || `验收场景 ${index + 1}`,
          given: item.given.trim() || null,
          when: item.when.trim() || null,
          // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
          then: item.then.trim() || null,
        }))

      if (publish) {
        const missing: string[] = []
        if (terminals.length === 0) missing.push('适用终端')
        if (roles.length === 0) missing.push('适用角色')
        if (cleanedRules.length === 0) missing.push('至少 1 条核心业务规则')
        if (!cleanedAcceptance.some((item) => item.category === 'main')) {
          missing.push('至少 1 条主流程验收标准')
        }
        if (missing.length > 0) {
          throw new Error(`发布前缺少必填项：${missing.join('、')}`)
        }
      }

      const mergedScope: Record<string, unknown> = {
        ...(isEdit && existing?.scope ? existing.scope : {}),
        terminals,
        roles,
      }
      const mergedContent: Record<string, unknown> = {
        ...(isEdit && existing?.content ? existing.content : {}),
        tech_stacks: techStacks,
      }

      if (!isEdit) {
        const created = await request<FullAtomDetail>('/atoms', {
          method: 'POST',
          body: JSON.stringify({
            code: trimmedCode,
            name: trimmedName,
            module_path: trimmedModulePath,
            reuse_scope: reuseScope,
            semver: trimmedSemver,
            statement: trimmedStatement,
            scope: mergedScope,
            content: mergedContent,
            rules: cleanedRules,
            estimate: estimatePayload,
            acceptance: cleanedAcceptance,
          }),
        })
        if (publish && created.current_version?.id) {
          await request(
            `/atoms/versions/${encodeURIComponent(created.current_version.id)}/publish`,
            { method: 'POST' },
          )
        }
        return created.id
      }

      const targetAtomId = atomId as string
      await request<FullAtomDetail>(
        `/atoms/${encodeURIComponent(targetAtomId)}`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            name: trimmedName,
            module_path: trimmedModulePath,
            reuse_scope: reuseScope,
          }),
        },
      )

      let targetVersionId: string
      if (isEditingDraft && currentVersion) {
        await request(
          `/atoms/versions/${encodeURIComponent(currentVersion.id)}`,
          {
            method: 'PATCH',
            body: JSON.stringify({
              statement: trimmedStatement,
              scope: mergedScope,
              content: mergedContent,
              rules: cleanedRules,
              estimate: estimatePayload,
              acceptance: cleanedAcceptance,
            }),
          },
        )
        targetVersionId = currentVersion.id
      } else {
        const createdVersion = await request<{ id: string }>(
          `/atoms/${encodeURIComponent(targetAtomId)}/versions`,
          {
            method: 'POST',
            body: JSON.stringify({
              semver: trimmedSemver,
              statement: trimmedStatement,
              scope: mergedScope,
              content: mergedContent,
              rules: cleanedRules,
              estimate: estimatePayload,
              acceptance: cleanedAcceptance,
              supersedes_id: currentVersion?.id ?? null,
            }),
          },
        )
        targetVersionId = createdVersion.id
      }

      if (publish) {
        await request(
          `/atoms/versions/${encodeURIComponent(targetVersionId)}/publish`,
          { method: 'POST' },
        )
      }
      return targetAtomId
    },
    onMutate: (publish) => {
      setFormError(null)
      setSubmitIntent(publish ? 'publish' : 'draft')
    },
    onSuccess: (savedAtomId) => {
      setSubmitIntent(null)
      onSaved(savedAtomId)
    },
    onError: (error) => {
      setSubmitIntent(null)
      setFormError(
        error instanceof Error ? error.message : '保存失败，请稍后重试',
      )
    },
  })

  return { formError, saveMutation, submitIntent }
}
