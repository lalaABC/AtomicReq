import {
  Button,
  HStack,
  StackItem,
  Text,
  TextInput,
  ToggleButton,
  VStack,
} from '@astryxdesign/core'
import { useState } from 'react'
import { TERMINALS } from '../createProjectModel'
import {
  ADMIN_STACKS,
  BACKEND_STACKS,
  CLIENT_STACKS,
  DEFAULT_ADMIN_STACK,
  DEFAULT_BACKEND_STACK,
  DEFAULT_CLIENT_STACK,
  splitTechStack,
} from '../projectAttributePresets'
import type { ConfirmationQuestionState } from './constants'
import {
  formatEndpointsAnswer,
  formatTechStackAnswer,
  parseEndpointsAnswer,
  parseTechStackAnswer,
  type QuestionCardSubmit,
  type TechStackParts,
} from './questionCards'

export function MultiForm({
  item,
  busy,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  onAnswer: QuestionCardSubmit
}) {
  const options = item.options ?? []
  const [selected, setSelected] = useState<string[]>([])
  const [draft, setDraft] = useState('')

  const toggle = (value: string) => {
    setSelected((previous) =>
      previous.includes(value)
        ? previous.filter((name) => name !== value)
        : [...previous, value],
    )
  }

  const submit = () => {
    const values = [...selected]
    const extra = draft.trim()
    if (extra && !values.includes(extra)) values.push(extra)
    if (values.length === 0) return
    onAnswer(item, values.join('、'))
    setSelected([])
    setDraft('')
  }

  return (
    <VStack gap={2}>
      {options.length > 0 && (
        <HStack gap={1} wrap="wrap">
          {options.map((option) => {
            const value = option.value.trim() || option.label.trim()
            return (
              <ToggleButton
                key={value}
                label={option.label}
                size="sm"
                isPressed={selected.includes(value)}
                isDisabled={busy}
                onPressedChange={() => toggle(value)}
              />
            )
          })}
        </HStack>
      )}
      <Text type="supporting">已选 {selected.length} 项 · 可多选</Text>
      <HStack gap={2} vAlign="center" wrap="nowrap" width="100%">
        <StackItem size="fill" style={{ minWidth: 0 }}>
          <TextInput
            label="补充口径"
            isLabelHidden
            size="sm"
            width="100%"
            isDisabled={busy}
            placeholder="补充口径，随已选项一并提交"
            value={draft}
            onChange={setDraft}
          />
        </StackItem>
        <Button
          label="提交"
          size="sm"
          variant="primary"
          isDisabled={busy || (selected.length === 0 && !draft.trim())}
          onClick={submit}
        />
      </HStack>
    </VStack>
  )
}

export function EndpointsForm({
  item,
  busy,
  projectEndpoints,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  projectEndpoints: string[]
  onAnswer: QuestionCardSubmit
}) {
  const answer = (item.answer ?? '').trim()
  const initial = parseEndpointsAnswer(answer)
  const [selected, setSelected] = useState<string[]>(
    initial.length > 0 ? initial : projectEndpoints,
  )

  const toggle = (terminal: string) => {
    setSelected((previous) =>
      previous.includes(terminal)
        ? previous.filter((name) => name !== terminal)
        : [...previous, terminal],
    )
  }

  return (
    <VStack gap={2}>
      <HStack gap={1} wrap="wrap">
        {TERMINALS.map((terminal) => (
          <ToggleButton
            key={terminal}
            label={terminal}
            size="sm"
            isPressed={selected.includes(terminal)}
            isDisabled={busy}
            onPressedChange={() => toggle(terminal)}
          />
        ))}
      </HStack>
      <Text type="supporting">
        已选 {selected.length} 端 · 确认后写回项目属性
      </Text>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Button
          label="确认适用终端"
          size="sm"
          variant="primary"
          isDisabled={busy || selected.length === 0}
          onClick={() => onAnswer(item, formatEndpointsAnswer(selected))}
        />
      </HStack>
    </VStack>
  )
}

export function TechStackForm({
  item,
  busy,
  projectTechStack,
  onAnswer,
}: {
  item: ConfirmationQuestionState
  busy: boolean
  projectTechStack: string[]
  onAnswer: QuestionCardSubmit
}) {
  const answer = (item.answer ?? '').trim()
  const parsed = parseTechStackAnswer(answer)
  const splitProject = splitTechStack(projectTechStack)
  const [draft, setDraft] = useState<TechStackParts>(() => ({
    backend: parsed.backend || splitProject.backend || DEFAULT_BACKEND_STACK,
    client: parsed.client || splitProject.client || DEFAULT_CLIENT_STACK,
    admin: parsed.admin || splitProject.admin || DEFAULT_ADMIN_STACK,
  }))

  const groups = [
    { key: 'backend', label: '后端', options: BACKEND_STACKS },
    { key: 'client', label: '客户端', options: CLIENT_STACKS },
    { key: 'admin', label: '管理端', options: ADMIN_STACKS },
  ] as const

  return (
    <VStack gap={2}>
      {groups.map((group) => (
        <HStack key={group.key} gap={2} vAlign="start" wrap="wrap">
          <StackItem size="static" style={{ width: '3.5rem' }}>
            <Text type="supporting">{group.label}</Text>
          </StackItem>
          <HStack gap={1} wrap="wrap">
            {group.options.map((tech) => (
              <ToggleButton
                key={tech}
                label={tech}
                size="sm"
                isPressed={draft[group.key] === tech}
                isDisabled={busy}
                onPressedChange={(pressed) =>
                  setDraft((previous) => ({
                    ...previous,
                    [group.key]: pressed ? tech : '',
                  }))
                }
              />
            ))}
            <ToggleButton
              label="不指定"
              size="sm"
              isPressed={draft[group.key] === ''}
              isDisabled={busy}
              onPressedChange={(pressed) =>
                setDraft((previous) => ({
                  ...previous,
                  [group.key]: pressed ? '' : previous[group.key],
                }))
              }
            />
          </HStack>
        </HStack>
      ))}
      <Text type="supporting">
        当前：{formatTechStackAnswer(draft) || '三段均不指定'} ·
        确认后写回项目属性
      </Text>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Button
          label="确认技术栈"
          size="sm"
          variant="primary"
          isDisabled={busy || !formatTechStackAnswer(draft)}
          onClick={() => onAnswer(item, formatTechStackAnswer(draft))}
        />
      </HStack>
    </VStack>
  )
}
