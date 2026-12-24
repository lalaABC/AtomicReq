import { Button, HStack, Icon, Token } from '@astryxdesign/core'
import {
  ChatComposer,
  ChatComposerDrawer,
  ChatComposerInput,
  type ChatComposerInputHandle,
  ChatSendButton,
} from '@astryxdesign/core/Chat'
import { PaperClipIcon } from '@heroicons/react/24/outline'
import { type ChangeEvent, type RefObject, useRef, useState } from 'react'

export type IntakeFile = {
  id: string
  name: string
  content: string
}

const ACCEPT = '.txt,.md,.csv,.json'
const ALLOWED_FILE = /\.(txt|md|csv|json)$/i
const MAX_FILE_BYTES = 512 * 1024

/** 新建项目与首页共用的 AI 输入框：标准 ChatComposer + 文件上传/粘贴/拖拽。 */
export function IntakeComposer({
  value,
  onChange,
  onSubmit,
  files,
  onFilesChange,
  placeholder,
  autoPromptOnAttach,
  density = 'balanced',
  elevation = 'low',
  inputRef,
  isDisabled = false,
}: {
  value: string
  onChange: (value: string) => void
  onSubmit: (value: string) => void
  files: IntakeFile[]
  onFilesChange: (files: IntakeFile[]) => void
  placeholder: string
  autoPromptOnAttach?: string
  density?: 'compact' | 'balanced' | 'spacious'
  elevation?: 'none' | 'low'
  inputRef?: RefObject<ChatComposerInputHandle | null>
  isDisabled?: boolean
}) {
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const composingRef = useRef(false)
  const compositionEndedRef = useRef(-Infinity)
  const [notice, setNotice] = useState<string | null>(null)

  const addFiles = async (picked: File[]) => {
    if (picked.length === 0) return
    setNotice(null)
    const added: IntakeFile[] = []
    let problem = ''
    for (const file of picked) {
      if (!ALLOWED_FILE.test(file.name)) {
        problem = `暂不支持「${file.name}」，请上传 .txt / .md / .csv / .json 文件。`
        continue
      }
      if (file.size > MAX_FILE_BYTES) {
        problem = `「${file.name}」超过 512KB，请拆分后再上传。`
        continue
      }
      const content = (await file.text()).trim()
      if (!content) {
        problem = `「${file.name}」内容为空，未添加。`
        continue
      }
      added.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}-${file.name}`,
        name: file.name,
        content,
      })
    }
    if (added.length > 0) {
      onFilesChange([...files, ...added])
      if (autoPromptOnAttach && !value.trim()) onChange(autoPromptOnAttach)
    }
    if (problem) setNotice(problem)
  }

  const handleFileInput = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(event.target.files ?? [])
    event.target.value = ''
    void addFiles(picked)
  }

  return (
    <ChatComposer
      density={density}
      elevation={elevation}
      isDisabled={isDisabled}
      drawer={
        files.length > 0 ? (
          <ChatComposerDrawer count={files.length} label="已添加文件">
            <HStack gap={1} wrap="wrap">
              {files.map((file) => (
                <Token
                  key={file.id}
                  label={file.name}
                  onRemove={() =>
                    onFilesChange(files.filter((item) => item.id !== file.id))
                  }
                />
              ))}
            </HStack>
          </ChatComposerDrawer>
        ) : undefined
      }
      headerActions={
        <>
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPT}
            multiple
            hidden
            onChange={handleFileInput}
          />
          <Button
            label="上传文件"
            variant="ghost"
            size="sm"
            isIconOnly
            icon={<Icon icon={PaperClipIcon} size="sm" />}
            tooltip="上传客户原话或会议纪要（.txt / .md / .csv / .json）"
            isDisabled={isDisabled}
            onClick={() => fileInputRef.current?.click()}
          />
        </>
      }
      input={
        <ChatComposerInput
          handleRef={inputRef}
          label="客户原话或需求补充"
          maxRows={5}
          hasHistory={false}
          pasteAsToken={false}
          placeholder={placeholder}
          isDisabled={isDisabled}
          value={value}
          onChange={onChange}
          onFiles={(picked) => void addFiles(picked)}
          onCompositionStart={() => {
            composingRef.current = true
          }}
          onCompositionEnd={() => {
            composingRef.current = false
            compositionEndedRef.current = performance.now()
          }}
          onKeyDown={(event) => {
            if (
              event.key === 'Enter' &&
              (composingRef.current ||
                event.nativeEvent.isComposing ||
                event.keyCode === 229 ||
                performance.now() - compositionEndedRef.current < 60)
            ) {
              event.preventDefault()
              event.stopPropagation()
            }
          }}
        />
      }
      value={value}
      onChange={onChange}
      onSubmit={onSubmit}
      placeholder={placeholder}
      status={notice ? { type: 'error', message: notice } : undefined}
      sendButton={<ChatSendButton />}
    />
  )
}
