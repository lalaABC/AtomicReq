import {
  Button,
  Card,
  Dialog,
  DialogHeader,
  Divider,
  Grid,
  HStack,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import type { ProjectRequirement } from '../../../api/client'
import { ESTIMATE_ROLES, estimateRoleLabel, formatHours } from '../projectMeta'
import type { DraftAdjustment } from '../reviewAdjustments'
import { type EstimateRole, formatDeltaLabel } from './types'
import type { DialogEvaluation } from './useAdjustDialog'

export function AdjustHoursDialog({
  editingReq,
  dialogInputs,
  setDialogInputs,
  dialogReason,
  setDialogReason,
  dialogEvaluation,
  draftAdjustments,
  closeAdjustDialog,
  handleResetDialogRow,
  handleSaveDialog,
}: {
  editingReq: ProjectRequirement | null
  dialogInputs: Record<EstimateRole, string>
  setDialogInputs: (
    value:
      | Record<EstimateRole, string>
      | ((prev: Record<EstimateRole, string>) => Record<EstimateRole, string>),
  ) => void
  dialogReason: string
  setDialogReason: (value: string) => void
  dialogEvaluation: DialogEvaluation | null
  draftAdjustments: Record<string, DraftAdjustment>
  closeAdjustDialog: () => void
  handleResetDialogRow: () => void
  handleSaveDialog: () => void
}) {
  return (
    <Dialog
      isOpen={Boolean(editingReq)}
      onOpenChange={(open) => {
        if (!open) closeAdjustDialog()
      }}
      purpose="form"
      padding={4}
      width="min(40rem, 94vw)"
      maxHeight="min(88dvh, 42rem)"
    >
      {editingReq && dialogEvaluation && (
        <VStack gap={3}>
          <DialogHeader
            title={`核定工时 · ${editingReq.name}`}
            subtitle={`需求编号 ${editingReq.code} · 模块 ${editingReq.custom_module_path || editingReq.module_path || '未分类模块'}`}
            onOpenChange={(open) => {
              if (!open) closeAdjustDialog()
            }}
          />
          <Grid columns={{ minWidth: 104, max: 5 }} gap={2}>
            {ESTIMATE_ROLES.map((key) => (
              <VStack key={key} gap={1}>
                <TextInput
                  label={`${estimateRoleLabel(key)} (h)`}
                  inputMode="decimal"
                  size="sm"
                  value={dialogInputs[key]}
                  onChange={(value) =>
                    setDialogInputs((prev) => ({ ...prev, [key]: value }))
                  }
                />
                <Text type="supporting" hasTabularNumbers>
                  原 {dialogEvaluation.orig[key]}h
                </Text>
              </VStack>
            ))}
          </Grid>

          <Card padding={3} variant="muted">
            <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
              <Text type="body" weight="semibold" hasTabularNumbers>
                原总工时 {formatHours(dialogEvaluation.origSum)} → 核定后{' '}
                {formatHours(dialogEvaluation.nextSum)}
              </Text>
              <Text type="supporting" hasTabularNumbers>
                {dialogEvaluation.changed
                  ? formatDeltaLabel(dialogEvaluation.diff)
                  : '未调整'}
              </Text>
            </HStack>
          </Card>

          <TextInput
            label="调时原因（修改工时时必填）"
            value={dialogReason}
            onChange={setDialogReason}
            placeholder="例如：复用历史相似模块，前后端工时核减 4.0h"
          />

          {!dialogEvaluation.validNumbers && (
            <Banner
              status="error"
              title="工时输入无效"
              description="五岗位工时均须为大于或等于 0 的有效数字。"
            />
          )}

          {dialogEvaluation.validNumbers &&
            dialogEvaluation.changed &&
            !dialogEvaluation.reasonOk && (
              <Banner
                status="warning"
                title="请填写调时原因"
                description="调时须填写原因，写入评审留痕。"
              />
            )}

          <Divider />

          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
            <HStack gap={2}>
              {draftAdjustments[editingReq.id] && (
                <Button
                  label="恢复原工时"
                  variant="secondary"
                  onClick={handleResetDialogRow}
                />
              )}
            </HStack>
            <HStack gap={2}>
              <Button
                label="取消"
                variant="secondary"
                onClick={closeAdjustDialog}
              />
              <Button
                label="确认核定"
                variant="primary"
                isDisabled={!dialogEvaluation.canConfirm}
                onClick={handleSaveDialog}
              />
            </HStack>
          </HStack>
        </VStack>
      )}
    </Dialog>
  )
}
