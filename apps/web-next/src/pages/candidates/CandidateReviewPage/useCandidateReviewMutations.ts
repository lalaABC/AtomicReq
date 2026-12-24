import { useMutation } from '@tanstack/react-query'
import {
  ApiError,
  acceptCandidate,
  aiTweakCandidate,
  draftGrowthCandidate,
  type GrowthDraft,
  rejectCandidate,
} from '../../../api/client'
import {
  appliedTweaks,
  extractAcceptanceStrings,
  hasDraft,
  patchCandidateDraft,
  promotionMeta,
} from './helpers'
import type { ExtendedCandidateItem } from './types'
import type { CandidateReviewState } from './useCandidateReviewState'

export function useCandidateReviewMutations(state: CandidateReviewState) {
  const {
    activeItem,
    activePromotionType,
    statementDraft,
    roleEstimate,
    reuseFactor,
    effectiveOriginalHours,
    aiAssistPrompt,
    aiTweakPrompt,
    editPromotionType,
    editCode,
    editName,
    editModulePath,
    editDomain,
    setActiveTab,
    setActiveId,
    setNote,
    setRawText,
    setNewDraftOpen,
    setReclassifyOpen,
    setEditedForId,
    setAiAssistPrompt,
    setAiAssistReply,
    setAiTweakPrompt,
    setAiTweakReply,
    setReuseFactor,
    advanceToNext,
    refreshQueries,
    openReclassifyDialog,
  } = state
  const patchMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string
      payload: Parameters<typeof patchCandidateDraft>[1]
    }) => patchCandidateDraft(id, payload),
    onSuccess: async () => {
      await refreshQueries()
    },
    onError: (error) =>
      setNote(error instanceof Error ? error.message : '保存草案修改失败'),
  })

  const draftMutation = useMutation({
    mutationFn: (text: string) => draftGrowthCandidate(text),
    onSuccess: async (created) => {
      setRawText('')
      setNewDraftOpen(false)
      setActiveTab('pending')
      setActiveId(created.id)
      setNote('AI 脱敏草案已生成，请核对归类落点、复用工时与验收标准后再签核。')
      await refreshQueries()
    },
    onError: (error) =>
      setNote(error instanceof Error ? error.message : '草案生成失败'),
  })

  const aiAssistMutation = useMutation({
    mutationFn: async () => {
      if (!activeItem) throw new Error('当前无选中的待审项')
      const draft = hasDraft(activeItem) ? activeItem.draft : null
      const contextText = [
        `原待审资产：${draft?.name || activeItem.statement || '未命名'}`,
        `当前归类：${promotionMeta(activePromotionType).label}，落点：${activeItem.module_path || '未分类'}`,
        `当前说明：${statementDraft}`,
        `原五岗位工时(h)：产品 ${roleEstimate.product} / UI ${roleEstimate.design} / 前端 ${roleEstimate.frontend} / 后端 ${roleEstimate.backend} / 测试 ${roleEstimate.test}`,
        `审核人微调指令：${aiAssistPrompt.trim()}`,
      ].join('\n')
      return (await draftGrowthCandidate(contextText)) as ExtendedCandidateItem
    },
    onSuccess: async (created) => {
      setAiAssistPrompt('')
      const reply =
        hasDraft(created) && created.draft.reply
          ? created.draft.reply
          : `已按微调指令生成优化草案「${hasDraft(created) ? created.draft.name : created.id}」，并加入待审队列。`
      setAiAssistReply(reply)
      setActiveId(created.id)
      setNote('AI 辅助微调已完成，已自动切换至最新优化草案供核对。')
      await refreshQueries()
    },
    onError: (error) =>
      setAiAssistReply(
        error instanceof Error
          ? `AI 微调未成功：${error.message}`
          : 'AI 微调失败',
      ),
  })

  const aiTweakMutation = useMutation({
    mutationFn: async () => {
      if (!activeItem) throw new Error('当前无选中的待审项')
      return (await aiTweakCandidate(
        activeItem.id,
        aiTweakPrompt.trim(),
      )) as ExtendedCandidateItem
    },
    onSuccess: async (updated) => {
      setAiTweakPrompt('')
      const applied = appliedTweaks(updated)
      setAiTweakReply(
        applied.length
          ? `已就地微调当前待审项：${applied.join('；')}，ROI 已按最新工时与复用系数重算。`
          : '未识别到可执行的微调指令，ROI 已按当前工时与复用系数重算。',
      )
      // 丢弃本地人工覆盖，改用服务端微调后的草案与 ROI。
      setEditedForId(null)
      setNote('AI 已就地微调当前待审项并重算 ROI，请核对后再签核。')
      await refreshQueries()
    },
    onError: (error) =>
      setAiTweakReply(
        error instanceof Error
          ? `AI 微调失败：${error.message}`
          : 'AI 微调失败',
      ),
  })

  const acceptMutation = useMutation({
    mutationFn: async (item: ExtendedCandidateItem) => {
      const draft = hasDraft(item) ? item.draft : null
      const baseCode = draft?.code || `STD-${item.id.slice(-6).toUpperCase()}`
      const baseName =
        draft?.name || item.statement?.slice(0, 40) || '新标准资产'
      const acceptDraft: GrowthDraft = {
        code: baseCode,
        name: baseName,
        statement: statementDraft.trim() || draft?.statement || item.raw_text,
        module_path: item.module_path || draft?.module_path || '未分类',
        domain: draft?.domain ?? null,
        sanitized_text: draft?.sanitized_text || item.raw_text,
        estimate: roleEstimate,
        acceptance: extractAcceptanceStrings(draft?.acceptance),
        confidence: item.confidence,
        reply: draft?.reply || '',
        questions: draft?.questions || [],
        model: draft?.model || '',
        promotion_type: activePromotionType,
      }
      return acceptCandidate(item.id, acceptDraft)
    },
    onSuccess: async (_res, item) => {
      advanceToNext(item.id)
      setNote('已批准入库并自动切换至下一条待审项。')
      await refreshQueries()
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.status === 409) {
        if (error.code === 'ATOM_CODE_EXISTS') {
          // 编码被占用：打开改码弹窗，人工改码确认后可重试，候选保持待审。
          openReclassifyDialog()
          setNote(
            '该资产编码已被占用，请在「改类型 / 归属」中改码后重新批准入库。',
          )
          return
        }
        if (error.details?.next_action === 'refresh_candidates') {
          setNote('该候选已完成裁决，请查看最新队列。')
          await refreshQueries()
          return
        }
      }
      if (
        error instanceof ApiError &&
        error.status === 422 &&
        error.validation.some(
          (issue) =>
            Array.isArray(issue.loc) && issue.loc.join('.') === 'body.code',
        )
      ) {
        openReclassifyDialog()
        setNote('资产编码格式无效，请在「改类型 / 归属」中改码后重新批准入库。')
        return
      }
      setNote(error instanceof Error ? error.message : '批准入库失败')
    },
  })

  const rejectMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason?: string }) =>
      rejectCandidate(id, reason || '审核人忽略归档'),
    onSuccess: async (_res, vars) => {
      advanceToNext(vars.id)
      setNote('已忽略归档，未写入标准资产库，并自动切换至下一条待审项。')
      await refreshQueries()
    },
    onError: async (error) => {
      if (
        error instanceof ApiError &&
        error.status === 409 &&
        error.details?.next_action === 'refresh_candidates'
      ) {
        setNote('该候选已完成裁决，请查看最新队列。')
        await refreshQueries()
        return
      }
      setNote(error instanceof Error ? error.message : '忽略归档失败')
    },
  })

  const handleReuseFactorSwitch = (factor: number) => {
    setReuseFactor(factor)
    if (!activeItem) return
    patchMutation.mutate(
      {
        id: activeItem.id,
        payload: {
          reuse_factor: factor,
          original_hours: effectiveOriginalHours,
        },
      },
      {
        onSuccess: () => {
          setNote(
            `复用系数已切换并持久化为 ${Math.round(factor * 100)}%，ROI 已实时更新。`,
          )
        },
      },
    )
  }

  const handleSaveRoleEstimate = () => {
    if (!activeItem) return
    patchMutation.mutate(
      {
        id: activeItem.id,
        payload: {
          estimate: roleEstimate,
          original_hours: effectiveOriginalHours,
          reuse_factor: reuseFactor,
          statement: statementDraft.trim() || undefined,
        },
      },
      {
        onSuccess: () => {
          setNote('五岗位工时与说明已保存并同步刷新 ROI 测算。')
        },
      },
    )
  }

  const handleSaveReclassify = () => {
    if (!activeItem) return
    patchMutation.mutate(
      {
        id: activeItem.id,
        payload: {
          promotion_type: editPromotionType,
          code: editCode.trim() || undefined,
          name: editName.trim() || undefined,
          module_path: editModulePath.trim() || '未分类',
          domain: editDomain.trim() || null,
        },
      },
      {
        onSuccess: () => {
          setReclassifyOpen(false)
          setNote(
            `已更新资产归类为「${promotionMeta(editPromotionType).label}」并保存落点路径。`,
          )
        },
      },
    )
  }

  return {
    patchMutation,
    draftMutation,
    aiAssistMutation,
    aiTweakMutation,
    acceptMutation,
    rejectMutation,
    handleReuseFactorSwitch,
    handleSaveRoleEstimate,
    handleSaveReclassify,
  }
}

export type CandidateReviewMutations = ReturnType<
  typeof useCandidateReviewMutations
>
