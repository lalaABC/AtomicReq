import { getToken, request } from './http.ts'

const API_BASE = '/api/v1'

export type DocTemplateType = 'srs' | 'confirmation' | 'contract' | 'other'

export type DocTemplateItem = {
  id: string
  name: string
  doc_type: DocTemplateType
  doc_type_label: string
  description: string
  filename: string
  size: number
  variables: string[]
  builtin: boolean
  is_default: boolean
  updated_at: string
}

export type DocTemplateVariable = {
  name: string
  description: string
}

export type DocTemplateListResponse = {
  items: DocTemplateItem[]
  doc_types: Array<{ value: DocTemplateType; label: string }>
  variables: DocTemplateVariable[]
}

export type DocTemplateValidateResponse = {
  valid: boolean
  variables: string[]
  error: string
}

export function listDocTemplates(docType?: DocTemplateType) {
  const qs = docType ? `?doc_type=${encodeURIComponent(docType)}` : ''
  return request<DocTemplateListResponse>(`/doc-templates${qs}`)
}

export async function validateDocTemplate(
  file: File,
): Promise<DocTemplateValidateResponse> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const form = new FormData()
  form.append('file', file)
  const response = await fetch(`${API_BASE}/doc-templates/validate`, {
    method: 'POST',
    headers,
    body: form,
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { message?: string }
    } | null
    throw new Error(
      body?.error?.message || `校验失败（HTTP ${response.status}）`,
    )
  }
  return (await response.json()) as DocTemplateValidateResponse
}

export async function uploadDocTemplate(input: {
  file: File
  name: string
  doc_type: DocTemplateType
  description: string
  set_default: boolean
}): Promise<DocTemplateItem> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const form = new FormData()
  form.append('file', input.file)
  form.append('name', input.name)
  form.append('doc_type', input.doc_type)
  form.append('description', input.description)
  form.append('set_default', String(input.set_default))
  const response = await fetch(`${API_BASE}/doc-templates`, {
    method: 'POST',
    headers,
    body: form,
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { message?: string }
    } | null
    throw new Error(
      body?.error?.message || `上传失败（HTTP ${response.status}）`,
    )
  }
  return (await response.json()) as DocTemplateItem
}

export function setDefaultDocTemplate(templateId: string) {
  return request<DocTemplateItem>(
    `/doc-templates/${encodeURIComponent(templateId)}/default`,
    { method: 'POST' },
  )
}

export function deleteDocTemplate(templateId: string) {
  return request<{ ok: boolean }>(
    `/doc-templates/${encodeURIComponent(templateId)}`,
    { method: 'DELETE' },
  )
}

export async function downloadDocTemplate(item: DocTemplateItem) {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(
    `${API_BASE}/doc-templates/${encodeURIComponent(item.id)}/download`,
    { method: 'GET', headers },
  )
  if (!response.ok) {
    throw new Error(`下载失败（HTTP ${response.status}）`)
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = item.filename || `${item.name}.docx`
  link.click()
  URL.revokeObjectURL(url)
}
