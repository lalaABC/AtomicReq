import { VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { createProject } from '../../api/client'
import { navigate, projectHref } from '../../shell/router'
import { TERMINALS } from '../projects/createProjectModel'
import { IntakeComposer, type IntakeFile } from '../projects/IntakeComposer'
import { splitTechStack } from '../projects/projectAttributePresets'
import {
  composeIntakeBrief,
  defaultProjectCode,
  parseBriefLocally,
} from '../projects/projectIntake'

/**
 * 首页新建项目入口：只有一个大 AI 输入框。
 * 提交即建档并进入项目 AI 沟通；只写入从原话真正识别出的值，
 * 没识别出来的端/栈留空，由装配助手在首轮对话里用题卡让用户确认。
 */
export function HomeProjectIntake() {
  const queryClient = useQueryClient()
  const [brief, setBrief] = useState('')
  const [files, setFiles] = useState<IntakeFile[]>([])

  const fileChunks = useMemo(
    () =>
      files
        .map((file) => `【导入文件：${file.name}】\n${file.content}`)
        .join('\n\n'),
    [files],
  )
  const rawBrief = [brief.trim(), fileChunks].filter(Boolean).join('\n\n')
  const parsed = useMemo(() => parseBriefLocally(rawBrief), [rawBrief])

  const parsedEndpoints = useMemo(() => {
    if (parsed.endpoints.length > 0) {
      return TERMINALS.filter((terminal) => parsed.endpoints.includes(terminal))
    }
    return []
  }, [parsed.endpoints])
  const parsedTech = splitTechStack(parsed.techStack)
  const techStack = [
    parsedTech.backend,
    parsedTech.client,
    parsedTech.admin,
  ].filter(Boolean)
  const resolvedIndustry = parsed.industry ?? ''
  const resolvedName =
    parsed.name ||
    brief.trim().slice(0, 40) ||
    files[0]?.name.replace(/\.[^.]+$/, '') ||
    '未命名项目'

  const createMutation = useMutation({
    mutationFn: async () => {
      const code = defaultProjectCode()
      const structuredBrief = composeIntakeBrief({
        customerName: parsed.customer ?? '',
        industry: resolvedIndustry,
        endpoints: parsedEndpoints,
        techStack,
        rawBrief,
      })
      const created = await createProject({
        code,
        name: resolvedName,
        industry: resolvedIndustry || undefined,
        endpoints: parsedEndpoints,
        tech_stack: techStack,
        initial_brief: structuredBrief || undefined,
        stage: 'lead',
      })
      return created.id
    },
    onSuccess: async (id) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['projects'] }),
        queryClient.invalidateQueries({ queryKey: ['home-projects'] }),
        queryClient.invalidateQueries({ queryKey: ['shell-active-project'] }),
      ])
      setBrief('')
      setFiles([])
      navigate(projectHref(id, 'scope'))
    },
  })

  return (
    <VStack gap={3}>
      <IntakeComposer
        value={brief}
        onChange={setBrief}
        onSubmit={() => {
          if (rawBrief && !createMutation.isPending) createMutation.mutate()
        }}
        files={files}
        onFilesChange={setFiles}
        autoPromptOnAttach="请按上传的文件识别项目需求。"
        placeholder="粘贴客户原话、会议纪要或一句需求，AI 自动建档并进入项目沟通…"
        isDisabled={createMutation.isPending}
      />

      {createMutation.isError && (
        <Banner
          status="error"
          title="创建项目失败"
          description={
            createMutation.error instanceof Error
              ? createMutation.error.message
              : '请检查输入后重试'
          }
        />
      )}
    </VStack>
  )
}
