import { Button, HStack, TextArea, VStack } from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'

export function NewDraftDialog({
  newDraftOpen,
  setNewDraftOpen,
  rawText,
  setRawText,
  isDraftPending,
  onCreateDraft,
}: {
  newDraftOpen: boolean
  setNewDraftOpen: (open: boolean) => void
  rawText: string
  setRawText: (val: string) => void
  isDraftPending: boolean
  onCreateDraft: (text: string) => void
}) {
  return (
    <Dialog
      isOpen={newDraftOpen}
      onOpenChange={setNewDraftOpen}
      purpose="info"
      width="min(38rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title="从项目定稿需求生成资产入库待审草案"
          subtitle="自动脱敏客户信息；编码与工时须人工核对"
          onOpenChange={setNewDraftOpen}
        />
        <VStack gap={3} padding={4}>
          <TextArea
            label="项目定稿需求 / 客户原话"
            value={rawText}
            onChange={setRawText}
            rows={4}
            placeholder="例如：客户需要多温层冷链入库验收功能……"
          />
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setNewDraftOpen(false)}
          />
          <Button
            label="生成入库待审草案"
            variant="primary"
            isLoading={isDraftPending}
            isDisabled={!rawText.trim()}
            onClick={() => onCreateDraft(rawText.trim())}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
