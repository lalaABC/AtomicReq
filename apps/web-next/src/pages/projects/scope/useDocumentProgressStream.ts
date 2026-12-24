import { useEffect, useState } from 'react'
import { getToken } from '../../../api/http'

export type DocumentProgressSnapshot = {
  manifest_id: string
  status: 'generating' | 'ready' | 'failed'
  audiences: {
    customer?: { stage: string; message: string }
    internal?: { stage: string; message: string }
  }
  error: string
}

export function useDocumentProgressStream(
  projectId: string,
  active: boolean,
): DocumentProgressSnapshot | null {
  const [snapshot, setSnapshot] = useState<DocumentProgressSnapshot | null>(
    null,
  )

  useEffect(() => {
    if (!active || !projectId) {
      setSnapshot(null)
      return
    }
    const controller = new AbortController()
    const headers = new Headers()
    const token = getToken()
    if (token) headers.set('Authorization', `Bearer ${token}`)

    void (async () => {
      try {
        const res = await fetch(
          `/api/v1/projects/${encodeURIComponent(projectId)}/documents/stream`,
          { method: 'GET', headers, signal: controller.signal },
        )
        if (!res.ok || !res.body) return
        const reader = res.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          const blocks = buffer.split('\n\n')
          buffer = blocks.pop() ?? ''
          for (const block of blocks) {
            const dataLine = block
              .split('\n')
              .find((line) => line.startsWith('data:'))
            if (!dataLine) continue
            const raw = dataLine.slice(5).trim()
            if (!raw || raw === '{}') continue
            try {
              const parsed = JSON.parse(raw) as DocumentProgressSnapshot
              if (parsed.manifest_id) setSnapshot(parsed)
            } catch {
              // 忽略不完整的单帧数据
            }
          }
        }
      } catch {
        // 断线或主动取消时由外层轮询兜底
      }
    })()

    return () => {
      controller.abort()
    }
  }, [active, projectId])

  return snapshot
}
