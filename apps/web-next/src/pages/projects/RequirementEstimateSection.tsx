import {
  Card,
  HStack,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Switch } from '@astryxdesign/core/Switch'
import {
  ESTIMATE_ROLES,
  estimateRoleLabel,
  formatDays,
  formatHours,
} from './projectMeta'
import { type EstimateDraft, parseHours } from './requirementEdit'
import { RequirementPendingEstimateRow } from './scope-review/RequirementPendingEstimateRow'

/**
 * 需求详情里的五岗位工时区块：淡填充整块（无边框），五项输入一行排开。
 * 工时只由 AI 生成或具备权限的人维护，其它人与锁版态只读。
 */
export function RequirementEstimateSection({
  isLocked,
  canEditEstimate,
  totalHours,
  hoursDraft,
  setHoursDraft,
  sharedBackendEnabled,
  onToggleSharedBackend,
  backendBaseBeforeFactor,
  estimatePending,
  closurePassed,
  estimateMutation,
}: {
  isLocked: boolean
  canEditEstimate: boolean
  totalHours: number
  hoursDraft: EstimateDraft
  setHoursDraft: (updater: (prev: EstimateDraft) => EstimateDraft) => void
  sharedBackendEnabled: boolean
  onToggleSharedBackend: (enabled: boolean) => void
  backendBaseBeforeFactor: string | null
  estimatePending: boolean
  closurePassed: boolean
  estimateMutation: {
    isPending: boolean
    isError: boolean
    error: unknown
    mutate: () => void
  }
}) {
  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <Text type="label" weight="semibold">
          五岗位工时明细（1 人天 = 8 小时）
        </Text>
        <Text type="supporting" hasTabularNumbers>
          总计 {formatHours(totalHours)} · {formatDays(totalHours)}
        </Text>
      </HStack>

      <Card variant="muted" padding={3}>
        <VStack gap={3}>
          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
            <Switch
              label="多端共用后端 1.15 系数"
              value={sharedBackendEnabled}
              isDisabled={isLocked || !canEditEstimate}
              onChange={onToggleSharedBackend}
            />
            {sharedBackendEnabled && (
              <Text type="supporting" hasTabularNumbers>
                后端工时已按{' '}
                {parseHours(backendBaseBeforeFactor ?? '0').toFixed(1)}h × 1.15
                = {parseHours(hoursDraft.backend).toFixed(1)}h 折算
              </Text>
            )}
          </HStack>

          <HStack gap={2} wrap="wrap">
            {ESTIMATE_ROLES.map((role) => (
              <StackItem key={role} size="fill" style={{ minWidth: '5.5rem' }}>
                <TextInput
                  label={`${estimateRoleLabel(role)} (h)`}
                  inputMode="decimal"
                  size="sm"
                  isDisabled={isLocked || !canEditEstimate}
                  value={hoursDraft[role]}
                  onChange={(val) => {
                    if (role === 'backend' && sharedBackendEnabled) {
                      onToggleSharedBackend(false)
                    }
                    setHoursDraft((prev) => ({ ...prev, [role]: val }))
                  }}
                />
              </StackItem>
            ))}
          </HStack>

          {estimatePending && (
            <RequirementPendingEstimateRow
              closurePassed={closurePassed}
              isLocked={isLocked}
              isPending={estimateMutation.isPending}
              onEstimate={() => estimateMutation.mutate()}
            />
          )}

          {estimateMutation.isError && (
            <Banner
              status="error"
              title="AI 生成工时失败"
              description={
                estimateMutation.error instanceof Error
                  ? estimateMutation.error.message
                  : '请稍后重试'
              }
            />
          )}

          {!canEditEstimate && (
            <Text type="supporting">
              工时由 AI 生成，仅商务组长/评审负责人与系统管理员可手工维护。
            </Text>
          )}
        </VStack>
      </Card>
    </VStack>
  )
}
