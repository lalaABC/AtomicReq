export type ReuseScope = 'generic' | 'industry' | 'customer'
export type CriterionCategory =
  | 'main'
  | 'exception'
  | 'boundary'
  | 'permission'
  | 'nfr'

export type FullAtomVersion = {
  id: string
  semver: string
  status: string
  statement: string
  content_hash?: string
  estimate?: Record<string, number>
  published_at?: string | null
}

export type FullAtomDetail = {
  id: string
  code: string
  name: string
  aliases: string[]
  tags: string[]
  module_path: string
  reuse_scope?: ReuseScope
  stability?: string
  complexity?: string
  quality_score: number
  usage_count: number
  status: string
  current_version: FullAtomVersion | null
  versions?: FullAtomVersion[]
  scope?: Record<string, unknown>
  content?: Record<string, unknown>
  rules?: unknown[]
  exclusions?: unknown[]
  acceptance_criteria?: Array<{
    id?: string
    seq?: number
    scenario: string
    given?: string | null
    when?: string | null
    then?: string | null
    category?: CriterionCategory
  }>
}

export type AcceptanceDraft = {
  localId: string
  category: CriterionCategory
  scenario: string
  given: string
  when: string
  then: string
}

export type RuleDraft = {
  localId: string
  text: string
}

export type RoleKey = 'product' | 'design' | 'frontend' | 'backend' | 'test'

export type FormProps = {
  isEdit: boolean
  atomId: string | null
  existing?: FullAtomDetail
  suggestedSequence: number
  onClose: () => void
  onSaved: (atomId: string) => void
}
