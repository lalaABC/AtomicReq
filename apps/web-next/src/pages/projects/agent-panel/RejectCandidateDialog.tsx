import { Button, HStack, Switch, Text, VStack } from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { TextArea } from '@astryxdesign/core/TextArea'
import { useState } from 'react'

/**
 * 跳过（驳回）一条装配候选草稿的确认弹窗。
 *
 * 可选勾选「记入项目红线：本期明确不做」：勾选后服务端把该功能沉淀为
 * 范围红线记忆，后续装配不再提议、原型不画、质检不再报。
 */
export function RejectCandidateDialog({
  candidateName,
  isPending,
  onCancel,
  onConfirm,
}: {
  candidateName: string
  isPending: boolean
  onCancel: () => void
  onConfirm: (params: { note?: string; excludeFromScope: boolean }) => void
}) {
  const [excludeFromScope, setExcludeFromScope] = useState(false)
  const [note, setNote] = useState('')

  return (
    <Dialog
      isOpen
      onOpenChange={(open) => {
        if (!open) onCancel()
      }}
      purpose="form"
    >
      <VStack gap={3}>
        <DialogHeader
          title="跳过这条草稿？"
          subtitle={candidateName || '这条装配草稿不会进入项目清单'}
          onOpenChange={(open) => {
            if (!open) onCancel()
          }}
        />
        <Switch
          label="记入项目红线：本期明确不做"
          description="勾选后后续装配不再提议、原型不画、质检不再报这项"
          value={excludeFromScope}
          onChange={setExcludeFromScope}
          size="sm"
        />
        <TextArea
          label="跳过原因（选填）"
          value={note}
          onChange={setNote}
          description="写清楚客户或业务方的真实原因，方便后续复盘"
        />
        <HStack gap={2} hAlign="end">
          <Button label="取消" variant="ghost" size="sm" onClick={onCancel} />
          <Button
            label={excludeFromScope ? '跳过并记入红线' : '直接跳过'}
            variant="secondary"
            size="sm"
            isLoading={isPending}
            onClick={() =>
              onConfirm({
                note: note.trim() || undefined,
                excludeFromScope,
              })
            }
          />
        </HStack>
        <Text type="supporting">
          只有客户明确说「本期不做」时才勾选；只是暂时跳过就保持不勾选。
        </Text>
      </VStack>
    </Dialog>
  )
}
