import {
  Button,
  Card,
  Grid,
  HStack,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { TextInput } from '@astryxdesign/core/TextInput'
import { Token } from '@astryxdesign/core/Token'
import type { AssemblyCandidate, ProjectDetail } from '../../../api/client'
import { formatDays, formatHours } from '../projectMeta'
import { PERMISSION_PRESETS } from './constants'
import {
  candidateTitle,
  type computeMergeDiff,
  slotLabel,
  slotPlaceholder,
} from './helpers'

export function CandidateSupplementDialog({
  candidate,
  slotValues,
  reviewingId,
  onClose,
  onSlotChange,
  onSubmit,
}: {
  candidate: AssemblyCandidate | null
  slotValues: Record<string, string>
  reviewingId: string | null
  onClose: () => void
  onSlotChange: (slot: string, value: string) => void
  onSubmit: () => void
}) {
  const slotMissing = candidate?.missing_slots ?? []
  return (
    <Dialog
      isOpen={Boolean(candidate)}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      purpose="form"
      width="min(32rem, 92vw)"
      padding={4}
    >
      <VStack gap={4}>
        <DialogHeader
          title="确认并加入清单"
          subtitle="均选填，不填按默认规则加入。"
          onOpenChange={(open) => {
            if (!open) onClose()
          }}
        />
        {candidate && (
          <VStack gap={3}>
            <Text type="supporting">{candidateTitle(candidate)}</Text>
            {slotMissing.includes('atom_instance') && (
              <Banner
                status="info"
                title="标准库暂未覆盖此功能"
                description="可直接按「库外共创项」加入清单。"
              />
            )}
            {slotMissing
              .filter((slot) => slot !== 'atom_instance')
              .map((slot) =>
                slot === 'permission' ? (
                  <VStack key={slot} gap={2}>
                    <Text type="body" weight="medium">
                      {slotLabel(slot)}
                    </Text>
                    <HStack gap={2} wrap="wrap">
                      {PERMISSION_PRESETS.map((preset) => {
                        const active =
                          (slotValues[slot] ?? '').trim() === preset
                        return (
                          <Button
                            key={preset}
                            label={preset}
                            size="sm"
                            variant={active ? 'primary' : 'secondary'}
                            onClick={() =>
                              onSlotChange(slot, active ? '' : preset)
                            }
                          />
                        )
                      })}
                    </HStack>
                    <Text type="supporting">不选按默认权限处理。</Text>
                  </VStack>
                ) : (
                  <TextInput
                    key={slot}
                    label={slotLabel(slot)}
                    value={slotValues[slot] ?? ''}
                    onChange={(value) => onSlotChange(slot, value)}
                    placeholder={slotPlaceholder(slot)}
                    description={
                      slot.startsWith('config:')
                        ? '选填，多项用逗号分隔。'
                        : undefined
                    }
                  />
                ),
              )}
          </VStack>
        )}
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button label="取消" variant="ghost" onClick={onClose} />
          <Button
            label={
              slotMissing.includes('atom_instance')
                ? '按库外共创项加入清单'
                : '直接加入清单'
            }
            variant="primary"
            isLoading={reviewingId === candidate?.id}
            onClick={onSubmit}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}

export function MergeDiffDialog({
  isOpen,
  project,
  mergeDiff,
  approvingAll,
  onOpenChange,
  onConfirm,
}: {
  isOpen: boolean
  project: ProjectDetail
  mergeDiff: ReturnType<typeof computeMergeDiff>
  approvingAll: boolean
  onOpenChange: (open: boolean) => void
  onConfirm: () => void
}) {
  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width="min(46rem, 94vw)"
      maxHeight="min(90dvh, 48rem)"
      padding={4}
    >
      <VStack gap={3}>
        <DialogHeader
          title="确认同步至方案清单"
          subtitle="确认后写入；疑似重复项本次不加入，也不会被自动拒绝，仍留在待审池由你逐条处理。"
          onOpenChange={onOpenChange}
        />
        <Banner
          status="info"
          title="保留「2. 方案清单」已有修改"
          description="重名或同编码项本次不加入、不覆盖已有调整，也不会被自动拒绝。"
        />
        <Card padding={3} variant="muted">
          <Grid columns={3} gap={2}>
            <VStack gap={0}>
              <Text type="supporting">当前总工时</Text>
              <Text type="body" weight="semibold" hasTabularNumbers>
                {formatHours(project.total_hours)}（
                {formatDays(project.total_hours)}）
              </Text>
            </VStack>
            <VStack gap={0}>
              <Text type="supporting">本次预计净增</Text>
              <Text type="body" weight="semibold" hasTabularNumbers>
                +{formatHours(mergeDiff.addedHours)}（{mergeDiff.willAdd.length}
                新增 / {mergeDiff.skipped.length} 项保留待审）
              </Text>
            </VStack>
            <VStack gap={0}>
              <Text type="supporting">同步后预估总工时</Text>
              <Text type="body" weight="semibold" hasTabularNumbers>
                {formatHours(project.total_hours + mergeDiff.addedHours)}（
                {formatDays(project.total_hours + mergeDiff.addedHours)}）
              </Text>
            </VStack>
          </Grid>
        </Card>
        <VStack
          gap={2}
          isScrollable
          style={{
            maxHeight: 'min(44dvh, 22rem)',
            scrollbarGutter: 'stable',
          }}
        >
          {mergeDiff.entries.length === 0 ? (
            <EmptyState
              title="暂无待同步候选"
              description="本轮所有候选功能已处理完毕。"
            />
          ) : (
            mergeDiff.entries.map((entry) => (
              <Card key={entry.candidate.id} padding={3} variant="muted">
                <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                  <VStack gap={1}>
                    <HStack gap={1} vAlign="center" wrap="wrap">
                      <Text type="body" weight="semibold">
                        {entry.title}
                      </Text>
                      <Token size="sm" label={entry.origin.label} />
                      <HStack gap={1} vAlign="center">
                        <StatusDot
                          variant={entry.isDuplicate ? 'neutral' : 'success'}
                          label={
                            entry.isDuplicate
                              ? '疑似重复，本次不加入'
                              : '即将新增'
                          }
                        />
                        <Text type="supporting">
                          {entry.isDuplicate
                            ? '疑似重复，本次不加入'
                            : '即将新增'}
                        </Text>
                      </HStack>
                    </HStack>
                    {entry.duplicateReason && (
                      <Text type="supporting">{entry.duplicateReason}</Text>
                    )}
                  </VStack>
                  <Text type="supporting" hasTabularNumbers>
                    {entry.hours > 0 ? formatHours(entry.hours) : '待审查评估'}
                  </Text>
                </HStack>
              </Card>
            ))
          )}
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button
            label="取消"
            variant="ghost"
            onClick={() => onOpenChange(false)}
          />
          <Button
            label={approvingAll ? '正在同步…' : '确认同步至方案清单'}
            variant="primary"
            isLoading={approvingAll}
            isDisabled={
              project.revision_locked ||
              approvingAll ||
              mergeDiff.entries.length === 0
            }
            onClick={onConfirm}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
