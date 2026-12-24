import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

export const shellStyles = stylex.create({
  root: {
    display: 'flex',
    flexDirection: 'column',
    height: '100%',
    minHeight: 0,
    backgroundColor: colorVars['--color-background-surface'],
  },
  topBarWrap: {
    flexShrink: 0,
    backgroundColor: colorVars['--color-background-surface'],
  },
  body: {
    display: 'flex',
    flexDirection: 'row',
    flex: 1,
    minHeight: 0,
    overflow: 'hidden',
    backgroundColor: colorVars['--color-background-surface'],
    '@media (max-width: 860px)': {
      flexDirection: 'column',
    },
  },
  leftPane: {
    display: 'flex',
    flexDirection: 'column',
    flexShrink: 0,
    minWidth: 0,
    width: 'var(--workspace-chat-width)',
    height: '100%',
    paddingInlineEnd: 'var(--spacing-2)',
    backgroundColor: colorVars['--color-background-surface'],
    '@media (max-width: 860px)': {
      width: '100%',
      flex: 1,
      paddingInlineEnd: 0,
    },
  },
  resizeHandleWrap: {
    display: 'flex',
    '@media (max-width: 860px)': {
      display: 'none',
    },
  },
  canvas: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    height: '100%',
    backgroundColor: colorVars['--color-background-surface'],
    '@media (max-width: 860px)': {
      display: 'none',
    },
  },
  canvasFull: {
    flex: 1,
    '@media (max-width: 860px)': {
      display: 'flex',
    },
  },
  canvasSurface: {
    display: 'flex',
    flexDirection: 'column',
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    height: '100%',
    backgroundColor: colorVars['--color-background-surface'],
    overflow: 'hidden',
  },
  softPendingPill: {
    display: 'inline-flex',
    alignItems: 'center',
    backgroundColor: colorVars['--color-warning-muted'],
    color: colorVars['--color-text-warning'],
    borderRadius: radiusVars['--radius-full'],
    paddingInline: '7px',
    paddingBlock: '1px',
    fontSize: '11px',
    fontWeight: 500,
    lineHeight: '16px',
    whiteSpace: 'nowrap',
  },
  roleBarTrack: {
    width: '100%',
    height: '6px',
    borderRadius: '999px',
    overflow: 'hidden',
    backgroundColor: colorVars['--color-neutral'],
  },
  roleBarSegment: {
    height: '100%',
  },
  roleProduct: { backgroundColor: colorVars['--color-info'] },
  roleDesign: { backgroundColor: colorVars['--color-icon-purple'] },
  roleFrontend: { backgroundColor: colorVars['--color-success'] },
  roleBackend: { backgroundColor: colorVars['--color-warning'] },
  roleTest: { backgroundColor: colorVars['--color-error'] },
})
