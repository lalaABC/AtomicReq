import {
  Button,
  HStack,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ToggleButton } from '@astryxdesign/core/ToggleButton'
import type { AssetStatus } from '../../../api/client'
import { CREATE_STATUS_OPTIONS, TECH_STACK_OPTIONS } from './constants'
import { moduleStyles } from './styles'

export function CreateModuleVariantDialog({
  createOpen,
  setCreateOpen,
  newCode,
  setNewCode,
  newName,
  setNewName,
  newDiffNote,
  setNewDiffNote,
  newTechStack,
  newStatus,
  setNewStatus,
  toggleTechStack,
  createPending,
  onCreate,
}: {
  createOpen: boolean
  setCreateOpen: (open: boolean) => void
  newCode: string
  setNewCode: (value: string) => void
  newName: string
  setNewName: (value: string) => void
  newDiffNote: string
  setNewDiffNote: (value: string) => void
  newTechStack: string[]
  newStatus: AssetStatus
  setNewStatus: (value: AssetStatus) => void
  toggleTechStack: (tech: string) => void
  createPending: boolean
  onCreate: () => void
}) {
  return (
    <Dialog
      isOpen={createOpen}
      onOpenChange={setCreateOpen}
      purpose="info"
      width="min(44rem, 94vw)"
      maxHeight="min(88dvh, 48rem)"
    >
      <VStack gap={0}>
        <DialogHeader
          title="新建功能模块变体"
          subtitle="建变体后按二级分组装配标准功能"
          onOpenChange={setCreateOpen}
        />
        <VStack
          gap={4}
          padding={4}
          isScrollable
          xstyle={moduleStyles.dialogScroll}
        >
          <HStack gap={3} wrap="wrap">
            <StackItem size="fill">
              <TextInput
                label="变体编码（系统自动生成，可微调）"
                value={newCode}
                onChange={setNewCode}
                placeholder="MOD-001"
                isRequired
              />
            </StackItem>
            <StackItem size="fill">
              <Selector
                label="初始状态"
                value={newStatus}
                onChange={(value) => setNewStatus(value as AssetStatus)}
                options={CREATE_STATUS_OPTIONS}
              />
            </StackItem>
          </HStack>
          <TextInput
            label="模块变体名称"
            value={newName}
            onChange={setNewName}
            placeholder="例如：商品交易与订单履约（多温层冷链版）"
            isRequired
          />
          <TextArea
            label="变体差异说明"
            value={newDiffNote}
            onChange={setNewDiffNote}
            rows={3}
            placeholder="相对标准版的核心差异与适用场景"
          />
          <VStack gap={2}>
            <Text type="label" weight="semibold">
              支持技术栈（复选）
            </Text>
            <HStack gap={2} wrap="wrap">
              {TECH_STACK_OPTIONS.map((tech) => (
                <ToggleButton
                  key={tech}
                  label={tech}
                  size="sm"
                  isPressed={newTechStack.includes(tech)}
                  onPressedChange={() => toggleTechStack(tech)}
                />
              ))}
            </HStack>
          </VStack>
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setCreateOpen(false)}
          />
          <Button
            label="创建模块变体"
            variant="primary"
            isLoading={createPending}
            isDisabled={!newCode.trim() || !newName.trim()}
            onClick={onCreate}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
