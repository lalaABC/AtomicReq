import { HStack, Text, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Spinner } from '@astryxdesign/core/Spinner'
import { renderAsync } from 'docx-preview'
import { useEffect, useRef, useState } from 'react'

export default function DocxPreviewCanvas({
  blob,
  filename,
}: {
  blob: Blob
  filename: string
}) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [elapsedMs, setElapsedMs] = useState<number | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    let cancelled = false
    const started = performance.now()
    setStatus('loading')
    setError(null)
    container.innerHTML = ''
    renderAsync(blob, container, undefined, {
      inWrapper: true,
      ignoreWidth: false,
      ignoreHeight: false,
      breakPages: true,
      renderHeaders: true,
      renderFooters: true,
      useBase64URL: true,
    })
      .then(() => {
        if (cancelled) return
        setElapsedMs(Math.round(performance.now() - started))
        setStatus('ready')
      })
      .catch((err) => {
        if (cancelled) return
        setError(err instanceof Error ? err.message : 'Word 渲染失败')
        setStatus('error')
      })
    return () => {
      cancelled = true
    }
  }, [blob])

  return (
    <VStack gap={0} height="100%" style={{ minHeight: 0, flex: 1 }}>
      {status === 'error' ? (
        <VStack padding={4}>
          <Banner status="error" title={error || 'Word 预览渲染失败'} />
        </VStack>
      ) : status === 'loading' ? (
        <HStack hAlign="center" vAlign="center" gap={2} padding={3}>
          <Spinner size="sm" />
          <Text type="supporting">正在渲染 Word 排版…</Text>
        </HStack>
      ) : (
        <HStack hAlign="end" vAlign="center" padding={2}>
          <Text type="supporting">
            {filename}
            {elapsedMs !== null ? ` · 轻量只读预览（${elapsedMs} ms）` : ''}
          </Text>
        </HStack>
      )}
      <VStack
        ref={containerRef}
        gap={0}
        isScrollable
        style={{
          flex: 1,
          minHeight: 0,
          backgroundColor: 'var(--color-bg-muted, var(--color-surface-sunken))',
        }}
      />
    </VStack>
  )
}
