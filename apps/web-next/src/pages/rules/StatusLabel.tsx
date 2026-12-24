import { Badge, Text } from '@astryxdesign/core'
import { statusMeta } from './ruleFlowsShared'

/**
 * Badge 只保留需要动作的「草稿」；已启用/已归档属于常态，降级为说明文本。
 */
export function StatusLabel({ status }: { status: string }) {
  const meta = statusMeta(status)
  if (meta.variant === 'warning') {
    return <Badge variant="warning" label={meta.label} />
  }
  return <Text type="supporting">{meta.label}</Text>
}
