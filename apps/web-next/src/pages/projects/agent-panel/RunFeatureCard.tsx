import { Button, Card, HStack, Text, Token, VStack } from '@astryxdesign/core'
import type { AssemblyCandidate } from '../../../api/assembly'
import { ListRow, ListRows } from '../../../shared/ui'
import { formatHours } from '../projectMeta'

const ORIGIN_LABELS: Record<string, string> = {
  reuse: '标准复用',
  variant: '变体',
  greenfield: '共创',
}

function originLabel(origin?: string | null): string {
  return (origin && ORIGIN_LABELS[origin]) || '共创'
}

/**
 * 本轮方案建议卡：对话内直接预览本轮命中的功能与工时，
 * 数据来自项目待审候选池按 run 分组；替代纯跳转卡。
 */
export function RunFeatureCard({
  candidates,
  onOpenScope,
}: {
  candidates: AssemblyCandidate[]
  onOpenScope: () => void
}) {
  const hours = candidates.reduce(
    (sum, item) =>
      typeof item.estimate_total === 'number'
        ? sum + Number(item.estimate_total)
        : sum,
    0,
  )
  const hasHours = candidates.some(
    (item) => typeof item.estimate_total === 'number',
  )
  const visible = candidates.slice(0, 6)
  const hiddenCount = Math.max(0, candidates.length - visible.length)

  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="body" weight="semibold">
            本轮方案建议
          </Text>
          <HStack gap={1} wrap="wrap">
            <Token size="sm" label={`功能 ${candidates.length} 项`} />
            {hasHours && (
              <Token size="sm" label={`工时 ${formatHours(hours)}`} />
            )}
          </HStack>
        </HStack>

        <ListRows>
          {visible.map((item) => {
            const modulePath = [item.module_l1, item.module_l2]
              .filter(Boolean)
              .join(' / ')
            return (
              <ListRow key={item.id} gap={1}>
                <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                  <VStack gap={0} style={{ minWidth: 0 }}>
                    <Text type="body" weight="medium" wordBreak="break-word">
                      {item.atom_name || item.object_label || '未命名功能'}
                    </Text>
                    {modulePath ? (
                      <Text type="supporting">{modulePath}</Text>
                    ) : null}
                  </VStack>
                  <HStack gap={2} vAlign="center" wrap="wrap">
                    <Text type="supporting">{originLabel(item.origin)}</Text>
                    {typeof item.estimate_total === 'number' && (
                      <Text type="supporting" hasTabularNumbers>
                        {formatHours(item.estimate_total)}
                      </Text>
                    )}
                  </HStack>
                </HStack>
              </ListRow>
            )
          })}
        </ListRows>

        {hiddenCount > 0 && (
          <Text type="supporting">其余 {hiddenCount} 项见右侧完整清单。</Text>
        )}
        <Button
          label="查看右侧完整清单"
          variant="secondary"
          size="sm"
          onClick={onOpenScope}
        />
      </VStack>
    </Card>
  )
}
