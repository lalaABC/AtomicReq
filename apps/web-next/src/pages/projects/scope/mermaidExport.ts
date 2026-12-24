import type { DocumentSection } from './scopeApi'

export interface ExportDiagramPayload {
  title: string
  png_base64: string
}

export function extractMermaidDiagrams(
  sections?: DocumentSection[] | null,
): Array<{ title: string; code: string }> {
  if (!sections?.length) return []
  const items: Array<{ title: string; code: string }> = []
  for (const section of sections) {
    for (const block of section.blocks) {
      if (block.type !== 'mermaid') continue
      const code = String(block.code || '').trim()
      if (!code) continue
      const title = String(
        block.title || block.summary || section.title || '业务流程图',
      ).trim()
      items.push({ title, code })
    }
  }
  return items.slice(0, 10)
}

async function svgToPngBase64(svgText: string): Promise<string> {
  const parser = new DOMParser()
  const doc = parser.parseFromString(svgText, 'image/svg+xml')
  const svgEl = doc.documentElement
  const viewBox = svgEl.getAttribute('viewBox')
  let width = 1200
  let height = 720
  if (viewBox) {
    const parts = viewBox.split(/[\s,]+/).map(Number)
    if (parts.length === 4 && parts[2] > 0 && parts[3] > 0) {
      width = Math.ceil(parts[2])
      height = Math.ceil(parts[3])
    }
  } else {
    const wAttr = Number.parseFloat(svgEl.getAttribute('width') || '')
    const hAttr = Number.parseFloat(svgEl.getAttribute('height') || '')
    if (wAttr > 0 && hAttr > 0) {
      width = Math.ceil(wAttr)
      height = Math.ceil(hAttr)
    }
  }
  svgEl.setAttribute('width', String(width))
  svgEl.setAttribute('height', String(height))

  const serialized = new XMLSerializer().serializeToString(svgEl)
  const blob = new Blob([serialized], { type: 'image/svg+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image()
      el.onload = () => resolve(el)
      el.onerror = () => reject(new Error('SVG 转换图片失败'))
      el.src = url
    })
    const scale = 2
    const canvas = document.createElement('canvas')
    canvas.width = width * scale
    canvas.height = height * scale
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('无法创建画布')
    ctx.fillStyle = '#FFFFFF'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.scale(scale, scale)
    ctx.drawImage(img, 0, 0, width, height)
    return canvas.toDataURL('image/png')
  } finally {
    URL.revokeObjectURL(url)
  }
}

export async function renderMermaidDiagramsForExport(
  sections?: DocumentSection[] | null,
): Promise<ExportDiagramPayload[]> {
  const sources = extractMermaidDiagrams(sections)
  if (!sources.length) return []

  const { default: mermaid } = await import('mermaid')
  mermaid.initialize({
    startOnLoad: false,
    theme: 'neutral',
    securityLevel: 'strict',
    fontFamily: '"PingFang SC", "Microsoft YaHei", sans-serif',
  })

  const rendered: ExportDiagramPayload[] = []
  for (let i = 0; i < sources.length; i += 1) {
    const item = sources[i]
    try {
      const id = `docx-export-mermaid-${Date.now()}-${i}`
      const { svg } = await mermaid.render(id, item.code)
      const png_base64 = await svgToPngBase64(svg)
      rendered.push({ title: item.title, png_base64 })
    } catch {
      // 单张图渲染失败时跳过，避免阻断整份 Word 导出
    }
  }
  return rendered
}
