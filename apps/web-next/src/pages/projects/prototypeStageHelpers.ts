/** 原型预览舞台 URL 构建与清理辅助函数。 */

export function buildStageFrameSrc({
  viewerBaseUrl,
  pageId,
  presentMode,
  annotateMode,
  wireframeMode,
  liveRunId,
  revisionTick,
}: {
  viewerBaseUrl: string | null
  pageId: string
  presentMode: boolean
  annotateMode: boolean
  wireframeMode: boolean
  liveRunId: string | null
  revisionTick: number
}): string | null {
  if (!viewerBaseUrl) return null
  const params = new URLSearchParams()
  if (pageId) params.set('page', pageId)
  // 仅工作台嵌入态传 embed=1（隐藏 viewer 自带侧栏与外层手机框）；
  // 纯净演示态不传 embed=1，让移动端保留 375×812 手机框居中展示而不被拉成宽屏平板
  if (!presentMode) params.set('embed', '1')
  if (liveRunId) params.set('run_id', liveRunId)
  if (annotateMode && !presentMode) params.set('annotate', '1')
  if (wireframeMode) params.set('wireframe', '1')
  if (revisionTick > 0) params.set('rev', String(revisionTick))
  const query = params.toString()
  return `${viewerBaseUrl}${viewerBaseUrl.includes('?') ? '&' : '?'}${query}`
}
