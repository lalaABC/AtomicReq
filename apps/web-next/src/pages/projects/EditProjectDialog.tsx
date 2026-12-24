import {
  Button,
  Grid,
  HStack,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ToggleButton } from '@astryxdesign/core/ToggleButton'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { type ProjectDetail, updateProject } from '../../api/projects'
import { projectKey } from '../../api/queryKeys'
import { TERMINALS } from './createProjectModel'
import {
  ADMIN_STACKS,
  BACKEND_STACKS,
  CLIENT_STACKS,
  CUSTOM_INDUSTRY,
  composeTechStack,
  INDUSTRY_PRESETS,
  splitTechStack,
} from './projectAttributePresets'

type Props = {
  project: ProjectDetail
  isOpen: boolean
  onOpenChange: (open: boolean) => void
}

function initialIndustryState(raw: string | null | undefined): {
  preset: string
  custom: string
} {
  const value = (raw ?? '').trim()
  if (!value) return { preset: '', custom: '' }
  if ((INDUSTRY_PRESETS as readonly string[]).includes(value)) {
    return { preset: value, custom: '' }
  }
  return { preset: CUSTOM_INDUSTRY, custom: value }
}

export function EditProjectDialog({ project, isOpen, onOpenChange }: Props) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(project.name)
  const [industry, setIndustry] = useState('')
  const [customIndustry, setCustomIndustry] = useState('')
  const [endpoints, setEndpoints] = useState<string[]>([])
  const [backendStack, setBackendStack] = useState('')
  const [clientStack, setClientStack] = useState('')
  const [adminStack, setAdminStack] = useState('')
  const [extraTechStack, setExtraTechStack] = useState<string[]>([])
  const [initialBrief, setInitialBrief] = useState('')
  const [syncTerminals, setSyncTerminals] = useState(true)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  useEffect(() => {
    if (!isOpen) return
    setName(project.name)
    const ind = initialIndustryState(project.industry)
    setIndustry(ind.preset)
    setCustomIndustry(ind.custom)
    setEndpoints(project.endpoints ?? [])
    const stack = splitTechStack(project.tech_stack ?? [])
    setBackendStack(stack.backend)
    setClientStack(stack.client)
    setAdminStack(stack.admin)
    setExtraTechStack(stack.extra)
    setInitialBrief(project.initial_brief ?? '')
    setSyncTerminals(true)
    setErrorMessage(null)
  }, [isOpen, project])

  const endpointsChanged = useMemo(() => {
    const prev = [...(project.endpoints ?? [])].sort().join('|')
    const next = [...endpoints].sort().join('|')
    return prev !== next
  }, [endpoints, project.endpoints])

  // 既提供全部标准端点，也保留项目历史上已选的非标准端点不丢失
  const endpointChoices = useMemo(() => {
    const merged: string[] = [...TERMINALS]
    for (const item of project.endpoints ?? []) {
      const text = item.trim()
      if (text && !merged.includes(text)) merged.push(text)
    }
    return merged
  }, [project.endpoints])

  const resolvedIndustry =
    industry === CUSTOM_INDUSTRY ? customIndustry.trim() : industry.trim()

  const toggleEndpoint = (terminal: string) => {
    setEndpoints((prev) =>
      prev.includes(terminal)
        ? prev.filter((item) => item !== terminal)
        : [...prev, terminal],
    )
  }

  const saveMutation = useMutation({
    mutationFn: () =>
      updateProject(project.id, {
        name: name.trim(),
        industry: resolvedIndustry || null,
        endpoints,
        tech_stack: composeTechStack({
          backend: backendStack,
          client: clientStack,
          admin: adminStack,
          extra: extraTechStack,
        }),
        initial_brief: initialBrief.trim() || null,
        sync_requirement_terminals:
          endpointsChanged && project.included_count > 0
            ? syncTerminals
            : false,
      }),
    onMutate: () => {
      setErrorMessage(null)
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: projectKey(project.id) }),
        queryClient.invalidateQueries({ queryKey: ['projects'] }),
        queryClient.invalidateQueries({ queryKey: ['home-projects'] }),
        queryClient.invalidateQueries({ queryKey: ['shell-active-project'] }),
        queryClient.invalidateQueries({
          queryKey: ['scope-closure-review', project.id],
        }),
      ])
      onOpenChange(false)
    },
    onError: (error) => {
      setErrorMessage(
        error instanceof Error ? error.message : '保存项目属性失败，请稍后重试',
      )
    },
  })

  const canSave =
    Boolean(name.trim()) &&
    endpoints.length > 0 &&
    !project.revision_locked &&
    !saveMutation.isPending

  return (
    <Dialog
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      purpose="form"
      width="min(46rem, 94vw)"
      maxHeight="min(92dvh, 52rem)"
      padding={3}
    >
      <VStack gap={3}>
        <DialogHeader
          title="编辑项目属性"
          subtitle={`项目编号 ${project.code} · 可随时修正名称、行业、适用端点与技术栈`}
          onOpenChange={onOpenChange}
        />

        {errorMessage && (
          <Banner
            status="error"
            title="保存失败"
            description={errorMessage}
            isDismissable
            onDismiss={() => setErrorMessage(null)}
          />
        )}

        <VStack gap={3}>
          <Grid columns={2} gap={3}>
            <TextInput
              label="项目名称 *"
              size="sm"
              value={name}
              onChange={setName}
              placeholder="输入项目名称"
              isDisabled={saveMutation.isPending}
            />
            <Selector
              label="所属行业"
              size="sm"
              hasClear
              value={industry}
              onChange={(value) => setIndustry(value ?? '')}
              placeholder="选择所属行业"
              options={[
                ...INDUSTRY_PRESETS.map((item) => ({
                  value: item,
                  label: item,
                })),
                { value: CUSTOM_INDUSTRY, label: CUSTOM_INDUSTRY },
              ]}
            />
          </Grid>

          {industry === CUSTOM_INDUSTRY && (
            <TextInput
              label="自定义行业"
              size="sm"
              value={customIndustry}
              onChange={setCustomIndustry}
              placeholder="例如：冷链物流设备"
              isDisabled={saveMutation.isPending}
            />
          )}

          <VStack gap={1}>
            <Text type="label" weight="semibold">
              适用端点 *
            </Text>
            <HStack gap={1} wrap="wrap">
              {endpointChoices.map((terminal) => (
                <ToggleButton
                  key={terminal}
                  label={terminal}
                  size="sm"
                  isPressed={endpoints.includes(terminal)}
                  isDisabled={saveMutation.isPending}
                  onPressedChange={() => toggleEndpoint(terminal)}
                />
              ))}
            </HStack>
            {endpoints.length === 0 && (
              <Text type="supporting">至少选择一个适用端点</Text>
            )}
            {endpointsChanged &&
              endpoints.length > 0 &&
              project.included_count > 0 && (
                <CheckboxInput
                  size="sm"
                  label={`同步更新本项目下已有需求的适用终端（共 ${project.included_count} 项），避免旧终端与新端点冲突`}
                  value={syncTerminals}
                  onChange={setSyncTerminals}
                />
              )}
          </VStack>

          <VStack gap={1}>
            <Text type="label" weight="semibold">
              技术栈偏好
            </Text>
            <Grid columns={3} gap={3}>
              <Selector
                label="后端"
                size="sm"
                hasClear
                value={backendStack}
                onChange={(value) => setBackendStack(value ?? '')}
                placeholder="不指定"
                options={BACKEND_STACKS.map((tech) => ({
                  value: tech,
                  label: tech,
                }))}
              />
              <Selector
                label="客户端"
                size="sm"
                hasClear
                value={clientStack}
                onChange={(value) => setClientStack(value ?? '')}
                placeholder="不指定"
                options={CLIENT_STACKS.map((tech) => ({
                  value: tech,
                  label: tech,
                }))}
              />
              <Selector
                label="管理端"
                size="sm"
                hasClear
                value={adminStack}
                onChange={(value) => setAdminStack(value ?? '')}
                placeholder="不指定"
                options={ADMIN_STACKS.map((tech) => ({
                  value: tech,
                  label: tech,
                }))}
              />
            </Grid>
            {extraTechStack.length > 0 && (
              <Text type="supporting">
                保留自定义技术栈：{extraTechStack.join('、')}
              </Text>
            )}
          </VStack>

          <TextArea
            label="项目简介与全局口径"
            size="sm"
            rows={4}
            value={initialBrief}
            onChange={setInitialBrief}
            placeholder="补充项目背景、客户诉求或全局业务口径…"
            isDisabled={saveMutation.isPending}
          />

          <Banner
            status="info"
            title="生效说明"
            description="修改端点或技术栈后，后续 AI 对话、工时评估、闭环质检与原型生成将按新配置生效；已生成的旧需求或旧原型不会自动覆盖。"
          />
        </VStack>

        <Divider />

        <HStack hAlign="end" vAlign="center" gap={2}>
          <Button
            label="取消"
            variant="secondary"
            size="sm"
            isDisabled={saveMutation.isPending}
            onClick={() => onOpenChange(false)}
          />
          <Button
            label={saveMutation.isPending ? '保存中…' : '保存项目属性'}
            variant="primary"
            size="sm"
            isLoading={saveMutation.isPending}
            isDisabled={!canSave}
            onClick={() => saveMutation.mutate()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
