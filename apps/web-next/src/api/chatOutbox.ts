import { useSyncExternalStore } from 'react'
import type { ChatRequest } from './assembly'

const changed = 'atomicreq-chat-outbox'
function subscribe(notify: () => void) {
  window.addEventListener(changed, notify)
  return () => window.removeEventListener(changed, notify)
}

function decode(stored: string | null, projectId: string): ChatRequest[] {
  if (!stored) return []
  try {
    const value = JSON.parse(stored)
    if (Array.isArray(value))
      return value.filter(
        (body) =>
          body?.project_id === projectId &&
          typeof body.idempotency_key === 'string' &&
          typeof body.message === 'string',
      )
    if (typeof value?.message === 'string' && typeof value.key === 'string')
      return [
        {
          project_id: projectId,
          message: value.message,
          idempotency_key: value.key,
        },
      ]
  } catch {
    return []
  }
  return []
}

export function useChatOutbox(userId: string, projectId: string) {
  const storage = `atomicreq_pending_chat:${userId}:${projectId}`
  const snapshot = () => sessionStorage.getItem(storage)
  const pending = decode(useSyncExternalStore(subscribe, snapshot), projectId)
  const update = (key: string, body?: ChatRequest) => {
    const rows = decode(snapshot(), projectId).filter(
      (row) => row.idempotency_key !== key,
    )
    if (body) rows.push(body)
    if (rows.length) sessionStorage.setItem(storage, JSON.stringify(rows))
    else sessionStorage.removeItem(storage)
    window.dispatchEvent(new Event(changed))
  }
  return {
    pending,
    save: (body: ChatRequest) => update(body.idempotency_key, body),
    acknowledge: (key: string) => update(key),
  }
}
