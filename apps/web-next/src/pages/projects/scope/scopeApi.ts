import { getToken, request } from '../../../api/http.ts'

const API_BASE = '/api/v1'

export type ExportFormat = 'docx' | 'xlsx' | 'md'
export type ExportAudience = 'customer' | 'internal'
export type DocumentPhase = 'draft' | 'final'
export type DocumentBlockerKind =
  | 'conflicts'
  | 'prototype_annotations'
  | 'questions'
  | 'confirmation_evidence'
  | 'readiness'
export type DocumentGeneration = {
  status: 'empty' | 'generating' | 'ready' | 'failed' | 'stale'
  phase: DocumentPhase | null
  message: string
  blocker_kind?: DocumentBlockerKind | null
  can_generate: boolean
  can_finalize: boolean
  has_prototype: boolean
  has_conflicts?: boolean
  source_hash: string
  version_id: string | null
  display_version_id?: string | null
  created_at: string | null
  history: { id: string; phase: DocumentPhase; created_at: string }[]
}

export type DocumentBlock =
  | { type: 'heading'; level: number; text: string }
  | { type: 'paragraph'; text: string }
  | { type: 'bullets'; items: string[] }
  | { type: 'table'; headers: string[]; rows: string[][] }
  | { type: 'mermaid'; code: string; title?: string; summary?: string }

export type DocumentSection = {
  id: string
  title: string
  blocks: DocumentBlock[]
}

export type ScopeDocumentView = {
  title: string
  subtitle: string
  sections: DocumentSection[]
  copy_text: string
}

export type ScopeExportPreview = {
  generation: DocumentGeneration
  audience: ExportAudience
  audience_label: string
  status_label: string
  version_label: string
  project: {
    id: string
    code: string
    name: string
    customer_name: string | null
    industry: string | null
    region: string | null
    endpoints: string[]
    revision: number
    revision_locked: boolean
    included_count: number
    excluded_count: number
    total_hours: number
    total_days: number
    owner_name: string | null
    stage: string | null
    approved_hash: string | null
  }
  views: {
    document: ScopeDocumentView | null
  }
}

export function fetchScopeExportPreview(
  projectId: string,
  audience: ExportAudience,
  versionId?: string,
): Promise<ScopeExportPreview> {
  const params = new URLSearchParams({ audience })
  if (versionId) params.set('version_id', versionId)
  return request<ScopeExportPreview>(
    `/projects/${encodeURIComponent(projectId)}/export/preview?${params.toString()}`,
  )
}

export type GenerationRequest =
  | { phase: 'draft'; confirmed: false; extra_instruction?: string }
  | {
      phase: 'final'
      confirmed: true
      source_hash: string
      extra_instruction?: string
    }

export function generateScopeDocument(
  projectId: string,
  input: GenerationRequest,
) {
  return request<{ status: 'generating' | 'ready'; version_id: string }>(
    `/projects/${encodeURIComponent(projectId)}/documents/generate`,
    { method: 'POST', body: JSON.stringify(input) },
  )
}

function parseDownloadFilename(
  disposition: string | null,
  fallback: string,
): string {
  if (!disposition) return fallback
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;\n]+)/i)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim())
    } catch {
      return utf8Match[1].trim()
    }
  }
  const plainMatch = disposition.match(/filename="?([^";\n]+)"?/i)
  if (plainMatch?.[1]) return plainMatch[1].trim()
  return fallback
}

import type { ExportDiagramPayload } from './mermaidExport'

export async function fetchProjectExport(
  projectId: string,
  projectCode: string,
  format: ExportFormat,
  audience: ExportAudience,
  diagrams?: ExportDiagramPayload[],
  templateId?: string,
): Promise<{ blob: Blob; filename: string }> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  if (format === 'docx' && diagrams && diagrams.length > 0) {
    headers.set('Content-Type', 'application/json')
    response = await fetch(
      `${API_BASE}/projects/${encodeURIComponent(projectId)}/export/docx`,
      {
        method: 'POST',
        headers,
        body: JSON.stringify({
          audience,
          diagrams,
          ...(templateId ? { template_id: templateId } : {}),
        }),
      },
    )
  } else {
    const params = new URLSearchParams({ format, audience })
    if (format === 'docx' && templateId) {
      params.set('template_id', templateId)
    }
    response = await fetch(
      `${API_BASE}/projects/${encodeURIComponent(projectId)}/export?${params.toString()}`,
      { method: 'GET', headers },
    )
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { message?: string }
      detail?: unknown
    } | null
    const detail = typeof body?.detail === 'string' ? body.detail : ''
    throw new Error(
      body?.error?.message || detail || `导出失败（HTTP ${response.status}）`,
    )
  }

  const blob = await response.blob()
  const audienceLabel = audience === 'customer' ? '客户交付版' : '内部评审版'
  const fallbackName = `${projectCode || '项目'}-需求方案-${audienceLabel}.${format}`
  const filename = parseDownloadFilename(
    response.headers.get('Content-Disposition'),
    fallbackName,
  )
  return { blob, filename }
}

export async function downloadProjectExport(
  projectId: string,
  projectCode: string,
  format: ExportFormat,
  audience: ExportAudience,
  diagrams?: ExportDiagramPayload[],
  templateId?: string,
): Promise<string> {
  const { blob, filename } = await fetchProjectExport(
    projectId,
    projectCode,
    format,
    audience,
    diagrams,
    templateId,
  )
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
  return filename
}
