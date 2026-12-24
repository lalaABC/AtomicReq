import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

export const closureStyles = stylex.create({
  summaryCard: {
    backgroundColor: colorVars['--color-background-muted'],
    borderRadius: radiusVars['--radius-container'],
    padding: 'var(--spacing-3)',
  },
  progressTrack: {
    width: '100%',
    height: '6px',
    borderRadius: radiusVars['--radius-full'],
    backgroundColor: colorVars['--color-neutral'],
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    borderRadius: radiusVars['--radius-full'],
    backgroundColor: colorVars['--color-accent'],
    transition: 'width 220ms ease',
  },
  progressFillDone: {
    backgroundColor: colorVars['--color-success'],
  },
  activeIssueCard: {
    backgroundColor: colorVars['--color-background-muted'],
    borderRadius: radiusVars['--radius-container'],
    padding: 'var(--spacing-3)',
  },
  compactIssueCard: {
    backgroundColor: 'transparent',
    borderRadius: radiusVars['--radius-element'],
    paddingInline: 'var(--spacing-2)',
    paddingBlock: 'var(--spacing-2)',
  },
  fixedIssueCard: {
    backgroundColor: 'transparent',
    borderRadius: radiusVars['--radius-element'],
    paddingInline: 'var(--spacing-2)',
    paddingBlock: 'var(--spacing-2)',
  },
  optionCard: {
    backgroundColor: colorVars['--color-background-muted'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: {
      default: colorVars['--color-border'],
      ':hover': colorVars['--color-accent'],
    },
    borderRadius: radiusVars['--radius-container'],
    paddingInline: 'var(--spacing-3)',
    paddingBlock: 'var(--spacing-2)',
    transition: 'border-color 140ms ease',
  },
  optionCardPrimary: {
    borderColor: {
      default: colorVars['--color-border-emphasized'],
      ':hover': colorVars['--color-accent'],
    },
  },
  batchPanel: {
    backgroundColor: colorVars['--color-background-muted'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-accent'],
    borderRadius: radiusVars['--radius-container'],
    padding: 'var(--spacing-3)',
  },
})
