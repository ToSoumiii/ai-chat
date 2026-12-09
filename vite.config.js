import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      // 业务后端：注册/登录/会话/消息 + 对话转发（Token 在后端 .env）
      '/api': {
        target: 'http://127.0.0.1:5000',
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('error', (err) => console.error('[api proxy error]', err.message))
        }
      }
    }
  }
})
