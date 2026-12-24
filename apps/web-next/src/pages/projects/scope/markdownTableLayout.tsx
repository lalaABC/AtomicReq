import { Table, type TableColumn, Text, VStack } from '@astryxdesign/core'
import type { MarkdownAstExtensionNode } from '@astryxdesign/core/Markdown'
import { createMarkdownPlugin } from '@astryxdesign/core/Markdown/plugins'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { FlowchartCanvas } from '../FlowchartCanvas'

const SCOPE_HEADERS = ['编号', '名称', '需求描述', '业务规则', '异常与验收']
const widths = [
  pixel(96),
  proportional(2, { minWidth: 108 }),
  proportional(4, { minWidth: 160 }),
  proportional(4, { minWidth: 160 }),
  proportional(4, { minWidth: 170 }),
]

type ScopeTableNode = MarkdownAstExtensionNode<
  'scope-requirement-table',
  'requirements',
  string[][],
  'block'
>
type ScopeMermaidNode = MarkdownAstExtensionNode<
  'scope-requirement-table',
  'flowchart',
  { title: string; code: string },
  'block'
>
type ScopeExtensionNode = ScopeTableNode | ScopeMermaidNode
type Row = { code: string; values: string[] }

const columns: TableColumn<Row>[] = SCOPE_HEADERS.map((header, index) => ({
  key: header,
  header,
  width: widths[index],
  renderCell: ({ values }) => {
    const value = values[index]
    if (index === 0) return <Text type="code">{value}</Text>
    if (index === 4) {
      const lines = value.split(/\s*[·；;、]\s*(?=AC-\d+)/)
      return (
        <VStack gap={1}>
          {lines.map((line) => (
            <Text key={line} type="body" wordBreak="break-word">
              {line}
            </Text>
          ))}
        </VStack>
      )
    }
    return (
      <Text
        type="body"
        weight={index === 1 ? 'semibold' : undefined}
        wordBreak="break-word"
      >
        {value}
      </Text>
    )
  },
}))

// 统一接管五列需求表与 Mermaid 业务流程图，其他 Markdown 元素交给原生渲染。
export const scopeTableLayout = createMarkdownPlugin<
  'scope-requirement-table',
  ScopeExtensionNode
>({
  name: 'scope-requirement-table',
  apiVersion: 1,
  transform: (document) => {
    let lastHeading = '核心业务流程图'
    return {
      ...document,
      children: document.children.map((node) => {
        if (node.type === 'heading') {
          const text = node.children
            .map((child) => ('value' in child ? String(child.value) : ''))
            .join('')
            .trim()
          if (text) lastHeading = text
          return node
        }
        if (node.type === 'code' && node.lang === 'mermaid') {
          return {
            type: 'extension',
            plugin: 'scope-requirement-table',
            name: 'flowchart',
            display: 'block',
            data: { title: lastHeading, code: node.value },
          } satisfies ScopeMermaidNode
        }
        if (node.type !== 'table') return node
        const parsed: string[][] = []
        for (const row of node.children) {
          if (row.children.length !== SCOPE_HEADERS.length) return node
          const values: string[] = []
          for (const cell of row.children) {
            let value = ''
            for (const token of cell.children) {
              if (token.type !== 'text') return node
              value += token.value
            }
            values.push(value)
          }
          parsed.push(values)
        }
        const [header, ...rows] = parsed
        if (!rows.length || !SCOPE_HEADERS.every((key, i) => header[i] === key))
          return node
        return {
          type: 'extension',
          plugin: 'scope-requirement-table',
          name: 'requirements',
          display: 'block',
          data: rows,
        } satisfies ScopeTableNode
      }),
    }
  },
  renderers: {
    requirements: {
      render: ({ node }) => (
        <Table
          data={node.data.map((values) => ({ code: values[0], values }))}
          columns={columns}
          idKey="code"
          density="compact"
          dividers="grid"
          textOverflow="wrap"
        />
      ),
      toText: ({ data }) =>
        [SCOPE_HEADERS, ...data].map((v) => v.join(' ｜ ')).join('\n'),
    },
    flowchart: {
      render: ({ node }) => (
        <FlowchartCanvas
          title={node.data.title}
          steps={[]}
          mermaidCode={node.data.code}
          compact
        />
      ),
      toText: ({ data }) => `流程图：${data.title}\n${data.code}`,
    },
  },
})
