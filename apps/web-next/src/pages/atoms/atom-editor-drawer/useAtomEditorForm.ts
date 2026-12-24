import { type Dispatch, type SetStateAction, useMemo, useState } from 'react'
import { statusOf } from '../atomMeta'
import { ROLE_FIELDS } from './constants'
import {
  defaultAtomCode,
  emptyEstimate,
  estimateToDraft,
  makeLocalId,
  nextMinorSemver,
  parseHours,
  stringList,
} from './helpers'
import type {
  AcceptanceDraft,
  CriterionCategory,
  FormProps,
  ReuseScope,
  RoleKey,
  RuleDraft,
} from './types'
import { useAtomEditorSave } from './useAtomEditorSave'

export function useAtomEditorForm({
  isEdit,
  atomId,
  existing,
  suggestedSequence,
  onSaved,
}: FormProps) {
  const currentVersion = existing?.current_version ?? null
  const isEditingDraft = Boolean(
    isEdit &&
      currentVersion &&
      (currentVersion.status === 'draft' || currentVersion.status === 'review'),
  )

  const [code, setCode] = useState(() =>
    isEdit && existing ? existing.code : defaultAtomCode(suggestedSequence),
  )
  const [name, setName] = useState(() =>
    isEdit && existing ? existing.name : '',
  )
  const [semver, setSemver] = useState(() => {
    if (!isEdit || !existing) return '0.1.0'
    if (isEditingDraft && currentVersion) return currentVersion.semver
    return nextMinorSemver(existing.versions, currentVersion?.semver ?? '1.0.0')
  })
  const [modulePath, setModulePath] = useState(() =>
    isEdit && existing ? existing.module_path || '' : '',
  )
  const [reuseScope, setReuseScope] = useState<ReuseScope>(() =>
    isEdit && existing ? (existing.reuse_scope ?? 'generic') : 'generic',
  )
  const [statement, setStatement] = useState(() =>
    isEdit && currentVersion ? (currentVersion.statement ?? '') : '',
  )
  const [techStacks, setTechStacks] = useState<string[]>(() =>
    isEdit && existing ? stringList(existing.content?.tech_stacks) : [],
  )
  const [terminals, setTerminals] = useState<string[]>(() =>
    isEdit && existing ? stringList(existing.scope?.terminals) : ['Web管理端'],
  )
  const [roles, setRoles] = useState<string[]>(() =>
    isEdit && existing ? stringList(existing.scope?.roles) : ['业务操作员'],
  )
  const [rules, setRules] = useState<RuleDraft[]>(() => {
    if (isEdit && existing) {
      const loaded = (existing.rules ?? [])
        .map((item) => (typeof item === 'string' ? item : String(item ?? '')))
        .filter((item) => item.trim().length > 0)
      if (loaded.length > 0) {
        return loaded.map((text, index) => ({ localId: `rule-${index}`, text }))
      }
    }
    return [{ localId: 'rule-init', text: '' }]
  })
  const [acceptance, setAcceptance] = useState<AcceptanceDraft[]>(() => {
    if (isEdit && existing?.acceptance_criteria?.length) {
      return existing.acceptance_criteria.map((item, index) => ({
        localId: item.id || `ac-${index}`,
        category: (item.category ?? 'main') as CriterionCategory,
        scenario: item.scenario ?? '',
        given: item.given ?? '',
        when: item.when ?? '',
        // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
        then: item.then ?? '',
      }))
    }
    return [
      {
        localId: 'ac-init',
        category: 'main',
        scenario: '',
        given: '',
        when: '',
        // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
        then: '',
      },
    ]
  })
  const [estimate, setEstimate] = useState<Record<RoleKey, string>>(() =>
    isEdit && currentVersion
      ? estimateToDraft(currentVersion.estimate)
      : emptyEstimate(),
  )

  const totalHours = useMemo(() => {
    let sum = 0
    for (const field of ROLE_FIELDS) {
      const parsed = parseHours(estimate[field.key])
      if (parsed !== null) sum += parsed
    }
    return Math.round(sum * 100) / 100
  }, [estimate])

  const toggleItem = (
    setter: Dispatch<SetStateAction<string[]>>,
    value: string,
  ) => {
    setter((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value],
    )
  }

  const updateAcceptance = (
    localId: string,
    patch: Partial<Omit<AcceptanceDraft, 'localId'>>,
  ) => {
    setAcceptance((prev) =>
      prev.map((item) =>
        item.localId === localId ? { ...item, ...patch } : item,
      ),
    )
  }

  const removeAcceptance = (localId: string) => {
    setAcceptance((prev) => prev.filter((item) => item.localId !== localId))
  }

  const addAcceptance = () => {
    setAcceptance((prev) => [
      ...prev,
      {
        localId: makeLocalId('ac'),
        category: prev.length === 0 ? 'main' : 'exception',
        scenario: '',
        given: '',
        when: '',
        // biome-ignore lint/suspicious/noThenProperty: then 是 BDD 验收字段，字段名由前后端契约锁定（后端读 item.get("then")），值恒为字符串并非 thenable
        then: '',
      },
    ])
  }

  const updateRule = (localId: string, text: string) => {
    setRules((prev) =>
      prev.map((item) => (item.localId === localId ? { ...item, text } : item)),
    )
  }

  const removeRule = (localId: string) => {
    setRules((prev) => prev.filter((item) => item.localId !== localId))
  }

  const addRule = () => {
    setRules((prev) => [...prev, { localId: makeLocalId('rule'), text: '' }])
  }

  const { formError, saveMutation, submitIntent } = useAtomEditorSave({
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
  })

  const currentStatusMeta = currentVersion
    ? statusOf(currentVersion.status)
    : null

  return {
    acceptance,
    addAcceptance,
    addRule,
    code,
    currentStatusMeta,
    currentVersion,
    estimate,
    formError,
    isEditingDraft,
    modulePath,
    name,
    removeAcceptance,
    removeRule,
    reuseScope,
    roles,
    rules,
    saveMutation,
    semver,
    setCode,
    setEstimate,
    setName,
    setModulePath,
    setReuseScope,
    setRoles,
    setSemver,
    setStatement,
    setTechStacks,
    setTerminals,
    statement,
    submitIntent,
    techStacks,
    terminals,
    toggleItem,
    totalHours,
    updateAcceptance,
    updateRule,
  }
}
