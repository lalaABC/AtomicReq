import { getToken } from './http'

export type ReviewWordKind = 'contract' | 'internal-word' | 'customer-word'

const FILE_NAMES: Record<ReviewWordKind, string> = {
  contract: '合同技术附件',
  'internal-word': '内部需求方案',
  'customer-word': '客户确认版',
}

/**
 * 下载已批准评审的 Word 交付物。
 * 后端在响应头回带版本与批准哈希，前端必须比对一致后才落盘，
 * 避免把别的评审版本当成当前版本交付给客户。
 */
export async function downloadReviewWord(
  projectId: string,
  review: { id: string; version: number; approved_hash?: string | null },
  kind: ReviewWordKind,
) {
  if (!review.approved_hash) throw new Error('此评审缺少批准哈希')
  const params = new URLSearchParams({
    version: String(review.version),
    approved_hash: review.approved_hash,
  })
  const path = `/projects/${encodeURIComponent(projectId)}/reviews/${encodeURIComponent(review.id)}/${kind}?${params}`
  const response = await fetch(`/api/v1${path}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  if (!response.ok)
    throw new Error((await response.json()).error?.message || '文档导出失败')
  if (
    response.headers.get('x-review-version') !== `R${review.version}` ||
    response.headers.get('x-review-hash') !== review.approved_hash
  )
    throw new Error('下载版本或批准哈希不匹配，请刷新评审历史')
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = `R${review.version}-${FILE_NAMES[kind]}.docx`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
