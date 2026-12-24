import {
  Heading,
  HStack,
  Step,
  Stepper,
  Text,
  VStack,
} from '@astryxdesign/core'
import type { ProjectDetail } from '../../../api/client'
import type { LockProgressState } from './lockProgress'
import { StatusLabel } from './StatusLabel'

export function LockProgressCard({
  project,
  progressState,
}: {
  project: ProjectDetail
  progressState: LockProgressState
}) {
  return (
    <VStack gap={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Heading level={3}>定稿锁版进度</Heading>
            <StatusLabel
              tone={progressState.badgeVariant}
              label={progressState.badgeLabel}
            />
            <Text type="supporting">
              当前版本 R{project.revision} ·{' '}
              {project.revision_locked ? '已锁版保护' : '编辑态'}
            </Text>
          </HStack>
          {project.approved_hash && (
            <Text type="code">
              快照校验码 {project.approved_hash.slice(0, 8)}
            </Text>
          )}
        </HStack>

        <Stepper
          activeStep={progressState.activeStep}
          density="compact"
          label="定稿与工时流程"
        >
          <Step
            step={0}
            label="需求定稿"
            description={progressState.step1Desc}
            status={progressState.step1Status}
          />
          <Step
            step={1}
            label="锁版送审"
            description={progressState.step2Desc}
            status={progressState.step2Status}
          />
          <Step
            step={2}
            label="组长核定工时"
            description={progressState.step3Desc}
            status={progressState.step3Status}
          />
          <Step
            step={3}
            label="批准放行与合同附件"
            description={progressState.step4Desc}
            status={progressState.step4Status}
          />
        </Stepper>
      </VStack>
    </VStack>
  )
}
