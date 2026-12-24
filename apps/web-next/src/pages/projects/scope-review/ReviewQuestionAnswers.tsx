import {
  Badge,
  Button,
  Card,
  HStack,
  Spinner,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { type ProjectDetail, request } from '../../../api/client'
import { refreshConfirmationViews } from '../scope/confirmationCache'
import {
  applySavedAnswer,
  buildAnswerPatch,
  canSaveAnswer,
  effectiveDraft,
  isAnswered,
  normalizeAnswerText,
  questionDraftKey,
} from './answerChoices'
import { type ReviewQuestion, ReviewQuestionRow } from './ReviewQuestionRow'

type SaveVariables = {
  projectId: string
  runId: string
  index: number
  answer: string
}

type Notice = {
  projectId: string
  tone: 'success' | 'warning'
  message: string
}

const NETWORK_ERROR =
  /(failed to fetch|networkerror|network error|load failed|timeout|aborted)/i
const AUTH_ERROR = /(401|403|forbidden|unauthori[sz]ed|无权限|没有权限)/i
const NOT_FOUND_ERROR = /(404|not found|不存在)/i
const CONFLICT_ERROR = /(409|conflict|locked|锁版|已锁定)/i

function errorDetail(error: unknown): string {
  if (error instanceof Error && error.message.trim())
    return error.message.trim()
  if (typeof error === 'string' && error.trim()) return error.trim()
  return ''
}

function loadErrorMessage(error: unknown): string {
  const detail = errorDetail(error)
  if (!detail) return '读取失败，请稍后重试。'
  if (NETWORK_ERROR.test(detail)) {
    return '网络连接异常，请检查网络后重试。'
  }
  if (AUTH_ERROR.test(detail)) {
    return '当前账号没有查看权限，请刷新后重试。'
  }
  return detail.length > 160 ? `${detail.slice(0, 160)}…` : detail
}

function saveErrorMessage(error: unknown): string {
  const detail = errorDetail(error)
  if (!detail) {
    return '保存失败，草稿已保留，请重新点击「保存回复」重试。'
  }
  if (NETWORK_ERROR.test(detail)) {
    return '网络连接异常，草稿已保留，请检查网络后重试。'
  }
  if (AUTH_ERROR.test(detail)) {
    return '当前账号没有保存权限，请刷新后确认项目状态。'
  }
  if (NOT_FOUND_ERROR.test(detail)) {
    return '这条问题已不存在或已更新，请关闭抽屉后重新打开。'
  }
  if (CONFLICT_ERROR.test(detail)) {
    return '项目已锁版或问题已更新，请关闭抽屉后重新查看。'
  }
  return detail.length > 160 ? `${detail.slice(0, 160)}…` : detail
}

function questionRank(item: ReviewQuestion): number {
  if (item.required && !isAnswered(item.answer)) return 0
  return item.required ? 1 : 2
}

export function ReviewQuestionAnswers({
  project,
  isOpen,
  busy,
}: {
  project: ProjectDetail
  isOpen: boolean
  busy: boolean
}) {
  const cache = useQueryClient()
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [savingKeys, setSavingKeys] = useState<Record<string, boolean>>({})
  const [saveErrors, setSaveErrors] = useState<Record<string, string>>({})
  const [notice, setNotice] = useState<Notice | null>(null)
  const inFlight = useRef(new Set<string>())

  const editKey = ['scope-review-edit', project.id]
  const list = useQuery({
    queryKey: ['confirmation', project.id],
    queryFn: () =>
      request<ReviewQuestion[]>(
        `/projects/${project.id}/confirmation-questions`,
      ),
    enabled: isOpen,
  })

  const save = useMutation({
    mutationKey: editKey,
    mutationFn: (variables: SaveVariables) =>
      request(
        `/projects/${variables.projectId}/confirmation-questions/${variables.runId}/${variables.index}`,
        {
          method: 'PATCH',
          body: JSON.stringify(buildAnswerPatch(variables.answer)),
        },
      ),
    onSuccess: async (_, variables) => {
      const key = questionDraftKey(
        variables.projectId,
        variables.runId,
        variables.index,
      )
      cache.setQueryData<ReviewQuestion[]>(
        ['confirmation', variables.projectId],
        (previous) =>
          applySavedAnswer(
            previous,
            variables.runId,
            variables.index,
            variables.answer,
          ),
      )
      setDrafts((previous) => {
        if (!(key in previous)) return previous
        if (
          normalizeAnswerText(previous[key]) !==
          normalizeAnswerText(variables.answer)
        ) {
          return previous
        }
        const next = { ...previous }
        delete next[key]
        return next
      })
      setNotice({
        projectId: variables.projectId,
        tone: 'success',
        message: '回复已保存。',
      })
      try {
        await refreshConfirmationViews(cache, variables.projectId)
      } catch {
        setNotice({
          projectId: variables.projectId,
          tone: 'warning',
          message: '回复已保存，相关视图刷新失败；回复本身已生效。',
        })
      }
    },
    onError: (error, variables) => {
      const key = questionDraftKey(
        variables.projectId,
        variables.runId,
        variables.index,
      )
      setSaveErrors((previous) => ({
        ...previous,
        [key]: saveErrorMessage(error),
      }))
    },
    onSettled: (_data, _error, variables) => {
      const key = questionDraftKey(
        variables.projectId,
        variables.runId,
        variables.index,
      )
      inFlight.current.delete(key)
      setSavingKeys((previous) => {
        if (!(key in previous)) return previous
        const next = { ...previous }
        delete next[key]
        return next
      })
    },
  })

  const updateDraft = (key: string, value: string) => {
    setDrafts((previous) => ({ ...previous, [key]: value }))
    setSaveErrors((previous) => {
      if (!(key in previous)) return previous
      const next = { ...previous }
      delete next[key]
      return next
    })
  }

  const resetDraft = (key: string) => {
    setDrafts((previous) => {
      if (!(key in previous)) return previous
      const next = { ...previous }
      delete next[key]
      return next
    })
    setSaveErrors((previous) => {
      if (!(key in previous)) return previous
      const next = { ...previous }
      delete next[key]
      return next
    })
  }

  const handleSave = (item: ReviewQuestion, key: string) => {
    const draft = drafts[key]
    const editable = !project.revision_locked && project.can_confirm_questions
    if (
      !canSaveAnswer({
        answer: item.answer,
        draft,
        editable: editable && !busy,
        saving: Boolean(savingKeys[key]),
      }) ||
      inFlight.current.has(key) ||
      cache.isMutating({ mutationKey: editKey })
    ) {
      return
    }

    const answer = normalizeAnswerText(effectiveDraft(item.answer, draft))
    inFlight.current.add(key)
    setSavingKeys((previous) => ({ ...previous, [key]: true }))
    setSaveErrors((previous) => {
      if (!(key in previous)) return previous
      const next = { ...previous }
      delete next[key]
      return next
    })
    save.mutate({
      projectId: project.id,
      runId: item.run_id,
      index: item.index,
      answer,
    })
  }

  if (!isOpen) return null

  const items = list.data ?? []
  if (list.isPending && items.length === 0) {
    return (
      <HStack gap={2} vAlign="center" role="status">
        <Spinner size="sm" label="正在读取客户问题…" />
        <Text type="body">正在读取客户问题…</Text>
      </HStack>
    )
  }
  if (list.isError && items.length === 0) {
    return (
      <Banner
        status="error"
        title="客户回复读取失败"
        description={loadErrorMessage(list.error)}
        endContent={
          <Button
            label="重新加载"
            size="sm"
            variant="secondary"
            onClick={() => void list.refetch()}
          />
        }
      />
    )
  }
  if (items.length === 0) return null

  const sorted = [...items].sort(
    (left, right) =>
      questionRank(left) - questionRank(right) || left.index - right.index,
  )
  const pendingRequired = sorted.filter((item) => questionRank(item) === 0)
  const remaining = sorted.filter((item) => questionRank(item) !== 0)
  const editable = !project.revision_locked && project.can_confirm_questions
  const answeredCount = items.filter((item) => isAnswered(item.answer)).length
  const openRequiredCount = pendingRequired.length
  const visibleNotice =
    notice && notice.projectId === project.id ? notice : null
  const readOnlyReason = project.revision_locked
    ? '项目已锁版，以下回复只读。'
    : '当前账号只能查看客户回复。'
  const editingHint = !editable
    ? readOnlyReason
    : busy
      ? '操作进行中，草稿会保留。'
      : '点选选项只填入草稿，保存后生效。'

  const renderRow = (item: ReviewQuestion, position: number) => {
    const key = questionDraftKey(project.id, item.run_id, item.index)
    return (
      <VStack key={key} gap={2} paddingBlock={1}>
        {position > 0 && <Divider />}
        <ReviewQuestionRow
          item={item}
          draft={drafts[key]}
          saving={Boolean(savingKeys[key])}
          error={saveErrors[key] ?? null}
          canEdit={editable}
          blocked={busy}
          onDraftChange={(value) => updateDraft(key, value)}
          onSave={() => handleSave(item, key)}
          onReset={() => resetDraft(key)}
        />
      </VStack>
    )
  }

  return (
    <Card padding={3}>
      <VStack gap={3}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Text type="body" weight="semibold">
            客户回复
          </Text>
          {openRequiredCount > 0 ? (
            <Badge
              variant="warning"
              label={`必答待回复 ${openRequiredCount}`}
            />
          ) : (
            <HStack gap={1} vAlign="center" wrap="wrap">
              <StatusDot variant="success" label="必答已齐" />
              <Text type="supporting">必答已齐</Text>
            </HStack>
          )}
          <Text type="supporting">
            {answeredCount}/{items.length} 题已答
          </Text>
        </HStack>

        <Text type="supporting">{editingHint}</Text>

        {visibleNotice && (
          <Banner
            status={visibleNotice.tone}
            title={visibleNotice.message}
            isDismissable
            onDismiss={() => setNotice(null)}
          />
        )}

        {list.isError && (
          <Banner
            status="error"
            title="客户回复刷新失败"
            description={loadErrorMessage(list.error)}
            endContent={
              <Button
                label="重新加载"
                size="sm"
                variant="secondary"
                onClick={() => void list.refetch()}
              />
            }
          />
        )}

        {pendingRequired.length > 0 && (
          <VStack gap={0}>
            <HStack
              hAlign="between"
              vAlign="center"
              wrap="wrap"
              gap={2}
              paddingBlock={1}
            >
              <Text type="supporting" weight="semibold">
                必答待回复
              </Text>
              <Text type="supporting" hasTabularNumbers>
                {pendingRequired.length} 题
              </Text>
            </HStack>
            {pendingRequired.map(renderRow)}
          </VStack>
        )}

        {remaining.length > 0 && (
          <VStack gap={0}>
            <HStack
              hAlign="between"
              vAlign="center"
              wrap="wrap"
              gap={2}
              paddingBlock={1}
            >
              <Text type="supporting" weight="semibold">
                已答 / 选答
              </Text>
              <Text type="supporting">
                {editable ? '已折叠，展开可查看或修改' : '以下为其余问题'}
              </Text>
            </HStack>
            {remaining.map(renderRow)}
          </VStack>
        )}
      </VStack>
    </Card>
  )
}
