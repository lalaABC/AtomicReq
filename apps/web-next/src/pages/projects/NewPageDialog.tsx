import {
  Button,
  HStack,
  Selector,
  TextArea,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { useState } from 'react'
import {
  type CustomPageDraft,
  channelLabelOf,
  type PageChannel,
} from './pageListModel'

const PAGE_CHANNEL_OPTIONS: Array<{
  value: PageChannel
  label: string
}> = [
  { value: 'mobile', label: channelLabelOf('mobile') },
  { value: 'admin', label: channelLabelOf('admin') },
  { value: 'screen', label: channelLabelOf('screen') },
]

type Props = {
  defaultChannel: PageChannel
  onOpenChange: (isOpen: boolean) => void
  onCreate: (draft: CustomPageDraft) => void
}

export function NewPageDialog({
  defaultChannel,
  onOpenChange,
  onCreate,
}: Props) {
  const [name, setName] = useState('')
  const [channel, setChannel] = useState<PageChannel>(defaultChannel)
  const [module, setModule] = useState('')
  const [description, setDescription] = useState('')

  const handleCreate = () => {
    const trimmedName = name.trim()
    if (!trimmedName) return
    onCreate({
      id: `custom_page_${Date.now()}`,
      name: trimmedName,
      channel,
      module: module.trim() || '核心业务模块',
      description: description.trim() || undefined,
    })
    onOpenChange(false)
  }

  return (
    <Dialog
      isOpen
      onOpenChange={onOpenChange}
      purpose="form"
      width="min(34rem, 94vw)"
      maxHeight="min(90dvh, 44rem)"
      padding={4}
    >
      <VStack gap={3}>
        <DialogHeader
          title="新增原型页面"
          subtitle="自定义规划一个前端页面；后续可直接在该页面下挂载功能，并同步进入 Tab 3 生成原型。"
          onOpenChange={onOpenChange}
        />
        <TextInput
          label="页面名称"
          value={name}
          onChange={setName}
          placeholder="例如：冷链异常告警工作台"
        />
        <Selector
          label="所属端"
          width="100%"
          value={channel}
          onChange={(value) => setChannel(value as PageChannel)}
          options={PAGE_CHANNEL_OPTIONS}
        />
        <TextInput
          label="所属模块"
          value={module}
          onChange={setModule}
          placeholder="例如：冷链监控（选填，默认核心业务模块）"
        />
        <TextArea
          label="页面说明（选填）"
          value={description}
          onChange={setDescription}
          rows={2}
          placeholder="简要说明该页面的核心角色、布局或交互要求（选填）"
        />
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button
            label="取消"
            variant="secondary"
            onClick={() => onOpenChange(false)}
          />
          <Button
            label="确认新增页面"
            variant="primary"
            isDisabled={!name.trim()}
            onClick={handleCreate}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
