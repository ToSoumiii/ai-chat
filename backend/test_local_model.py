"""本地模型接入自测：用假响应对象代替 VM 里的 Ollama（不占端口，纯离线）"""
import json
import sys

import routes_chat
from app import create_app
from config_store import set_config
from models import Conversation, Message, SystemConfig, User, db
from werkzeug.security import generate_password_hash

received = []      # 记录假上游收到的请求体，用来验证 system 提示词与多轮历史


class FakeUpstream:
    """模拟 requests 的流式响应对象"""

    def __init__(self, pieces):
        self.status_code = 200
        self._chunks = []
        for p in pieces:
            evt = {'choices': [{'delta': {'content': p}}]}
            self._chunks.append(
                f'data: {json.dumps(evt, ensure_ascii=False)}\n\n'.encode())
        self._chunks.append(b'data: [DONE]\n\n')
        self.text = ''

    def iter_content(self, chunk_size=512):
        for c in self._chunks:
            yield c

    def close(self):
        pass


def fake_post(url, headers=None, json=None, stream=False, timeout=None):
    received.append({'url': url, 'body': json, 'headers': headers})
    return FakeUpstream(['根据', '参考资料', '：鸿蒙', '系统', '2019 年发布。'])


routes_chat.requests.post = fake_post

app = create_app()
c = app.test_client()
ok = True


def check(name, cond, detail=''):
    global ok
    ok &= bool(cond)
    print(f"{'✅' if cond else '❌'} {name} {detail}")


# ── 准备账号 + 会话 ──
with app.app_context():
    u = User.query.filter_by(username='localtest').first()
    if not u:
        u = User(username='localtest',
                 password_hash=generate_password_hash('test12345'))
        db.session.add(u)
        db.session.commit()
    uid = u.id
    conv = Conversation(user_id=uid, title='新对话', coze_session_id='local-test')
    db.session.add(conv)
    db.session.commit()
    conv_id = conv.id
    set_config('MODEL_PROVIDER', 'local')
    set_config('LOCAL_API_BASE', 'http://192.168.10.5:11434/v1')
    set_config('LOCAL_MODEL', 'qwen2.5:7b')
    set_config('CHAT_RETRIES', '0')

from auth import make_token
H = {'Authorization': f'Bearer {make_token(uid)}'}

print('== 1. 本地模型流式对话 ==')
r = c.post('/api/chat', headers=H, json={'conversationId': conv_id,
                                         'text': '鸿蒙系统什么时候发布的'})
raw = r.get_data(as_text=True)
check('返回 SSE', 'text/event-stream' in r.headers.get('Content-Type', ''))
n_ans = raw.count('"type": "answer"')
check('含 answer 增量', n_ans == 5, f'事件数 {n_ans}')
check('含 message_end', '"message_end"' in raw)
assembled = ''.join(
    json.loads(l[5:])['content'].get('answer', '')
    for l in raw.split('\n') if l.startswith('data:') and '"answer"' in l)
check('文本正确拼接', assembled == '根据参考资料：鸿蒙系统2019 年发布。', assembled)

print('\n== 2. 发给本地模型的请求体 ==')
last = received[-1]
check('地址为 /v1/chat/completions', last['url'].endswith('/v1/chat/completions'), last['url'])
msgs = last['body']['messages']
check('首条为 system 角色', msgs[0]['role'] == 'system')
check('system 含锁定规则', '只能依据' in msgs[0]['content'])
check('用户消息含资料块', '参考资料' in msgs[-1]['content'])
check('model 名称正确', last['body']['model'] == 'qwen2.5:7b')

print('\n== 3. 落库校验 ==')
with app.app_context():
    msgs_db = (Message.query.filter_by(conversation_id=conv_id)
               .order_by(Message.id).all())
    check('用户消息已存', any(m.role == 'user' and '鸿蒙' in m.content for m in msgs_db))
    check('AI 回复已存', any(m.role == 'assistant' and '鸿蒙系统' in m.content
                              for m in msgs_db), f'共 {len(msgs_db)} 条')
    check('耗时字段已记录', all(m.time_cost is not None for m in msgs_db
                                 if m.role == 'assistant'))

print('\n== 4. 第二轮带历史上下文 ==')
c.post('/api/chat', headers=H, json={'conversationId': conv_id, 'text': '它是什么系统'})
msgs = received[-1]['body']['messages']
roles = [m['role'] for m in msgs]
check('携带了历史消息', len(msgs) >= 4, f'消息数 {len(msgs)}：{roles}')
check('结尾是本次提问', roles[-1] == 'user' and '它是什么系统' in msgs[-1]['content'])

print('\n== 5. 上游不可达时报错清晰 ==')
routes_chat.requests.post = lambda *a, **k: (_ for _ in ()).throw(
    __import__('requests').RequestException('Connection refused'))
r = c.post('/api/chat', headers=H, json={'conversationId': conv_id, 'text': '测试不可达'})
check('返回 502 错误提示', r.json['code'] == 502 and '本地模型调用失败' in r.json['msg'],
      r.json['msg'][:70])

print('\n== 6. 未配置时给出引导 ==')
with app.app_context():
    set_config('LOCAL_MODEL', '')
r = c.post('/api/chat', headers=H, json={'conversationId': conv_id, 'text': 'x'})
check('提示去后台配置', r.json['code'] == 500 and 'LOCAL_API_BASE' in r.json['msg'],
      r.json['msg'][:50])

# ── 还原配置（回到扣子）并清理 ──
with app.app_context():
    for k in ('MODEL_PROVIDER', 'LOCAL_API_BASE', 'LOCAL_MODEL'):
        row = db.session.get(SystemConfig, k)
        if row:
            db.session.delete(row)
    set_config('CHAT_RETRIES', '1')
    conv = db.session.get(Conversation, conv_id)
    if conv:
        db.session.delete(conv)
    u = User.query.filter_by(username='localtest').first()
    if u:
        db.session.delete(u)
    db.session.commit()
print('\n已还原配置并清理测试数据')

print('\n' + ('🎉 全部通过' if ok else '💥 存在失败项'))
sys.exit(0 if ok else 1)
