import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import {
  type AiSkillItem,
  type AiSkillVersionDetail,
  deleteAiSkill,
  listAiSkillHistory,
  readAiSkillVersion,
  restoreAiSkillVersion,
  saveAiSkill,
} from '../../../api/governanceAiAssets'
import {
  type AttributedSkill,
  resolveAgentSkills,
  SHARED_AGENT_ID,
} from '../agentHubSkills'
import type { PipelineFeedback } from './types'

interface UseAgentSkillWorkspaceParams {
  activeAgent: AiAgentConfigEntry | null
  skills: AiSkillItem[]
  onFeedback: (feedback: PipelineFeedback) => void
}

export function useAgentSkillWorkspace({
  activeAgent,
  skills,
  onFeedback,
}: UseAgentSkillWorkspaceParams) {
  const queryClient = useQueryClient()

  // Skill 工作区状态
  const sharedSkills = useMemo(
    () => skills.filter((item) => item.agentId === SHARED_AGENT_ID),
    [skills],
  )
  const agentAttributedSkills = useMemo<AttributedSkill[]>(() => {
    if (!activeAgent) {
      return sharedSkills.map((skill) => ({
        skill,
        attribution: 'shared',
        attributionLabel: '全局共用',
      }))
    }
    return resolveAgentSkills(activeAgent, skills)
  }, [activeAgent, sharedSkills, skills])

  const [selectedSkillKey, setSelectedSkillKey] = useState<string>('')
  const activeAttributedSkill = useMemo<AttributedSkill | null>(() => {
    if (!agentAttributedSkills.length) return null
    const found = agentAttributedSkills.find(
      (entry) =>
        `${entry.skill.agentId}::${entry.skill.id}` === selectedSkillKey,
    )
    return found ?? agentAttributedSkills[0] ?? null
  }, [agentAttributedSkills, selectedSkillKey])

  const activeSkill = activeAttributedSkill?.skill ?? null
  const [selectedSkillFile, setSelectedSkillFile] = useState<string>('')
  const resolvedSkillFilename = useMemo(() => {
    if (!activeSkill) return 'SKILL.md'
    if (
      selectedSkillFile &&
      activeSkill.files.some((file) => file.filename === selectedSkillFile)
    ) {
      return selectedSkillFile
    }
    return activeSkill.files[0]?.filename || 'SKILL.md'
  }, [activeSkill, selectedSkillFile])

  const activeSkillFileContent = useMemo(() => {
    if (!activeSkill) return ''
    const file = activeSkill.files.find(
      (item) => item.filename === resolvedSkillFilename,
    )
    return file?.content ?? activeSkill.files[0]?.content ?? ''
  }, [activeSkill, resolvedSkillFilename])

  const [skillDrafts, setSkillDrafts] = useState<Record<string, string>>({})
  const skillEditorKey = activeSkill
    ? `${activeSkill.agentId}::${activeSkill.id}::${resolvedSkillFilename}`
    : ''
  const currentSkillContent = skillEditorKey
    ? (skillDrafts[skillEditorKey] ?? activeSkillFileContent)
    : ''

  const [skillHistoryOpen, setSkillHistoryOpen] = useState(false)
  const [skillError, setSkillError] = useState<string | null>(null)
  const [viewingSkillVersion, setViewingSkillVersion] =
    useState<AiSkillVersionDetail | null>(null)

  const skillHistoryQuery = useQuery({
    queryKey: ['ai-skill-history', activeSkill?.agentId, activeSkill?.id],
    queryFn: () =>
      listAiSkillHistory(activeSkill?.id ?? '', activeSkill?.agentId ?? ''),
    enabled: Boolean(activeSkill) && skillHistoryOpen,
  })

  // 页内新建 Skill 表单（零抽屉）
  const [newSkillOpen, setNewSkillOpen] = useState(false)
  const [newSkillId, setNewSkillId] = useState('')
  const [newSkillFile, setNewSkillFile] = useState('SKILL.md')
  const [newSkillContent, setNewSkillContent] = useState('')

  const saveSkillMutation = useMutation({
    mutationFn: (params: {
      skillId: string
      agentId: string
      filename?: string
      content?: string
      enabled?: boolean
      isNew?: boolean
    }) =>
      saveAiSkill(params.skillId, {
        agentId: params.agentId,
        filename: params.filename,
        content: params.content,
        enabled: params.enabled,
      }),
    onSuccess: async (saved, params) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-skills'] })
      await queryClient.invalidateQueries({ queryKey: ['ai-skill-history'] })
      setSkillError(null)
      if (params.isNew) {
        setNewSkillOpen(false)
        setNewSkillId('')
        setNewSkillFile('SKILL.md')
        setNewSkillContent('')
        setSelectedSkillKey(`${saved.agentId}::${saved.id}`)
        setSelectedSkillFile(saved.files[0]?.filename || 'SKILL.md')
      } else if (params.filename && skillEditorKey) {
        setSkillDrafts((prev) => {
          const next = { ...prev }
          delete next[skillEditorKey]
          return next
        })
      }
      onFeedback({
        status: 'success',
        title: `Skill「${saved.id}」已保存`,
        description: params.isNew
          ? '已自动挂载到当前节点，下一轮对话即加载生效。'
          : '配置与正文已实时生效。',
      })
    },
    onError: (err) => {
      const message =
        err instanceof Error ? err.message : '请检查标识、文件名与正文'
      setSkillError(message)
      onFeedback({
        status: 'error',
        title: '保存 Skill 失败',
        description: message,
      })
    },
  })

  const deleteSkillMutation = useMutation({
    mutationFn: (params: { skillId: string; agentId: string }) =>
      deleteAiSkill(params.skillId, params.agentId),
    onSuccess: async (_, params) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-skills'] })
      await queryClient.invalidateQueries({ queryKey: ['ai-skill-history'] })
      if (selectedSkillKey === `${params.agentId}::${params.skillId}`) {
        setSelectedSkillKey('')
        setSelectedSkillFile('')
        setViewingSkillVersion(null)
      }
      onFeedback({
        status: 'success',
        title: `已移除自定义 Skill「${params.skillId}」`,
      })
    },
    onError: (err) => {
      onFeedback({
        status: 'error',
        title: '移除 Skill 失败',
        description: err instanceof Error ? err.message : '请稍后重试',
      })
    },
  })

  const viewSkillVersionMutation = useMutation({
    mutationFn: (versionId: string) => {
      if (!activeSkill) throw new Error('未选择 Skill')
      return readAiSkillVersion(activeSkill.id, activeSkill.agentId, versionId)
    },
    onSuccess: (version) => setViewingSkillVersion(version),
    onError: (err) =>
      setSkillError(err instanceof Error ? err.message : '读取 Skill 历史失败'),
  })

  const restoreSkillVersionMutation = useMutation({
    mutationFn: (versionId: string) => {
      if (!activeSkill) throw new Error('未选择 Skill')
      return restoreAiSkillVersion(
        activeSkill.id,
        activeSkill.agentId,
        versionId,
      )
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: ['ai-skills'] })
      await queryClient.invalidateQueries({
        queryKey: ['ai-skill-history', saved.agentId, saved.id],
      })
      const fname = saved.files[0]?.filename || 'SKILL.md'
      setSelectedSkillFile(fname)
      setSkillDrafts((prev) => {
        const next = { ...prev }
        delete next[`${saved.agentId}::${saved.id}::${fname}`]
        return next
      })
      setViewingSkillVersion(null)
      onFeedback({
        status: 'success',
        title: `已恢复 Skill「${saved.id}」到历史版本`,
      })
    },
    onError: (err) =>
      setSkillError(err instanceof Error ? err.message : '恢复 Skill 版本失败'),
  })

  return {
    sharedSkills,
    agentAttributedSkills,
    activeAttributedSkill,
    activeSkill,
    selectedSkillFile,
    setSelectedSkillFile,
    resolvedSkillFilename,
    skillDrafts,
    setSkillDrafts,
    skillEditorKey,
    currentSkillContent,
    skillHistoryOpen,
    setSkillHistoryOpen,
    skillError,
    setSkillError,
    viewingSkillVersion,
    setViewingSkillVersion,
    skillHistoryQuery,
    newSkillOpen,
    setNewSkillOpen,
    newSkillId,
    setNewSkillId,
    newSkillFile,
    setNewSkillFile,
    newSkillContent,
    setNewSkillContent,
    saveSkillMutation,
    deleteSkillMutation,
    viewSkillVersionMutation,
    restoreSkillVersionMutation,
    setSelectedSkillKey,
  }
}
