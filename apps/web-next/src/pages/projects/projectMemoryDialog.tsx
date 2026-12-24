import {
  Button,
  HStack,
  SegmentedControl,
  SegmentedControlItem,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { TextArea } from '@astryxdesign/core/TextArea'
import { TextInput } from '@astryxdesign/core/TextInput'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  confirmProjectMemory,
  createProjectMemory,
  type ProjectMemoryCategory,
  type ProjectMemoryItem,
  updateProjectMemory,
} from '../../api/client'

const CATEGORY_OPTIONS: { key: ProjectMemoryCategory; label: string }[] = [
  { key: 'decision', label: '已拍板决策' },
  { key: 'exclusion', label: '范围红线（不做）' },
  { key: 'waiver', label: '已知悉豁免' },
  { key: 'fact', label: '项目事实' },
  { key: 'preference', label: '项目偏好' },
]

/**
 * 新增 / 编辑项目记忆的弹窗。
 *
 * 保存即生效：人工直写默认生效；编辑由服务端生成新版本并取代旧条，绝不原地覆写。
 */
export function MemoryFormDialog({
  projectId,
  mode,
  editing,
  revisionLocked,
  onClose,
}: {
  projectId: string
  mode: 'create' | 'edit' | 'confirm'
  editing: ProjectMemoryItem | null
  revisionLocked: boolean
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const [category, setCategory] = useState<ProjectMemoryCategory>(
    (editing?.category as ProjectMemoryCategory | undefined) ?? 'decision',
  )
  const [title, setTitle] = useState(editing?.title ?? '')
  const [content, setContent] = useState(
    mode === 'confirm' ? (editing?.content ?? '') : (editing?.content ?? ''),
  )
  const [error, setError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: async () => {
      if (mode === 'create') {
        return createProjectMemory(projectId, {
          category,
          title: title.trim() || undefined,
          content: content.trim(),
        })
      }
      if (mode === 'confirm' && editing) {
        return confirmProjectMemory(projectId, editing.id, {
          category,
          title: title.trim() || undefined,
          content: content.trim(),
        })
      }
      return updateProjectMemory(projectId, editing?.id ?? '', {
        category,
        title: title.trim() || undefined,
        content: content.trim(),
      })
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ['project-memory', projectId],
      })
      void queryClient.invalidateQueries({
        queryKey: ['scope-closure-review', projectId],
      })
      onClose()
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : '保存失败，请稍后重试')
    },
  })

  const titleMap: Record<typeof mode, string> = {
    create: '新增项目记忆',
    edit: '编辑项目记忆',
    confirm: '确认 AI 提议',
  }
  const submitLabelMap: Record<typeof mode, string> = {
    create: '保存并生效',
    edit: '保存为新版本',
    confirm: '确认生效',
  }
  const canSubmit = content.trim().length > 0 && !revisionLocked

  return (
    <Dialog
      isOpen
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      purpose="form"
    >
      <VStack gap={3}>
        <DialogHeader
          title={titleMap[mode]}
          subtitle={
            mode === 'confirm'
              ? '确认后立即生效；同一主题的旧口径会自动标记为已取代'
              : '保存后立即生效；同一主题的旧口径会自动标记为已取代'
          }
          onOpenChange={(open) => {
            if (!open) onClose()
          }}
        />
        {error && (
          <Banner status="error" title="保存失败" description={error} />
        )}
        <VStack gap={3}>
          <VStack gap={1}>
            <Text type="label">类别</Text>
            <SegmentedControl
              label="记忆类别"
              value={category}
              onChange={(value) => setCategory(value as ProjectMemoryCategory)}
              size="sm"
              isDisabled={revisionLocked}
            >
              {CATEGORY_OPTIONS.map((item) => (
                <SegmentedControlItem
                  key={item.key}
                  value={item.key}
                  label={item.label}
                />
              ))}
            </SegmentedControl>
          </VStack>
          <TextInput
            label="一句话标题"
            value={title}
            onChange={setTitle}
            description="给商务看的索引标题，120 字以内"
            isDisabled={revisionLocked}
          />
          <TextArea
            label="完整口径"
            value={content}
            onChange={setContent}
            description="写成可直接生效的业务结论，不留模糊措辞；口径会同步给装配、原型、估时与质检"
            isRequired
            isDisabled={revisionLocked}
          />
        </VStack>
        <HStack gap={2} hAlign="end">
          <Button label="取消" variant="ghost" size="sm" onClick={onClose} />
          <Button
            label={submitLabelMap[mode]}
            variant="primary"
            size="sm"
            isLoading={mutation.isPending}
            isDisabled={!canSubmit}
            onClick={() => mutation.mutate()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
