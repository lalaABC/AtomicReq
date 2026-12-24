import {
  Button,
  HStack,
  Icon,
  StackItem,
  Text,
  VStack,
} from '@astryxdesign/core'
import { MoreMenu } from '@astryxdesign/core/MoreMenu'
import { Popover } from '@astryxdesign/core/Popover'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { ChartBarIcon } from '@heroicons/react/24/outline'
import type { ProjectDetail } from '../../api/client'
import { MetaStatusLabel } from '../../shared/ui'
import {
  ESTIMATE_ROLES,
  estimateRoleLabel,
  formatDays,
  formatHours,
  stageOf,
} from './projectMeta'
import { shellStyles } from './workspaceShellStyles'

function roleShortLabel(roleKey: string): string {
  if (roleKey === 'design') return 'UI'
  return estimateRoleLabel(roleKey)
}

export function ProjectStatusCluster({ project }: { project: ProjectDetail }) {
  return (
    <HStack gap={2} vAlign="center" wrap="nowrap">
      <Text type="code" color="secondary">
        R{project.revision}
      </Text>
      <MetaStatusLabel meta={stageOf(project.stage)} />
    </HStack>
  )
}

/** 顶栏右段：工时/复用率胶囊 + 五岗位 Popover + 待确认 + 项目记忆 + 对客演示 + 主动作。 */
export function SummaryControls({
  project,
  demoMode,
  onToggleDemo,
  onPendingOpen,
  onMemoryOpen,
  pendingMemoryCount,
  activeMemoryCount,
  pendingConfirmCount,
  reuseRatePct,
  reusedCount,
  includedCount,
  actionLabel,
  actionPending,
  actionDisabled,
  actionTooltip,
  onAction,
}: {
  project: ProjectDetail
  demoMode: boolean
  onToggleDemo: () => void
  onPendingOpen: () => void
  onMemoryOpen: () => void
  pendingMemoryCount: number
  activeMemoryCount: number
  pendingConfirmCount: number
  reuseRatePct: number | null
  reusedCount: number
  includedCount: number
  actionLabel: string
  actionPending: boolean
  actionDisabled: boolean
  actionTooltip?: string
  onAction: () => void
}) {
  const roleHourTotals = ESTIMATE_ROLES.map((roleKey) => {
    const raw = project.totals?.[roleKey]
    const rawNum = raw !== null && raw !== undefined ? Number(raw) : Number.NaN
    const fromRequirements = project.requirements
      .filter((req) => req.status === 'included')
      .reduce((sum, req) => sum + Number(req.estimate?.[roleKey] ?? 0), 0)
    return {
      roleKey,
      label: roleShortLabel(roleKey),
      hours: Math.max(
        0,
        Number.isFinite(rawNum) ? Number(rawNum) : fromRequirements,
      ),
    }
  })
  const denominator = roleHourTotals.reduce((sum, item) => sum + item.hours, 0)
  const hoursText = `${formatHours(project.total_hours)} · ${formatDays(project.total_hours)}`
  return (
    <HStack gap={2} vAlign="center" wrap="nowrap">
      {demoMode ? (
        <Text type="body" weight="semibold" hasTabularNumbers>
          {hoursText}
        </Text>
      ) : (
        <Popover
          placement="below"
          alignment="end"
          width={280}
          label="五岗位工时明细"
          content={
            <VStack gap={2}>
              <Text type="supporting" weight="semibold">
                五岗位工时构成
              </Text>
              {denominator > 0 && (
                <HStack gap={0} xstyle={shellStyles.roleBarTrack}>
                  {roleHourTotals.map((item) => {
                    if (item.hours <= 0) return null
                    const style =
                      item.roleKey === 'product'
                        ? shellStyles.roleProduct
                        : item.roleKey === 'design'
                          ? shellStyles.roleDesign
                          : item.roleKey === 'frontend'
                            ? shellStyles.roleFrontend
                            : item.roleKey === 'backend'
                              ? shellStyles.roleBackend
                              : shellStyles.roleTest
                    return (
                      <StackItem
                        key={item.roleKey}
                        size="static"
                        xstyle={[shellStyles.roleBarSegment, style]}
                        style={{
                          width: `${((item.hours / denominator) * 100).toFixed(2)}%`,
                        }}
                      />
                    )
                  })}
                </HStack>
              )}
              <VStack gap={1}>
                {roleHourTotals.map((item) => (
                  <HStack
                    key={item.roleKey}
                    hAlign="between"
                    vAlign="center"
                    gap={2}
                  >
                    <Text type="supporting">{item.label}</Text>
                    <Text type="supporting" hasTabularNumbers>
                      {item.hours.toFixed(1)} h
                    </Text>
                  </HStack>
                ))}
              </VStack>
              <Text type="supporting" hasTabularNumbers>
                复用率{' '}
                {reuseRatePct !== null
                  ? `${reuseRatePct}% (${reusedCount}/${includedCount})`
                  : '—'}
              </Text>
            </VStack>
          }
        >
          <Button
            label={hoursText}
            variant="secondary"
            size="sm"
            icon={<Icon icon={ChartBarIcon} size="sm" />}
            tooltip={`五岗位工时明细；复用率 ${
              reuseRatePct !== null
                ? `${reuseRatePct}% (${reusedCount}/${includedCount})`
                : '—'
            }`}
          />
        </Popover>
      )}
      {!demoMode && (
        <Button
          label={`项目记忆 ${activeMemoryCount}`}
          variant={pendingMemoryCount > 0 ? 'secondary' : 'ghost'}
          size="sm"
          icon={
            pendingMemoryCount > 0 ? (
              <StatusDot variant="warning" label="有 AI 提议待确认" />
            ) : undefined
          }
          onClick={onMemoryOpen}
          tooltip={
            pendingMemoryCount > 0
              ? `范围红线、已拍板决策与豁免共 ${activeMemoryCount} 条生效；另有 ${pendingMemoryCount} 条 AI 提议待确认`
              : '查看范围红线、已拍板决策与质检豁免'
          }
        />
      )}
      {!demoMode && (
        <Button
          label={`待确认 ${pendingConfirmCount}`}
          variant={pendingConfirmCount > 0 ? 'secondary' : 'ghost'}
          size="sm"
          icon={
            pendingConfirmCount > 0 ? (
              <StatusDot variant="warning" label="有待确认问题" />
            ) : undefined
          }
          onClick={onPendingOpen}
          tooltip={
            pendingConfirmCount > 0
              ? `还有 ${pendingConfirmCount} 项客户必答问题待确认`
              : '查看客户必答确认项'
          }
        />
      )}
      <MoreMenu
        label="更多工作台操作"
        size="sm"
        placement="below"
        alignment="end"
        items={[
          {
            id: 'toggle-demo',
            label: demoMode ? '退出对客演示' : '对客演示',
            onClick: onToggleDemo,
          },
        ]}
      />
      {!demoMode && (
        <Button
          label={actionLabel}
          variant="primary"
          size="sm"
          isLoading={actionPending}
          isDisabled={actionDisabled}
          tooltip={actionTooltip}
          onClick={onAction}
        />
      )}
    </HStack>
  )
}
