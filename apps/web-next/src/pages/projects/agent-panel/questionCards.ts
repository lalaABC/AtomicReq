import type {
  ConfirmationQuestionOption,
  ConfirmationQuestionState,
} from '../../../api/confirmation'

export type QuestionCardSubmit = (
  item: ConfirmationQuestionState,
  answer: string,
) => void

export type QuestionCardKind =
  | 'single'
  | 'multi'
  | 'endpoints'
  | 'tech_stack'
  | 'confirm'
  | 'number'
  | 'text'
  | 'fields'
  | 'table'

const QUESTION_KINDS: readonly QuestionCardKind[] = [
  'single',
  'multi',
  'endpoints',
  'tech_stack',
  'confirm',
  'number',
  'text',
  'fields',
  'table',
]

/** 归一化题卡形态：未标注或非法 kind 一律按单选处理。 */
export function questionKind(
  item: ConfirmationQuestionState,
): QuestionCardKind {
  const kind = (item.kind ?? 'single') as QuestionCardKind
  return QUESTION_KINDS.includes(kind) ? kind : 'single'
}

export function questionStateKey(runId: string, index: number): string {
  return `${runId}/${index}`
}

/** 作答与跳过的 PATCH 体：作答撤必答并写结论，跳过只撤必答。 */
export function buildQuestionAnswerBody(answer: string | null): {
  answer?: string
  required: boolean
} {
  return answer === null ? { required: false } : { answer, required: false }
}

/** 选项的提交值：value 为空时退回 label。 */
export function optionAnswerValue(option: ConfirmationQuestionOption): string {
  return option.value.trim() || option.label.trim()
}

/** 按 run 分组并按题号排序，供消息流内题卡渲染。 */
export function groupQuestionsByRun(
  data: ConfirmationQuestionState[],
): Map<string, ConfirmationQuestionState[]> {
  const grouped = new Map<string, ConfirmationQuestionState[]>()
  for (const item of data) {
    const list = grouped.get(item.run_id)
    if (list) list.push(item)
    else grouped.set(item.run_id, [item])
  }
  for (const list of grouped.values()) {
    list.sort((a, b) => a.index - b.index)
  }
  return grouped
}

/** 把答案拼进自动续聊消息时，选项值命中时补上更易读的选项标题。 */
export function formatAnswerForMessage(
  answer: string,
  options?: ConfirmationQuestionOption[],
): string {
  const trimmed = answer.trim()
  const matched = options?.find((opt) => opt.value.trim() === trimmed)
  const label = matched?.label.trim() ?? ''
  return label && label !== trimmed ? `${label}（${trimmed}）` : trimmed
}

export type TechStackParts = {
  backend: string
  client: string
  admin: string
}

const TECH_GROUP_KEYS = new Set(['后端', '客户端', '管理端'])

/** 把「PC Web 管理后台、微信小程序」拆成端点列表（去重）。 */
export function parseEndpointsAnswer(answer?: string | null): string[] {
  const result: string[] = []
  for (const part of (answer ?? '').split(/[、,，;；\n]+/)) {
    const value = part.trim()
    if (value && !result.includes(value)) result.push(value)
  }
  return result
}

export function formatEndpointsAnswer(values: string[]): string {
  return values
    .map((item) => item.trim())
    .filter(Boolean)
    .join('、')
}

/** 把「后端：PHP；客户端：Uni-app；管理端：Vue 3」拆成三段。 */
export function parseTechStackAnswer(answer?: string | null): TechStackParts {
  const parts: TechStackParts = { backend: '', client: '', admin: '' }
  for (const raw of (answer ?? '').split(/[;；\n]+/)) {
    const piece = raw.trim()
    if (!piece) continue
    const match = piece.match(/^([^：:]+)[：:](.+)$/)
    if (match && TECH_GROUP_KEYS.has(match[1].trim())) {
      const key = match[1].trim()
      const value = match[2].trim()
      if (key === '后端') parts.backend = value
      else if (key === '客户端') parts.client = value
      else parts.admin = value
    }
  }
  return parts
}

export function formatTechStackAnswer(parts: TechStackParts): string {
  return [
    parts.backend.trim() ? `后端：${parts.backend.trim()}` : '',
    parts.client.trim() ? `客户端：${parts.client.trim()}` : '',
    parts.admin.trim() ? `管理端：${parts.admin.trim()}` : '',
  ]
    .filter(Boolean)
    .join('；')
}
