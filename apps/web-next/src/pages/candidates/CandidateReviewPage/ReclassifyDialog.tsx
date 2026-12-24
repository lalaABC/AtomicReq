import {
  Button,
  HStack,
  StackItem,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { Selector } from '@astryxdesign/core/Selector'
import { PROMOTION_TYPE_OPTIONS } from './constants'
import type { PromotionTypeKey } from './types'

export function ReclassifyDialog({
  reclassifyOpen,
  setReclassifyOpen,
  editPromotionType,
  setEditPromotionType,
  editCode,
  setEditCode,
  editName,
  setEditName,
  editModulePath,
  setEditModulePath,
  editDomain,
  setEditDomain,
  isPatchPending,
  handleSaveReclassify,
}: {
  reclassifyOpen: boolean
  setReclassifyOpen: (open: boolean) => void
  editPromotionType: PromotionTypeKey
  setEditPromotionType: (val: PromotionTypeKey) => void
  editCode: string
  setEditCode: (val: string) => void
  editName: string
  setEditName: (val: string) => void
  editModulePath: string
  setEditModulePath: (val: string) => void
  editDomain: string
  setEditDomain: (val: string) => void
  isPatchPending: boolean
  handleSaveReclassify: () => void
}) {
  return (
    <Dialog
      isOpen={reclassifyOpen}
      onOpenChange={setReclassifyOpen}
      purpose="info"
      width="min(38rem, 94vw)"
    >
      <VStack gap={0}>
        <DialogHeader
          title="调整资产归类与入库落点"
          onOpenChange={setReclassifyOpen}
        />
        <VStack gap={3} padding={4}>
          <Selector
            label="入库去向类型"
            value={editPromotionType}
            onChange={(val) =>
              val && setEditPromotionType(val as PromotionTypeKey)
            }
            options={PROMOTION_TYPE_OPTIONS.map((item) => ({
              value: item.value,
              label: item.label,
            }))}
            width="100%"
          />
          <HStack gap={3} wrap="wrap">
            <StackItem size="static" style={{ width: 'min(12rem, 100%)' }}>
              <TextInput
                label="资产编码"
                value={editCode}
                onChange={setEditCode}
                placeholder="STD-001"
              />
            </StackItem>
            <StackItem size="fill" style={{ minWidth: '14rem' }}>
              <TextInput
                label="资产名称"
                value={editName}
                onChange={setEditName}
              />
            </StackItem>
          </HStack>
          <TextInput
            label="入库落点路径"
            value={editModulePath}
            onChange={setEditModulePath}
            placeholder="例如：冷链仓储/入库温控验收"
          />
          <TextInput
            label="所属行业或业务域（可选）"
            value={editDomain}
            onChange={setEditDomain}
            placeholder="例如：冷链物流"
          />
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setReclassifyOpen(false)}
          />
          <Button
            label="保存归类与落点"
            variant="primary"
            isLoading={isPatchPending}
            isDisabled={!editName.trim()}
            onClick={handleSaveReclassify}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
