import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Layout, LayoutContent } from '@astryxdesign/core/Layout'
import type { ReactNode } from 'react'
import type { ProjectDetail } from '../../api/client'
import { WORKSPACE_TAB_LABELS, type WorkspaceTab } from '../../shell/router'
import {
  CandidateSupplementDialog,
  MergeDiffDialog,
} from './agent-panel/CandidateReview'
import {
  AddRequirementDialog,
  EditRequirementDialog,
} from './agent-panel/RequirementDialogs'
import type { CandidateReview } from './agent-panel/useCandidateReview'
import type { ProjectRequirements } from './agent-panel/useProjectRequirements'
import { EditProjectDialog } from './EditProjectDialog'
import { ProjectConfirmationDrawer } from './ProjectConfirmationDrawer'
import { ProjectMemoryDrawer } from './ProjectMemoryDrawer'

/** 工作台挂载的抽屉与弹窗。 */
export function WorkspaceOverlays({
  project,
  effectiveTab,
  canvas,
  mobileCanvasOpen,
  onMobileCanvasOpenChange,
  pendingOpen,
  onPendingOpenChange,
  memoryDrawerOpen,
  onMemoryDrawerOpenChange,
  editProjectOpen,
  onEditProjectOpenChange,
  review,
  requirements,
}: {
  project: ProjectDetail
  effectiveTab: WorkspaceTab
  canvas: ReactNode
  mobileCanvasOpen: boolean
  onMobileCanvasOpenChange: (open: boolean) => void
  pendingOpen: boolean
  onPendingOpenChange: (open: boolean) => void
  memoryDrawerOpen: boolean
  onMemoryDrawerOpenChange: (open: boolean) => void
  editProjectOpen: boolean
  onEditProjectOpenChange: (open: boolean) => void
  review: CandidateReview
  requirements: ProjectRequirements
}) {
  return (
    <>
      <Dialog
        isOpen={mobileCanvasOpen}
        onOpenChange={onMobileCanvasOpenChange}
        purpose="info"
        variant="fullscreen"
      >
        <Layout
          header={
            <DialogHeader
              title={WORKSPACE_TAB_LABELS[effectiveTab]}
              subtitle={project.name}
              hasDivider
              onOpenChange={onMobileCanvasOpenChange}
            />
          }
          content={<LayoutContent padding={0}>{canvas}</LayoutContent>}
        />
      </Dialog>
      <ProjectConfirmationDrawer
        project={project}
        isOpen={pendingOpen}
        onOpenChange={onPendingOpenChange}
      />
      <ProjectMemoryDrawer
        project={project}
        isOpen={memoryDrawerOpen}
        onOpenChange={onMemoryDrawerOpenChange}
      />
      <EditProjectDialog
        project={project}
        isOpen={editProjectOpen}
        onOpenChange={onEditProjectOpenChange}
      />
      <CandidateSupplementDialog
        candidate={review.slotCandidate}
        slotValues={review.slotValues}
        reviewingId={review.reviewingId}
        onClose={review.closeSupplement}
        onSlotChange={review.setSlotValue}
        onSubmit={review.onSubmitSupplement}
      />
      <MergeDiffDialog
        isOpen={review.mergeDiffOpen}
        project={project}
        mergeDiff={review.mergeDiff}
        approvingAll={review.approvingAll}
        onOpenChange={review.setMergeDiffOpen}
        onConfirm={() => void review.handleConfirmMergeDiff()}
      />
      <EditRequirementDialog
        requirement={requirements.editingReq}
        name={requirements.editName}
        priority={requirements.editPriority}
        hours={requirements.editHours}
        totalHours={requirements.editTotalHours}
        canEditHours={requirements.canEditEstimate}
        submitting={requirements.editSubmitting}
        locked={project.revision_locked}
        onOpenChange={(open) => {
          if (!open) requirements.closeEditRequirement()
        }}
        onNameChange={requirements.setEditName}
        onPriorityChange={requirements.setEditPriority}
        onHoursChange={requirements.setEditHour}
        onSubmit={requirements.saveEdit}
      />
      <AddRequirementDialog
        isOpen={requirements.addReqOpen}
        project={project}
        name={requirements.addReqName}
        modulePath={requirements.addReqModulePath}
        terminal={requirements.addReqTerminal}
        description={requirements.addReqDescription}
        priority={requirements.addReqPriority}
        submitting={requirements.addReqSubmitting}
        isError={requirements.addReqError}
        errorMessage={requirements.addReqErrorMessage}
        onOpenChange={requirements.setAddReqOpen}
        onNameChange={requirements.setAddReqName}
        onModulePathChange={requirements.setAddReqModulePath}
        onTerminalChange={requirements.setAddReqTerminal}
        onDescriptionChange={requirements.setAddReqDescription}
        onPriorityChange={requirements.setAddReqPriority}
        onSubmit={requirements.submitAddRequirement}
      />
    </>
  )
}
