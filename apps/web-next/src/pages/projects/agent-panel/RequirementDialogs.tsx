import {
  Button,
  HStack,
  StackItem,
  Text,
  TextArea,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { Selector } from '@astryxdesign/core/Selector'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import {
  ESTIMATE_ROLES,
  estimateRoleLabel,
  formatDays,
  formatHours,
  isEstimatePending,
} from '../projectMeta'
import { PRIORITY_OPTIONS, TERMINAL_SELECT_OPTIONS } from './constants'

export function AddRequirementDialog({
  isOpen,
  project,
  name,
  modulePath,
  terminal,
  description,
  priority,
  submitting,
  isError,
  errorMessage,
  onOpenChange,
  onNameChange,
  onModulePathChange,
  onTerminalChange,
  onDescriptionChange,
  onPriorityChange,
  onSubmit,
}: {
  isOpen: boolean
  project: ProjectDetail
  name: string
  modulePath: string
  terminal: string
  description: string
  priority: string
  submitting: boolean
  isError: boolean
  errorMessage: string
  onOpenChange: (open: boolean) => void
  onNameChange: (value: string) => void
  onModulePathChange: (value: string) => void
  onTerminalChange: (value: string) => void
  onDescriptionChange: (value: string) => void
  onPriorityChange: (value: string) => void
  onSubmit: () => void
}) {
  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width="min(42rem, 94vw)"
      maxHeight="min(90dvh, 48rem)"
      padding={4}
    >
      <VStack gap={3}>
        <DialogHeader
          title="直接新增项目需求"
          subtitle="作为库外共创项加入方案清单，工时由 AI 自动生成。"
          onOpenChange={onOpenChange}
        />
        {isError && (
          <Banner
            status="error"
            title="新增需求失败"
            description={errorMessage || '请检查填写内容后重试'}
          />
        )}
        <VStack
          gap={3}
          isScrollable
          style={{
            maxHeight: 'min(58dvh, 32rem)',
            scrollbarGutter: 'stable',
          }}
        >
          <TextInput
            label="功能名称"
            value={name}
            onChange={onNameChange}
            placeholder="例如：冷链异常温度实时短信告警"
          />
          <TextInput
            label="所属模块路径"
            value={modulePath}
            onChange={onModulePathChange}
            placeholder="例如：冷链监控 / 异常预警（选填）"
          />
          <Selector
            label="所属端（选填）"
            width="100%"
            value={terminal || 'auto'}
            onChange={(val) => onTerminalChange(val === 'auto' ? '' : val)}
            options={TERMINAL_SELECT_OPTIONS}
          />
          <Selector
            label="优先级"
            width="100%"
            value={priority}
            onChange={onPriorityChange}
            options={PRIORITY_OPTIONS}
          />
          <TextArea
            label="功能说明"
            value={description}
            onChange={onDescriptionChange}
            rows={3}
            placeholder="简要描述客户业务诉求、边界条件与验收要点（选填）"
          />
          <Text type="supporting">
            工时由 AI
            自动生成：入库后立即回填五岗位预估工时，无需手工填写；生成失败可在需求详情中重试。
          </Text>
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button
            label="取消"
            variant="secondary"
            onClick={() => onOpenChange(false)}
          />
          <Button
            label="确认新增"
            variant="primary"
            isLoading={submitting}
            isDisabled={project.revision_locked || !name.trim() || submitting}
            onClick={onSubmit}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}

export function EditRequirementDialog({
  requirement,
  name,
  priority,
  hours,
  totalHours,
  canEditHours,
  submitting,
  locked,
  onOpenChange,
  onNameChange,
  onPriorityChange,
  onHoursChange,
  onSubmit,
}: {
  requirement: ProjectRequirement | null
  name: string
  priority: string
  hours: Record<string, string>
  totalHours: number
  canEditHours: boolean
  submitting: boolean
  locked: boolean
  onOpenChange: (open: boolean) => void
  onNameChange: (value: string) => void
  onPriorityChange: (value: string) => void
  onHoursChange: (roleKey: string, value: string) => void
  onSubmit: () => void
}) {
  const hoursSummary = isEstimatePending(requirement)
    ? '待审查评估'
    : ESTIMATE_ROLES.map(
        (roleKey) => `${estimateRoleLabel(roleKey)} ${hours[roleKey] ?? '0'}`,
      ).join(' · ')
  return (
    <Dialog
      isOpen={Boolean(requirement)}
      onOpenChange={(open) => {
        if (!open) onOpenChange(false)
      }}
      purpose="form"
      width="min(36rem, 94vw)"
      padding={4}
    >
      <VStack gap={0}>
        <DialogHeader
          title="原地微调项目需求"
          subtitle="保存后实时更新项目总工时。"
          onOpenChange={(open) => {
            if (!open) onOpenChange(false)
          }}
        />
        <VStack gap={3} padding={4}>
          <TextInput
            label="需求名称"
            value={name}
            onChange={onNameChange}
            placeholder="输入项目需求名称"
          />
          <Selector
            label="优先级"
            width="100%"
            value={priority}
            onChange={onPriorityChange}
            options={PRIORITY_OPTIONS}
          />
          {canEditHours ? (
            <VStack gap={2}>
              <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
                <Text type="supporting" weight="semibold">
                  五岗位预估工时（小时 h）
                </Text>
                <Text type="body" weight="semibold" hasTabularNumbers>
                  小计 {formatHours(totalHours)}（{formatDays(totalHours)}）
                </Text>
              </HStack>
              <HStack gap={2} wrap="wrap">
                {ESTIMATE_ROLES.map((roleKey) => (
                  <StackItem
                    key={roleKey}
                    size="static"
                    style={{ width: '6rem' }}
                  >
                    <TextInput
                      label={estimateRoleLabel(roleKey)}
                      inputMode="decimal"
                      size="sm"
                      value={hours[roleKey] ?? '0'}
                      onChange={(value) => onHoursChange(roleKey, value)}
                    />
                  </StackItem>
                ))}
              </HStack>
            </VStack>
          ) : (
            <VStack gap={1}>
              <Text type="supporting" weight="semibold">
                五岗位预估工时（小时 h）
              </Text>
              <Text type="body" hasTabularNumbers>
                {hoursSummary}
              </Text>
              <Text type="supporting">
                工时由 AI 生成，仅商务组长/评审负责人与系统管理员可手工维护。
              </Text>
            </VStack>
          )}
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => onOpenChange(false)}
          />
          <Button
            label="保存修改"
            variant="primary"
            isLoading={submitting}
            isDisabled={locked || !name.trim() || submitting}
            onClick={onSubmit}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
