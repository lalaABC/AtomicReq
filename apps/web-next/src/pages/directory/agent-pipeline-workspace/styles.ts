import { colorVars, radiusVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

export const styles = stylex.create({
  split: {
    alignItems: 'flex-start',
    width: '100%',
    '@media (max-width: 960px)': {
      flexDirection: 'column',
    },
  },
  sidebar: {
    width: '18.5rem',
    flexShrink: 0,
    '@media (max-width: 960px)': {
      width: '100%',
    },
  },
  detail: {
    flex: 1,
    minWidth: 0,
    width: '100%',
  },
  navItemSelected: {
    backgroundColor: colorVars['--color-background-surface'],
    borderRadius: radiusVars['--radius-element'],
    fontWeight: 600,
  },
  skillRowSelected: {
    backgroundColor: colorVars['--color-background-surface'],
    borderRadius: radiusVars['--radius-element'],
  },
})
