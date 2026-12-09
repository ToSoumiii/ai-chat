"""后端接口自测：注册/登录/隔离/对话（不需要前端参与）"""
import json
import sys

import requests

BASE = 'http://127.0.0.1:5000'
s = requests.Session()
s.trust_env = False  # 绕开本机代理


def j(r):
    print(f'  HTTP {r.status_code}: {json.dumps(r.json(), ensure_ascii=False)[:120]}')
    return r.json()


ok = True

print('== 1. 注册 alice ==')
j(s.post(f'{BASE}/api/auth/register', json={'username': 'alice', 'password': 'abc12345'}))

print('== 2. 重复注册（应报占用）==')
j(s.post(f'{BASE}/api/auth/register', json={'username': 'alice', 'password': 'abc12345'}))

print('== 3. 密码错误（应报错）==')
j(s.post(f'{BASE}/api/auth/login', json={'username': 'alice', 'password': 'wrong'}))

print('== 4. 注册并登录 bob ==')
s.post(f'{BASE}/api/auth/register', json={'username': 'bob', 'password': 'xyz98765'})
tok_b = j(s.post(f'{BASE}/api/auth/login', json={'username': 'bob', 'password': 'xyz98765'}))['data']['token']

print('== 5. alice 登录 ==')
tok_a = j(s.post(f'{BASE}/api/auth/login', json={'username': 'alice', 'password': 'abc12345'}))['data']['token']

ha = {'Authorization': f'Bearer {tok_a}'}
hb = {'Authorization': f'Bearer {tok_b}'}

print('== 6. alice 建会话 ==')
conv = j(s.post(f'{BASE}/api/conversations', headers=ha, json={}))['data']
conv_id = conv['id']

print('== 7. bob 直接访问 alice 的会话（应 403）==')
r = s.get(f'{BASE}/api/conversations/{conv_id}/messages', headers=hb)
print(f'  HTTP {r.status_code}: {r.json()["msg"]}')
ok &= r.json().get('code') == 403

print('== 8. bob 删除 alice 的会话（应 403）==')
r = s.delete(f'{BASE}/api/conversations/{conv_id}', headers=hb)
print(f'  HTTP {r.status_code}: {r.json()["msg"]}')
ok &= r.json().get('code') == 403

print('== 9. bob 的会话列表（应为空）==')
d = j(s.get(f'{BASE}/api/conversations', headers=hb))
ok &= d['data'] == []

print('== 10. 无凭证访问（应 401）==')
r = s.get(f'{BASE}/api/conversations')
print(f'  HTTP {r.status_code}: {r.json()["msg"]}')
ok &= r.json().get('code') == 401

print('== 11. alice 真实对话一轮（流式，截前 200 字）==')
buf = ''
with s.post(f'{BASE}/api/chat', headers=ha,
            json={'conversationId': conv_id, 'text': '用一句话介绍你自己'},
            stream=True, timeout=120) as r:
    print(f'  HTTP {r.status_code} {r.headers.get("Content-Type")}')
    for chunk in r.iter_content(chunk_size=256):
        buf += chunk.decode('utf-8', 'replace')
print('  收到字节:', len(buf))

print('== 12. 消息落库检查（应 2 条）==')
msgs = j(s.get(f'{BASE}/api/conversations/{conv_id}/messages', headers=ha))['data']
print(f'  共 {len(msgs)} 条')
for m in msgs:
    print(f'  [{m["role"]}] {m["content"][:60]}…  耗时{m["timeCost"]}ms')
ok &= len(msgs) == 2 and msgs[1]['role'] == 'assistant'

print('== 13. 多轮上下文（同会话追问）==')
with s.post(f'{BASE}/api/chat', headers=ha,
            json={'conversationId': conv_id, 'text': '我上一句问了什么？一句话回答'},
            stream=True, timeout=120) as r:
    pass
msgs = s.get(f'{BASE}/api/conversations/{conv_id}/messages', headers=ha).json()['data']
print('  AI:', msgs[-1]['content'][:80])

print()
print('✅ 全部通过' if ok else '❌ 有断言失败')
sys.exit(0 if ok else 1)
