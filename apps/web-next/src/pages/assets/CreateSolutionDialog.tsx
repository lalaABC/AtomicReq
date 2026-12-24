import {
  Button,
  Divider,
  HStack,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ToggleButton } from '@astryxdesign/core/ToggleButton'
import type { AssetStatus } from '../../api/client'
import {
  CREATE_STATUS_OPTIONS,
  solutionStyles,
  TECH_STACK_OPTIONS,
  TERMINAL_OPTIONS,
} from './solutionsShared'
import type { useCreateSolutionDialog } from './useCreateSolutionDialog'

export function CreateSolutionDialog(
  props: ReturnType<typeof useCreateSolutionDialog>,
) {
  const {
    createOpen,
    setCreateOpen,
    newIndustry,
    setNewIndustry,
    newCode,
    setNewCode,
    newName,
    setNewName,
    newDescription,
    setNewDescription,
    newTerminals,
    setNewTerminals,
    newTechStack,
    setNewTechStack,
    newStatus,
    setNewStatus,
    createMutation,
    toggleSelection,
  } = props

  return (
    <Dialog
      isOpen={createOpen}
      onOpenChange={setCreateOpen}
      purpose="info"
      width="min(46rem, 94vw)"
      maxHeight="min(88dvh, 50rem)"
    >
      <VStack gap={0}>
        <DialogHeader
          title="新建行业方案"
          subtitle="建方案后装配模块并裁剪功能"
          onOpenChange={setCreateOpen}
        />
        <VStack
          gap={4}
          padding={4}
          isScrollable
          xstyle={solutionStyles.dialogScroll}
        >
          <HStack gap={3} wrap="wrap">
            <StackItem size="fill">
              <TextInput
                label="行业分类"
                value={newIndustry}
                onChange={setNewIndustry}
                placeholder="例如：生鲜冷链B2B / 工业设备维保"
                isRequired
              />
            </StackItem>
            <StackItem size="fill">
              <TextInput
                label="方案编码（系统自动生成，可微调）"
                value={newCode}
                onChange={setNewCode}
                placeholder="SOL-001"
                isRequired
              />
            </StackItem>
          </HStack>
          <TextInput
            label="行业方案名称"
            value={newName}
            onChange={setNewName}
            placeholder="例如：生鲜冷链城配B2B标准方案"
            isRequired
          />
          <TextArea
            label="方案定位说明"
            value={newDescription}
            onChange={setNewDescription}
            rows={3}
            placeholder="目标客户、核心场景与交付边界"
          />
          <VStack gap={2}>
            <Text type="label" weight="semibold">
              适用业务端（复选）
            </Text>
            <HStack gap={2} wrap="wrap">
              {TERMINAL_OPTIONS.map((terminal) => (
                <ToggleButton
                  key={terminal}
                  label={terminal}
                  size="sm"
                  isPressed={newTerminals.includes(terminal)}
                  onPressedChange={() =>
                    toggleSelection(newTerminals, terminal, setNewTerminals)
                  }
                />
              ))}
            </HStack>
          </VStack>
          <VStack gap={2}>
            <Text type="label" weight="semibold">
              推荐技术栈（复选）
            </Text>
            <HStack gap={2} wrap="wrap">
              {TECH_STACK_OPTIONS.map((tech) => (
                <ToggleButton
                  key={tech}
                  label={tech}
                  size="sm"
                  isPressed={newTechStack.includes(tech)}
                  onPressedChange={() =>
                    toggleSelection(newTechStack, tech, setNewTechStack)
                  }
                />
              ))}
            </HStack>
          </VStack>
          <Selector
            label="初始状态"
            value={newStatus}
            onChange={(value) => setNewStatus(value as AssetStatus)}
            options={CREATE_STATUS_OPTIONS}
          />
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setCreateOpen(false)}
          />
          <Button
            label="创建方案"
            variant="primary"
            isLoading={createMutation.isPending}
            isDisabled={
              !newIndustry.trim() || !newCode.trim() || !newName.trim()
            }
            onClick={() => createMutation.mutate()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
