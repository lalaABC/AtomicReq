import * as stylex from '@stylexjs/stylex'

export type SolutionDetailTab = 'modules' | 'rules_flows'

export const TERMINAL_OPTIONS = [
  'Web 管理端',
  '微信小程序',
  'H5 移动端',
  'iOS / Android App',
  '数据大屏',
  'PDA / 终端设备',
]

export const TECH_STACK_OPTIONS = [
  'Java / Spring Boot',
  'Python / FastAPI',
  'Node.js / NestJS',
  'React / TypeScript',
  'Vue 3 / TypeScript',
  'UniApp / 微信小程序',
  'PostgreSQL',
]

export const STATUS_OPTIONS = [
  { value: 'all', label: '全部状态' },
  { value: 'active', label: '已启用' },
  { value: 'draft', label: '草稿' },
  { value: 'archived', label: '已归档' },
]

export const CREATE_STATUS_OPTIONS = [
  { value: 'draft', label: '草稿' },
  { value: 'active', label: '已启用' },
]

export const ROLE_LABELS: Array<{ key: string; label: string }> = [
  { key: 'pm', label: '产品' },
  { key: 'ui', label: '设计' },
  { key: 'fe', label: '前端' },
  { key: 'be', label: '后端' },
  { key: 'qa', label: '测试' },
]

export const solutionStyles = stylex.create({
  workspaceGrid: {
    gridTemplateColumns: {
      default: 'minmax(17rem, 21rem) minmax(0, 1fr)',
      '@media (max-width: 60rem)': '1fr',
    },
    alignItems: 'start',
  },
  sidebarScroll: {
    maxHeight: 'min(72dvh, 44rem)',
    overflowY: 'auto',
  },
  dialogScroll: {
    maxHeight: 'min(66dvh, 38rem)',
  },
})

export function formatHours(value: number | undefined): string {
  const num = Number(value ?? 0)
  return Number.isFinite(num) ? `${num.toFixed(1)}h` : '0.0h'
}

export function formatDays(value: number | undefined): string {
  const num = Number(value ?? 0)
  return Number.isFinite(num) ? `${num.toFixed(2)}d` : '0.00d'
}

export function nextSolutionCode(count: number): string {
  return `SOL-${String(count + 1).padStart(3, '0')}`
}

export function extractTechStackList(
  raw: Record<string, unknown> | string[],
): string[] {
  if (Array.isArray(raw)) return raw.map((item) => String(item)).filter(Boolean)
  if (!raw || typeof raw !== 'object') return []
  const items: string[] = []
  for (const val of Object.values(raw)) {
    if (Array.isArray(val)) {
      for (const entry of val) {
        if (entry) items.push(String(entry))
      }
    } else if (typeof val === 'string' && val.trim()) {
      items.push(val.trim())
    }
  }
  return items
}
