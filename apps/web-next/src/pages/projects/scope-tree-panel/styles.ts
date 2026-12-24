import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

export const treeStyles = stylex.create({
  draftStrip: {
    backgroundColor: colorVars['--color-warning-muted'],
    borderRadius: radiusVars['--radius-element'],
    paddingInline: '12px',
    paddingBlock: '8px',
  },
  softWarningPill: {
    display: 'inline-flex',
    alignItems: 'center',
    backgroundColor: colorVars['--color-warning-muted'],
    color: colorVars['--color-text-warning'],
    borderRadius: radiusVars['--radius-full'],
    paddingInline: '6px',
    paddingBlock: '1px',
    fontSize: '11px',
    fontWeight: 500,
    lineHeight: '16px',
    flexShrink: 0,
  },
  searchGrow: {
    flex: '1 1 200px',
    minWidth: '180px',
  },
})
