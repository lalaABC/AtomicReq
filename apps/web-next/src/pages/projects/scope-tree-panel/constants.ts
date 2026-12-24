import type { FeatureLayer, PageChannel } from '../pageListModel'

export const CHANNEL_OPTIONS: Array<{ value: PageChannel; label: string }> = [
  { value: 'mobile', label: '移动端' },
  { value: 'admin', label: 'PC 后台' },
  { value: 'screen', label: '数据大屏' },
]

export const LAYER_OPTIONS: Array<{
  value: Exclude<FeatureLayer, 'unknown'>
  label: string
}> = [
  { value: 'frontend', label: '前端' },
  { value: 'backend', label: '后端' },
  { value: 'both', label: '前后端' },
]
