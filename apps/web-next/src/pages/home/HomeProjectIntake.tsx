import { VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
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

  const createMutation = useMutation({
    mutationFn: async (submittedText: string) => {
      const text = submittedText.trim()
      const fileChunks = files
        .map((file) => `【导入文件：${file.name}】\n${file.content}`)
        .join('\n\n')
      const rawBrief = [text, fileChunks].filter(Boolean).join('\n\n')
      if (!rawBrief) {
        throw new Error('请输入项目需求或上传需求文件')
      }

      const parsed = parseBriefLocally(rawBrief)
      const parsedEndpoints =
        parsed.endpoints.length > 0
          ? TERMINALS.filter((terminal) => parsed.endpoints.includes(terminal))
          : []
      const parsedTech = splitTechStack(parsed.techStack)
      const techStack = [
        parsedTech.backend,
        parsedTech.client,
        parsedTech.admin,
      ].filter(Boolean)
      const resolvedIndustry = parsed.industry ?? ''
      const resolvedName =
        parsed.name ||
        text.slice(0, 40) ||
        files[0]?.name.replace(/\.[^.]+$/, '') ||
        '未命名项目'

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
    onError: (_error, submittedText) => {
      // ChatComposer 提交后会立即清空输入框，建档失败时把原话恢复出来避免丢失
      if (submittedText.trim()) setBrief(submittedText)
    },
  })

  return (
    <VStack gap={3}>
      <IntakeComposer
        value={brief}
        onChange={setBrief}
        onSubmit={(submittedText) => {
          const effectiveText = submittedText.trim() || brief.trim()
          if (
            (effectiveText || files.length > 0) &&
            !createMutation.isPending
          ) {
            createMutation.mutate(effectiveText)
          }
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
