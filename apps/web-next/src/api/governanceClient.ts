import { getToken } from './http'

const API_BASE = '/api/v1'

export class GovernanceApiError extends Error {
  status: number
  code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'GovernanceApiError'
    this.status = status
    this.code = code
  }
}

function readToken(): string | null {
  try {
    return getToken()
  } catch {
    return null
  }
}

export async function governanceRequest<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const headers = new Headers(init?.headers)
  if (!headers.has('Content-Type') && init?.body !== undefined) {
    headers.set('Content-Type', 'application/json')
  }
  const token = readToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers })
  if (response.status === 204) {
    return undefined as T
  }

  const payload = (await response.json().catch(() => null)) as
    | {
        error?: { code?: string; message?: string }
        detail?:
          | string
          | { code?: string; message?: string }
          | Array<{ msg?: string }>
      }
    | T
    | null

  if (!response.ok) {
    const errBody = payload as {
      error?: { code?: string; message?: string }
      detail?:
        | string
        | { code?: string; message?: string }
        | Array<{ msg?: string }>
    } | null
    const detailObj =
      errBody?.detail &&
      typeof errBody.detail === 'object' &&
      !Array.isArray(errBody.detail)
        ? errBody.detail
        : null
    const detailText =
      typeof errBody?.detail === 'string'
        ? errBody.detail
        : detailObj?.message
          ? detailObj.message
          : Array.isArray(errBody?.detail)
            ? errBody.detail
                .map((item) => item.msg)
                .filter(Boolean)
                .join('；')
            : ''
    const code = errBody?.error?.code || detailObj?.code
    const message =
      errBody?.error?.message || detailText || `请求失败（${response.status}）`
    throw new GovernanceApiError(message, response.status, code)
  }

  return payload as T
}
