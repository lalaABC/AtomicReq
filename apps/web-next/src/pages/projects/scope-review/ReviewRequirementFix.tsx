import {
  Badge,
  Button,
  HStack,
  StackItem,
  Text,
  TextArea,
  VStack,
} from '@astryxdesign/core'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import type { ClosureIssue } from '../../../api/closureReview'
import { projectKey } from '../../../api/queryKeys'
import { resolveIssueRequirements } from './closureSignals'
import {
  applyClosureIssueFix,
  GLOBAL_TARGET_KEY,
  isScopeExpandingOption,
} from './issueFixRunner'
import { isAcceptanceIssue } from './scopeClarification'
import { closureStyles } from './styles'

type Props = {
  project: ProjectDetail
  issue: ClosureIssue
  busy: boolean
  onLocateRequirement: (id: string) => void
  onFixed?: () => void
}

export function ReviewRequirementFix({
  project,
  issue,
  busy,
  onLocateRequirement,
  onFixed,
}: Props) {
  const cache = useQueryClient()
  const [selectedId, setSelectedId] = useState('')
  const [applyToAll, setApplyToAll] = useState(true)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [pendingNote, setPendingNote] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<{
    key: string
    message: string
    failed?: boolean
  } | null>(null)
  const writing = useRef(false)
  const composingRef = useRef(false)
  const compositionEndedRef = useRef(-Infinity)

  const { valid, missingIds } = resolveIssueRequirements(
    issue,
    project.requirements,
  )
  const isGlobal = valid.length === 0
  const isAcceptance = isAcceptanceIssue(issue)
  const selected = isGlobal
    ? null
    : (valid.find((req) => req.id === selectedId) ?? valid[0])
  const targetKey = isGlobal ? GLOBAL_TARGET_KEY : (selected?.id ?? '')
  const draft = drafts[targetKey] ?? ''
  const suggestedAnswers = Array.from(
    new Set(
      (issue.suggested_answers ?? [])
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  )
  const mutationKey = ['scope-review-edit', project.id]

  const save = useMutation({
    mutationKey,
    mutationFn: async ({
      targetIds,
      note,
    }: {
      targetKey: string
      targetIds: string[]
      note: string
    }) => {
      const latest =
        cache.getQueryData<ProjectDetail>(projectKey(project.id)) ?? project
      return applyClosureIssueFix({
        project: latest,
        issue,
        note,
        targetIds,
      })
    },
    onSuccess: async (result, { targetKey: key }) => {
      setDrafts((old) => ({ ...old, [key]: '' }))
      const msg = result.isAcceptance
        ? result.count > 1
          ? `验收标准已同步写入全部 ${result.count} 条关联需求，并记入项目记忆。`
          : '验收标准已写入这条需求的验收清单，并记入项目记忆。'
        : result.count > 1
          ? `确认口径已记入项目记忆，关联全部 ${result.count} 条需求。`
          : '确认口径已记入项目记忆（装配、原型与质检都会严守）。'
      setFeedback({ key, message: msg })
      await Promise.all([
        cache.invalidateQueries({ queryKey: projectKey(project.id) }),
        cache.invalidateQueries({
          queryKey: ['scope-closure-review', project.id],
        }),
        // 补齐口径现在写项目记忆，记忆面板与顶栏徽标同步刷新。
        cache.invalidateQueries({
          queryKey: ['project-memory', project.id],
        }),
      ])
      onFixed?.()
    },
    onError: (error, { targetKey: key }) =>
      setFeedback({
        key,
        message: error.message || '保存失败，请重试。',
        failed: true,
      }),
    onSettled: () => {
      writing.current = false
      setPendingNote(null)
    },
  })

  const disabled = busy || save.isPending
  const submitNote = (rawNote: string) => {
    const note = rawNote.trim()
    if (
      !note ||
      !targetKey ||
      project.revision_locked ||
      disabled ||
      writing.current ||
      cache.isMutating({ mutationKey })
    ) {
      return
    }
    writing.current = true
    setPendingNote(note)
    setFeedback(null)
    const targetIds = isGlobal
      ? [GLOBAL_TARGET_KEY]
      : valid.length > 1 && applyToAll
        ? valid.map((req) => req.id)
        : [targetKey]
    save.mutate({ targetKey, targetIds, note })
  }

  return (
    <VStack gap={3}>
      {isGlobal ? (
        <VStack gap={1}>
          <Text type="supporting" weight="semibold">
            作用范围：项目全局口径说明
          </Text>
          {missingIds.length > 0 && (
            <Text type="supporting">
              原报告关联的需求已移出本期范围，补充口径将写入项目全局说明。
            </Text>
          )}
        </VStack>
      ) : valid.length === 1 && selected ? (
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text type="supporting" weight="semibold">
            关联需求：{selected.name}（{selected.code}）
          </Text>
          <Button
            label="定位需求"
            size="sm"
            variant="ghost"
            onClick={() => onLocateRequirement(selected.id)}
          />
        </HStack>
      ) : (
        <VStack gap={1}>
          <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
            <Text type="supporting" weight="semibold">
              涉及 {valid.length} 条需求
            </Text>
            {selected && (
              <Button
                label="定位当前需求"
                size="sm"
                variant="ghost"
                onClick={() => onLocateRequirement(selected.id)}
              />
            )}
          </HStack>
          <HStack gap={1} wrap="wrap" vAlign="center">
            {valid.map((req) => (
              <Button
                key={req.id}
                label={`${req.name}（${req.code}）`}
                size="sm"
                variant={selected?.id === req.id ? 'primary' : 'secondary'}
                isDisabled={disabled}
                onClick={() => {
                  setSelectedId(req.id)
                  setFeedback(null)
                }}
              />
            ))}
          </HStack>
          {!project.revision_locked && (
            <CheckboxInput
              size="sm"
              label={
                isAcceptance
                  ? `同步写入全部 ${valid.length} 条关联需求的验收标准`
                  : `同步写入全部 ${valid.length} 条关联需求（避免只改单条导致前后口径打架）`
              }
              value={applyToAll}
              onChange={setApplyToAll}
            />
          )}
        </VStack>
      )}

      {!project.revision_locked && suggestedAnswers.length > 0 && (
        <VStack gap={2}>
          <Text type="supporting" weight="semibold">
            可选收敛方案（点右侧按钮直接采纳并跳下一条）
          </Text>
          <VStack gap={2}>
            {suggestedAnswers.map((suggestion, idx) => {
              const isExpanding = isScopeExpandingOption(suggestion)
              const isMinimalPrimary = idx === 0 && !isExpanding
              const isSubmittingThis =
                save.isPending && pendingNote === suggestion
              return (
                <VStack
                  key={suggestion}
                  gap={1}
                  xstyle={[
                    closureStyles.optionCard,
                    isMinimalPrimary && closureStyles.optionCardPrimary,
                  ]}
                >
                  <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      {isMinimalPrimary ? (
                        <StackItem style={{ flexShrink: 0 }}>
                          <Badge
                            variant="success"
                            label="最小范围 · 不增功能"
                          />
                        </StackItem>
                      ) : isExpanding ? (
                        <StackItem style={{ flexShrink: 0 }}>
                          <Badge variant="warning" label="增范围 · 另计工时" />
                        </StackItem>
                      ) : (
                        <Text type="supporting">备选口径 {idx + 1}</Text>
                      )}
                    </HStack>
                    <HStack gap={1} style={{ flexShrink: 0 }}>
                      <Button
                        label="微调"
                        size="sm"
                        variant="ghost"
                        isDisabled={disabled}
                        onClick={() => {
                          setDrafts((old) => ({
                            ...old,
                            [targetKey]: suggestion,
                          }))
                          setFeedback(null)
                        }}
                      />
                      <Button
                        label={isSubmittingThis ? '写入中…' : '采纳并继续'}
                        size="sm"
                        variant={isMinimalPrimary ? 'primary' : 'secondary'}
                        isLoading={isSubmittingThis}
                        isDisabled={disabled}
                        onClick={() => submitNote(suggestion)}
                      />
                    </HStack>
                  </HStack>
                  <Text type="body" wordBreak="break-word">
                    {suggestion}
                  </Text>
                </VStack>
              )
            })}
          </VStack>
        </VStack>
      )}

      {!project.revision_locked && (
        <VStack gap={1}>
          <TextArea
            label={
              isGlobal
                ? '或自定义补充项目全局口径'
                : isAcceptance
                  ? '或自定义验收标准'
                  : '或自定义补充需求口径'
            }
            size="sm"
            rows={2}
            value={draft}
            placeholder="输入确认口径（Enter / Ctrl+Enter 直接保存，Shift+Enter 换行）…"
            isDisabled={disabled}
            onCompositionStart={() => {
              composingRef.current = true
            }}
            onCompositionEnd={() => {
              composingRef.current = false
              compositionEndedRef.current = performance.now()
            }}
            onKeyDown={(event) => {
              const isIme =
                composingRef.current ||
                event.nativeEvent.isComposing ||
                event.keyCode === 229 ||
                performance.now() - compositionEndedRef.current < 60
              if (event.key === 'Enter' && !event.shiftKey) {
                if (isIme) return
                event.preventDefault()
                submitNote(draft)
              }
            }}
            onChange={(value) => {
              setDrafts((old) => ({ ...old, [targetKey]: value }))
              setFeedback(null)
            }}
          />
          <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
            {feedback?.key === targetKey ? (
              <Text
                type="supporting"
                color={feedback.failed ? 'primary' : 'secondary'}
                role={feedback.failed ? 'alert' : 'status'}
              >
                {feedback.message}
              </Text>
            ) : (
              <Text type="supporting">
                仅保存当前条目，全部补齐后再由您统一触发复检
              </Text>
            )}
            <Button
              label={
                save.isPending && pendingNote === draft.trim()
                  ? '保存中…'
                  : '保存自定义口径'
              }
              size="sm"
              variant="secondary"
              isLoading={save.isPending && pendingNote === draft.trim()}
              isDisabled={disabled || !draft.trim()}
              onClick={() => submitNote(draft)}
            />
          </HStack>
        </VStack>
      )}
    </VStack>
  )
}
