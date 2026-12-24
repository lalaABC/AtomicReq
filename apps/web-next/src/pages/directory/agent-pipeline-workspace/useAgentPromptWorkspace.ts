import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import {
  type AiPromptItem,
  diffAiPromptVersion,
  discardAiPromptDraft,
  listAiPromptHistory,
  publishAiPrompt,
  readAiPromptVersion,
  restoreAiPromptVersion,
  saveAiPromptDraft,
} from '../../../api/governanceAiAssets'
import { resolveAgentPromptIds } from '../agentHubSkills'
import { formatUpdatedAt } from './helpers'
import type { PipelineFeedback } from './types'

interface UseAgentPromptWorkspaceParams {
  activeAgent: AiAgentConfigEntry | null
  prompts: AiPromptItem[]
  onFeedback: (feedback: PipelineFeedback) => void
}

export function useAgentPromptWorkspace({
  activeAgent,
  prompts,
  onFeedback,
}: UseAgentPromptWorkspaceParams) {
  const queryClient = useQueryClient()

  // 提示词工作区状态
  const [selectedPromptId, setSelectedPromptId] = useState<string>('')
  const activePromptIds = useMemo(
    () => resolveAgentPromptIds(activeAgent),
    [activeAgent],
  )
  const resolvedPromptId =
    selectedPromptId && activePromptIds.includes(selectedPromptId)
      ? selectedPromptId
      : (activePromptIds[0] ?? '')
  const matchedPrompt = useMemo(() => {
    if (!resolvedPromptId) return null
    return prompts.find((item) => item.id === resolvedPromptId) ?? null
  }, [prompts, resolvedPromptId])

  const [promptDrafts, setPromptDrafts] = useState<Record<string, string>>({})
  const [promptHistoryOpen, setPromptHistoryOpen] = useState(false)
  const [promptError, setPromptError] = useState<string | null>(null)
  const [promptPreview, setPromptPreview] = useState<{
    key: string
    label: string
    mode: 'content' | 'diff'
    text: string
  } | null>(null)

  const currentPromptText = matchedPrompt
    ? (promptDrafts[matchedPrompt.id] ??
      matchedPrompt.draft ??
      matchedPrompt.content)
    : ''

  const promptHistoryQuery = useQuery({
    queryKey: ['ai-prompt-history', matchedPrompt?.id],
    queryFn: () => listAiPromptHistory(matchedPrompt?.id ?? ''),
    enabled: Boolean(matchedPrompt) && promptHistoryOpen,
  })

  const applySavedPrompt = async (saved: AiPromptItem) => {
    await queryClient.invalidateQueries({ queryKey: ['ai-prompts'] })
    await queryClient.invalidateQueries({
      queryKey: ['ai-prompt-history', saved.id],
    })
    setPromptDrafts((prev) => {
      const next = { ...prev }
      delete next[saved.id]
      return next
    })
    setPromptPreview(null)
    setPromptError(null)
  }

  const savePromptDraftMutation = useMutation({
    mutationFn: () => {
      if (!matchedPrompt) throw new Error('未选择提示词规范')
      return saveAiPromptDraft(matchedPrompt.id, currentPromptText)
    },
    onSuccess: async (saved) => {
      await applySavedPrompt(saved)
      onFeedback({
        status: 'success',
        title: `草稿已保存「${saved.agentName} · ${saved.filename}」`,
        description: saved.draft
          ? '线上智能体仍执行已发布版本，点击「保存并生效」后才切换。'
          : '内容与已发布一致，草稿已自动清理。',
      })
    },
    onError: (err) => {
      const message = err instanceof Error ? err.message : '请检查管理员权限'
      setPromptError(message)
      onFeedback({
        status: 'error',
        title: '保存草稿失败',
        description: message,
      })
    },
  })

  const discardPromptDraftMutation = useMutation({
    mutationFn: () => {
      if (!matchedPrompt) throw new Error('未选择提示词规范')
      return discardAiPromptDraft(matchedPrompt.id)
    },
    onSuccess: async (saved) => {
      await applySavedPrompt(saved)
      onFeedback({
        status: 'success',
        title: '已放弃草稿',
        description: '编辑器已还原为当前已发布版本。',
      })
    },
    onError: (err) => {
      const message = err instanceof Error ? err.message : '请检查管理员权限'
      setPromptError(message)
      onFeedback({
        status: 'error',
        title: '放弃草稿失败',
        description: message,
      })
    },
  })

  const publishPromptMutation = useMutation({
    mutationFn: () => {
      if (!matchedPrompt) throw new Error('未选择提示词规范')
      return publishAiPrompt(matchedPrompt.id, currentPromptText)
    },
    onSuccess: async (saved) => {
      await applySavedPrompt(saved)
      onFeedback({
        status: 'success',
        title: `已发布「${saved.agentName} · ${saved.filename}」`,
        description: '下一轮智能体对话按新内容执行；历史版本已自动留存。',
      })
    },
    onError: (err) => {
      const message = err instanceof Error ? err.message : '请检查管理员权限'
      setPromptError(message)
      onFeedback({
        status: 'error',
        title: '发布失败，当前已发布内容保持不变',
        description: message,
      })
    },
  })

  const viewPromptVersionMutation = useMutation({
    mutationFn: (versionId: string) => {
      if (!matchedPrompt) throw new Error('未选择提示词')
      return readAiPromptVersion(matchedPrompt.id, versionId)
    },
    onSuccess: (version) =>
      setPromptPreview({
        key: `content:${version.versionId}`,
        label: `历史版本 ${formatUpdatedAt(version.savedAt)} · ${version.sha8}（只读）`,
        mode: 'content',
        text: version.content,
      }),
    onError: (err) =>
      setPromptError(err instanceof Error ? err.message : '读取历史版本失败'),
  })

  const diffPromptVersionMutation = useMutation({
    mutationFn: (versionId: string) => {
      if (!matchedPrompt) throw new Error('未选择提示词')
      return diffAiPromptVersion(matchedPrompt.id, versionId)
    },
    onSuccess: (version) =>
      setPromptPreview({
        key: `diff:${version.versionId}`,
        label: `与当前已发布的差异（${version.sha8}）`,
        mode: 'diff',
        text: version.diff || '和当前已发布的内容完全一致。',
      }),
    onError: (err) =>
      setPromptError(err instanceof Error ? err.message : '读取版本差异失败'),
  })

  const restorePromptVersionMutation = useMutation({
    mutationFn: (versionId: string) => {
      if (!matchedPrompt) throw new Error('未选择提示词')
      return restoreAiPromptVersion(matchedPrompt.id, versionId)
    },
    onSuccess: async (saved) => {
      await applySavedPrompt(saved)
      onFeedback({
        status: 'success',
        title: `已恢复「${saved.agentName}」到历史版本并发布`,
        description: '恢复前的内容仍可在版本列表里找回。',
      })
    },
    onError: (err) =>
      setPromptError(err instanceof Error ? err.message : '恢复历史版本失败'),
  })

  return {
    activePromptIds,
    resolvedPromptId,
    setSelectedPromptId,
    matchedPrompt,
    promptDrafts,
    setPromptDrafts,
    promptHistoryOpen,
    setPromptHistoryOpen,
    promptError,
    setPromptError,
    promptPreview,
    setPromptPreview,
    currentPromptText,
    promptHistoryQuery,
    savePromptDraftMutation,
    discardPromptDraftMutation,
    publishPromptMutation,
    viewPromptVersionMutation,
    diffPromptVersionMutation,
    restorePromptVersionMutation,
  }
}
