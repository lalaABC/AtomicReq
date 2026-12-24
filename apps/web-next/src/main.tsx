import { InternationalizationProvider } from '@astryxdesign/core/i18n'
import { LayerProvider } from '@astryxdesign/core/Layer'
import zhCN from '@astryxdesign/core/locales/zh-CN.json'
import { Theme } from '@astryxdesign/core/theme'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { defaultThemeSlug, themes } from './astryx-themes'
import { ErrorBoundary } from './shared/errors/ErrorBoundary'
import { projectsHref } from './shell/router'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <InternationalizationProvider locale="zh-CN" messages={{ 'zh-CN': zhCN }}>
      <QueryClientProvider client={queryClient}>
        <Theme theme={themes[defaultThemeSlug]} mode="light">
          <LayerProvider
            toast={{ position: 'bottomEnd', maxVisible: 3 }}
            inset={{ blockStart: 48, blockEnd: 16 }}
          >
            <ErrorBoundary scope="app" safeHref={projectsHref()}>
              <App />
            </ErrorBoundary>
          </LayerProvider>
        </Theme>
      </QueryClientProvider>
    </InternationalizationProvider>
  </StrictMode>,
)
