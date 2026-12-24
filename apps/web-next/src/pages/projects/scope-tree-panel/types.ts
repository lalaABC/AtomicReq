import type { UpdateProjectRequirementInput } from '../../../api/batch1'
import type { AssemblyCandidate, ProjectRequirement } from '../../../api/client'
import type {
  CustomPageDraft,
  FeatureLayer,
  PageChannel,
} from '../pageListModel'
import type { ScopeFeatureRow } from '../scopeTreeModel'

export type ScopeTreeCorrections = {
  onChangePageChannel: (identityKey: string, channel: PageChannel) => void
  onChangeFeatureLayer: (
    row: ScopeFeatureRow,
    layer: Exclude<FeatureLayer, 'unknown'>,
  ) => void
  onChangeFeaturePage: (row: ScopeFeatureRow, pageName: string) => void
  onUpdateRequirement?: (
    requirementId: string,
    patch: UpdateProjectRequirementInput,
  ) => Promise<void>
  onBatchUpdateRequirements?: (
    updates: Array<{
      requirementId: string
      patch: UpdateProjectRequirementInput
    }>,
  ) => Promise<void>
  correctingId?: string | null
  correctionError?: string | null
}

export type ScopeTreePlanning = {
  onCreatePage: (draft: CustomPageDraft) => void
  onRenameCustomPage?: (pageId: string, nextName: string) => void
  onDeleteCustomPage: (pageId: string) => void
  onTogglePrototypeInclusion: (pageId: string) => void
  onGeneratePrototype: () => void
  onAddRequirementForPage: (page: {
    module: string
    name: string
    channel: PageChannel
  }) => void
  includedPrototypePagesCount: number
  scopeReady?: boolean
  scopeGateMessage?: string
}

export type ScopeTreeReview = {
  pendingCount: number
  approvingAll: boolean
  reviewingId: string | null
  onApproveAll: () => void
  onReview: (
    candidate: AssemblyCandidate,
    decision: 'approve' | 'reject',
    excludeFromScope?: boolean,
    note?: string,
  ) => void
  onDirectApprove?: (candidate: AssemblyCandidate) => void
  onSupplement: (candidate: AssemblyCandidate) => void
}

export type ScopeTreeRequirementActions = {
  deletingId: string | null
  promotingId: string | null
  onEdit: (req: ProjectRequirement) => void
  onDelete: (req: ProjectRequirement) => void
  onPromote?: (req: ProjectRequirement) => void
}
