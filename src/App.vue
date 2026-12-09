<template>
  <div class="app-container">
    <!-- 认证页：登录 / 注册 -->
    <div v-if="!isLogin" class="login-wrap">
      <div class="bg-blob blob-1"></div>
      <div class="bg-blob blob-2"></div>
      <div class="bg-blob blob-3"></div>
      <div class="login-card">
        <div class="brand">
          <div class="brand-logo"><el-icon :size="26"><Service /></el-icon></div>
          <h2>AI 智能对话助手</h2>
          <p class="brand-sub">基于 Coze 大模型平台的智能问答系统</p>
        </div>
        <div class="auth-tabs">
          <span :class="{active: authMode==='login'}" @click="authMode='login'">登录</span>
          <span :class="{active: authMode==='register'}" @click="authMode='register'">注册</span>
        </div>
        <el-input v-model="authName" placeholder="用户名（2~20 个字符）" class="mb-3" @keyup.enter="submitAuth"/>
        <el-input v-model="authPwd" placeholder="密码（至少 6 位）" type="password" show-password class="mb-3" @keyup.enter="submitAuth"/>
        <el-input
          v-if="authMode==='register'"
          v-model="authPwd2" placeholder="请再次输入密码" type="password" show-password
          class="mb-3" @keyup.enter="submitAuth"
        />
        <el-button type="primary" class="auth-btn" :loading="authLoading" @click="submitAuth">
          {{ authMode === 'login' ? '登 录' : '注 册 并 登 录' }}
        </el-button>
        <div class="feature-row">
          <div class="feature"><el-icon><ChatDotRound /></el-icon><span>流式回复</span></div>
          <div class="feature"><el-icon><Lock /></el-icon><span>账号隔离</span></div>
          <div class="feature"><el-icon><Collection /></el-icon><span>历史持久化</span></div>
        </div>
        <div class="auth-foot">毕业设计作品 · Vue3 + Flask + Coze API</div>
      </div>
    </div>

    <!-- 主界面 -->
    <div v-else class="main-wrap">
      <!-- 侧边栏 -->
      <div class="sidebar">
        <div class="side-top">
          <h3 class="side-title">AI助手</h3>
          <el-button type="primary" class="new-chat-btn" @click="newChat">+ 新建对话</el-button>
          <div class="chat-list">
            <div
              v-for="item in filteredSessions"
              :key="item.id"
              class="chat-item"
              :class="{active: currentChatId === item.id}"
              @click="switchChat(item.id)"
            >
              <span class="chat-item-title">{{ item.title }}</span>
              <el-icon class="del-chat" @click.stop="delChat(item.id)"><Close /></el-icon>
            </div>
            <div v-if="!filteredSessions.length" class="empty-tip">没有匹配的对话</div>
          </div>
        </div>
        <div class="side-bottom">
          <div class="user-name">👤 {{ currentUserName }}<span v-if="isAdmin" class="role-tag">管理员</span></div>
          <el-button class="side-btn" @click="openKb">📚 知识库</el-button>
          <el-button class="side-btn" @click="openModelCfg">🤖 模型设置</el-button>
          <el-button v-if="isAdmin" class="side-btn" @click="openAdmin">⚙ 管理后台</el-button>
          <el-button class="side-btn" @click="openProfile">🔑 个人中心</el-button>
          <el-button type="danger" class="side-btn" @click="handleLogout">退出登录</el-button>
        </div>
      </div>

      <!-- 对话区域 -->
      <div class="chat-main">
        <div class="chat-blob cb-1"></div>
        <div class="chat-blob cb-2"></div>
        <!-- 移动端：点击遮罩关闭侧栏 -->
        <div v-if="sidebarOpen" class="drawer-mask" @click="sidebarOpen=false"></div>
        <div class="chat-header">
          <el-icon class="menu-btn" @click="sidebarOpen = true"><Menu /></el-icon>
          <el-icon class="header-icon"><CircleCheckFilled /></el-icon>
          <span class="chat-title">智能对话助手</span>
          <el-tag class="model-tag" size="small" :type="myModelSource === 'custom' ? 'warning' : 'info'">
            {{ modelSourceLabel }}
          </el-tag>
          <el-input v-model="searchKey" size="small" placeholder="搜索对话" class="search-input" clearable/>
          <div class="header-btns">
            <el-button size="small" @click="exportChat">导出</el-button>
            <el-button size="small" type="danger" @click="clearChat">清空</el-button>
          </div>
        </div>
        <div class="msg-container" ref="msgScroll">
          <div v-if="!msgList.length" class="empty-chat">
            <p>开始你的第一次对话吧</p>
            <p class="empty-sub">输入问题后回车发送，AI 将流式回复</p>
          </div>
          <div v-for="item in msgList" :key="item.id" class="msg-row" :class="item.role">
            <div class="avatar">
              <el-icon><User v-if="item.role==='user'" /><Service v-else /></el-icon>
            </div>
            <div class="msg-box">
              <div v-if="item.role === 'user'" class="msg-text">{{ item.content }}</div>
              <div v-else class="msg-text">
                <span v-if="item.loading && !item.content" class="thinking">AI思考中...</span>
                <span v-else v-html="item.htmlContent"></span>
                <span v-if="item.loading && item.content" class="cursor">▍</span>
              </div>
              <div class="msg-op">
                <span class="op-btn" @click="copyMsg(item.content)">复制</span>
                <span class="op-btn red" @click="delMsg(item.id)">删除</span>
                <span
                  v-if="item.role === 'assistant' && !item.loading && item.id === lastAssistantId"
                  class="op-btn"
                  @click="regenerate"
                >重新生成</span>
                <span v-if="item.role === 'assistant' && item.timeCost" class="meta">
                  {{ (item.timeCost / 1000).toFixed(1) }}s · {{ (item.content || '').length }} 字
                </span>
              </div>
            </div>
          </div>
        </div>
        <div class="input-area">
          <el-input
            v-model="sendText"
            placeholder="请输入你的问题，回车发送（Shift+回车换行）"
            @keydown.enter.exact.prevent="sendMsg"
          />
          <el-button v-if="sending" type="danger" @click="stopSend">停止</el-button>
          <el-button v-else type="primary" @click="sendMsg">发送</el-button>
        </div>
      </div>
    </div>

    <!-- 个人中心：修改密码 -->
    <el-dialog v-model="profileVisible" title="个人中心 · 修改密码" width="400px">
      <div class="profile-info">当前账号：<b>{{ currentUserName }}</b></div>
      <el-input v-model="pwdForm.oldPassword" placeholder="原密码" type="password" show-password class="mb-3"/>
      <el-input v-model="pwdForm.newPassword" placeholder="新密码（至少 6 位）" type="password" show-password class="mb-3"/>
      <el-input v-model="pwdForm.confirm" placeholder="确认新密码" type="password" show-password class="mb-3"/>
      <template #footer>
        <el-button @click="profileVisible=false">取消</el-button>
        <el-button type="primary" :loading="pwdLoading" @click="submitPwd">确认修改</el-button>
      </template>
    </el-dialog>

    <!-- 模型设置：平台模型 / 自己的 API -->
    <el-dialog v-model="modelCfgVisible" title="🤖 模型设置" width="480px">
      <p class="tool-desc">
        选择提问时使用的模型来源；选「自己的 API」需为 OpenAI 兼容接口
        （Ollama / vLLM / 各大模型官方接口及中转服务均适用）。
        提问时依旧自动检索知识库并锁定回答范围。
      </p>
      <el-radio-group v-model="modelForm.source" class="mb-3" style="display:block;">
        <el-radio value="platform" style="display:block;margin-bottom:10px;">平台提供的模型（管理员统一配置）</el-radio>
        <el-radio value="custom" style="display:block;">我自己的模型 API</el-radio>
      </el-radio-group>
      <template v-if="modelForm.source === 'custom'">
        <el-input v-model="modelForm.apiBase" placeholder="API 地址，如 http://192.168.1.6:11434/v1" class="mb-3"/>
        <el-input v-model="modelForm.model" placeholder="模型名称，如 qwen2.5:3b / gpt-4o-mini" class="mb-3"/>
        <el-input
          v-model="modelForm.apiKey" type="password" show-password class="mb-3"
          :placeholder="modelHasSavedKey ? 'API Key（已保存，留空表示不修改）' : 'API Key（无鉴权服务如 Ollama 可留空）'"
        />
      </template>
      <template #footer>
        <el-button @click="modelCfgVisible=false">取消</el-button>
        <el-button type="primary" :loading="modelCfgSaving" @click="submitModelCfg">保存</el-button>
      </template>
    </el-dialog>

    <!-- 知识库管理（通用知识库） -->
    <el-dialog v-model="kbVisible" title="📚 通用知识库" width="560px">
      <p class="tool-desc">
        平台共享知识库：仅管理员可上传/删除文档，所有用户提问时系统自动检索最相关的段落，
        并锁定 AI 仅依据知识库内容回答；资料未覆盖的问题将回复「知识库中没有相关内容」。
        支持 .txt / .md / .docx / .doc / .pptx / .ppt / .xlsx / .xls / .pdf，
        以及图片 .png / .jpg / .bmp / .webp（自动 OCR 识别文字，10MB 以内），
        以及音频 .mp3 / .wav / .m4a / .flac / .ogg（自动语音转文字，≤3 分钟，转写需稍候）。
      </p>
      <div class="kb-upload-row" v-if="isAdmin">
        <el-button type="primary" :loading="kbUploading" @click="triggerKbUpload">上传文档</el-button>
        <input ref="fileInput" type="file" accept=".txt,.md,.docx,.doc,.pptx,.ppt,.xlsx,.xls,.pdf,.png,.jpg,.jpeg,.bmp,.webp,.tif,.tiff,.mp3,.wav,.m4a,.flac,.ogg" hidden @change="onKbFile"/>
        <span class="kb-count">共 {{ kbDocs.length }} 个文档</span>
      </div>
      <div class="kb-upload-row" v-else>
        <span class="kb-count">共 {{ kbDocs.length }} 个文档（上传请联系管理员）</span>
      </div>
      <div class="kb-list">
        <div v-for="d in kbDocs" :key="d.id" class="kb-item">
          <div class="kb-item-main">
            <div class="kb-name">📄 {{ d.filename }}</div>
            <div class="kb-meta">{{ d.charCount }} 字 · {{ d.chunkCount }} 块 · {{ d.createdAt }}</div>
          </div>
          <el-button v-if="isAdmin" size="small" type="danger" plain @click="delKbDoc(d)">删除</el-button>
        </div>
        <div v-if="!kbDocs.length" class="kb-empty">知识库还没有文档，等待管理员上传</div>
      </div>
    </el-dialog>

    <!-- 管理后台 -->
    <el-dialog v-model="adminVisible" title="管理后台" width="680px">
      <el-tabs v-model="adminTab" @tab-change="onAdminTab">
        <el-tab-pane label="数据统计" name="stats">
          <div v-if="adminStats" class="stat-grid">
            <div class="stat-card"><div class="stat-num">{{ adminStats.todayUsers }}</div><div class="stat-label">今日新增用户</div></div>
            <div class="stat-card"><div class="stat-num">{{ adminStats.todayConversations }}</div><div class="stat-label">今日新建会话</div></div>
            <div class="stat-card"><div class="stat-num">{{ adminStats.totalUsers }}</div><div class="stat-label">累计用户</div></div>
            <div class="stat-card"><div class="stat-num">{{ adminStats.totalConversations }}</div><div class="stat-label">累计会话</div></div>
            <div class="stat-card"><div class="stat-num">{{ adminStats.totalMessages }}</div><div class="stat-label">累计消息</div></div>
            <div class="stat-card"><div class="stat-num">{{ adminStats.totalDocuments }}</div><div class="stat-label">知识库文档</div></div>
          </div>
          <div v-if="adminStats" class="stat-user-title">各用户提问次数</div>
          <el-table v-if="adminStats" :data="adminStats.userQuestionCounts" size="small" max-height="220">
            <el-table-column prop="username" label="用户名" min-width="120"/>
            <el-table-column prop="role" label="角色" width="90"/>
            <el-table-column prop="questionCount" label="提问次数" width="110" sortable/>
            <el-table-column label="操作" width="110">
              <template #default="{row}">
                <el-button size="small" @click="viewUserHistory(row)">查看历史</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="用户管理" name="users">
          <el-table :data="adminUsers" size="small" max-height="360">
            <el-table-column prop="username" label="用户名" min-width="110"/>
            <el-table-column prop="role" label="角色" width="80"/>
            <el-table-column label="状态" width="80">
              <template #default="{row}">
                <el-tag :type="row.isActive ? 'success' : 'danger'" size="small">
                  {{ row.isActive ? '正常' : '禁用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="createdAt" label="注册时间" min-width="130"/>
            <el-table-column label="操作" width="200">
              <template #default="{row}">
                <el-button size="small" @click="viewUserHistory(row)">历史</el-button>
                <el-button v-if="row.username !== currentUserName" size="small" @click="doToggleUser(row)">
                  {{ row.isActive ? '禁用' : '启用' }}
                </el-button>
                <el-button v-if="row.username !== currentUserName" size="small" type="danger" plain @click="doDeleteUser(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="系统配置" name="config">
          <p class="tool-desc">修改后立即生效，无需重启；Token 留空或保持掩码不变即不更新。</p>
          <div v-for="(item, key) in adminCfg" :key="key" class="cfg-row">
            <div class="cfg-label">{{ item.label }}</div>
            <el-input v-model="item.value" size="small" :placeholder="key"/>
          </div>
          <el-button type="primary" :loading="adminCfgSaving" @click="doSaveCfg">保存配置</el-button>
        </el-tab-pane>
        <el-tab-pane label="检索对照" name="retrieval">
          <p class="tool-desc">
            每次提问时 AI 自动检索知识库，这里可对照「检索命中的内容 ↔ 来源文档 ↔ AI 回答」，
            点击任意一行查看完整对照详情。
          </p>
          <el-table :data="adminRetrievalLogs" size="small" max-height="360" @row-click="viewRetrievalDetail" class="retrieval-table">
            <el-table-column prop="username" label="用户" width="90"/>
            <el-table-column prop="question" label="问题" min-width="150" show-overflow-tooltip/>
            <el-table-column label="命中" width="70">
              <template #default="{row}">{{ row.hits.length }} 块</template>
            </el-table-column>
            <el-table-column prop="modelSource" label="模型来源" width="150" show-overflow-tooltip/>
            <el-table-column prop="createdAt" label="时间" width="150"/>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-dialog>

    <!-- 用户历史消息（管理员） -->
    <el-dialog v-model="historyVisible" :title="`💬 ${historyUser} 的历史消息（最近 100 条）`" width="620px">
      <div v-loading="historyLoading" class="history-list">
        <div v-for="m in historyMsgs" :key="m.id" class="history-item">
          <div class="history-head">
            <el-tag :type="m.role === 'user' ? 'primary' : 'success'" size="small">
              {{ m.role === 'user' ? '提问' : '回答' }}
            </el-tag>
            <span class="history-meta">{{ m.conversationTitle }} · {{ m.createdAt }}</span>
          </div>
          <div class="history-content">{{ m.content }}</div>
        </div>
        <div v-if="!historyLoading && !historyMsgs.length" class="kb-empty">该用户还没有任何消息</div>
      </div>
    </el-dialog>

    <!-- 检索对照详情（管理员） -->
    <el-dialog v-model="retrievalDetailVisible" title="🔍 检索对照详情" width="680px">
      <div v-if="retrievalDetail" class="retrieval-detail">
        <div class="rd-block">
          <div class="rd-label">用户提问</div>
          <div class="rd-content rd-question">{{ retrievalDetail.question }}</div>
        </div>
        <div class="rd-block">
          <div class="rd-label">检索命中的知识库内容（{{ retrievalDetail.hits.length }} 块）</div>
          <div v-for="(h, i) in retrievalDetail.hits" :key="i" class="rd-hit">
            <div class="rd-hit-meta">资料{{ i + 1 }} · 来源文档：{{ h.documentName || '未知' }} · 相关度得分 {{ h.score }}</div>
            <div class="rd-hit-content">{{ h.content }}</div>
          </div>
          <div v-if="!retrievalDetail.hits.length" class="kb-empty">本次检索未命中任何资料</div>
        </div>
        <div class="rd-block">
          <div class="rd-label">
            AI 回答（{{ retrievalDetail.modelSource }} · 耗时 {{ (retrievalDetail.timeCost / 1000).toFixed(1) }}s）
          </div>
          <div class="rd-content rd-answer">{{ retrievalDetail.answer }}</div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { marked } from 'marked'
import { CircleCheckFilled, Close, User, Service, ChatDotRound, Lock, Collection, Menu, FolderOpened, Setting } from '@element-plus/icons-vue'
import {
  ApiError,
  getToken, getUserName, getUserRole, setAuth, clearAuth,
  register, login, changePassword,
  listConversations, createConversation, renameConversation,
  deleteConversation, clearConversation, listMessages, deleteMessage,
  chatStream,
  uploadKbDoc, listKbDocs, deleteKbDoc,
  getAdminUsers, toggleAdminUser, deleteAdminUser,
  getAdminConfig, putAdminConfig, getAdminStats, getAdminUserMessages,
  getAdminRetrievalLogs, getMyModelConfig, putMyModelConfig
} from './api/backend'

// ── 认证 ──
const isLogin = ref(false)
const authMode = ref('login')        // login | register
const authName = ref('')
const authPwd = ref('')
const authPwd2 = ref('')             // 注册时的确认密码
const authLoading = ref(false)
const currentUserName = ref('')
const isAdmin = ref(false)
const sidebarOpen = ref(false)     // 移动端侧栏抽屉开关

onMounted(async () => {
  // 已有 token 时尝试恢复登录态
  if (getToken()) {
    try {
      await listConversations()
      currentUserName.value = getUserName()
      isAdmin.value = getUserRole() === 'admin'
      isLogin.value = true
      await loadSessions()
      await loadModelCfg()
      return
    } catch { /* token 失效，走登录页 */ }
  }
})

const submitAuth = async () => {
  const name = authName.value.trim()
  const pwd = authPwd.value
  if (!name) return ElMessage.warning('请输入用户名')
  if (pwd.length < 6) return ElMessage.warning('密码至少 6 位')
  if (authMode.value === 'register' && pwd !== authPwd2.value) {
    return ElMessage.warning('两次输入的密码不一致')
  }

  authLoading.value = true
  try {
    const fn = authMode.value === 'login' ? login : register
    const data = await fn(name, pwd)
    setAuth(data.token, data.username, data.role)
    currentUserName.value = data.username
    isAdmin.value = data.role === 'admin'
    isLogin.value = true
    ElMessage.success(`欢迎，${data.username}`)
    await loadSessions()
    await loadModelCfg()
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    authLoading.value = false
  }
}

const handleLogout = () => {
  clearAuth()
  isLogin.value = false
  currentUserName.value = ''
  isAdmin.value = false
  chatSessionList.value = []
  msgList.value = []
  currentChatId.value = ''
  myModelSource.value = 'platform'
}

// ── 会话管理（数据全部来自后端）──
const chatSessionList = ref([])
const currentChatId = ref('')
const msgList = ref([])
const searchKey = ref('')

const filteredSessions = computed(() => {
  const k = searchKey.value.trim()
  if (!k) return chatSessionList.value
  return chatSessionList.value.filter(s => s.title.includes(k))
})
const currentSession = () => chatSessionList.value.find(i => i.id === currentChatId.value)

const loadSessions = async () => {
  chatSessionList.value = await listConversations()
  if (chatSessionList.value.length) {
    await switchChat(chatSessionList.value[0].id)
  } else {
    await newChat()
  }
}

const newChat = async () => {
  try {
    const conv = await createConversation()
    chatSessionList.value.unshift(conv)
    await switchChat(conv.id)
  } catch (err) {
    ElMessage.error(err.message)
  }
}

const switchChat = async (id) => {
  if (currentChatId.value === id) return
  currentChatId.value = id
  try {
    const list = await listMessages(id)
    msgList.value = list.map(m => ({
      ...m,
      htmlContent: m.role === 'assistant' ? renderMarkdown(m.content) : ''
    }))
    scrollBottom()
  } catch (err) {
    msgList.value = []
    ElMessage.error(err.message)
  }
}

const delChat = async (id) => {
  try {
    await deleteConversation(id)
    const idx = chatSessionList.value.findIndex(i => i.id === id)
    chatSessionList.value.splice(idx, 1)
    if (currentChatId.value === id) {
      if (chatSessionList.value.length) await switchChat(chatSessionList.value[0].id)
      else await newChat()
    }
    ElMessage.success('会话已删除')
  } catch (err) {
    ElMessage.error(err.message)
  }
}

const clearChat = async () => {
  const s = currentSession()
  if (!s) return
  try {
    const conv = await clearConversation(s.id)
    msgList.value = []
    s.cozeSessionId = conv.cozeSessionId
    ElMessage.success('对话已清空')
  } catch (err) {
    ElMessage.error(err.message)
  }
}

const scrollBottom = () => nextTick(() => {
  if (msgScroll.value) msgScroll.value.scrollTop = msgScroll.value.scrollHeight
})

// ── 消息操作 ──
const lastAssistantId = computed(() => {
  for (let i = msgList.value.length - 1; i >= 0; i--) {
    if (msgList.value[i].role === 'assistant') return msgList.value[i].id
  }
  return null
})
const copyMsg = async (txt) => {
  if (!txt) return ElMessage.warning('这条消息还没有内容')
  await navigator.clipboard.writeText(txt)
  ElMessage.success('复制成功')
}
const delMsg = async (id) => {
  const i = msgList.value.findIndex(m => m.id === id)
  if (i < 0) return
  try {
    await deleteMessage(id)
    msgList.value.splice(i, 1)
  } catch (err) {
    ElMessage.error(err.message)
  }
}

const exportChat = () => {
  if (!msgList.value.length) return ElMessage.warning('当前对话为空')
  const title = currentSession()?.title || '对话'
  const lines = [`# ${title}`, `> 导出时间：${new Date().toLocaleString()}`, '']
  for (const m of msgList.value) {
    lines.push(m.role === 'user' ? '## 我' : '## AI 助手')
    lines.push(m.content || '')
    lines.push('')
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${title.replace(/[\\/:*?"<>|]/g, '_')}.md`
  a.click()
  URL.revokeObjectURL(a.href)
  ElMessage.success('已导出 Markdown')
}

// ── 渲染工具 ──
function escapeHtml(str) {
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}
const renderMarkdown = (txt) => marked.parse(txt || '')

// ── 发送（流式）──
const sendText = ref('')
const msgScroll = ref(null)
const sending = ref(false)
let abortCtl = null
let renderTimer = null

const ask = async (text, { pushUser = true } = {}) => {
  const session = currentSession()
  if (!session) return

  if (pushUser) {
    msgList.value.push({ id: `local-${Date.now()}`, role: 'user', content: text })
    // 首条消息用内容命名会话
    if (/^新对话$/.test(session.title)) {
      const conv = await renameConversation(session.id, text.slice(0, 20)).catch(() => null)
      if (conv) session.title = conv.title
    }
  }

  const aiMsg = { id: `local-${Date.now() + 1}`, role: 'assistant', content: '', htmlContent: '', loading: true, timeCost: 0 }
  msgList.value.push(aiMsg)
  scrollBottom()

  sending.value = true
  abortCtl = new AbortController()

  const scheduleRender = () => {
    if (renderTimer) return
    renderTimer = setTimeout(() => {
      renderTimer = null
      aiMsg.htmlContent = renderMarkdown(aiMsg.content)
      scrollBottom()
    }, 60)
  }

  try {
    const result = await chatStream({
      conversationId: session.id,
      text,
      modelSource: myModelSource.value,
      signal: abortCtl.signal,
      onDelta: (delta) => {
        aiMsg.content += delta
        scheduleRender()
      },
      onStatus: (s) => {
        if (!aiMsg.content) aiMsg.htmlContent = escapeHtml(s)
      }
    })
    aiMsg.loading = false
    aiMsg.content = result.content
    aiMsg.timeCost = result.timeCost
    aiMsg.htmlContent = renderMarkdown(result.content)
  } catch (err) {
    aiMsg.loading = false
    if (!aiMsg.content) {
      aiMsg.content = `请求失败：${err.message}`
      aiMsg.htmlContent = escapeHtml(aiMsg.content)
      ElMessage.error(err.message)
    } else {
      aiMsg.content += `\n\n（回复中断：${err.message}）`
      aiMsg.htmlContent = renderMarkdown(aiMsg.content)
    }
    if (!(err instanceof ApiError)) console.error('[chat]', err)
  } finally {
    sending.value = false
    abortCtl = null
    if (renderTimer) { clearTimeout(renderTimer); renderTimer = null }
  }
}

const sendMsg = async () => {
  if (sending.value) return
  const text = sendText.value.trim()
  if (!text) return ElMessage.warning('请输入内容')
  sendText.value = ''
  await ask(text)
}

const regenerate = async () => {
  if (sending.value) return
  const idx = msgList.value.map(m => m.role).lastIndexOf('assistant')
  if (idx < 0) return
  let userText = ''
  for (let i = idx - 1; i >= 0; i--) {
    if (msgList.value[i].role === 'user') { userText = msgList.value[i].content; break }
  }
  if (!userText) return ElMessage.warning('找不到对应的提问')
  msgList.value.splice(idx, 1)
  await ask(userText, { pushUser: false })
}

const stopSend = () => abortCtl?.abort()

// ── 知识库管理 ──
const kbVisible = ref(false)
const kbDocs = ref([])
const kbUploading = ref(false)
const fileInput = ref(null)

const openKb = async () => {
  kbVisible.value = true
  sidebarOpen.value = false
  try { kbDocs.value = await listKbDocs() } catch (e) { ElMessage.error(e.message) }
}
const triggerKbUpload = () => fileInput.value?.click()
const onKbFile = async (e) => {
  const file = e.target.files[0]
  if (!file) return
  e.target.value = ''
  kbUploading.value = true
  try {
    const doc = await uploadKbDoc(file)
    ElMessage.success(`${doc.filename} 已入库（${doc.chunkCount} 块）`)
    kbDocs.value = await listKbDocs()
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    kbUploading.value = false
  }
}
const delKbDoc = async (doc) => {
  try {
    await deleteKbDoc(doc.id)
    kbDocs.value = kbDocs.value.filter(d => d.id !== doc.id)
    ElMessage.success('文档已删除')
  } catch (err) {
    ElMessage.error(err.message)
  }
}

// ── 管理后台 ──
const adminVisible = ref(false)
const adminTab = ref('stats')
const adminStats = ref(null)
const adminUsers = ref([])
const adminCfg = ref({})
const adminCfgSaving = ref(false)

const openAdmin = async () => {
  adminVisible.value = true
  adminTab.value = 'stats'
  sidebarOpen.value = false
  await loadAdminTab('stats')
}
const loadAdminTab = async (tab) => {
  try {
    if (tab === 'stats') adminStats.value = await getAdminStats()
    else if (tab === 'users') adminUsers.value = await getAdminUsers()
    else if (tab === 'config') adminCfg.value = await getAdminConfig()
    else if (tab === 'retrieval') adminRetrievalLogs.value = await getAdminRetrievalLogs()
  } catch (err) {
    ElMessage.error(err.message)
  }
}
const onAdminTab = (tab) => loadAdminTab(tab)

// ── 检索对照（管理员）──
const adminRetrievalLogs = ref([])
const retrievalDetailVisible = ref(false)
const retrievalDetail = ref(null)

const viewRetrievalDetail = (row) => {
  retrievalDetail.value = row
  retrievalDetailVisible.value = true
}

const doToggleUser = async (u) => {
  try {
    const res = await toggleAdminUser(u.id)
    ElMessage.success(res.msg || '操作成功')
    adminUsers.value = await getAdminUsers()
  } catch (err) { ElMessage.error(err.message) }
}
const doDeleteUser = async (u) => {
  try {
    const res = await deleteAdminUser(u.id)
    ElMessage.success(res.msg || '已删除')
    adminUsers.value = await getAdminUsers()
  } catch (err) { ElMessage.error(err.message) }
}
const doSaveCfg = async () => {
  adminCfgSaving.value = true
  try {
    const body = {}
    for (const [k, v] of Object.entries(adminCfg.value)) {
      body[k] = v.value
    }
    const res = await putAdminConfig(body)
    ElMessage.success(res.msg)
    adminCfg.value = await getAdminConfig()
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    adminCfgSaving.value = false
  }
}

// ── 用户历史消息查看 ──
const historyVisible = ref(false)
const historyLoading = ref(false)
const historyUser = ref('')
const historyMsgs = ref([])

const viewUserHistory = async (u) => {
  historyUser.value = u.username
  historyVisible.value = true
  historyLoading.value = true
  historyMsgs.value = []
  try {
    historyMsgs.value = await getAdminUserMessages(u.id)
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    historyLoading.value = false
  }
}

// ── 模型设置：平台模型 / 自己的 API ──
const modelCfgVisible = ref(false)
const modelCfgSaving = ref(false)
const myModelSource = ref('platform')       // 当前生效的模型来源
const modelHasSavedKey = ref(false)         // 后端是否已保存过 Key（不回显明文）
const modelForm = ref({ source: 'platform', apiBase: '', model: '', apiKey: '' })

const modelSourceLabel = computed(() =>
  myModelSource.value === 'custom' ? '模型：我的 API' : '模型：平台提供')

const loadModelCfg = async () => {
  try {
    const cfg = await getMyModelConfig()
    myModelSource.value = cfg.source || 'platform'
    modelHasSavedKey.value = !!cfg.hasKey
    modelForm.value = {
      source: cfg.source || 'platform',
      apiBase: cfg.apiBase || '',
      model: cfg.model || '',
      apiKey: ''
    }
  } catch { /* 配置读取失败不阻塞聊天，回落到平台模型 */ }
}

const openModelCfg = () => {
  sidebarOpen.value = false
  modelCfgVisible.value = true
  loadModelCfg()
}

const submitModelCfg = async () => {
  const f = modelForm.value
  if (f.source === 'custom') {
    if (!/^https?:\/\/.+/.test(f.apiBase.trim())) {
      return ElMessage.warning('API 地址必须以 http:// 或 https:// 开头')
    }
    if (!f.model.trim()) return ElMessage.warning('请填写模型名称')
  }
  modelCfgSaving.value = true
  try {
    await putMyModelConfig({
      source: f.source,
      apiBase: f.apiBase,
      model: f.model,
      apiKey: f.apiKey       // 留空 = 不修改已保存的 Key
    })
    await loadModelCfg()
    modelCfgVisible.value = false
    ElMessage.success('模型配置已保存')
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    modelCfgSaving.value = false
  }
}

// ── 个人中心：修改密码 ──
const profileVisible = ref(false)
const pwdLoading = ref(false)
const pwdForm = ref({ oldPassword: '', newPassword: '', confirm: '' })

const openProfile = () => {
  pwdForm.value = { oldPassword: '', newPassword: '', confirm: '' }
  profileVisible.value = true
}

const submitPwd = async () => {
  const { oldPassword, newPassword, confirm } = pwdForm.value
  if (!oldPassword) return ElMessage.warning('请输入原密码')
  if (newPassword.length < 6) return ElMessage.warning('新密码至少 6 位')
  if (newPassword !== confirm) return ElMessage.warning('两次输入的新密码不一致')

  pwdLoading.value = true
  try {
    await changePassword(oldPassword, newPassword)
    profileVisible.value = false
    ElMessage.success('密码修改成功，请重新登录')
    handleLogout()   // 改密后强制重新登录，旧 token 立即失效
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    pwdLoading.value = false
  }
}

</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box;}
/* 布局修复：不用 100vw（会因纵向滚动条产生横向滚动），并用 overflow 锁死外层 */
.app-container{width:100%;height:100vh;display:flex;background:#eef2f7;overflow:hidden;}

/* ───────── 登录页：渐变背景 + 浮动光斑 + 毛玻璃卡片 ───────── */
.login-wrap{
  width:100%;display:flex;align-items:center;justify-content:center;position:relative;overflow:hidden;
  background:linear-gradient(135deg,#e0ecff 0%,#eee6ff 45%,#ffe9f3 100%);
}
.bg-blob{position:absolute;border-radius:50%;filter:blur(70px);opacity:.55;pointer-events:none;animation:float 14s ease-in-out infinite;}
.blob-1{width:420px;height:420px;background:#93b8ff;top:-120px;left:-100px;}
.blob-2{width:360px;height:360px;background:#c9a8ff;bottom:-120px;right:-80px;animation-delay:-5s;}
.blob-3{width:260px;height:260px;background:#ffb3cf;top:55%;left:62%;animation-delay:-9s;}
@keyframes float{0%,100%{transform:translateY(0) scale(1);}50%{transform:translateY(-28px) scale(1.06);}}
.login-card{
  position:relative;z-index:1;background:rgba(255,255,255,.72);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);
  padding:34px 36px 22px;border-radius:18px;width:400px;box-shadow:0 12px 40px rgba(80,80,160,.18);
  border:1px solid rgba(255,255,255,.65);
}
.brand{display:flex;flex-direction:column;align-items:center;margin-bottom:18px;}
.brand-logo{
  width:56px;height:56px;border-radius:16px;display:flex;align-items:center;justify-content:center;color:#fff;margin-bottom:12px;
  background:linear-gradient(135deg,#3b82f6,#8b5cf6);box-shadow:0 6px 16px rgba(99,102,241,.4);
}
.login-card h2{text-align:center;color:#1f2937;font-size:22px;letter-spacing:1px;}
.brand-sub{font-size:12px;color:#8b90a0;margin-top:6px;}
.auth-tabs{display:flex;justify-content:center;gap:28px;margin-bottom:18px;}
.auth-tabs span{cursor:pointer;padding:4px 2px;color:#909399;border-bottom:2px solid transparent;transition:color .2s;}
.auth-tabs span.active{color:#2563eb;border-bottom-color:#2563eb;font-weight:bold;}
.auth-btn{width:100%;margin-top:4px;height:40px;font-size:15px;letter-spacing:2px;}
.feature-row{display:flex;justify-content:space-between;margin-top:18px;padding:0 6px;}
.feature{display:flex;align-items:center;gap:5px;font-size:12px;color:#6b7280;background:rgba(255,255,255,.6);border:1px solid rgba(120,130,255,.18);border-radius:20px;padding:5px 12px;}
.feature .el-icon{color:#6366f1;}
.auth-foot{text-align:center;font-size:11px;color:#b0b4c3;margin-top:16px;}
.mb-3{margin-bottom:16px;}
.main-wrap{display:flex;width:100%;height:100%;min-width:0;}
.sidebar{
  width:260px;flex-shrink:0;color:#fff;padding:16px;display:flex;flex-direction:column;justify-content:space-between;min-height:0;
  background:linear-gradient(180deg,#1e293b 0%,#25324a 100%);
}
.side-top{display:flex;flex-direction:column;flex:1;min-height:0;}
.side-title{text-align:center;margin-bottom:16px;flex-shrink:0;}
.new-chat-btn{width:100%;margin-bottom:12px;flex-shrink:0;}
/* 会话列表：唯一需要滚动的区域之一，用细滚动条 */
.chat-list{flex:1;min-height:0;overflow-y:auto;scrollbar-width:thin;scrollbar-color:#475569 transparent;}
.chat-list::-webkit-scrollbar{width:4px;}
.chat-list::-webkit-scrollbar-thumb{background:#475569;border-radius:2px;}
.chat-list::-webkit-scrollbar-track{background:transparent;}
.chat-item{padding:8px 10px;border-radius:6px;margin-bottom:6px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px;}
.chat-item:hover{background:#334155;}
.chat-item.active{background:#2563eb;}
.chat-item-title{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.del-chat{color:#ff8888;cursor:pointer;flex-shrink:0;visibility:hidden;}
.chat-item:hover .del-chat{visibility:visible;}
.empty-tip{color:#94a3b8;font-size:12px;text-align:center;padding:12px 0;}
.side-bottom{margin-top:16px;flex-shrink:0;display:flex;flex-direction:column;gap:8px;}
.user-name{text-align:center;opacity:0.85;margin-bottom:2px;}
.role-tag{font-size:11px;color:#fbbf24;border:1px solid #fbbf2455;border-radius:10px;padding:1px 8px;margin-left:6px;}
/* 覆盖 Element Plus 相邻按钮默认的 margin-left，保证侧栏各按钮左右边缘完全齐平 */
.side-bottom .el-button.side-btn{margin-left:0 !important;width:100%;box-sizing:border-box;}
.chat-main{
  flex:1;display:flex;flex-direction:column;min-width:0;min-height:0;position:relative;overflow:hidden;
  background:linear-gradient(135deg,#eef3ff 0%,#f2edfc 50%,#fdeef5 100%);
}
/* 对话区背景光斑：固定在底层，不随消息滚动 */
.chat-blob{position:absolute;border-radius:50%;filter:blur(80px);opacity:.5;pointer-events:none;z-index:0;animation:float 16s ease-in-out infinite;}
.cb-1{width:380px;height:380px;background:#a5c2ff;top:-140px;right:-100px;}
.cb-2{width:320px;height:320px;background:#d5b5ff;bottom:-140px;left:30%;animation-delay:-8s;}
.chat-header{
  position:relative;z-index:1;
  padding:12px 16px;display:flex;align-items:center;gap:8px;flex-shrink:0;
  background:linear-gradient(90deg,rgba(255,255,255,.85) 0%,rgba(244,246,255,.6) 100%);border-bottom:1px solid #e8ebf4;
}
.menu-btn{display:none;font-size:20px;cursor:pointer;color:#475569;}
.header-icon{color:#2563eb;}
.chat-title{font-weight:bold;white-space:nowrap;}
.search-input{width:180px;margin-left:auto;margin-right:8px;}
.header-btns{display:flex;gap:6px;flex-shrink:0;}
/* 消息区：滚动区域，背景透明以露出底层光斑 */
.msg-container{
  position:relative;z-index:1;
  flex:1;min-height:0;padding:20px 24px;overflow-y:auto;
  background:transparent;
  scrollbar-width:thin;scrollbar-color:#c8cbe0 transparent;
}
.msg-container::-webkit-scrollbar{width:6px;}
.msg-container::-webkit-scrollbar-thumb{background:#d1d5db;border-radius:3px;}
.msg-container::-webkit-scrollbar-track{background:transparent;}
.empty-chat{text-align:center;color:#c0c4cc;padding-top:20vh;}
.empty-chat p:first-child{font-size:16px;}
.empty-sub{font-size:13px;margin-top:6px;}
.msg-row{display:flex;margin-bottom:14px;gap:10px;}
.msg-row.user{flex-direction:row-reverse;}
.avatar{width:36px;height:36px;border-radius:50%;background:#2563eb;color:#fff;display:flex;align-items:center;justify-content:center;flex-shrink:0;}
.msg-row.user .avatar{background:#36d399;}
.msg-box{max-width:70%;min-width:0;}
.msg-text{padding:10px 14px;border-radius:10px;background:#fff;box-shadow:0 1px 4px #00000012;white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere;}
.msg-row.user .msg-text{background:#3b82f6;color:#fff;}
.msg-text :deep(p){margin:0 0 6px;}
.msg-text :deep(pre){background:#f5f5f5;padding:8px;border-radius:6px;overflow-x:auto;}
.msg-text :deep(code){background:#f0f0f0;padding:1px 4px;border-radius:3px;font-size:13px;}
.msg-text :deep(table){border-collapse:collapse;}
.msg-text :deep(th),.msg-text :deep(td){border:1px solid #ddd;padding:4px 8px;}
.thinking{color:#909399;}
.cursor{color:#2563eb;animation:blink 1s infinite;}
@keyframes blink{0%,100%{opacity:1}50%{opacity:0}}
.msg-op{margin-top:4px;font-size:12px;display:flex;align-items:center;gap:10px;}
.op-btn{color:#666;cursor:pointer;}
.op-btn.red{color:#ef4444;}
.meta{color:#b0b3b8;}
.input-area{
  position:relative;z-index:1;
  display:flex;padding:12px 16px;gap:8px;flex-shrink:0;
  background:rgba(255,255,255,.75);backdrop-filter:blur(6px);border-top:1px solid #e8ebf4;
}
.input-area :deep(.el-input){flex:1;}
.profile-info{font-size:13px;color:#606266;margin-bottom:14px;}
.tool-desc{font-size:13px;color:#909399;margin-bottom:10px;line-height:1.6;}
/* 知识库弹窗 */
.kb-upload-row{display:flex;align-items:center;gap:12px;margin-bottom:12px;}
.kb-count{font-size:12px;color:#909399;}
.kb-list{max-height:300px;overflow-y:auto;}
.kb-item{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-radius:8px;background:#f7f8fc;margin-bottom:8px;}
.kb-name{font-size:13px;color:#303133;}
.kb-meta{font-size:12px;color:#909399;margin-top:2px;}
.kb-empty{text-align:center;color:#c0c4cc;font-size:13px;padding:24px 0;}
.stat-user-title{font-size:13px;color:#606266;margin:14px 0 8px;}
.history-list{max-height:420px;overflow-y:auto;}
.history-item{padding:8px 10px;border-radius:8px;background:#f7f8fc;margin-bottom:8px;}
.history-head{display:flex;align-items:center;gap:8px;margin-bottom:4px;}
.history-meta{font-size:12px;color:#909399;}
.history-content{font-size:13px;color:#303133;white-space:pre-wrap;word-break:break-word;}
/* 管理后台 */
.stat-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;}
.stat-card{background:#f7f8fc;border-radius:10px;padding:16px;text-align:center;}
.stat-num{font-size:26px;font-weight:bold;color:#2563eb;}
.stat-label{font-size:12px;color:#909399;margin-top:4px;}
.cfg-row{margin-bottom:12px;}
.cfg-label{font-size:12px;color:#606266;margin-bottom:4px;}
/* 移动端抽屉遮罩 */
.drawer-mask{display:none;}

/* ───────── 多终端自适应：≤768px 切换为移动端布局 ───────── */
@media (max-width: 768px){
  /* 侧栏收为抽屉 */
  .sidebar{
    position:fixed;left:0;top:0;bottom:0;z-index:30;width:240px;
    transform:translateX(-100%);transition:transform .25s ease;box-shadow:4px 0 24px rgba(0,0,0,.25);
  }
  .sidebar.open{transform:translateX(0);}
  .drawer-mask{
    display:block;position:fixed;inset:0;z-index:25;background:rgba(0,0,0,.35);
  }
  .menu-btn{display:block;}
  /* 登录卡片自适应 */
  .login-card{width:min(400px,calc(100vw - 28px));padding:26px 22px 18px;}
  .feature-row{flex-wrap:wrap;gap:8px;justify-content:center;}
  /* 消息气泡加宽 */
  .msg-box{max-width:85%;}
  .msg-container{padding:14px 12px;}
  .input-area{padding:10px 12px;}
  .search-input{width:120px;}
  .chat-title{display:none;}
}
@media (max-width: 480px){
  .stat-grid{grid-template-columns:repeat(2,1fr);}
}
.mb-3{margin-bottom:16px;}

/* ── 模型设置 / 检索对照 ── */
.model-tag{margin-left:10px;cursor:default;}
.retrieval-table :deep(tbody tr){cursor:pointer;}
.retrieval-detail{max-height:55vh;overflow-y:auto;}
.rd-block{margin-bottom:16px;}
.rd-label{font-size:12px;color:#909399;margin-bottom:6px;font-weight:600;}
.rd-content{background:#f5f7fa;border-radius:6px;padding:10px 12px;font-size:13px;line-height:1.6;white-space:pre-wrap;word-break:break-word;}
.rd-question{color:#303133;}
.rd-answer{background:#f0f9eb;}
.rd-hit{background:#f5f7fa;border-radius:6px;padding:8px 12px;margin-bottom:8px;font-size:13px;line-height:1.6;}
.rd-hit-meta{font-size:12px;color:#e6a23c;margin-bottom:4px;}
.rd-hit-content{color:#606266;white-space:pre-wrap;word-break:break-word;}
</style>
