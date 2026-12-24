import { useCallback, useRef, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import type { ConfirmationQuestionState } from './constants'
import { formatAnswerForMessage, questionStateKey } from './questionCards'
import type { ChatComposerState } from './useChatComposer'
import type { ConfirmationQuestions } from './useConfirmationQuestions'

// 批量确认口径：收集用户对澄清问题的作答，全部答完后交由面板提示“继续生成方案”批量提交
export function useAnsweredBatch({
  composer,
  project,
  confirmation,
  setActionError,
}: {
  composer: ChatComposerState
  project: ProjectDetail
  confirmation: ConfirmationQuestions
  setActionError: (message: string | null) => void
}) {
  const [answeredBatch, setAnsweredBatch] = useState<
    Array<{ key: string; question: string; answer: string }>
  >([])
  const composerSubmitRef = useRef(composer.submit)
  composerSubmitRef.current = composer.submit
  const confirmationRef = useRef(confirmation)
  confirmationRef.current = confirmation

  const handleQuestionAnswer = useCallback(
    async (item: ConfirmationQuestionState, answer: string) => {
      try {
        await confirmationRef.current.quickAnswer(
          item.run_id,
          item.index,
          answer,
        )
      } catch (error) {
        setActionError(
          error instanceof Error && error.message.trim()
            ? error.message
            : '保存失败，请重试',
        )
        return
      }
      const trimmed = answer.trim()
      if (!trimmed) return
      const key = questionStateKey(item.run_id, item.index)
      const entry = {
        key,
        question: item.question,
        answer: formatAnswerForMessage(trimmed, item.options),
      }
      setAnsweredBatch((prev) => {
        const existingIdx = prev.findIndex((row) => row.key === key)
        if (existingIdx >= 0) {
          const next = [...prev]
          next[existingIdx] = entry
          return next
        }
        return [...prev, entry]
      })
    },
    [setActionError],
  )

  const hasUnansweredQuestions = confirmation.data.some(
    (item) => !(item.answer ?? '').trim(),
  )

  const readyToContinue =
    !hasUnansweredQuestions &&
    !confirmation.quickAnswerPending &&
    answeredBatch.length > 0 &&
    !composer.sending &&
    !project.revision_locked

  const handleContinueWithAnswers = useCallback(() => {
    if (answeredBatch.length === 0) return
    const batch = answeredBatch
    setAnsweredBatch([])
    const lines = batch.map(
      (item, idx) => `${idx + 1}. ${item.question} -> ${item.answer}`,
    )
    void composerSubmitRef.current(
      `已确认以上澄清问题：\n${lines.join('\n')}\n请根据以上确认口径生成完整的功能清单与业务流程。`,
    )
  }, [answeredBatch])

  return {
    answeredBatch,
    setAnsweredBatch,
    readyToContinue,
    handleQuestionAnswer,
    handleContinueWithAnswers,
  }
}
