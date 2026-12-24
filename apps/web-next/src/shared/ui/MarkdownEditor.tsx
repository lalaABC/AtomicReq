import { Card, HStack, Text, VStack } from '@astryxdesign/core'
import { Markdown } from '@astryxdesign/core/Markdown'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { TextArea } from '@astryxdesign/core/TextArea'
import {
  markdownToEditorStateJSON,
  RichTextEditor,
  RichTextEditorAutoLinkPlugin,
  type RichTextEditorRef,
  RichTextEditorToolbar,
} from '@astryxdesign/richtext'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'

type EditorMode = 'rich' | 'source'

export interface MarkdownEditorProps {
  label: string
  isLabelHidden?: boolean
  description?: string
  value: string
  onChange?: (markdown: string) => void
  placeholder?: string
  isReadOnly?: boolean
  isDisabled?: boolean
  rows?: number
  minHeight?: string | number
  defaultMode?: EditorMode
  resetKey?: string | number
  status?: { type: 'warning' | 'error' | 'success'; message?: string }
  toolbarEndContent?: ReactNode
}

function safeMarkdownToStateJson(markdown: string): string | undefined {
  const source = String(markdown ?? '')
  if (!source.trim()) return undefined
  try {
    return markdownToEditorStateJSON(source)
  } catch {
    return undefined
  }
}

export function MarkdownEditor({
  label,
  isLabelHidden = false,
  description,
  value,
  onChange,
  placeholder,
  isReadOnly = false,
  isDisabled = false,
  rows = 12,
  minHeight = '16rem',
  defaultMode = 'rich',
  resetKey,
  status,
  toolbarEndContent,
}: MarkdownEditorProps) {
  const [mode, setMode] = useState<EditorMode>(defaultMode)
  const [mountEpoch, setMountEpoch] = useState(0)
  const [seedMarkdown, setSeedMarkdown] = useState(value)
  const editorRef = useRef<RichTextEditorRef>(null)
  const latestValueRef = useRef(value)
  const lastResetKeyRef = useRef(resetKey)

  useEffect(() => {
    const keyChanged = resetKey !== lastResetKeyRef.current
    const externalChanged = value !== latestValueRef.current
    if (keyChanged || externalChanged) {
      lastResetKeyRef.current = resetKey
      latestValueRef.current = value
      setSeedMarkdown(value)
      setMountEpoch((n) => n + 1)
    }
  }, [value, resetKey])

  const initialEditorState = useMemo(
    () => safeMarkdownToStateJson(seedMarkdown),
    [seedMarkdown],
  )

  const handleModeChange = (next: string) => {
    const target = next === 'source' ? 'source' : 'rich'
    if (target === mode) return
    if (mode === 'rich') {
      const md = editorRef.current?.getMarkdown()
      if (typeof md === 'string' && md !== latestValueRef.current) {
        latestValueRef.current = md
        onChange?.(md)
      }
    } else {
      latestValueRef.current = value
      setSeedMarkdown(value)
      setMountEpoch((n) => n + 1)
    }
    setMode(target)
  }

  return (
    <VStack gap={1}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        {!isLabelHidden ? (
          <Text type="label" weight="semibold">
            {label}
          </Text>
        ) : (
          <Text type="supporting">Markdown</Text>
        )}
        <SegmentedControl
          label={`${label} 编辑模式`}
          size="sm"
          value={mode}
          onChange={handleModeChange}
        >
          <SegmentedControlItem value="rich" label="可视化" />
          <SegmentedControlItem value="source" label="源码" />
        </SegmentedControl>
      </HStack>

      {description && !isReadOnly && mode === 'rich' && (
        <Text type="supporting">{description}</Text>
      )}

      {isReadOnly ? (
        mode === 'rich' ? (
          <Card variant="muted" padding={3}>
            <Markdown contentWidth="100%">{value || '（暂无内容）'}</Markdown>
          </Card>
        ) : (
          <TextArea
            label={label}
            isLabelHidden
            value={value}
            onChange={() => {}}
            isReadOnly
            rows={rows}
          />
        )
      ) : mode === 'rich' ? (
        <RichTextEditor
          key={`${String(resetKey ?? '')}:${mountEpoch}`}
          ref={editorRef}
          label={label}
          isLabelHidden
          defaultValue={initialEditorState}
          placeholder={placeholder}
          isDisabled={isDisabled}
          minHeight={minHeight}
          status={status}
          toolbar={
            <RichTextEditorToolbar
              size="sm"
              hasLink={false}
              endContent={toolbarEndContent}
            />
          }
          plugins={<RichTextEditorAutoLinkPlugin />}
          onChange={() => {
            const md = editorRef.current?.getMarkdown()
            if (typeof md === 'string' && md !== latestValueRef.current) {
              latestValueRef.current = md
              onChange?.(md)
            }
          }}
        />
      ) : (
        <TextArea
          label={label}
          isLabelHidden
          description={description}
          value={value}
          onChange={(nextVal) => {
            latestValueRef.current = nextVal
            onChange?.(nextVal)
          }}
          placeholder={placeholder}
          isDisabled={isDisabled}
          status={status}
          rows={rows}
        />
      )}
    </VStack>
  )
}
