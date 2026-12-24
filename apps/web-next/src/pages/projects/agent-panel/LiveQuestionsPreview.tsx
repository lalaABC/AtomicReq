import { Text, VStack } from '@astryxdesign/core'
import { useSyncExternalStore } from 'react'
import type { ConfirmationQuestionState } from './constants'
import {
  getEarlyAnswersSnapshot,
  getEarlyQuestionsSnapshot,
  setEarlyAnswer,
  subscribe as subscribeLiveReply,
} from './liveReplyStore'
import { RunQuestionCards } from './RunQuestionCards'

/**
 * 题卡早产交互：模型刚通过 submit_requirement_analysis 校验就立刻渲染完整题卡，
 * 用户的作答先暂存在 liveReplyStore，等 done 拿到权威 run_id 后自动批量落库。
 */
export function LiveQuestionsPreview({
  projectEndpoints = [],
  projectTechStack = [],
}: {
  projectEndpoints?: string[]
  projectTechStack?: string[]
}) {
  const rawQuestions = useSyncExternalStore(
    subscribeLiveReply,
    getEarlyQuestionsSnapshot,
  )
  const earlyAnswers = useSyncExternalStore(
    subscribeLiveReply,
    getEarlyAnswersSnapshot,
  )
  if (rawQuestions.length === 0) return null
  const items: ConfirmationQuestionState[] = rawQuestions.map((raw, idx) => {
    const base =
      typeof raw === 'string'
        ? { question: raw, required: true, options: [] }
        : raw
    return {
      run_id: '__early__',
      index: idx,
      question: base.question,
      why: base.why ?? null,
      options: base.options ?? [],
      kind: (base as { kind?: ConfirmationQuestionState['kind'] }).kind ?? null,
      unit: (base as { unit?: string }).unit,
      columns: (base as { columns?: string[] }).columns,
      rows: (base as { rows?: string[][] }).rows,
      fields: (base as { fields?: ConfirmationQuestionState['fields'] }).fields,
      required: base.required ?? true,
      answer: earlyAnswers[idx] ?? null,
    }
  })
  return (
    <VStack gap={2} paddingBlockStart={2}>
      <Text type="supporting" color="secondary">
        已生成 {items.length} 张确认卡，可直接点选（回复完成后自动保存）
      </Text>
      <RunQuestionCards
        questions={items}
        editable
        busy={false}
        projectEndpoints={projectEndpoints}
        projectTechStack={projectTechStack}
        onAnswer={(item, answer) => setEarlyAnswer(item.index, answer)}
      />
    </VStack>
  )
}
