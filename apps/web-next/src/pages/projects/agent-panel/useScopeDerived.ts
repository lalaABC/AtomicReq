import { useMemo } from 'react'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import type { CustomRuleItem } from './constants'
import {
  buildProjectMatchKeywords,
  extractMountedProjectRules,
  type MountedProjectRule,
} from './helpers'

export type ScopeDerived = {
  mountedProjectRules: MountedProjectRule[]
  projectMatchKeywords: string[]
  featureCount: number
  flowCount: number
  ruleCount: number
}

export function useScopeDerived({
  project,
  includedRequirements,
  pendingCandidateCount,
  projectFlowCount,
  customRules,
}: {
  project: ProjectDetail
  includedRequirements: ProjectRequirement[]
  pendingCandidateCount: number
  projectFlowCount: number
  customRules: CustomRuleItem[]
}): ScopeDerived {
  const mountedProjectRules = useMemo(
    () => extractMountedProjectRules(includedRequirements),
    [includedRequirements],
  )

  const projectMatchKeywords = useMemo(
    () => buildProjectMatchKeywords(project, includedRequirements),
    [project, includedRequirements],
  )

  return {
    mountedProjectRules,
    projectMatchKeywords,
    featureCount: includedRequirements.length + pendingCandidateCount,
    // 流程只认项目级实体：AI 结构化产出落草稿、人工确认，不再从回复正文里正则抓。
    flowCount: projectFlowCount,
    ruleCount: mountedProjectRules.length + customRules.length,
  }
}
