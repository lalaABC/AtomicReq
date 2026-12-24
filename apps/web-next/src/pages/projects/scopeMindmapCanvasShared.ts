import {
  colorVars,
  shadowVars,
  spacingVars,
} from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'
import type { INode } from 'markmap-common'
import { Transformer } from 'markmap-lib'
import type { ProjectRequirement } from '../../api/client'
import type { ScopeChannelKey } from './scopeExcelModel'
import type {
  DraftPlacement,
  MindmapNodeKind,
  MindmapNodeMeta,
} from './scopeMindmapModel'
import type { ScopePageInfo } from './scopeTreeModel'
import type { ScopeTreeActions } from './useScopeTree'

export const transformer = new Transformer()

export type PathNodeEntry = {
  markmapNode: INode
  meta: MindmapNodeMeta
}

export type EditingState =
  | {
      editKey: number
      mode: 'create'
      createKind: 'page' | 'feature'
      contextLabel: string
      placeholder: string
      channel?: ScopeChannelKey
      moduleName?: string
      pageName?: string
      blockName?: string
      /** true 时（按模块视图根下新建）同时把节点名称作为一级模块名。 */
      useInputAsModule?: boolean
      draftPlacement: DraftPlacement
    }
  | {
      editKey: number
      mode: 'rename'
      targetNodeId: string
      targetKind: MindmapNodeKind
      contextLabel: string
      placeholder: string
      originalName: string
      channel?: ScopeChannelKey
      moduleName?: string
      pageInfo?: ScopePageInfo
      requirement?: ProjectRequirement
      affectedRequirements: ProjectRequirement[]
    }

export type EditorRect = {
  editKey: number
  left: number
  top: number
  width: number
}

export type MindmapTreeActions = Pick<
  ScopeTreeActions,
  | 'createPage'
  | 'renameCustomPage'
  | 'updateRequirement'
  | 'batchUpdateRequirements'
>

export const styles = stylex.create({
  rootFill: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    height: '100%',
    minHeight: 0,
  },
  topBar: {
    flexShrink: 0,
    paddingInline: spacingVars['--spacing-4'],
    paddingBlock: spacingVars['--spacing-2'],
    borderBottomWidth: '1px',
    borderBottomStyle: 'solid',
    borderBottomColor: colorVars['--color-border'],
    backgroundColor: colorVars['--color-background-card'],
  },
  canvasShell: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    minHeight: 0,
    outline: 'none',
    backgroundColor: colorVars['--color-background-card'],
  },
  svgStage: {
    position: 'relative',
    flex: 1,
    width: '100%',
    minHeight: '24rem',
    overflow: 'hidden',
  },
  floatingEditor: {
    position: 'absolute',
    zIndex: 10,
  },
  floatingEditorControl: {
    backgroundColor: colorVars['--color-background-card'],
    borderColor: {
      default: colorVars['--color-accent'],
      ':focus-within': colorVars['--color-accent'],
    },
    boxShadow: shadowVars['--shadow-med'],
  },
  hintFooter: {
    flexShrink: 0,
    borderTopWidth: '1px',
    borderTopStyle: 'solid',
    borderTopColor: colorVars['--color-border'],
    backgroundColor: colorVars['--color-background-muted'],
    paddingInline: spacingVars['--spacing-4'],
    paddingBlock: spacingVars['--spacing-1-5'],
  },
  searchFill: {
    minWidth: '10rem',
  },
})

const MINDMAP_BRANCH_PALETTE = [
  colorVars['--color-accent'],
  colorVars['--color-text-secondary'],
  colorVars['--color-border-emphasized'],
] as const

export function mindmapBranchColor(node: INode): string {
  const depth = node.state?.depth ?? 0
  if (depth <= 1) return MINDMAP_BRANCH_PALETTE[0]
  if (depth === 2) return MINDMAP_BRANCH_PALETTE[1]
  return MINDMAP_BRANCH_PALETTE[2]
}

export function buildMarkmapPathIndex(
  rootINode: INode,
  lineMetaMap: Map<number, MindmapNodeMeta>,
): {
  pathMap: Map<string, PathNodeEntry>
  idToPathMap: Map<string, string>
} {
  const pathMap = new Map<string, PathNodeEntry>()
  const idToPathMap = new Map<string, string>()

  const walk = (node: INode) => {
    const linesAttr = node.payload?.lines
    if (typeof linesAttr === 'string') {
      const startLine = Number(linesAttr.split(',')[0])
      const meta = Number.isFinite(startLine)
        ? lineMetaMap.get(startLine)
        : undefined
      if (meta && node.state?.path) {
        pathMap.set(node.state.path, { markmapNode: node, meta })
        idToPathMap.set(meta.id, node.state.path)
      }
    }
    for (const child of node.children ?? []) {
      walk(child)
    }
  }

  walk(rootINode)
  return { pathMap, idToPathMap }
}

export function buildMarkmapThemeStyle(id: string): string {
  return [
    `.${id} .markmap-highlight rect { fill: ${colorVars['--color-accent-muted']}; stroke: ${colorVars['--color-accent']}; stroke-width: 1.5px; rx: 4px; ry: 4px; }`,
    `.${id} g.markmap-node { cursor: pointer; }`,
  ].join('\n')
}
