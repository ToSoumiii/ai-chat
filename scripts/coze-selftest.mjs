/**
 * 扣子编程项目 · 智能体接口连通性自检（绕过前端直接验证）
 *
 * 用法（项目根目录）：
 *   node scripts/coze-selftest.mjs <API_TOKEN> <PROJECT_ID> ["你好"] [部署域名]
 *
 * 例：
 *   node scripts/coze-selftest.mjs eyJhbGci...... 7000000000000000000 "你好" your-agent.coze.site
 *
 * 判断标准：
 *   ✅ 打印出 answer 文本        => 接口通，问题在前端
 *   ❌ HTTP 401/403             => Token 无效（必须用部署页「API Token」，不是 pat_ 个人令牌）
 *   ❌ HTTP 404                 => 域名错，或项目未部署 / 已下线
 *   ❌ 有事件但 answer 为空      => 智能体没返回文本，去部署页看运行记录
 */

const [token, projectId, question = '你好', site = 'your-agent.coze.site'] = process.argv.slice(2)

if (!token || !projectId) {
  console.error('用法: node scripts/coze-selftest.mjs <API_TOKEN> <PROJECT_ID> ["你好"] [部署域名]')
  process.exit(1)
}

const url = `https://${site}/stream_run`
const sessionId = `selftest-${Date.now()}`

console.log('[1/2] 发起流式请求 …')
console.log('      URL        =', url)
console.log('      project_id =', projectId)
console.log('      session_id =', sessionId)

const res = await fetch(url, {
  method: 'POST',
  headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
  body: JSON.stringify({
    content: { query: { prompt: [{ type: 'text', content: { text: question } }] } },
    type: 'query',
    session_id: sessionId,
    project_id: Number(projectId)
  })
})

console.log('      HTTP', res.status, res.headers.get('content-type') || '')

if (!res.ok) {
  const raw = await res.text().catch(() => '')
  console.error('\n❌ 失败:', raw.slice(0, 400))
  if (res.status === 401 || res.status === 403) {
    console.error('   → Token 无效：必须用部署页「管理 API Token」生成的令牌（ey 开头），不能用 pat_ 个人访问令牌')
  }
  if (res.status === 404) {
    console.error('   → 域名不对，或项目未部署/已下线')
  }
  process.exit(1)
}

console.log('[2/2] 读取事件流 …')

const reader = res.body.getReader()
const decoder = new TextDecoder()
let buffer = ''
let answer = ''
let thinking = ''
let endInfo = null
const counts = {}

while (true) {
  const { done, value } = await reader.read()
  if (done) break
  buffer += decoder.decode(value, { stream: true })
  const blocks = buffer.split('\n\n')
  buffer = blocks.pop() ?? ''
  for (const block of blocks) {
    const line = block.split('\n').find((l) => l.startsWith('data:'))
    if (!line) continue
    let evt
    try {
      evt = JSON.parse(line.slice(5).trim())
    } catch {
      continue
    }
    counts[evt.type] = (counts[evt.type] || 0) + 1
    const c = evt.content || {}
    if (evt.type === 'answer' && c.answer) answer += c.answer
    if (evt.type === 'thinking' && c.thinking) thinking += c.thinking
    if (evt.type === 'message_end') endInfo = c.message_end
    if (c.error) console.error('      [error]', JSON.stringify(c.error))
  }
}

console.log('      事件统计:', counts)
if (endInfo) console.log('      耗时:', endInfo.time_cost_ms, 'ms')

if (thinking) {
  console.log('\n--- 思考过程（前 200 字）---')
  console.log(thinking.slice(0, 200))
}

if (answer.trim()) {
  console.log('\n--- AI 回复 ---')
  console.log(answer.trim())
  console.log('\n✅ 接口正常，把 Token 填进页面「参数配置」即可使用')
} else {
  console.log('\n❌ 没有取到 answer 文本：智能体未返回内容，去部署页「运行记录」查看本轮执行情况')
  process.exit(1)
}
