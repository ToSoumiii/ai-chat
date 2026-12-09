/**
 * 后端接口封装 —— 所有请求带 JWT，统一解析 {code, msg, data}
 * Token 存 localStorage；对话走 /api/chat 流式（Coze 凭证由后端保管）
 */

const BASE = '/api'
const TOKEN_KEY = 'auth_token'
const NAME_KEY = 'auth_name'

export class ApiError extends Error {
  constructor(message, code) {
    super(message)
    this.name = 'ApiError'
    this.code = code
  }
}

export const getToken = () => localStorage.getItem(TOKEN_KEY) || ''
export const getUserName = () => localStorage.getItem(NAME_KEY) || ''
export const getUserRole = () => localStorage.getItem('auth_role') || 'user'
export const setAuth = (token, name, role = 'user') => {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(NAME_KEY, name)
  localStorage.setItem('auth_role', role)
}
export const clearAuth = () => {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(NAME_KEY)
  localStorage.removeItem('auth_role')
}

async function request(path, { method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body)
    })
  } catch (err) {
    throw new ApiError('无法连接服务器，请确认后端已启动（python backend/app.py）')
  }

  let data
  try {
    data = await res.json()
  } catch {
    throw new ApiError(`服务器返回异常（HTTP ${res.status}）`, res.status)
  }
  if (data.code === 401) {
    clearAuth()
    throw new ApiError(data.msg || '登录已过期', 401)
  }
  if (data.code !== 0) throw new ApiError(data.msg || `请求失败（${data.code}）`, data.code)
  return data.data
}

// ── 认证 ──
export const register = (username, password) =>
  request('/auth/register', { method: 'POST', body: { username, password } })
export const login = (username, password) =>
  request('/auth/login', { method: 'POST', body: { username, password } })
export const changePassword = (oldPassword, newPassword) =>
  request('/auth/password', { method: 'PUT', body: { oldPassword, newPassword } })

// ── 知识库 ──
export async function uploadKbDoc(file) {
  const fd = new FormData()
  fd.append('file', file)
  let res
  try {
    res = await fetch(`${BASE}/kb/upload`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${getToken()}` },
      body: fd
    })
  } catch {
    throw new ApiError('无法连接服务器，请确认后端已启动')
  }
  const data = await res.json().catch(() => { throw new ApiError(`服务器返回异常（HTTP ${res.status}）`) })
  if (data.code !== 0) throw new ApiError(data.msg || '上传失败', data.code)
  return data.data
}
export const listKbDocs = () => request('/kb/documents')
export const deleteKbDoc = (id) => request(`/kb/documents/${id}`, { method: 'DELETE' })
export const searchKb = (q) => request(`/kb/search?q=${encodeURIComponent(q)}`)

// ── 管理后台 ──
export const getAdminUsers = () => request('/admin/users')
export const toggleAdminUser = (id) => request(`/admin/users/${id}/toggle`, { method: 'PUT' })
export const deleteAdminUser = (id) => request(`/admin/users/${id}`, { method: 'DELETE' })
export const getAdminConfig = () => request('/admin/config')
export const putAdminConfig = (cfg) => request('/admin/config', { method: 'PUT', body: cfg })
export const getAdminStats = () => request('/admin/stats')
export const getAdminUserMessages = (id) => request(`/admin/users/${id}/messages`)
export const getAdminRetrievalLogs = () => request('/admin/retrieval-logs')

// ── 用户个人模型配置 ──
export const getMyModelConfig = () => request('/me/model-config')
export const putMyModelConfig = (cfg) => request('/me/model-config', { method: 'PUT', body: cfg })

// ── 会话 ──
export const listConversations = () => request('/conversations')
export const createConversation = (title = '') =>
  request('/conversations', { method: 'POST', body: { title } })
export const renameConversation = (id, title) =>
  request(`/conversations/${id}`, { method: 'PUT', body: { title } })
export const deleteConversation = (id) =>
  request(`/conversations/${id}`, { method: 'DELETE' })
export const clearConversation = (id) =>
  request(`/conversations/${id}/clear`, { method: 'POST' })
export const listMessages = (id) => request(`/conversations/${id}/messages`)
export const deleteMessage = (id) => request(`/messages/${id}`, { method: 'DELETE' })

/**
 * 流式对话：/api/chat 返回的 SSE 与 Coze 原生格式一致（后端原样转发），
 * 解析逻辑与直连版相同，但无需任何 Token
 */
export async function chatStream({
  conversationId,
  text,
  modelSource = 'platform',
  onDelta,
  onStatus,
  signal,
  timeout = 180000
}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(new Error('timeout')), timeout)
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener('abort', () => controller.abort(), { once: true })
  }

  onStatus?.('正在连接服务器…')

  let res
  try {
    res = await fetch(`${BASE}/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${getToken()}`
      },
      body: JSON.stringify({ conversationId, text, modelSource }),
      signal: controller.signal
    })
  } catch (err) {
    clearTimeout(timer)
    if (controller.signal.reason?.message === 'timeout') {
      throw new ApiError(`请求超时（${Math.round(timeout / 1000)} 秒）`)
    }
    throw new ApiError('无法连接服务器，请确认后端已启动')
  }
  clearTimeout(timer)

  // 后端出错时返回 JSON 而不是 SSE
  const ctype = res.headers.get('Content-Type') || ''
  if (!res.ok || ctype.includes('application/json')) {
    let msg = `服务器错误（HTTP ${res.status}）`
    try { msg = (await res.json()).msg || msg } catch { /* ignore */ }
    throw new ApiError(msg, res.status)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let content = ''
  let timeCost = 0
  let finished = false

  onStatus?.('AI 正在回复…')

  try {
    while (!finished) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      const blocks = buffer.split('\n\n')
      buffer = blocks.pop() ?? ''

      for (const block of blocks) {
        const dataLine = block.split('\n').find((l) => l.startsWith('data:'))
        if (!dataLine) continue
        let evt
        try {
          evt = JSON.parse(dataLine.slice(5).trim())
        } catch {
          continue
        }
        const c = evt.content || {}
        if (c.error) {
          throw new ApiError(`智能体执行出错：${c.error.message || JSON.stringify(c.error)}`)
        }
        if (evt.type === 'answer' && c.answer) {
          content += c.answer
          onDelta?.(c.answer)
        } else if (evt.type === 'message_end') {
          timeCost = c.message_end?.time_cost_ms || 0
          finished = true
          break
        }
      }
    }
  } catch (err) {
    if (err.name === 'AbortError') throw new ApiError('已取消本次请求')
    if (err instanceof ApiError) throw err
    throw new ApiError(`读取回复失败：${err.message}`)
  } finally {
    try { await reader.cancel() } catch { /* ignore */ }
  }

  return { content, timeCost }
}
