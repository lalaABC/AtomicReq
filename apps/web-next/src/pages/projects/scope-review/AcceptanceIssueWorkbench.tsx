import {
  Badge,
  Button,
  HStack,
  Icon,
  Spinner,
  StackItem,
  Text,
  TextArea,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { SparklesIcon } from '@heroicons/react/24/outline'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { updateProjectRequirement } from '../../../api/batch1'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import { draftClosureAcceptance } from '../../../api/closureReview'
import { projectKey } from '../../../api/queryKeys'
import { appendAcceptanceOverride } from './scopeClarification'
import { closureStyles } from './styles'

type Props = {
  project: ProjectDetail
  requirements: ProjectRequirement[]
  busy: boolean
  onLocateRequirement: (id: string) => void
  onFixed?: () => void
}

export function AcceptanceIssueWorkbench({
  project,
  requirements,
  busy,
  onLocateRequirement,
  onFixed,
}: Props) {
  const queryClient = useQueryClient()
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const autoLoadedKeyRef = useRef<string>('')

  const reqIdsKey = useMemo(
    () => requirements.map((req) => req.id).join(','),
    [requirements],
  )

  const draftMutation = useMutation({
    mutationFn: () =>
      draftClosureAcceptance(
        project.id,
        requirements.map((req) => req.id),
      ),
    onMutate: () => setErrorMsg(null),
    onSuccess: (generated) => {
      setDrafts((prev) => {
        const next = { ...prev }
        for (const req of requirements) {
          if (generated[req.id]) {
            next[req.id] = generated[req.id]
          }
        }
        return next
      })
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : '生成专属验收草稿失败，请稍后重试。',
      )
    },
  })

  // 打开专属验收卡时自动为每条需求生成各自的专属验收草稿（零万金油复制粘贴）
  const runDraftRef = useRef(draftMutation.mutate)
  runDraftRef.current = draftMutation.mutate
  useEffect(() => {
    if (project.revision_locked || requirements.length === 0) return
    const key = `${project.id}|${reqIdsKey}`
    if (autoLoadedKeyRef.current === key) return
    autoLoadedKeyRef.current = key
    runDraftRef.current()
  }, [project.id, project.revision_locked, reqIdsKey, requirements.length])

  const filledRows = requirements.filter((req) =>
    Boolean((drafts[req.id] ?? '').trim()),
  )

  const saveAllMutation = useMutation({
    mutationKey: ['scope-review-edit', project.id],
    mutationFn: async () => {
      const latest =
        queryClient.getQueryData<ProjectDetail>(projectKey(project.id)) ??
        project
      if (latest.revision_locked) {
        throw new Error('当前项目已锁版，请先开启新修订版后再修改。')
      }
      let savedCount = 0
      for (const req of filledRows) {
        const note = (drafts[req.id] ?? '').trim()
        if (!note) continue
        const liveReq =
          latest.requirements.find((item) => item.id === req.id) ?? req
        const acceptance_overrides = appendAcceptanceOverride(liveReq, note)
        await updateProjectRequirement(latest.id, req.id, {
          acceptance_overrides,
        })
        savedCount += 1
      }
      if (savedCount === 0) {
        throw new Error('请至少填写一条验收标准后再保存。')
      }
      return savedCount
    },
    onMutate: () => setErrorMsg(null),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: projectKey(project.id) }),
        queryClient.invalidateQueries({
          queryKey: ['scope-closure-review', project.id],
        }),
      ])
      onFixed?.()
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof Error ? err.message : '保存验收标准失败，请稍后重试。',
      )
    },
  })

  const disabled = busy || saveAllMutation.isPending || draftMutation.isPending

  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Text type="supporting" weight="semibold">
            逐条确认专属验收标准（共 {requirements.length} 项功能）
          </Text>
          <StackItem style={{ flexShrink: 0 }}>
            <Badge variant="success" label="按条定制 · 不增范围" />
          </StackItem>
        </HStack>
        {!project.revision_locked && (
          <Button
            label={
              draftMutation.isPending ? '正在起草…' : '重新生成每条专属草稿'
            }
            size="sm"
            variant="secondary"
            icon={<Icon icon={SparklesIcon} size="sm" />}
            isLoading={draftMutation.isPending}
            isDisabled={disabled}
            onClick={() => draftMutation.mutate()}
          />
        )}
      </HStack>

      {errorMsg && (
        <Banner status="error" title="操作失败" description={errorMsg} />
      )}

      {draftMutation.isPending && filledRows.length === 0 ? (
        <HStack gap={2} vAlign="center" paddingBlock={2}>
          <Spinner size="sm" label="正在为每条功能起草专属验收标准…" />
          <Text type="supporting">正在按每条功能说明分别起草专属验收标准…</Text>
        </HStack>
      ) : (
        <VStack gap={2}>
          {requirements.map((req) => (
            <VStack
              key={req.id}
              gap={1}
              xstyle={closureStyles.compactIssueCard}
            >
              <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                <HStack gap={2} vAlign="center" wrap="wrap">
                  <Text type="body" weight="semibold">
                    {req.name}
                  </Text>
                  <Text type="code" color="secondary">
                    {req.code}
                  </Text>
                  {req.terminal && (
                    <Text type="supporting">· {req.terminal}</Text>
                  )}
                </HStack>
                <Button
                  label="定位"
                  size="sm"
                  variant="ghost"
                  onClick={() => onLocateRequirement(req.id)}
                />
              </HStack>
              <TextArea
                label={`${req.name}验收标准`}
                isLabelHidden
                size="sm"
                rows={2}
                value={drafts[req.id] ?? ''}
                placeholder="输入该功能的可观察验收结果…"
                isDisabled={disabled || project.revision_locked}
                onChange={(value) => {
                  setDrafts((prev) => ({ ...prev, [req.id]: value }))
                  setErrorMsg(null)
                }}
              />
            </VStack>
          ))}
        </VStack>
      )}

      {!project.revision_locked && (
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text type="supporting">
            写入后将分别保存到每条需求；项目审批入库时会自动沉淀到标准资产库供后续复用。
          </Text>
          <Button
            label={
              saveAllMutation.isPending
                ? '正在写入…'
                : `确认写入全部验收标准（${filledRows.length} 条）`
            }
            size="sm"
            variant="primary"
            isLoading={saveAllMutation.isPending}
            isDisabled={disabled || filledRows.length === 0}
            onClick={() => saveAllMutation.mutate()}
          />
        </HStack>
      )}
    </VStack>
  )
}
