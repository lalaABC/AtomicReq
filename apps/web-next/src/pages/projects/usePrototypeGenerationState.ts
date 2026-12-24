import { useMemo, useRef, useState } from 'react'
import type { ProjectDetail, ProjectPrototypeRun } from '../../api/client'
import {
  defaultPrompt,
  type PageBrief,
  type PageDirectoryItem,
  type PageGenStatus,
  type SharedComponentBrief,
} from './projectPrototypeModel'

export function usePrototypeGenerationState(project: ProjectDetail) {
  const [prompt, setPrompt] = useState(() => defaultPrompt(project))
  const [pageListExtraPromptOpen, setPageListExtraPromptOpen] = useState(false)
  const [pageListExtraPrompt, setPageListExtraPrompt] = useState('')
  const [phase, setPhase] = useState<
    'idle' | 'planning' | 'planned' | 'generating' | 'ready'
  >('idle')
  const [planRun, setPlanRun] = useState<ProjectPrototypeRun | null>(null)
  const [pages, setPages] = useState<PageBrief[]>([])
  const [sharedComponents, setSharedComponents] = useState<
    SharedComponentBrief[]
  >([])
  const [endpoints, setEndpoints] = useState<string[]>([])
  const [genTargetCount, setGenTargetCount] = useState(0)
  const [writtenPages, setWrittenPages] = useState<
    Array<{ id: string; title: string }>
  >([])
  const [liveRunId, setLiveRunId] = useState<string | null>(null)
  const [pageGenStatus, setPageGenStatus] = useState<
    Record<string, PageGenStatus>
  >({})
  const [failedPagesMeta, setFailedPagesMeta] = useState<{
    pageIds: string[]
    prompt: string
    endpoints: string[]
  } | null>(null)
  const [liveDirectorySeed, setLiveDirectorySeed] = useState<
    PageDirectoryItem[]
  >([])
  const streamAbortRef = useRef<AbortController | null>(null)
  const executingRunIdRef = useRef<string | null>(null)
  const liveProtoIdRef = useRef<string | null>(null)
  const livePreviewUrlRef = useRef<string | null>(null)
  const hasFormalRoutesRef = useRef(false)

  const endpointLabels = useMemo(() => {
    if (endpoints.length === 0) return '按项目端自动规划'
    const labelMap: Record<string, string> = {
      admin: 'PC后台',
      mobile: '移动端',
      screen: '数据大屏',
    }
    return endpoints.map((e) => labelMap[e] || e).join(' / ')
  }, [endpoints])

  return {
    prompt,
    setPrompt,
    pageListExtraPromptOpen,
    setPageListExtraPromptOpen,
    pageListExtraPrompt,
    setPageListExtraPrompt,
    phase,
    setPhase,
    planRun,
    setPlanRun,
    pages,
    setPages,
    sharedComponents,
    setSharedComponents,
    endpoints,
    setEndpoints,
    genTargetCount,
    setGenTargetCount,
    writtenPages,
    setWrittenPages,
    liveRunId,
    setLiveRunId,
    pageGenStatus,
    setPageGenStatus,
    failedPagesMeta,
    setFailedPagesMeta,
    liveDirectorySeed,
    setLiveDirectorySeed,
    streamAbortRef,
    executingRunIdRef,
    liveProtoIdRef,
    livePreviewUrlRef,
    hasFormalRoutesRef,
    endpointLabels,
  }
}

export type PrototypeGenerationState = ReturnType<
  typeof usePrototypeGenerationState
>
