import { Button } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import type { ScopeReadiness } from '../../../api/scopeReadiness'
import { navigate, projectHref } from '../../../shell/router'

export function ScopeReadinessGateBanner({
  projectId,
  readiness,
  sceneLabel,
  onNavigateScope,
}: {
  projectId: string
  readiness?: ScopeReadiness
  sceneLabel: string
  onNavigateScope?: () => void
}) {
  if (!readiness || readiness.ready) return null
  const first = readiness.blockers[0]
  const message =
    first?.message ??
    '请先在功能清单完成逻辑完善、通过闭环审查并完成共创工时评估。'
  return (
    <Banner
      status="warning"
      title={`暂不可${sceneLabel}：${first?.title ?? '方案尚未就绪'}`}
      description={message}
      endContent={
        <Button
          size="sm"
          variant="secondary"
          label="去功能清单处理"
          onClick={() => {
            if (onNavigateScope) {
              onNavigateScope()
            } else {
              navigate(projectHref(projectId, 'scope'))
            }
          }}
        />
      }
    />
  )
}
