import { Icon, Text } from '@astryxdesign/core'
import { IconButton } from '@astryxdesign/core/IconButton'
import { ArrowDownTrayIcon } from '@heroicons/react/24/outline'

/** 产物表格的下载操作：可用时是一枚图标按钮，缺失时只提示不可下载。 */
export function ProjectArtifactDownloadCell({
  available,
  downloading,
  onDownload,
}: {
  available?: boolean
  downloading: boolean
  onDownload: () => void
}) {
  if (!available) return <Text type="supporting">文件缺失</Text>
  return (
    <IconButton
      label="下载"
      tooltip="下载文件"
      size="sm"
      variant="ghost"
      isLoading={downloading}
      icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
      onClick={onDownload}
    />
  )
}
