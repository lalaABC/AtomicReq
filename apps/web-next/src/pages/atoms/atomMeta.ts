export type StatusVariant = 'success' | 'warning' | 'info' | 'neutral'

const STATUS: Record<string, { label: string; variant: StatusVariant }> = {
  published: { label: '已发布', variant: 'success' },
  draft: { label: '草稿', variant: 'warning' },
  review: { label: '待审', variant: 'info' },
  deprecated: { label: '已弃用', variant: 'neutral' },
  archived: { label: '已归档', variant: 'neutral' },
}

export function statusOf(status: string): {
  label: string
  variant: StatusVariant
} {
  return STATUS[status] ?? { label: status || '—', variant: 'neutral' }
}

export function qualityVariant(score: number): 'success' | 'warning' | 'error' {
  if (score >= 90) return 'success'
  if (score >= 70) return 'warning'
  return 'error'
}

export function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
}
