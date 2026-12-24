import { Banner } from '@astryxdesign/core/Banner'

/** 跨视图共用的错误提示条：成功回执已收拢为轻 Toast，仅错误保留行内可关闭提示。 */
export function ScopeExportErrorBanner({
  exportError,
  onExportErrorChange,
}: {
  exportError: string | null
  onExportErrorChange: (value: string | null) => void
}) {
  if (!exportError) return null
  return (
    <Banner
      status="error"
      title="导出失败"
      description={exportError}
      onDismiss={() => onExportErrorChange(null)}
    />
  )
}
