import {
  Badge,
  Button,
  HStack,
  StackItem,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { Divider } from '@astryxdesign/core/Divider'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import { projectKey } from '../../../api/queryKeys'
import { applyClosureIssueFix, type BatchCandidateItem } from './issueFixRunner'
import { closureStyles } from './styles'

type Props = {
  project: ProjectDetail
  items: BatchCandidateItem[]
  onCancel: () => void
  onApplied: (appliedKeys: string[]) => void
}

export function MinimalScopeBatchPanel({
  project,
  items,
  onCancel,
  onApplied,
}: Props) {
  const queryClient = useQueryClient()
  const [checkedKeys, setCheckedKeys] = useState<Set<string>>(
    () => new Set(items.map((item) => item.key)),
  )
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  useEffect(() => {
    setCheckedKeys(new Set(items.map((item) => item.key)))
    setErrorMsg(null)
  }, [items])

  const selectedItems = items.filter((item) => checkedKeys.has(item.key))

  const batchMutation = useMutation({
    mutationKey: ['scope-review-edit', project.id],
    mutationFn: async () => {
      let currentProject =
        queryClient.getQueryData<ProjectDetail>(projectKey(project.id)) ??
        project
      const applied: string[] = []
      for (const item of selectedItems) {
        await applyClosureIssueFix({
          project: currentProject,
          issue: item.issue,
          note: item.note,
        })
        applied.push(item.key)
        currentProject =
          queryClient.getQueryData<ProjectDetail>(projectKey(project.id)) ??
          currentProject
      }
      return applied
    },
    onMutate: () => setErrorMsg(null),
    onSuccess: async (applied) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: projectKey(project.id) }),
        queryClient.invalidateQueries({
          queryKey: ['scope-closure-review', project.id],
        }),
      ])
      onApplied(applied)
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof Error ? err.message : '批量写入失败，请稍后重试。',
      )
    },
  })

  const toggleItem = (key: string, checked: boolean) => {
    setCheckedKeys((prev) => {
      const next = new Set(prev)
      if (checked) next.add(key)
      else next.delete(key)
      return next
    })
  }

  return (
    <VStack gap={3} xstyle={closureStyles.batchPanel}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Text type="body" weight="semibold">
            最小范围批量补齐预览
          </Text>
          <StackItem style={{ flexShrink: 0 }}>
            <Badge variant="success" label="严防蔓延 · 仅收敛不增功能" />
          </StackItem>
        </HStack>
        <Text type="supporting">
          请扫一眼确认以下口径均未新增额外功能，再点确认写入
        </Text>
      </HStack>

      {errorMsg && (
        <Banner status="error" title="批量写入失败" description={errorMsg} />
      )}

      <VStack gap={2}>
        {items.map((item) => {
          const isChecked = checkedKeys.has(item.key)
          return (
            <VStack
              key={item.key}
              gap={1}
              xstyle={closureStyles.compactIssueCard}
            >
              <CheckboxInput
                size="sm"
                label={item.issue.title}
                value={isChecked}
                isDisabled={batchMutation.isPending}
                onChange={(checked) => toggleItem(item.key, checked)}
              />
              <Text type="supporting" wordBreak="break-word">
                拟写入：{item.note}
              </Text>
            </VStack>
          )
        })}
      </VStack>

      <Divider />

      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <Text type="supporting" hasTabularNumbers>
          已勾选 {selectedItems.length} / {items.length}{' '}
          项（写入后不会自动重审，可先核对再统一复检）
        </Text>
        <HStack gap={2} vAlign="center">
          <Button
            label="取消"
            size="sm"
            variant="ghost"
            isDisabled={batchMutation.isPending}
            onClick={onCancel}
          />
          <Button
            label={
              batchMutation.isPending
                ? '正在写入…'
                : `确认批量写入（${selectedItems.length} 项）`
            }
            size="sm"
            variant="primary"
            isLoading={batchMutation.isPending}
            isDisabled={
              selectedItems.length === 0 ||
              batchMutation.isPending ||
              project.revision_locked
            }
            onClick={() => batchMutation.mutate()}
          />
        </HStack>
      </HStack>
    </VStack>
  )
}
