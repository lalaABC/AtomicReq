import type { FeatureLayer } from '../pageListModel'
import type { ScopeFeatureRow } from '../scopeTreeModel'

export function layerLabel(layer: FeatureLayer): string {
  if (layer === 'frontend') return '前端'
  if (layer === 'backend') return '后端'
  if (layer === 'both') return '前后端'
  return '待判定'
}

export function layerSourceLabel(
  source: ScopeFeatureRow['layerSource'],
): string {
  if (source === 'manual') return '人工纠偏'
  if (source === 'ai') return 'AI 判定'
  return '规则兜底'
}
