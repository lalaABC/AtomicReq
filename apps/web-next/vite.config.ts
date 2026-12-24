import { createRequire } from 'node:module'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin, type ProxyOptions } from 'vite'

// @stylexjs/unplugin 是 CJS 包；NodeNext 下 default 导入被类型化成命名空间，
// 用 createRequire 取真正的函数。
const require = createRequire(import.meta.url)
const stylex = (
  require('@stylexjs/unplugin/vite') as {
    default: (options?: Record<string, unknown>) => Plugin
  }
).default

// Astryx 自己的组件是预编译的；这个插件只编译我们源码里的 stylex.create
// （页面模板可能带 StyleX）。stylex 必须先于 react 执行。
const apiTarget = process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'

// 后端按 Host 生成原型页面的 CSP 白名单。dev proxy 默认 changeOrigin 会把 Host 改写成
// 后端端口，浏览器实际访问的前端端口就对不上白名单（echarts/annotate 等被 CSP 拦掉），
// 所以显式把浏览器访问的 host 转发给后端。
const apiProxy: ProxyOptions = {
  target: apiTarget,
  configure: (proxy) => {
    proxy.on('proxyReq', (proxyReq, req) => {
      if (req.headers.host)
        proxyReq.setHeader('X-Forwarded-Host', req.headers.host)
      proxyReq.setHeader('X-Forwarded-Proto', 'http')
    })
  },
}

export default defineConfig({
  plugins: [stylex({ classNamePrefix: 'aq-' }), react()],
  server: {
    port: 5180,
    proxy: {
      '/api': apiProxy,
      '/prototype-viewer': apiProxy,
      '/prototype-admin': apiProxy,
      '/prototype-mobile': apiProxy,
      '/prototype-files': apiProxy,
      '/static': apiProxy,
      '/admin-shell-assets': apiProxy,
    },
  },
})
