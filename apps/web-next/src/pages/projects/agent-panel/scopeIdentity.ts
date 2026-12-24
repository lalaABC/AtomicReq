import type { AssemblyCandidate, ProjectRequirement } from '../../../api/client'

export function candidateOriginKey(
  candidate: AssemblyCandidate,
): 'standard' | 'variant' | 'greenfield' {
  if (
    candidate.origin === 'greenfield' ||
    (!candidate.atom_id &&
      !candidate.atom_name &&
      candidate.origin !== 'variant')
  ) {
    return 'greenfield'
  }
  if (candidate.origin === 'variant') {
    return 'variant'
  }
  return 'standard'
}

export function candidateOriginMeta(candidate: AssemblyCandidate): {
  label: string
  variant: 'success' | 'info' | 'warning'
} {
  const key = candidateOriginKey(candidate)
  if (key === 'greenfield') {
    return { label: '库外共创', variant: 'warning' }
  }
  if (key === 'variant') {
    return { label: '功能变体', variant: 'info' }
  }
  return { label: '标准复用', variant: 'success' }
}

export type MergeDiffEntry = {
  candidate: AssemblyCandidate
  title: string
  origin: { label: string; variant: 'success' | 'info' | 'warning' }
  hours: number
  isDuplicate: boolean
  duplicateReason: string | null
}

/**
 * 名称去重键：与服务端 ai_requirement_service._normalize_name 同口径，
 * 忽略空白、标点与大小写，避免「导出 数据」与「导出数据」被当成两个功能。
 *
 * 必须用 Unicode 属性而不是 \W：JS 的 \W 会把中文一并删掉（Python 的 \W 不会），
 * 那样中文功能名会归一化成空串，名称判重直接失效。
 */
const NAME_NOISE_RE = /[^\p{L}\p{N}]+/gu

export function normalizeScopeName(value: unknown): string {
  return String(value ?? '')
    .replace(NAME_NOISE_RE, '')
    .toLowerCase()
}

export function computeMergeDiff(
  pendingList: AssemblyCandidate[],
  includedRequirements: ProjectRequirement[],
): {
  entries: MergeDiffEntry[]
  willAdd: AssemblyCandidate[]
  skipped: AssemblyCandidate[]
  addedHours: number
} {
  const existingCodes = new Set(
    includedRequirements
      .map((r) => (r.atom_code || '').trim().toUpperCase())
      .filter(Boolean),
  )
  const existingNames = new Set(
    includedRequirements.map((r) => normalizeScopeName(r.name)).filter(Boolean),
  )
  const seenCodes = new Set<string>()
  const seenNames = new Set<string>()
  const entries: MergeDiffEntry[] = []
  const willAdd: AssemblyCandidate[] = []
  const skipped: AssemblyCandidate[] = []
  let addedHours = 0

  for (const cand of pendingList) {
    const title = candidateName(cand)
    const normName = normalizeScopeName(title)
    const code = (cand.atom_code || '').trim().toUpperCase()
    const hours = Number(cand.estimate_total ?? 0)
    const origin = candidateOriginMeta(cand)

    let duplicateReason: string | null = null
    if (code && existingCodes.has(code)) {
      duplicateReason = `与已纳入清单同编码（${code}），本次不加入，保留在待审池`
    } else if (normName && existingNames.has(normName)) {
      duplicateReason = '与已纳入清单重名，本次不加入，保留在待审池'
    } else if (code && seenCodes.has(code)) {
      duplicateReason = `待审候选中已有同编码（${code}），本次不加入，保留在待审池`
    } else if (normName && seenNames.has(normName)) {
      duplicateReason = '待审候选中已有同名功能，本次不加入，保留在待审池'
    }

    const isDuplicate = Boolean(duplicateReason)
    entries.push({
      candidate: cand,
      title,
      origin,
      hours: Number.isFinite(hours) && hours > 0 ? hours : 0,
      isDuplicate,
      duplicateReason,
    })

    if (isDuplicate) {
      skipped.push(cand)
    } else {
      willAdd.push(cand)
      if (Number.isFinite(hours) && hours > 0) {
        addedHours += hours
      }
      if (code) seenCodes.add(code)
      if (normName) seenNames.add(normName)
    }
  }

  return { entries, willAdd, skipped, addedHours }
}

/**
 * 候选的真实业务功能名。
 *
 * AI 装配路径创建候选时能力模板一律取兜底模板，模板名（例如「导出数据」）与业务功能
 * 无关，不能当功能名用：既会让清单显示成同一个名字，也会让不同功能互相判重。
 */
export function candidateName(candidate: AssemblyCandidate): string {
  const configName = candidate.proposed_config?.name
  const picked =
    (typeof configName === 'string' ? configName.trim() : '') ||
    candidate.object_label?.trim() ||
    candidate.atom_name?.trim() ||
    candidate.template_name?.trim() ||
    candidate.object_type?.trim() ||
    ''
  return picked || '未命名候选'
}

export function candidateTitle(candidate: AssemblyCandidate): string {
  return candidateName(candidate)
}

export type MergeSyncPlan = {
  approve: AssemblyCandidate[]
  /** 恒为空：批量同步只做采纳，判重项留在待审池由人工逐条处理，不替用户拒绝。 */
  reject: AssemblyCandidate[]
}

export function planMergeSync(mergeDiff: {
  willAdd: AssemblyCandidate[]
  skipped: AssemblyCandidate[]
}): MergeSyncPlan {
  return { approve: mergeDiff.willAdd, reject: [] }
}
