import { Button, Divider, HStack, TextInput, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Selector } from '@astryxdesign/core/Selector'
import { TextArea } from '@astryxdesign/core/TextArea'
import type { useAgentHubProviders } from './useAgentHubProviders'

type ProviderEditor = ReturnType<typeof useAgentHubProviders>

/** 编辑 / 新增模型供应商弹窗（替代抽屉）。 */
export function ProviderEditDialog({
  providerEditor,
  apiOptions,
}: {
  providerEditor: ProviderEditor
  apiOptions: string[]
}) {
  const {
    providerModalOpen,
    setProviderModalOpen,
    editingProviderId,
    pId,
    setPId,
    pName,
    setPName,
    pBaseUrl,
    setPBaseUrl,
    pApi,
    setPApi,
    pApiKey,
    setPApiKey,
    pModelsText,
    setPModelsText,
    probeMessage,
    saveProviderMutation,
    probeMutation,
  } = providerEditor

  return (
    <Dialog
      isOpen={providerModalOpen}
      onOpenChange={setProviderModalOpen}
      purpose="form"
      width="min(38rem, 94vw)"
    >
      <VStack gap={3}>
        <DialogHeader
          title={
            editingProviderId
              ? `编辑供应商 · ${editingProviderId}`
              : '新增模型供应商'
          }
          onOpenChange={setProviderModalOpen}
        />
        <TextInput
          label="供应商 ID（唯一标识）"
          value={pId}
          onChange={setPId}
          placeholder="例如：deepseek / openai / openrouter"
          isDisabled={Boolean(editingProviderId)}
        />
        <TextInput
          label="显示名称"
          value={pName}
          onChange={setPName}
          placeholder="例如：DeepSeek 官方接口"
        />
        <TextInput
          label="Base URL"
          value={pBaseUrl}
          onChange={setPBaseUrl}
          placeholder="https://api.openai.com/v1"
        />
        <Selector
          label="API 协议格式"
          value={pApi}
          onChange={setPApi}
          options={apiOptions.map((a) => ({ value: a, label: a }))}
        />
        <TextInput
          label="API Key（留空则保留原已存密钥）"
          type="password"
          value={pApiKey}
          onChange={setPApiKey}
          placeholder="sk-..."
          description="密钥只写不回显，存于服务器。"
        />
        <HStack hAlign="end">
          <Button
            label="拉取远端模型"
            size="sm"
            variant="secondary"
            isLoading={probeMutation.isPending}
            isDisabled={!pBaseUrl.trim()}
            onClick={() => probeMutation.mutate()}
          />
        </HStack>
        {probeMessage && (
          <Banner
            status={probeMessage.startsWith('探测失败') ? 'error' : 'info'}
            title={probeMessage}
          />
        )}
        <TextArea
          label={`可用模型 ID 清单（当前 ${
            pModelsText
              .split(/[\n,]+/)
              .map((s) => s.trim())
              .filter(Boolean).length
          } 个，每行一个或逗号分隔）`}
          value={pModelsText}
          onChange={setPModelsText}
          rows={8}
          placeholder="gpt-4o\ndeepseek-chat"
        />
        <Divider />
        <HStack hAlign="end" gap={2}>
          <Button
            label="取消"
            variant="secondary"
            onClick={() => setProviderModalOpen(false)}
          />
          <Button
            label="保存供应商配置"
            variant="primary"
            isLoading={saveProviderMutation.isPending}
            onClick={() => saveProviderMutation.mutate()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
