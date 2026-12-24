import { HStack, Text, Token, VStack } from '@astryxdesign/core'
import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import type { AssemblyCandidate } from '../../../api/assembly'
import { formatHours } from '../projectMeta'

const styles = stylex.create({
  card: {
    borderWidth: 1,
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    borderRadius: radiusVars['--radius-container'],
    backgroundColor: colorVars['--color-background-surface'],
    paddingBlock: 'var(--spacing-3)',
    paddingInline: 'var(--spacing-3)',
  },
})

const ORIGIN_LABELS: Record<string, string> = {
  reuse: '标准复用',
  variant: '变体',
}

/**
 * 本轮概要与命中标准资产卡（Summary + AssetHits）：
 * 在装配轮次消息下方用短事实块汇总功能数、工时与命中的标准资产编码。
 */
export function RunSummaryCard({
  candidates,
}: {
  candidates: AssemblyCandidate[]
}) {
  if (candidates.length === 0) return null
  const moduleSet = new Set(
    candidates.map((item) => item.module_l1).filter(Boolean),
  )
  const assetHits = candidates.filter(
    (item) =>
      (item.origin === 'reuse' || item.origin === 'variant') && item.atom_code,
  )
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
  const uniqueHits = Array.from(
    new Map(assetHits.map((item) => [item.atom_code as string, item])).values(),
  ).slice(0, 6)

  return (
    <VStack gap={2} xstyle={styles.card}>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Text type="supporting" color="secondary" weight="semibold">
          本轮概要
        </Text>
        <Token size="sm" label={`模块 ${moduleSet.size || 1} 个`} />
        <Token size="sm" label={`功能 ${candidates.length} 项`} />
        {hasHours && (
          <Token size="sm" label={`预估工时 ${formatHours(hours)}`} />
        )}
        <Token size="sm" label={`命中标准资产 ${assetHits.length} 项`} />
      </HStack>
      {uniqueHits.length > 0 && (
        <HStack gap={1} vAlign="center" wrap="wrap">
          <Text type="supporting" color="secondary">
            复用资产：
          </Text>
          {uniqueHits.map((item) => (
            <Token
              key={item.atom_code as string}
              size="sm"
              label={`${item.atom_code} · ${ORIGIN_LABELS[item.origin ?? ''] ?? '复用'}`}
            />
          ))}
        </HStack>
      )}
    </VStack>
  )
}
