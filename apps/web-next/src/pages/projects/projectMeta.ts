import type { WorkspaceTab } from '../../shell/router'

export type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'error'

type Meta = { label: string; variant: Tone }

const PROJECT_STAGES = [
  'lead',
  'scoping',
  'prototyping',
  'review',
  'approved',
  'archived',
] as const

export type ProjectStage = (typeof PROJECT_STAGES)[number]

const LEGACY_STAGE_MAP: Record<string, ProjectStage> = {
  lead: 'lead',
  qualified: 'lead',
  scoping: 'scoping',
  quoted: 'scoping',
  revising: 'scoping',
  prototyping: 'prototyping',
  review: 'review',
  pending_review: 'review',
  approved: 'approved',
  archived: 'archived',
  archive: 'archived',
}

const STAGE_META: Record<ProjectStage, Meta> = {
  lead: { label: '需求沟通', variant: 'info' },
  scoping: { label: '方案确认', variant: 'info' },
  prototyping: { label: '原型预览', variant: 'info' },
  review: { label: '待工时评审', variant: 'warning' },
  approved: { label: '已批准锁版', variant: 'success' },
  archived: { label: '已归档', variant: 'neutral' },
}

const ROLE_LABELS: Record<string, string> = {
  bd: '商务 / 售前',
  pm: '产品经理',
  reviewer: '商务组长 / 评审负责人',
  admin: '系统管理员',
  qa: '质量 / 评审',
}

const ROLE_SHORT_LABELS: Record<string, string> = {
  product: '产品',
  design: '设计',
  frontend: '前端',
  backend: '后端',
  test: '测试',
}

export const ESTIMATE_ROLES = [
  'product',
  'design',
  'frontend',
  'backend',
  'test',
] as const

function normalizeProjectStage(
  stage: string | null | undefined,
): ProjectStage | null {
  if (!stage) return null
  return LEGACY_STAGE_MAP[stage] ?? null
}

/**
 * Maps a project stage (including legacy values) to the default workspace tab.
 */
export function defaultTabForStage(stage: string): WorkspaceTab {
  const normalized = normalizeProjectStage(stage)
  if (
    normalized === 'review' ||
    normalized === 'approved' ||
    stage === 'locked'
  )
    return 'review'
  if (normalized === 'prototyping') return 'proto'
  return 'scope'
}

/** 评审人打开待审项目时的自动姿态：收起左栏并停在「定稿与管理」。 */
export function shouldApplyReviewerPose(role: string, stage: string): boolean {
  return (
    role === 'reviewer' && (stage === 'review' || stage === 'pending_review')
  )
}

export function stageOf(stage: string): Meta {
  const normalized = normalizeProjectStage(stage)
  if (normalized) return STAGE_META[normalized]
  return { label: stage || '未设置阶段', variant: 'neutral' }
}

export function stageCountForFilter(
  counts: Record<string, number>,
  filter: 'active' | ProjectStage,
): number {
  if (filter === 'active') return counts.active ?? 0
  if (filter === 'lead') return (counts.lead ?? 0) + (counts.qualified ?? 0)
  if (filter === 'scoping')
    return (counts.scoping ?? 0) + (counts.quoted ?? 0) + (counts.revising ?? 0)
  if (filter === 'prototyping') return counts.prototyping ?? 0
  if (filter === 'review')
    return (counts.review ?? 0) + (counts.pending_review ?? 0)
  if (filter === 'approved') return counts.approved ?? 0
  return (counts.archived ?? 0) + (counts.archive ?? 0)
}

export function roleLabel(role: string | null | undefined): string {
  if (!role) return '未知角色'
  return ROLE_LABELS[role] ?? role
}

export function estimateRoleLabel(key: string): string {
  return ROLE_SHORT_LABELS[key] ?? key
}

export function formatHours(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${Number(value).toFixed(1)} h`
}

export function formatDays(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${(Number(value) / 8).toFixed(1)} 人天`
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`
}

/**
 * 库外共创功能工时为空 = 待完善逻辑并通过审查后统一评估，界面上显示「待审查评估」。
 * 标准功能（atom_version_id 非空）的工时由资产库决定，不算待评估。
 */
export function isEstimatePending(
  requirement:
    | { atom_version_id?: string | null; estimate_total?: number | null }
    | null
    | undefined,
): boolean {
  if (!requirement) return false
  if (requirement.atom_version_id) return false
  return Number(requirement.estimate_total ?? 0) <= 0
}
