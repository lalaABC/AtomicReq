import { Button, HStack, StackItem, TextInput } from '@astryxdesign/core'
import { useRef, useState } from 'react'

/** 卡尾自由输入：Enter 与提交按钮同效，带中文输入法守卫。 */
export function FreeInput({
  placeholder,
  busy,
  onSubmit,
}: {
  placeholder: string
  busy: boolean
  onSubmit: (value: string) => void
}) {
  const [draft, setDraft] = useState('')
  const composingRef = useRef(false)
  const compositionEndedRef = useRef(-Infinity)

  const submit = () => {
    const value = draft.trim()
    if (!value || busy) return
    onSubmit(value)
    setDraft('')
  }

  return (
    <HStack gap={2} vAlign="center" wrap="nowrap">
      <StackItem size="fill" style={{ minWidth: 0 }}>
        <TextInput
          label="自由输入回答"
          isLabelHidden
          size="sm"
          width="100%"
          isDisabled={busy}
          placeholder={placeholder}
          value={draft}
          onChange={setDraft}
          onCompositionStart={() => {
            composingRef.current = true
          }}
          onCompositionEnd={() => {
            composingRef.current = false
            compositionEndedRef.current = performance.now()
          }}
          onKeyDown={(event) => {
            if (event.key !== 'Enter') return
            const isIme =
              composingRef.current ||
              event.nativeEvent.isComposing ||
              event.keyCode === 229 ||
              performance.now() - compositionEndedRef.current < 60
            if (isIme) {
              event.preventDefault()
              event.stopPropagation()
              return
            }
            event.preventDefault()
            submit()
          }}
        />
      </StackItem>
      <Button
        label="提交"
        size="sm"
        variant="primary"
        isDisabled={busy || !draft.trim()}
        onClick={submit}
      />
    </HStack>
  )
}
