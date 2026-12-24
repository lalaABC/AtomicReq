import { useState } from 'react'
import type {
  AssemblyCandidate,
  ProjectDetail,
  ProjectRequirement,
} from '../../../api/client'
import type { ConfirmationQuestionState } from './constants'
import {
  buildAggregatedWechatScript,
  candidateOriginMeta,
  candidateTitle,
  requirementOriginKey,
} from './helpers'

export type WechatScript = {
  open: boolean
  draft: string
  copied: boolean
  greenfieldCount: number
  openDialog: () => void
  setOpen: (open: boolean) => void
  setDraft: (value: string) => void
  copy: () => Promise<void>
}

export function useWechatScript({
  project,
  includedRequirements,
  pendingCandidates,
  confirmationData,
  setActionError,
}: {
  project: ProjectDetail
  includedRequirements: ProjectRequirement[]
  pendingCandidates: AssemblyCandidate[]
  confirmationData: ConfirmationQuestionState[]
  setActionError: (message: string | null) => void
}): WechatScript {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [copied, setCopied] = useState(false)

  const greenfieldCount =
    includedRequirements.filter((r) => requirementOriginKey(r) === 'greenfield')
      .length +
    pendingCandidates.filter((c) => candidateOriginMeta(c).label === '库外共创')
      .length

  const openDialog = () => {
    const openQuestions = confirmationData
      .filter((item) => item.required && !item.answer)
      .map((item) => item.question)
    const greenfieldItems: Array<{ name: string; hours: number }> = []
    const seenGreenfield = new Set<string>()
    for (const req of includedRequirements) {
      if (requirementOriginKey(req) === 'greenfield') {
        const key = req.name.trim().toLowerCase()
        if (!seenGreenfield.has(key)) {
          seenGreenfield.add(key)
          greenfieldItems.push({
            name: req.name,
            hours: Number(req.estimate_total ?? 0),
          })
        }
      }
    }
    for (const cand of pendingCandidates) {
      if (candidateOriginMeta(cand).label === '库外共创') {
        const title = candidateTitle(cand)
        const key = title.trim().toLowerCase()
        if (!seenGreenfield.has(key)) {
          seenGreenfield.add(key)
          greenfieldItems.push({
            name: title,
            hours: Number(cand.estimate_total ?? 0),
          })
        }
      }
    }
    setDraft(
      buildAggregatedWechatScript(project.name, openQuestions, greenfieldItems),
    )
    setCopied(false)
    setOpen(true)
  }

  const copy = async () => {
    if (!draft.trim()) return
    try {
      await navigator.clipboard.writeText(draft)
      setCopied(true)
      window.setTimeout(() => {
        setCopied(false)
      }, 2000)
    } catch {
      setActionError('浏览器未授予剪贴板权限，请手动复制话术文本。')
    }
  }

  return {
    open,
    draft,
    copied,
    greenfieldCount,
    openDialog,
    setOpen,
    setDraft,
    copy,
  }
}
