import {
  Button,
  Card,
  HStack,
  StackItem,
  Text,
  TextInput,
  ToggleButton,
  VStack,
} from '@astryxdesign/core'
import { TextArea } from '@astryxdesign/core/TextArea'
import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import { useState } from 'react'
import type { ConfirmationQuestionState } from './constants'
import { FreeInput } from './FreeInput'
import { EndpointsForm, MultiForm, TechStackForm } from './QuestionCardForms'
import { FieldsForm, TableForm } from './QuestionCardInputs'
import {
  optionAnswerValue,
  type QuestionCardSubmit,
  questionKind,
  questionStateKey,
} from './questionCards'

const cardStyles = stylex.create({
  shell: {
    borderWidth: 1,
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    borderRadius: radiusVars['--radius-container'],
    backgroundColor: colorVars['--color-background-surface'],
  },
  optionRow: {
    borderWidth: 1,
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    borderRadius: radiusVars['--radius-element'],
    paddingBlock: 'var(--spacing-2)',
    paddingInline: 'var(--spacing-3)',
    backgroundColor: colorVars['--color-background-surface'],
  },
  optionRowSelected: {
    borderColor: colorVars['--color-accent'],
    backgroundColor: colorVars['--color-background-muted'],
  },
  answeredBar: {
    backgroundColor: colorVars['--color-background-muted'],
    borderRadius: radiusVars['--radius-element'],
    paddingBlock: 'var(--spacing-2)',
    paddingInline: 'var(--spacing-3)',
  },
  impactChip: {
    backgroundColor: colorVars['--color-background-muted'],
    borderRadius: radiusVars['--radius-full'],
    paddingBlock: 2,
    paddingInline: 'var(--spacing-2)',
  },
})

type CardProps = {
  item: ConfirmationQuestionState
  editable: boolean
  busy: boolean
  projectEndpoints: string[]
  projectTechStack: string[]
  onAnswer: QuestionCardSubmit
}

function OptionRows({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const options = item.options ?? []
  return (
    <VStack gap={2}>
      {options.map((option) => {
        const value = optionAnswerValue(option)
        const selected = (item.answer ?? '').trim() === value
        return (
          <HStack
            key={value}
            gap={3}
            hAlign="between"
            vAlign="center"
            wrap="wrap"
            xstyle={[
              cardStyles.optionRow,
              selected ? cardStyles.optionRowSelected : null,
            ]}
          >
            <VStack gap={0} style={{ flex: 1, minWidth: 0 }}>
              <Text type="body" weight="medium" wordBreak="break-word">
                {option.label}
              </Text>
              {value !== option.label.trim() ? (
                <Text type="supporting" wordBreak="break-word">
                  {value}
                </Text>
              ) : null}
            </VStack>
            <HStack gap={2} vAlign="center" wrap="nowrap">
              {option.impact?.trim() ? (
                <HStack xstyle={cardStyles.impactChip}>
                  <Text type="supporting">{option.impact.trim()}</Text>
                </HStack>
              ) : null}
              <Button
                label={selected ? '已选' : '选择'}
                size="sm"
                variant={selected ? 'primary' : 'secondary'}
                isDisabled={busy}
                onClick={() => onAnswer(item, value)}
              />
            </HStack>
          </HStack>
        )
      })}
    </VStack>
  )
}

function ConfirmForm({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const options = item.options ?? []
  if (options.length === 0) {
    return (
      <FreeInput
        placeholder="输入确认口径，按 Enter 提交"
        busy={busy}
        onSubmit={(value) => onAnswer(item, value)}
      />
    )
  }
  return (
    <HStack gap={2} wrap="wrap">
      {options.map((option) => (
        <ToggleButton
          key={optionAnswerValue(option)}
          label={option.label}
          size="sm"
          isDisabled={busy}
          onPressedChange={() => onAnswer(item, optionAnswerValue(option))}
        />
      ))}
    </HStack>
  )
}

function NumberForm({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const unit = item.unit ?? ''
  const [value, setValue] = useState('')
  const submit = () => {
    const text = value.trim()
    if (!text) return
    onAnswer(item, `${text}${unit}`)
    setValue('')
  }
  return (
    <VStack gap={2}>
      <HStack gap={2} vAlign="center" wrap="nowrap">
        <StackItem size="static" style={{ width: '9rem' }}>
          <TextInput
            label="数量"
            isLabelHidden
            size="sm"
            width="100%"
            isDisabled={busy}
            value={value}
            onChange={setValue}
          />
        </StackItem>
        {unit ? <Text type="supporting">{unit}</Text> : null}
        <Button
          label="提交"
          size="sm"
          variant="primary"
          isDisabled={busy || !value.trim()}
          onClick={submit}
        />
      </HStack>
      {(item.options ?? []).length > 0 && (
        <HStack gap={1} wrap="wrap">
          {item.options?.map((option) => (
            <ToggleButton
              key={optionAnswerValue(option)}
              label={option.label}
              size="sm"
              isDisabled={busy}
              onPressedChange={() =>
                onAnswer(item, `${optionAnswerValue(option)}${unit}`)
              }
            />
          ))}
        </HStack>
      )}
    </VStack>
  )
}

function TextForm({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const [draft, setDraft] = useState('')
  return (
    <VStack gap={2}>
      <TextArea
        label="客户原话"
        isLabelHidden
        rows={3}
        width="100%"
        isDisabled={busy}
        placeholder="客户怎么说就怎么贴，原文直接入档"
        value={draft}
        onChange={setDraft}
      />
      <HStack hAlign="end" gap={2} vAlign="center" wrap="wrap">
        <Button
          label="提交"
          size="sm"
          variant="primary"
          isDisabled={busy || !draft.trim()}
          onClick={() => {
            onAnswer(item, draft.trim())
            setDraft('')
          }}
        />
      </HStack>
    </VStack>
  )
}

function QuestionCardBody(props: CardProps) {
  const { item, editable, busy } = props
  const kind = questionKind(item)
  const answer = (item.answer ?? '').trim()
  const answered = Boolean(answer)
  // 改答：记录点改答时的答案快照，重新提交后 item.answer 变化即自动退出改答态
  const [editingFrom, setEditingFrom] = useState<string | null>(null)
  const reediting = editingFrom !== null && editingFrom === answer
  const showForm = editable && (!answered || reediting)

  const form = (() => {
    switch (kind) {
      case 'single':
        return (
          <VStack gap={2}>
            <OptionRows item={item} busy={busy} onAnswer={props.onAnswer} />
            <FreeInput
              placeholder="或输入其他口径，按 Enter 确认"
              busy={busy}
              onSubmit={(value) => props.onAnswer(item, value)}
            />
          </VStack>
        )
      case 'multi':
        return <MultiForm item={item} busy={busy} onAnswer={props.onAnswer} />
      case 'endpoints':
        return (
          <EndpointsForm
            item={item}
            busy={busy}
            projectEndpoints={props.projectEndpoints}
            onAnswer={props.onAnswer}
          />
        )
      case 'tech_stack':
        return (
          <TechStackForm
            item={item}
            busy={busy}
            projectTechStack={props.projectTechStack}
            onAnswer={props.onAnswer}
          />
        )
      case 'confirm':
        return <ConfirmForm item={item} busy={busy} onAnswer={props.onAnswer} />
      case 'number':
        return <NumberForm item={item} busy={busy} onAnswer={props.onAnswer} />
      case 'text':
        return <TextForm item={item} busy={busy} onAnswer={props.onAnswer} />
      case 'fields':
        return <FieldsForm item={item} busy={busy} onAnswer={props.onAnswer} />
      case 'table':
        return <TableForm item={item} busy={busy} onAnswer={props.onAnswer} />
      default:
        return null
    }
  })()

  return (
    <VStack gap={3}>
      <VStack gap={1}>
        <Text type="body" weight="semibold" wordBreak="break-word">
          {item.question}
        </Text>
        {item.why?.trim() ? (
          <Text type="supporting" wordBreak="break-word">
            为什么要确认：{item.why.trim()}
          </Text>
        ) : null}
        {!item.required && !answered ? (
          <Text type="supporting" wordBreak="break-word">
            选填 · 不答不阻塞方案
          </Text>
        ) : null}
      </VStack>
      {showForm ? form : null}
      {answered && !reediting ? (
        <HStack
          gap={2}
          hAlign="between"
          vAlign="center"
          wrap="wrap"
          xstyle={cardStyles.answeredBar}
        >
          <Text type="body" weight="medium" wordBreak="break-word">
            已确认：{answer}
          </Text>
          {editable ? (
            <Button
              label="改答"
              size="sm"
              variant="secondary"
              onClick={() => setEditingFrom(answer)}
            />
          ) : null}
        </HStack>
      ) : null}
    </VStack>
  )
}

function QuestionCard(props: CardProps) {
  return (
    <Card padding={4} xstyle={cardStyles.shell}>
      <QuestionCardBody {...props} />
    </Card>
  )
}

export function RunQuestionCards({
  questions,
  editable,
  busy,
  projectEndpoints,
  projectTechStack,
  onAnswer,
}: {
  questions: ConfirmationQuestionState[]
  editable: boolean
  busy: boolean
  projectEndpoints: string[]
  projectTechStack: string[]
  onAnswer: QuestionCardSubmit
}) {
  return (
    <VStack gap={3} width="100%" data-testid="inline-question-cards">
      {questions.map((item) => (
        <QuestionCard
          key={questionStateKey(item.run_id, item.index)}
          item={item}
          editable={editable}
          busy={busy}
          projectEndpoints={projectEndpoints}
          projectTechStack={projectTechStack}
          onAnswer={onAnswer}
        />
      ))}
    </VStack>
  )
}
