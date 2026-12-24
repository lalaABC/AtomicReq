import * as stylex from '@stylexjs/stylex'

export const reviewStyles = stylex.create({
  workbenchGrid: {
    gridTemplateColumns: {
      default: 'minmax(16.5rem, 20rem) minmax(0, 1fr)',
      '@media (max-width: 60rem)': '1fr',
    },
    alignItems: 'start',
  },
  queueScroll: {
    maxHeight: 'min(74dvh, 46rem)',
    overflowY: 'auto',
  },
  queueRowActive: {
    backgroundColor: 'var(--color-background-muted)',
  },
})
