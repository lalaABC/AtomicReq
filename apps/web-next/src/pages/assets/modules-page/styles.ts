import * as stylex from '@stylexjs/stylex'

export const moduleStyles = stylex.create({
  workspaceGrid: {
    gridTemplateColumns: {
      default: 'minmax(17rem, 21rem) minmax(0, 1fr)',
      '@media (max-width: 60rem)': '1fr',
    },
    alignItems: 'start',
  },
  sidebarScroll: {
    maxHeight: 'min(72dvh, 44rem)',
    overflowY: 'auto',
  },
  dialogScroll: {
    maxHeight: 'min(64dvh, 36rem)',
  },
})
