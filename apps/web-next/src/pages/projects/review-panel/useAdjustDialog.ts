import { useMemo, useState } from 'react'
import type { ProjectRequirement } from '../../../api/client'
import { ESTIMATE_ROLES } from '../projectMeta'
import {
  type DraftAdjustment,
  hasEstimateChanged,
  normalizeRoleEstimate,
  type RoleEstimate,
  roundHours,
  sumRoleEstimate,
} from '../reviewAdjustments'
import type { EstimateRole } from './types'

export function useAdjustDialog({
  draftAdjustments,
  setDraftAdjustments,
}: {
  draftAdjustments: Record<string, DraftAdjustment>
  setDraftAdjustments: (
    value:
      | Record<string, DraftAdjustment>
      | ((
          prev: Record<string, DraftAdjustment>,
        ) => Record<string, DraftAdjustment>),
  ) => void
}) {
  const [editingReq, setEditingReq] = useState<ProjectRequirement | null>(null)
  const [dialogInputs, setDialogInputs] = useState<
    Record<EstimateRole, string>
  >({
    product: '0',
    design: '0',
    frontend: '0',
    backend: '0',
    test: '0',
  })
  const [dialogReason, setDialogReason] = useState('')

  const openAdjustDialog = (req: ProjectRequirement) => {
    const orig = normalizeRoleEstimate(req.estimate)
    const draft = draftAdjustments[req.id]
    const source = draft?.estimate ?? orig
    setDialogInputs({
      product: String(source.product),
      design: String(source.design),
      frontend: String(source.frontend),
      backend: String(source.backend),
      test: String(source.test),
    })
    setDialogReason(draft?.reason ?? '')
    setEditingReq(req)
  }

  const closeAdjustDialog = () => {
    setEditingReq(null)
    setDialogReason('')
  }

  const dialogEvaluation = useMemo(() => {
    if (!editingReq) return null
    const orig = normalizeRoleEstimate(editingReq.estimate)
    const origSum = sumRoleEstimate(orig)
    const parsed = {} as RoleEstimate
    let validNumbers = true
    for (const key of ESTIMATE_ROLES) {
      const raw = dialogInputs[key].trim()
      const num = Number(raw)
      if (!raw || !Number.isFinite(num) || num < 0) {
        validNumbers = false
        parsed[key] = 0
      } else {
        parsed[key] = roundHours(num)
      }
    }
    const nextSum = sumRoleEstimate(parsed)
    const diff = roundHours(nextSum - origSum)
    const changed = validNumbers && hasEstimateChanged(orig, parsed)
    const reasonOk = !changed || Boolean(dialogReason.trim())
    return {
      orig,
      origSum,
      parsed,
      nextSum,
      diff,
      validNumbers,
      changed,
      reasonOk,
      canConfirm: validNumbers && reasonOk,
    }
  }, [dialogInputs, dialogReason, editingReq])

  const handleSaveDialog = () => {
    if (!editingReq || !dialogEvaluation?.canConfirm) return
    if (!dialogEvaluation.changed) {
      setDraftAdjustments((prev) => {
        const next = { ...prev }
        delete next[editingReq.id]
        return next
      })
    } else {
      setDraftAdjustments((prev) => ({
        ...prev,
        [editingReq.id]: {
          estimate: dialogEvaluation.parsed,
          reason: dialogReason.trim(),
        },
      }))
    }
    closeAdjustDialog()
  }

  const handleResetDialogRow = () => {
    if (!editingReq) return
    setDraftAdjustments((prev) => {
      const next = { ...prev }
      delete next[editingReq.id]
      return next
    })
    closeAdjustDialog()
  }

  return {
    editingReq,
    dialogInputs,
    setDialogInputs,
    dialogReason,
    setDialogReason,
    openAdjustDialog,
    closeAdjustDialog,
    dialogEvaluation,
    handleSaveDialog,
    handleResetDialogRow,
  }
}

export type DialogEvaluation = NonNullable<
  ReturnType<typeof useAdjustDialog>['dialogEvaluation']
>
