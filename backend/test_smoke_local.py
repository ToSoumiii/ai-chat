"""接口冒烟测试：用户自选模型 API + 检索对照审计
用临时数据库（DATABASE_URI_OVERRIDE），不碰真实 app.db。跑完即可删除本脚本。
"""
import os
import tempfile

os.environ['DATABASE_URI_OVERRIDE'] = 'sqlite:///' + tempfile.mkdtemp().replace('\\', '/') + '/test.db'

import app as appmod          # noqa: E402
from models import User, db   # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

# 种子 admin 的初始密码是启动时随机生成的，这里在临时库里重置为固定值
SMOKE_ADMIN_PWD = 'admin_smoke_pwd'

with appmod.app.app_context():
    db.create_all()
    _admin = User.query.filter_by(username='admin').first()
    if _admin:
        _admin.password_hash = generate_password_hash(SMOKE_ADMIN_PWD)
        db.session.commit()

client = appmod.app.test_client()
ok_count = 0


def check(name, cond, detail=''):
    global ok_count
    mark = 'PASS' if cond else 'FAIL'
    print(f'[{mark}] {name}' + (f'  -> {detail}' if detail and not cond else ''))
    if cond:
        ok_count += 1
    else:
        raise SystemExit(f'测试失败：{name} {detail}')


def token_of(username):
    r = client.post('/api/auth/login', json={'username': username, 'password': 'pass123456'})
    assert r.get_json()['code'] == 0, r.get_json()
    return r.get_json()['data']['token']


H = lambda t: {'Authorization': f'Bearer {t}', 'Content-Type': 'application/json'}  # noqa: E731

# 1. 管理员登录（种子账号）+ 注册普通用户
r = client.post('/api/auth/login', json={'username': 'admin', 'password': SMOKE_ADMIN_PWD})
check('管理员种子账号登录', r.get_json()['code'] == 0, r.get_data(as_text=True))
admin_tok = r.get_json()['data']['token']

r = client.post('/api/auth/register', json={'username': 'tester1', 'password': 'pass123456'})
check('注册普通用户', r.get_json()['code'] == 0, r.get_data(as_text=True))
user_tok = token_of('tester1')

# 2. 默认模型配置 = platform
r = client.get('/api/me/model-config', headers=H(user_tok))
d = r.get_json()
check('默认来源为 platform', d['code'] == 0 and d['data']['source'] == 'platform', r.get_data(as_text=True))
check('未存过 Key 时 hasKey=false', d['data']['hasKey'] is False)

# 3. 切 custom：非法地址应被拒
r = client.put('/api/me/model-config', headers=H(user_tok),
               json={'source': 'custom', 'apiBase': 'ftp://x', 'model': 'm1'})
check('非法 API 地址被拒(400)', r.get_json()['code'] == 400, r.get_data(as_text=True))

# 4. 缺模型名应被拒
r = client.put('/api/me/model-config', headers=H(user_tok),
               json={'source': 'custom', 'apiBase': 'http://127.0.0.1:11434/v1'})
check('缺模型名被拒(400)', r.get_json()['code'] == 400, r.get_data(as_text=True))

# 5. 合法保存
r = client.put('/api/me/model-config', headers=H(user_tok),
               json={'source': 'custom', 'apiBase': 'http://127.0.0.1:11434/v1/',
                     'model': 'qwen2.5:3b', 'apiKey': 'sk-test-abc'})
d = r.get_json()
check('合法配置保存成功', d['code'] == 0 and d['data']['source'] == 'custom', r.get_data(as_text=True))
check('地址尾部斜杠被规范去除', d['data']['apiBase'] == 'http://127.0.0.1:11434/v1')
check('响应不含明文 Key', 'sk-test-abc' not in r.get_data(as_text=True))

# 6. 再读：hasKey=True，且 Key 只存掩码
r = client.get('/api/me/model-config', headers=H(user_tok))
d = r.get_json()
check('hasKey=true（Key 已保存）', d['data']['hasKey'] is True)
check('读取接口不回显 Key', 'sk-test-abc' not in r.get_data(as_text=True))

# 7. Key 留空 = 不修改
r = client.put('/api/me/model-config', headers=H(user_tok),
               json={'source': 'custom', 'apiBase': 'http://127.0.0.1:11434/v1',
                     'model': 'qwen2.5:3b', 'apiKey': ''})
with appmod.app.app_context():
    from models import UserModelConfig
    row = UserModelConfig.query.get(2)   # tester1 = 用户 2
    check('Key 留空时保留原 Key', row.api_key == 'sk-test-abc', repr(row.api_key))

# 8. 切回平台模型
r = client.put('/api/me/model-config', headers=H(user_tok), json={'source': 'platform'})
check('切回 platform 成功', r.get_json()['data']['source'] == 'platform', r.get_data(as_text=True))

# 9. 建会话，modelSource=custom 但配置已切回 platform → 明确报 400 提示
r = client.post('/api/conversations', headers=H(user_tok), json={})
conv_id = r.get_json()['data']['id']
r = client.post('/api/chat', headers=H(user_tok),
                json={'conversationId': conv_id, 'text': '你好', 'modelSource': 'custom'})
check('custom 已切回 platform 时报错提示(400)', r.get_json().get('code') == 400, r.get_data(as_text=True))

# 10. 权限：普通用户访问检索对照接口 → 403
r = client.get('/api/admin/retrieval-logs', headers=H(user_tok))
check('普通用户访问检索对照被拒(403)', r.get_json()['code'] == 403, r.get_data(as_text=True))

# 11. 管理员访问检索对照（空列表）
r = client.get('/api/admin/retrieval-logs', headers=H(admin_tok))
check('管理员查询检索对照列表', r.get_json()['code'] == 0 and r.get_json()['data'] == [],
      r.get_data(as_text=True))

# 12. 本地模型分支 + 检索日志落库：起一个假 OpenAI 兼容流式服务
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class FakeLLM(BaseHTTPRequestHandler):
    def do_POST(self):
        body = b'data: {"choices":[{"delta":{"content":"\xe4\xbd\xa0\xe5\xa5\xbd"}}]}\n\n' \
               b'data: {"choices":[{"delta":{"content":"\xef\xbc\x8c\xe4\xb8\x96\xe7\x95\x8c"}}]}\n\n' \
               b'data: [DONE]\n\n'
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


srv = HTTPServer(('127.0.0.1', 0), FakeLLM)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

# 管理员配置平台本地模型指向假服务
r = client.put('/api/admin/config', headers=H(admin_tok),
               json={'MODEL_PROVIDER': 'local',
                     'LOCAL_API_BASE': f'http://127.0.0.1:{port}/v1',
                     'LOCAL_MODEL': 'fake-model'})
check('管理员配置本地模型', r.get_json()['code'] == 0, r.get_data(as_text=True))

# 传一份知识库文档让检索有内容可命中（md 纯文本，无需解析依赖）
md = ('# 黎明职业大学简介\n\n黎明职业大学位于福建省泉州市，有丰泽、鲤城、洛江（在建）三个校区。\n\n'
      '学校创办于1984年，是一所以工科为主的全日制高职院校。\n')
import io as _io
r = client.post('/api/kb/upload', headers={'Authorization': f'Bearer {admin_tok}'},
                data={'file': (_io.BytesIO(md.encode('utf-8')), 'intro.md', 'text/markdown')})
check('管理员上传知识库文档', r.get_json()['code'] == 0, r.get_data(as_text=True))

r = client.post('/api/conversations', headers=H(admin_tok), json={})
admin_conv = r.get_json()['data']['id']
r = client.post('/api/chat', headers=H(admin_tok),
                json={'conversationId': admin_conv, 'text': '黎明职业大学有几个校区？'})
body = r.get_data(as_text=True)
check('本地模型分支流式返回', '你好' in body, body[:200])

# 13. 检索对照日志已有记录，且包含命中的文档名
r = client.get('/api/admin/retrieval-logs', headers=H(admin_tok))
logs = r.get_json()['data']
check('检索对照日志已生成 1 条', len(logs) == 1, r.get_data(as_text=True)[:300])
if logs:
    lg = logs[0]
    check('日志含命中块与来源文档', lg['hits'] and lg['hits'][0]['documentName'] == 'intro.md',
          str(lg['hits'])[:200])
    check('日志含回答与模型来源', lg['answer'].strip() and lg['modelSource'] == 'platform:local:fake-model',
          f"answer={lg['answer']!r} source={lg['modelSource']!r}")

# 14. 用户自选 API（同样指向假服务）走 custom 分支
r = client.put('/api/me/model-config', headers=H(user_tok),
               json={'source': 'custom', 'apiBase': f'http://127.0.0.1:{port}/v1',
                     'model': 'my-model'})
check('用户配置自己的 API', r.get_json()['code'] == 0, r.get_data(as_text=True))
r = client.post('/api/chat', headers=H(user_tok),
                json={'conversationId': conv_id, 'text': '你好', 'modelSource': 'custom'})
body = r.get_data(as_text=True)
check('custom 分支调用用户自己的 API', '你好' in body, body[:200])

r = client.get('/api/admin/retrieval-logs', headers=H(admin_tok))
logs = r.get_json()['data']
check('custom 分支也产生审计日志', len(logs) == 2 and logs[0]['modelSource'] == 'custom:my-model',
      str([l['modelSource'] for l in logs]))

srv.shutdown()
print(f'\n全部通过：{ok_count} 项')
