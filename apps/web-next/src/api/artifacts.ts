import { getToken, request } from './http'

/** 产物目录条目：不同类别字段不同，公共字段之外按需读取。 */
export type ArtifactItem = {
  id: string
  name?: string
  title?: string
  code?: string
  path?: string
  template?: string
  content_version?: string
  version?: number
  kind?: string
  mode?: string
  status?: string
  review_status?: string
  priority?: string
  origin?: string
  source?: string
  category?: string
  content?: string
  doc_type?: string
  mime?: string
  size_bytes?: number
  page_count?: number
  format?: string
  file_path?: string
  available?: boolean
  download_url?: string
  created_at?: string
  updated_at?: string
}

export type ArtifactCategory = {
  key: string
  label: string
  count: number
  items: ArtifactItem[]
}

export type ProjectArtifacts = {
  project_id: string
  categories: ArtifactCategory[]
}

export function listProjectArtifacts(
  projectId: string,
): Promise<ProjectArtifacts> {
  return request(`/projects/${encodeURIComponent(projectId)}/artifacts`)
}

/** 导出包下载走 blob：下载端点要带登录态，不能直接 <a href>。 */
export async function downloadExportArtifact(
  item: ArtifactItem,
): Promise<void> {
  // download_url 已是完整路径（含 /api/v1），不要再拼 BASE
  const response = await fetch(item.download_url ?? '', {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  if (!response.ok) throw new Error('导出包下载失败')
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = item.file_path?.split('/').pop() || `${item.id}.bin`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
