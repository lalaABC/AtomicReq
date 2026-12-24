import {
  Badge,
  Button,
  HStack,
  StatusDot,
  Text,
  TextArea,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { Token } from '@astryxdesign/core/Token'
import type { ConfirmationQuestionOption } from '../../../api/confirmation'
import { toneDotVariant } from '../../../shared/ui'
import type {
  QuestionAnswerStatus,
  QuestionStatusPresentation,
} from './answerChoices'
import {
  buildQuestionChoiceGroups,
  canSaveAnswer,
  effectiveDraft,
  isAnswered,
  isDraftDirty,
  normalizeAnswerText,
  questionStatusPresentation,
} from './answerChoices'

export const CUSTOMER_ANSWER_MAX_LENGTH = 4000

// 只有失败 / 未保存的草稿需要人动作；待填写仅在必答题上才算待办
const STATUS_NEEDS_ACTION: ReadonlySet<QuestionAnswerStatus> = new Set([
  'draft',
  'cleared',
  'error',
])

function QuestionStatusLabel({
  status,
  required,
}: {
  status: QuestionStatusPresentation
  required: boolean
}) {
  const needsAction =
    STATUS_NEEDS_ACTION.has(status.kind) ||
    (status.kind === 'blank' && required)
  if (needsAction) {
    return <Badge variant={status.tone} label={status.label} />
  }
  return (
    <HStack gap={1} vAlign="center" wrap="wrap">
      <StatusDot variant={toneDotVariant(status.tone)} label={status.label} />
      <Text type="supporting">{status.label}</Text>
    </HStack>
  )
}

export type ReviewQuestion = {
  run_id: string
  index: number
  question: string
  why?: string | null
  options?: ConfirmationQuestionOption[]
  answer: string | null
  required: boolean
}

type Props = {
  item: ReviewQuestion
  draft: string | undefined
  saving: boolean
  error: string | null
  canEdit: boolean
  blocked: boolean
  onDraftChange: (value: string) => void
  onSave: () => void
  onReset: () => void
}

export function ReviewQuestionRow({
  item,
  draft,
  saving,
  error,
  canEdit,
  blocked,
  onDraftChange,
  onSave,
  onReset,
}: Props) {
  const answered = isAnswered(item.answer)
  const value = effectiveDraft(item.answer, draft)
  const dirty = isDraftDirty(item.answer, draft)
  const trimmedValue = normalizeAnswerText(value)
  const status = questionStatusPresentation({
    answer: item.answer,
    draft,
    editable: canEdit,
    saving,
    error,
  })
  const canSubmit = canSaveAnswer({
    answer: item.answer,
    draft,
    editable: canEdit && !blocked,
    saving,
  })
  const structuredOptions = (item.options ?? []).filter((opt) =>
    Boolean(opt.label?.trim() || opt.value?.trim()),
  )
  const groups =
    canEdit && structuredOptions.length === 0
      ? buildQuestionChoiceGroups(item.question)
      : []
  const questionLabel = item.question.trim() || `第 ${item.index + 1} 题`

  const meta = (
    <HStack gap={1} vAlign="center" wrap="wrap">
      <Text type="supporting" hasTabularNumbers>
        第 {item.index + 1} 题
      </Text>
      <Token size="sm" label={item.required ? '必答' : '选答'} />
      <QuestionStatusLabel status={status} required={item.required} />
    </HStack>
  )

  if (!canEdit) {
    return (
      <VStack role="group" aria-label={questionLabel} gap={1}>
        {meta}
        <Text type="body" weight="semibold" wordBreak="break-word">
          {questionLabel}
        </Text>
        <Text
          type="body"
          wordBreak="break-word"
          style={{ whiteSpace: 'pre-wrap' }}
        >
          {answered ? item.answer : '客户尚未回复。'}
        </Text>
      </VStack>
    )
  }

  return (
    <Collapsible
      role="group"
      aria-label={questionLabel}
      defaultIsOpen={item.required && !answered}
      trigger={
        <HStack gap={2} vAlign="center" wrap="wrap">
          {meta}
          <Text type="body" weight="semibold" wordBreak="break-word">
            {questionLabel}
          </Text>
        </HStack>
      }
    >
      <VStack gap={2} paddingBlock={2}>
        {item.why?.trim() && (
          <Text type="supporting" wordBreak="break-word">
            确认原因：{item.why.trim()}
          </Text>
        )}
        {structuredOptions.length > 0 && (
          <VStack gap={1}>
            <Text type="supporting" weight="semibold">
              AI 建议选项（点击填入）
            </Text>
            <HStack gap={1} vAlign="center" wrap="wrap">
              {structuredOptions.map((option) => {
                const answerVal = option.value.trim() || option.label.trim()
                return (
                  <Button
                    key={answerVal}
                    label={
                      option.impact?.trim()
                        ? `${option.label}（${option.impact.trim()}）`
                        : option.label
                    }
                    size="sm"
                    variant={
                      trimmedValue === answerVal ? 'primary' : 'secondary'
                    }
                    isDisabled={blocked || saving}
                    onClick={() => onDraftChange(answerVal)}
                  />
                )
              })}
            </HStack>
          </VStack>
        )}
        {groups.map((group) => (
          <HStack key={group.id} gap={1} vAlign="center" wrap="wrap">
            <Text type="supporting" weight="semibold">
              {group.title}
            </Text>
            {group.choices.map((choice) => (
              <Button
                key={choice.id}
                label={choice.label}
                size="sm"
                variant={
                  trimmedValue === choice.label ? 'primary' : 'secondary'
                }
                tooltip={choice.hint}
                isDisabled={blocked || saving}
                onClick={() => onDraftChange(choice.label)}
              />
            ))}
          </HStack>
        ))}

        <TextArea
          label="客户回复"
          value={value}
          rows={2}
          maxLength={CUSTOMER_ANSWER_MAX_LENGTH}
          htmlMaxLength={CUSTOMER_ANSWER_MAX_LENGTH}
          placeholder="填写客户确认结论或微信原话。"
          isDisabled={blocked || saving}
          disabledMessage={
            blocked && !saving ? '操作进行中，稍后可编辑。' : undefined
          }
          onChange={onDraftChange}
        />

        {dirty && trimmedValue === '' && (
          <Text type="supporting">空内容不会保存。</Text>
        )}

        <HStack hAlign="end" gap={2} wrap="wrap">
          {dirty && !saving && (
            <Button
              label="放弃修改"
              size="sm"
              variant="ghost"
              isDisabled={blocked}
              onClick={onReset}
            />
          )}
          {(dirty || !answered || saving) && (
            <Button
              label="保存回复"
              size="sm"
              variant="primary"
              isLoading={saving}
              isDisabled={!canSubmit}
              onClick={onSave}
            />
          )}
        </HStack>

        {error && (
          <Banner status="error" title="保存失败" description={error} />
        )}
      </VStack>
    </Collapsible>
  )
}
