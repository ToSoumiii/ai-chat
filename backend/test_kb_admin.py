"""知识库权限 + 多格式解析 + 统计模块 自测（不需要前端参与）"""
import io
import sys

from flask import Flask

from app import create_app
from models import User, db
from werkzeug.security import generate_password_hash

app = create_app()
c = app.test_client()

ok = True


def check(name, cond, detail=''):
    global ok
    ok &= bool(cond)
    print(f"{'✅' if cond else '❌'} {name} {detail}")


# ── 准备测试账号（直接建库，避开密码被改过的问题）──
with app.app_context():
    for name, role in (('kbtest_admin', 'admin'), ('kbtest_u1', 'user')):
        u = User.query.filter_by(username=name).first()
        if not u:
            db.session.add(User(username=name,
                                password_hash=generate_password_hash('test12345'),
                                role=role))
    db.session.commit()
    admin_id = User.query.filter_by(username='kbtest_admin').first().id
    u1_id = User.query.filter_by(username='kbtest_u1').first().id


def login(uid):
    from auth import make_token
    return {'Authorization': f'Bearer {make_token(uid)}'}


HA = login(admin_id)
HU = login(u1_id)

# ── 生成测试文件 ──
docx_buf, pptx_buf, pdf_buf = io.BytesIO(), io.BytesIO(), io.BytesIO()
import docx
d = docx.Document()
d.add_paragraph('华为公司成立于1987年，总部位于深圳，主营业务包括通信设备与智能手机。')
d.add_paragraph('华为的鸿蒙系统于2019年正式发布，面向物联网与手机终端。')
d.save(docx_buf)

import pptx
prs = pptx.Presentation()
slide = prs.slides.add_slide(prs.slide_layouts[1])
slide.shapes.title.text = '鸿蒙系统介绍'
slide.placeholders[1].text = '鸿蒙OS是华为自主研发的操作系统'
prs.save(pptx_buf)

try:
    from reportlab.pdfgen import canvas
    cnv = canvas.Canvas(pdf_buf)
    cnv.drawString(100, 800, 'Huawei was founded in 1987 in Shenzhen.')
    cnv.save()
    has_reportlab = True
except ImportError:
    has_reportlab = False

def docx_file():
    return {'file': (io.BytesIO(docx_buf.getvalue()), '测试文档.docx',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document')}

def pptx_file():
    return {'file': (io.BytesIO(pptx_buf.getvalue()), '测试演示.pptx',
            'application/vnd.openxmlformats-officedocument.presentationml.presentation')}

print('\n== 1. 普通用户上传知识库（应 403）==')
r = c.post('/api/kb/upload', headers=HU, data=docx_file())
check('普通用户上传被拒', r.json['code'] == 403, r.json['msg'])

print('\n== 2. 管理员上传 docx ==')
r = c.post('/api/kb/upload', headers=HA, data=docx_file())
check('docx 入库', r.json['code'] == 0, r.json['msg'])
docx_doc_id = r.json.get('data', {}).get('id')

print('\n== 3. 管理员上传 pptx ==')
r = c.post('/api/kb/upload', headers=HA, data=pptx_file())
check('pptx 入库', r.json['code'] == 0, r.json['msg'])
pptx_doc_id = r.json.get('data', {}).get('id')

if has_reportlab:
    print('\n== 4. 管理员上传 pdf ==')
    r = c.post('/api/kb/upload', headers=HA,
               data={'file': (io.BytesIO(pdf_buf.getvalue()), '测试.pdf', 'application/pdf')})
    check('pdf 入库', r.json['code'] == 0, r.json['msg'])
    pdf_doc_id = r.json.get('data', {}).get('id')
else:
    print('\n== 4. 跳过 pdf（未安装 reportlab，仅测试用依赖）==')

print('\n== 5. 普通用户删除文档（应 403）==')
r = c.delete(f'/api/kb/documents/{docx_doc_id}', headers=HU)
check('普通用户删除被拒', r.json['code'] == 403, r.json['msg'])

print('\n== 6. 普通用户查看文档列表（应可见全部）==')
r = c.get('/api/kb/documents', headers=HU)
check('通用知识库人人可读', r.json['code'] == 0 and len(r.json['data']) >= 2,
      f"共 {len(r.json.get('data', []))} 个文档")

print('\n== 7. 锁定提示词注入（含资料命中）==')
from kb import build_context
with app.app_context():
    ctx = build_context('华为的鸿蒙系统是什么时候发布的')
check('包含系统锁定规则', '系统规则' in ctx and '只能依据' in ctx)
check('命中 docx 资料', '鸿蒙' in ctx)

print('\n== 8. 锁定提示词注入（无命中）==')
# 注意：不能用「今天天气怎么样」，测试用例表 TC-016 里恰好包含这句话会误命中
with app.app_context():
    ctx2 = build_context('今晚股票大盘会涨吗')
check('无命中仍锁定', '未命中任何资料' in ctx2 and '系统规则' in ctx2)

print('\n== 9. 管理端统计：每用户提问次数 ==')
r = c.get('/api/admin/stats', headers=HA)
d = r.json['data']
check('stats 含 userQuestionCounts', 'userQuestionCounts' in d,
      f"用户数 {len(d.get('userQuestionCounts', []))}")

print('\n== 10. 管理员查看普通用户历史 ==')
r = c.get(f'/api/admin/users/{u1_id}/messages', headers=HA)
check('历史接口可用', r.json['code'] == 0, f"消息数 {len(r.json['data'])}")

print('\n== 11. 普通用户访问管理接口（应 403）==')
r = c.get('/api/admin/stats', headers=HU)
check('越权被拒', r.json['code'] == 403, r.json['msg'])
r = c.get(f'/api/admin/users/{admin_id}/messages', headers=HU)
check('越权看历史被拒', r.json['code'] == 403, r.json['msg'])

print('\n== 12. 不支持的格式被拦截 ==')
r = c.post('/api/kb/upload', headers=HA,
           data={'file': (io.BytesIO(b'MZ fake'), 'virus.exe', 'application/x-msdownload')})
check('.exe 被拒绝', r.json['code'] == 400, r.json['msg'])

# ── 清理测试数据 ─
print('\n== 清理测试数据 ==')
with app.app_context():
    from models import Document
    for did in [docx_doc_id, pptx_doc_id]:
        if did:
            doc = Document.query.get(did)
            if doc:
                db.session.delete(doc)
    for name in ('kbtest_admin', 'kbtest_u1'):
        u = User.query.filter_by(username=name).first()
        if u:
            db.session.delete(u)
    db.session.commit()
print('已清理测试文档与测试账号')

print('\n' + ('🎉 全部通过' if ok else '💥 存在失败项'))
sys.exit(0 if ok else 1)
