import type {
  CandidateReviewItem,
  GrowthDraft,
  GrowthRoi,
} from '../../../api/client'

export type ActiveTab = 'pending' | 'history' | 'decisions'
export type DetailSubTab = 'estimate' | 'assist'

export type PromotionTypeKey =
  | 'solution_package'
  | 'standard_feature'
  | 'feature_variant'
  | 'business_rule'
  | 'business_process'
  | 'customer_private'

export type RoleKey = 'product' | 'design' | 'frontend' | 'backend' | 'test'

export interface SolutionFeatureRow extends Record<string, unknown> {
  id: string
  included: boolean
  moduleName: string
  featureGroup: string
  featureName: string
  hours: number
}

export interface ExtendedDraft extends GrowthDraft {
  features?: Array<{
    id?: string
    module?: string
    module_name?: string
    feature_group?: string
    group?: string
    name?: string
    hours?: number
    estimate?: Record<string, number>
  }>
  items?: Array<{
    id?: string
    module?: string
    module_name?: string
    feature_group?: string
    group?: string
    name?: string
    hours?: number
    estimate?: Record<string, number>
  }>
}

export interface ExtendedCandidateItem extends CandidateReviewItem {
  promotion_type?: string
  roi?: GrowthRoi | null
  review_note?: string | null
  draft: ExtendedDraft | Record<string, never>
}

export type RoleEstimate = Record<RoleKey, number>
export type SolutionRowsUpdater =
  | SolutionFeatureRow[]
  | ((prev: SolutionFeatureRow[]) => SolutionFeatureRow[])
