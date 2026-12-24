import { colorVars } from '@astryxdesign/core/theme/tokens.stylex'
import * as stylex from '@stylexjs/stylex'

export const agentStyles = stylex.create({
  preserveUserText: {
    whiteSpace: 'pre-wrap',
  },
  composerInputMinHeight: {
    minHeight: '44px',
  },
  emptySendButton: {
    backgroundColor: colorVars['--color-neutral'],
    color: colorVars['--color-icon-secondary'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    opacity: 1,
  },
})
