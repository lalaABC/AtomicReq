import {
  Button,
  HStack,
  type TableColumn,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { ProjectRequirement } from '../../../api/client'
import {
  ESTIMATE_ROLES,
  estimateRoleLabel,
  formatHours,
  type Tone,
} from '../projectMeta'
import {
  type DraftAdjustment,
  hasEstimateChanged,
  normalizeRoleEstimate,
  type RoleEstimate,
  roundHours,
  sumRoleEstimate,
} from '../reviewAdjustments'
import { StatusLabel } from './StatusLabel'
import { formatDeltaLabel } from './types'

function formatRoleBreakdown(estimate: RoleEstimate): string {
  return ESTIMATE_ROLES.map(
    (key) => `${estimateRoleLabel(key)} ${estimate[key]}`,
  ).join(' / ')
}

function originBadgeMeta(req: ProjectRequirement): {
  label: string
  variant: Tone
} {
  if (req.origin === 'greenfield' || !req.atom_version_id) {
    return { label: '库外共创', variant: 'warning' }
  }
  if (req.origin === 'variant' || req.derived_variant_id) {
    return { label: '功能变体', variant: 'info' }
  }
  return { label: '标准复用', variant: 'neutral' }
}

export function buildReviewColumns({
  draftAdjustments,
  isPending,
  onOpenAdjust,
}: {
  draftAdjustments: Record<string, DraftAdjustment>
  isPending: boolean
  onOpenAdjust: (req: ProjectRequirement) => void
}): TableColumn<ProjectRequirement>[] {
  return [
    {
      key: 'name',
      header: '需求名称',
      width: proportional(2.3, { minWidth: 220 }),
      renderCell: (req) => {
        const origin = originBadgeMeta(req)
        const modulePath =
          req.custom_module_path || req.module_path || '未分类模块'
        const draft = draftAdjustments[req.id]
        const orig = normalizeRoleEstimate(req.estimate)
        const isChanged = Boolean(
          draft && hasEstimateChanged(orig, draft.estimate),
        )
        return (
          <VStack gap={1} style={{ minWidth: 0 }}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Text type="body" weight="semibold" wordBreak="break-word">
                {req.name}
              </Text>
              <Token size="sm" label={origin.label} />
              <Text type="code">{req.code}</Text>
            </HStack>
            <Text type="supporting" wordBreak="break-word">
              模块：{modulePath}
              {req.terminal ? ` · ${req.terminal}` : ''}
              {req.role ? ` · ${req.role}` : ''}
            </Text>
            {(req.description || req.effective_scope?.description) && (
              <Text type="supporting" maxLines={2} wordBreak="break-word">
                {req.description || req.effective_scope?.description}
              </Text>
            )}
            {isChanged && draft?.reason && (
              <Text type="supporting" color="accent" wordBreak="break-word">
                调时原因：{draft.reason}
              </Text>
            )}
          </VStack>
        )
      },
    },
    {
      key: 'original',
      header: '原五岗位工时 / 原总工时',
      width: pixel(210),
      renderCell: (req) => {
        const orig = normalizeRoleEstimate(req.estimate)
        const origSum = sumRoleEstimate(orig)
        return (
          <VStack gap={1}>
            <Text type="body" weight="semibold" hasTabularNumbers>
              {formatHours(origSum)}
            </Text>
            <Text type="supporting" hasTabularNumbers>
              {formatRoleBreakdown(orig)}
            </Text>
          </VStack>
        )
      },
    },
    {
      key: 'adjusted',
      header: '核定后总工时',
      width: pixel(200),
      renderCell: (req) => {
        const orig = normalizeRoleEstimate(req.estimate)
        const draft = draftAdjustments[req.id]
        const isChanged = Boolean(
          draft && hasEstimateChanged(orig, draft.estimate),
        )
        const active = isChanged && draft ? draft.estimate : orig
        const activeSum = sumRoleEstimate(active)
        return (
          <VStack gap={1}>
            <Text
              type="body"
              weight={isChanged ? 'semibold' : 'normal'}
              color={isChanged ? 'accent' : 'primary'}
              hasTabularNumbers
            >
              {formatHours(activeSum)}
            </Text>
            <Text type="supporting" hasTabularNumbers>
              {isChanged ? formatRoleBreakdown(active) : '同原提报五岗位'}
            </Text>
          </VStack>
        )
      },
    },
    {
      key: 'diff',
      header: '变化量 Diff',
      width: pixel(104),
      renderCell: (req) => {
        const orig = normalizeRoleEstimate(req.estimate)
        const draft = draftAdjustments[req.id]
        const isChanged = Boolean(
          draft && hasEstimateChanged(orig, draft.estimate),
        )
        if (!isChanged || !draft) {
          return <StatusLabel tone="neutral" label="未调整" />
        }
        const delta = roundHours(
          sumRoleEstimate(draft.estimate) - sumRoleEstimate(orig),
        )
        return (
          <Text type="supporting" hasTabularNumbers>
            {formatDeltaLabel(delta)}
          </Text>
        )
      },
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(116),
      renderCell: (req) => {
        const orig = normalizeRoleEstimate(req.estimate)
        const draft = draftAdjustments[req.id]
        const isChanged = Boolean(
          draft && hasEstimateChanged(orig, draft.estimate),
        )
        return (
          <Button
            label="核定工时"
            size="sm"
            variant={isChanged ? 'primary' : 'secondary'}
            isDisabled={isPending}
            onClick={() => onOpenAdjust(req)}
          />
        )
      },
    },
  ]
}
