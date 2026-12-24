import { Button, HStack, TextInput, VStack } from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import type { ScopeFeatureRow } from '../scopeTreeModel'
import type { ScopeTreeCorrections } from './types'

type Props = {
  row: ScopeFeatureRow
  pageDraftName: string
  onPageDraftNameChange: (name: string) => void
  corrections: ScopeTreeCorrections
  onClose: () => void
}

export function ScopeTreePageDialog({
  row,
  pageDraftName,
  onPageDraftNameChange,
  corrections,
  onClose,
}: Props) {
  return (
    <Dialog
      isOpen
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      purpose="form"
      width="min(30rem, 94vw)"
      padding={4}
    >
      <VStack gap={3}>
        <DialogHeader
          title="改所属页面"
          subtitle={`把「${row.name}」挂到另一个页面；填新页面名会自动新建该页面。`}
          onOpenChange={(open) => {
            if (!open) onClose()
          }}
        />
        <TextInput
          label="页面名称"
          value={pageDraftName}
          onChange={onPageDraftNameChange}
          placeholder="例如：订单详情页"
        />
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button label="取消" variant="secondary" onClick={onClose} />
          <Button
            label="确认修改"
            variant="primary"
            isDisabled={!pageDraftName.trim()}
            onClick={() => {
              corrections.onChangeFeaturePage(row, pageDraftName.trim())
              onClose()
            }}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
