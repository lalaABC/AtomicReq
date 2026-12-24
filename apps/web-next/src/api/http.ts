export const BASE = '/api/v1'
const TOKEN_KEY = 'atomicreq_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  status: number
  code?: string
  details?: Record<string, unknown>
  validation: { loc?: unknown[]; msg?: string }[]

  constructor(
    message: string,
    status: number,
    code?: string,
    details?: Record<string, unknown>,
    validation: ApiError['validation'] = [],
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.validation = validation
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (!headers.has('Content-Type'))
    headers.set('Content-Type', 'application/json')
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`${BASE}${path}`, { ...init, headers })
  type Failure = {
    success?: boolean
    error?: {
      code?: string
      message?: string
      details?: Record<string, unknown>
    }
    detail?: unknown
  }
  const payload = (await response.json().catch(() => null)) as
    | Failure
    | T
    | null

  if (!response.ok) {
    if (
      response.status === 401 &&
      token &&
      token === getToken() &&
      path !== '/auth/login'
    ) {
      clearToken()
      window.dispatchEvent(new Event('atomicreq:logout'))
    }
    const error = payload as Failure | null
    const validation: ApiError['validation'] = Array.isArray(error?.detail)
      ? error.detail.filter((issue) => issue && typeof issue === 'object')
      : []
    const detail =
      typeof error?.detail === 'string'
        ? error.detail
        : validation
            .map((issue) => issue.msg)
            .filter(Boolean)
            .join('；')
    throw new ApiError(
      error?.error?.message || detail || `请求失败（${response.status}）`,
      response.status,
      error?.error?.code,
      error?.error?.details,
      validation,
    )
  }
  return payload as T
}
