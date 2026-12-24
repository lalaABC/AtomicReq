export type StatusTone = 'neutral' | 'info' | 'success' | 'warning' | 'error'

type DotVariant = 'success' | 'warning' | 'error' | 'accent' | 'neutral'

/** 常态信息用色点承载，避免每行重复 Badge 的视觉权重。 */
export function toneDotVariant(tone: string): DotVariant {
  if (
    tone === 'success' ||
    tone === 'warning' ||
    tone === 'error' ||
    tone === 'neutral'
  ) {
    return tone
  }
  return 'accent'
}
