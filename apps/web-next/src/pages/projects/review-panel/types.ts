import type { ESTIMATE_ROLES } from '../projectMeta'

export type Review = {
  id: string
  version: number
  status: string
  total_hours_before: number
  total_hours_after: number | null
  submitted_by?: string | null
  submitted_by_name?: string | null
  submitted_at: string
  reviewed_by?: string | null
  reviewed_by_name?: string | null
  reviewed_at?: string | null
  submit_comment?: string | null
  decision_comment?: string | null
  comment: string | null
  baseline_hash?: string | null
  approved_hash?: string | null
  confirmation_evidence?: 'recorded' | 'missing' | 'unknown'
}

export type EstimateRole = (typeof ESTIMATE_ROLES)[number]

export type Action =
  | 'submit'
  | 'approve'
  | 'reject'
  | 'download'
  | 'internal-word'
  | 'revision'

export const REVIEW_SECTIONS = [
  { key: 'lock', label: '锁版与工时核定' },
  { key: 'confirm', label: '客户确认记录' },
  { key: 'memory', label: '项目记忆' },
  { key: 'meta', label: '项目信息与成员' },
] as const

export type ReviewSection = (typeof REVIEW_SECTIONS)[number]['key']

export function formatDeltaLabel(delta: number): string {
  if (Math.abs(delta) < 0.05) return '未调整'
  return `${delta > 0 ? '+' : ''}${delta.toFixed(1)}h`
}
