export type QuestionChoice = {
  id: string
  label: string
  hint?: string
}

export type QuestionChoiceGroupId =
  | 'merchant-model'
  | 'delivery-model'
  | 'explicit'
  | 'yes-no'

export type QuestionChoiceGroup = {
  id: QuestionChoiceGroupId
  title: string
  description: string
  choices: QuestionChoice[]
}

export type QuestionStatusTone =
  | 'neutral'
  | 'info'
  | 'success'
  | 'warning'
  | 'error'

export type QuestionAnswerStatus =
  | 'blank'
  | 'draft'
  | 'saving'
  | 'error'
  | 'answered'
  | 'readonly'
  | 'cleared'

export type QuestionStatusPresentation = {
  kind: QuestionAnswerStatus
  label: string
  tone: QuestionStatusTone
}

export function normalizeAnswerText(value: string | null | undefined): string {
  return (value ?? '').replace(/\r\n?/g, '\n').trim()
}

export function isAnswered(answer: string | null | undefined): boolean {
  return normalizeAnswerText(answer).length > 0
}

export function effectiveDraft(
  answer: string | null | undefined,
  draft: string | undefined,
): string {
  return draft !== undefined ? draft : (answer ?? '')
}

export function isDraftDirty(
  answer: string | null | undefined,
  draft: string | undefined,
): boolean {
  return (
    draft !== undefined &&
    normalizeAnswerText(draft) !== normalizeAnswerText(answer)
  )
}

export function canSaveAnswer({
  answer,
  draft,
  editable,
  saving,
}: {
  answer: string | null | undefined
  draft: string | undefined
  editable: boolean
  saving: boolean
}): boolean {
  if (!editable || saving) return false
  const text = normalizeAnswerText(draft ?? answer)
  return text.length > 0 && text !== normalizeAnswerText(answer)
}

export function buildAnswerPatch(answer: string): { answer: string } {
  return { answer: normalizeAnswerText(answer) }
}

export function questionKey(runId: string, index: number): string {
  return `${runId}/${index}`
}

export function questionDraftKey(
  projectId: string,
  runId: string,
  index: number,
): string {
  return `${projectId}::${questionKey(runId, index)}`
}

export function applySavedAnswer<
  T extends { run_id: string; index: number; answer: string | null },
>(
  questions: T[] | undefined,
  runId: string,
  index: number,
  answer: string,
): T[] | undefined {
  if (!questions) return questions
  const nextAnswer = normalizeAnswerText(answer) || null
  return questions.map((item) =>
    item.run_id === runId && item.index === index
      ? { ...item, answer: nextAnswer }
      : item,
  )
}

export function questionStatusPresentation({
  answer,
  draft,
  editable,
  saving,
  error,
}: {
  answer: string | null | undefined
  draft: string | undefined
  editable: boolean
  saving: boolean
  error: string | null
}): QuestionStatusPresentation {
  if (error) {
    return { kind: 'error', label: '保存失败', tone: 'error' }
  }
  if (saving) {
    return { kind: 'saving', label: '保存中', tone: 'info' }
  }
  if (!editable) {
    return isAnswered(answer)
      ? { kind: 'readonly', label: '已答 · 只读', tone: 'success' }
      : { kind: 'readonly', label: '未答 · 只读', tone: 'neutral' }
  }
  if (isDraftDirty(answer, draft)) {
    return normalizeAnswerText(draft) === ''
      ? {
          kind: 'cleared',
          label: '已清空 · 未保存',
          tone: 'warning',
        }
      : { kind: 'draft', label: '待保存', tone: 'info' }
  }
  if (isAnswered(answer)) {
    return { kind: 'answered', label: '已答 · 可修改', tone: 'success' }
  }
  return { kind: 'blank', label: '待填写', tone: 'neutral' }
}

const MERCHANT_TOPIC = /(商家|商户|店铺|门店|平台|招商|商城)/
const MERCHANT_SELF_CUES =
  /(自营|单商家|一个商家|只卖自己|自己家|自己.*(卖|经营|开店))/
const MERCHANT_MULTI_CUES =
  /(入驻|多商家|多个商家|其他商家|别的商家|招商|招募.*商家|第三方商家)/
const DELIVERY_TOPIC = /(配送|骑手|运力|履约|送单|跑腿)/
const DELIVERY_SELF_CUES =
  /(自营|自己.*(送|配送|跑腿|招募|骑手|团队|运力)|商家.*(送|配送|跑腿)|平台.*(送|配送|跑腿)|自有.*(骑手|团队|运力|配送))/
const DELIVERY_OTHER_CUES = /(第三方|外包|众包)/
const EXPLICIT_SEPARATOR = /\s*(?:还是|或者|或是)\s*/
const INVALID_CHOICE_CUE =
  /(什么|怎么|如何|哪些|是否|为什么|多少|哪一个|哪一种)/
const TRAILING_PUNCTUATION = /[，,。.！!？?；;：:、\s]+$/g
const QUOTED_CHOICE = /[「『“"']([^」』”"'\n]{1,24})[」』”"']/g
const CHOICE_SEPARATOR = /^\s*(?:[、，,；;/／]|还是|或者|或是)\s*$/
const EITHER_OR_SEPARATOR = /^\s*(?:还是|或者|或是)\s*$/
const ENUMERATION_LEAD =
  /(?:选项|可选|可以选择|可选择|包括|例如|比如|以下|如下)[：:]?\s*$/
const QUESTION_STEM_TAIL = /(?:^|[^但可总只还就否不是])是(?!否)([^是]{1,12})$/

function hasContrastingPair(
  parts: string[],
  selfCue: RegExp,
  otherCue: RegExp,
): boolean {
  for (let index = 1; index < parts.length; index += 1) {
    const previous = parts[index - 1]
    const current = parts[index]
    if (
      (selfCue.test(previous) && otherCue.test(current)) ||
      (otherCue.test(previous) && selfCue.test(current))
    ) {
      return true
    }
  }
  return false
}

function cleanChoice(value: string): string {
  let text = value.trim()
  text = text.replace(/^[「『“"']+|[」』”"']+$/g, '')
  text = text.replace(/^(?:请问|想问下|确认下|你们|您|客户|老板|咱们|我们)/, '')
  text = text.replace(/^(?:是|希望|打算|准备|想要)/, '')
  text = text.replace(/^(?:要|选择|选|用|采用|支持|可选|包括|例如|比如)/, '')
  text = text.replace(TRAILING_PUNCTUATION, '')
  text = text.replace(/[吗呢吧]+$/g, '')
  return text.trim()
}

function isValidChoice(value: string): boolean {
  if (!value || value.length > 24) return false
  if (/[？?！!。；;\n]/.test(value)) return false
  if (INVALID_CHOICE_CUE.test(value)) return false
  if (/(还是|或者|或是)/.test(value)) return false
  return true
}

function uniqueChoices(values: string[]): string[] {
  const seen = new Set<string>()
  const result: string[] = []
  for (const raw of values) {
    const label = cleanChoice(raw)
    if (!isValidChoice(label) || seen.has(label)) continue
    seen.add(label)
    result.push(label)
    if (result.length >= 5) break
  }
  return result
}

function quotedChoices(text: string): string[] {
  const matches = Array.from(text.matchAll(QUOTED_CHOICE))
  if (matches.length < 2) return []

  const gaps: string[] = []
  for (let index = 1; index < matches.length; index += 1) {
    const previous = matches[index - 1]
    gaps.push(
      text.slice(
        (previous.index ?? 0) + previous[0].length,
        matches[index].index,
      ),
    )
  }
  if (!gaps.every((gap) => CHOICE_SEPARATOR.test(gap))) return []

  // Quoted prose is common ("客户原话是……"). Only treat quotes as options
  // when they are joined by either-or wording or introduced as a list.
  const lead = text.slice(0, matches[0].index ?? 0)
  const framedAsChoices =
    gaps.every((gap) => EITHER_OR_SEPARATOR.test(gap)) ||
    ENUMERATION_LEAD.test(lead)
  if (!framedAsChoices) return []

  const labels = uniqueChoices(matches.map((match) => match[1]))
  return labels.length >= 2 ? labels : []
}

function trimQuestionStem(value: string): string {
  const text = value.replace(TRAILING_PUNCTUATION, '').trim()
  const match = text.match(QUESTION_STEM_TAIL)
  return match ? match[1].trim() : value
}

function alternativeChoices(text: string): string[] {
  const parts = text.split(EXPLICIT_SEPARATOR)
  if (parts.length < 2 || parts.length > 4) return []
  const labels = uniqueChoices(parts.map(trimQuestionStem))
  return labels.length >= 2 ? labels : []
}

function colonChoices(text: string): string[] {
  const match = text.match(/[:：]\s*([^。！!？?\n]{2,80})[？?]?\s*$/)
  if (!match) return []
  const labels = uniqueChoices(match[1].split(/[、，,；;/／]|(?:\s+或\s+)/))
  return labels.length >= 2 ? labels : []
}

function slashChoices(text: string): string[] {
  const parts = text.split(/\s*[/／]\s*/)
  if (parts.length < 2 || parts.length > 5) return []
  const labels = uniqueChoices(parts)
  return labels.length >= 2 ? labels : []
}

function extractExplicitChoices(text: string): string[] {
  // An empty array is truthy in JS: chaining these extractors with || would
  // stop at the first one returning [], so pick the first non-empty result.
  for (const extract of [
    quotedChoices,
    alternativeChoices,
    colonChoices,
    slashChoices,
  ]) {
    const choices = extract(text)
    if (choices.length >= 2) return choices
  }
  return []
}

function merchantChoiceGroup(): QuestionChoiceGroup {
  return {
    id: 'merchant-model',
    title: '商家经营模式',
    description: '按客户实际经营方式选择，也可以直接在下方改写成客户原话。',
    choices: [
      {
        id: 'merchant-self',
        label: '单商家自营',
        hint: '只有一个商家或门店自己卖货，平台不招其他商家入驻',
      },
      {
        id: 'merchant-multi',
        label: '多商家入驻',
        hint: '平台招募多个商家开店，商家分别经营和结算',
      },
    ],
  }
}

function deliveryChoiceGroup(): QuestionChoiceGroup {
  return {
    id: 'delivery-model',
    title: '配送运力来源',
    description: '按客户实际配送方式选择，也可以直接在下方改写成客户原话。',
    choices: [
      {
        id: 'delivery-self',
        label: '自营骑手',
        hint: '商家或平台自己招聘、管理骑手配送',
      },
      {
        id: 'delivery-third',
        label: '第三方配送',
        hint: '交给美团、饿了么、达达等第三方运力配送',
      },
    ],
  }
}

function explicitChoiceGroup(labels: string[]): QuestionChoiceGroup {
  return {
    id: 'explicit',
    title: '题面列出的可选方向',
    description: '点选后仍可编辑，也可以直接填写客户原话。',
    choices: labels.map((label, index) => ({
      id: `explicit-${index}`,
      label,
    })),
  }
}

function yesNoChoices(text: string): QuestionChoice[] | null {
  if (/(要不要|需不需要|是否需要|用不用)/.test(text)) {
    return [
      { id: 'yes-no-0', label: '需要', hint: '客户确认本期需要' },
      { id: 'yes-no-1', label: '不需要', hint: '客户确认本期不需要' },
    ]
  }
  if (/(有没有|是否有)/.test(text)) {
    return [
      { id: 'yes-no-0', label: '有', hint: '客户确认当前已有' },
      { id: 'yes-no-1', label: '没有', hint: '客户确认当前没有' },
    ]
  }
  if (/(能不能|能否|可不可以|是否可以|是否支持)/.test(text)) {
    return [
      { id: 'yes-no-0', label: '可以', hint: '客户确认可以支持' },
      { id: 'yes-no-1', label: '不可以', hint: '客户确认不能支持' },
    ]
  }
  if (/是否/.test(text)) {
    return [
      { id: 'yes-no-0', label: '是', hint: '客户确认属于这种情况' },
      { id: 'yes-no-1', label: '否', hint: '客户确认不属于这种情况' },
    ]
  }
  return null
}

function modelChoiceGroups(text: string): QuestionChoiceGroup[] {
  // Industry wording alone (自营/入驻/配送) does not make a question a model
  // choice: the two sides of the either-or must themselves carry the
  // opposing semantics, otherwise words like 自营商家 are only background.
  const parts = text.split(EXPLICIT_SEPARATOR)
  if (parts.length < 2 || parts.length > 4) return []
  const groups: QuestionChoiceGroup[] = []
  if (
    MERCHANT_TOPIC.test(text) &&
    hasContrastingPair(parts, MERCHANT_SELF_CUES, MERCHANT_MULTI_CUES)
  ) {
    groups.push(merchantChoiceGroup())
  }
  if (
    DELIVERY_TOPIC.test(text) &&
    hasContrastingPair(parts, DELIVERY_SELF_CUES, DELIVERY_OTHER_CUES)
  ) {
    groups.push(deliveryChoiceGroup())
  }
  return groups
}

export function buildQuestionChoiceGroups(
  question: string,
): QuestionChoiceGroup[] {
  const text = question.trim()
  if (!text) return []

  const modelGroups = modelChoiceGroups(text)
  if (modelGroups.length > 0) return modelGroups

  const explicit = extractExplicitChoices(text)
  if (explicit.length >= 2) {
    return [explicitChoiceGroup(explicit)]
  }

  const yesNo = yesNoChoices(text)
  if (!yesNo) return []
  return [
    {
      id: 'yes-no',
      title: '是否型参考选项',
      description: '点选后仍可编辑，也可以直接填写客户原话。',
      choices: yesNo,
    },
  ]
}
