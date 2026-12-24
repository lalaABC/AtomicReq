import { formatHours, type Tone } from '../projectMeta'
import type { Review } from './types'

export function buildLockProgressState({
  isApproved,
  pending,
  isRejected,
  hasIncluded,
  allGatesPassed,
  current,
  includedCount,
  revision,
  totalHours,
}: {
  isApproved: boolean
  pending: boolean
  isRejected: boolean
  hasIncluded: boolean
  allGatesPassed: boolean
  current?: Review
  includedCount: number
  revision: number
  totalHours: number
}) {
  if (isApproved) {
    return {
      activeStep: 4,
      badgeLabel: '已批准放行',
      badgeVariant: 'success' as Tone,
      step1Status: 'success' as const,
      step2Status: 'success' as const,
      step3Status: 'success' as const,
      step4Status: 'success' as const,
      step1Desc: `已纳入 ${includedCount} 项功能`,
      step2Desc: `R${current?.version ?? revision} 已定稿锁版`,
      step3Desc: `核定 ${formatHours(current?.total_hours_after ?? totalHours)}`,
      step4Desc: '已批准 · 可下载合同附件',
    }
  }
  if (pending) {
    return {
      activeStep: 2,
      badgeLabel: '待组长核定工时',
      badgeVariant: 'warning' as Tone,
      step1Status: 'success' as const,
      step2Status: 'success' as const,
      step3Status: 'accent' as const,
      step4Status: undefined,
      step1Desc: `已纳入 ${includedCount} 项功能`,
      step2Desc: `R${current?.version ?? revision} 已锁版送审`,
      step3Desc: '等待组长核定五岗位工时',
      step4Desc: '批准后解锁合同附件',
    }
  }
  if (isRejected) {
    return {
      activeStep: 1,
      badgeLabel: '已退回修订',
      badgeVariant: 'error' as Tone,
      step1Status: 'success' as const,
      step2Status: 'accent' as const,
      step3Status: 'error' as const,
      step4Status: undefined,
      step1Desc: `已纳入 ${includedCount} 项功能`,
      step2Desc: '修订确认后可重新锁版送审',
      step3Desc: current?.comment
        ? `组长退回：${current.comment}`
        : '组长已退回修订',
      step4Desc: '批准后解锁合同附件',
    }
  }
  if (!hasIncluded) {
    return {
      activeStep: 0,
      badgeLabel: '待需求定稿',
      badgeVariant: 'neutral' as Tone,
      step1Status: 'accent' as const,
      step2Status: undefined,
      step3Status: undefined,
      step4Status: undefined,
      step1Desc: '请先在方案清单中纳入需求',
      step2Desc: '通过门禁检查后锁版送审',
      step3Desc: '由商务组长核定工时',
      step4Desc: '批准后解锁合同附件',
    }
  }
  return {
    activeStep: 1,
    badgeLabel: allGatesPassed ? '就绪 · 待锁版送审' : '待完成锁版门禁',
    badgeVariant: (allGatesPassed ? 'info' : 'warning') as Tone,
    step1Status: 'success' as const,
    step2Status: 'accent' as const,
    step3Status: undefined,
    step4Status: undefined,
    step1Desc: `已纳入 ${includedCount} 项功能`,
    step2Desc: allGatesPassed
      ? `R${revision} 已就绪，可提交锁版`
      : '清零必答确认项后可锁版送审',
    step3Desc: '由商务组长核定工时',
    step4Desc: '批准后解锁合同附件',
  }
}

export type LockProgressState = ReturnType<typeof buildLockProgressState>
