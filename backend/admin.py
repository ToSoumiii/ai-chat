"""
后台管理端：用户管理 / 系统配置 / 数据统计

权限设计（答辩讲点）：
1. User.role 区分 admin 与普通用户，@admin_required 基于 @login_required 之上二次校验
2. 普通用户访问管理接口一律 403；管理接口全部挂双层装饰器
3. 管理员不能禁用/删除自己 —— 防止误操作把自己锁在门外
4. Coze Token 在读取接口中掩码显示，只有提交新值才会真正更新
"""
from datetime import datetime

from flask import Blueprint, g, jsonify, request
from werkzeug.security import generate_password_hash

from auth import login_required
from config_store import get_config, set_config
from models import Conversation, Document, Message, RetrievalLog, User, db

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')

# 可在线配置的键（白名单，防止任意写入）
CONFIG_KEYS = {
    'MODEL_PROVIDER': '模型来源（coze=扣子云端 / local=本地模型）',
    'PROJECT_TOKEN': 'Coze API Token（部署页生成）',
    'PROJECT_ID':    'Coze 项目 ID',
    'COZE_SITE':     'Coze 部署域名',
    'LOCAL_API_BASE': '本地模型地址（OpenAI 兼容，如 http://192.168.10.5:11434/v1）',
    'LOCAL_MODEL':   '本地模型名称（如 qwen2.5:7b）',
    'LOCAL_API_KEY': '本地模型 Key（Ollama 留空即可）',
    'CHAT_TIMEOUT':  '对话超时（秒）',
    'CHAT_RETRIES':  '失败重试次数',
    'KB_TOP_K':      '知识库每次注入块数',
}


def admin_required(fn):
    """登录 + 管理员双重校验"""
    @login_required
    def wrapper(*args, **kwargs):
        user = db.session.get(User, g.user_id)
        if not user or user.role != 'admin':
            return jsonify(code=403, msg='需要管理员权限'), 200
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


# ─────────────── 用户管理 ───────────────

@admin_bp.get('/users')
@admin_required
def list_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify(code=0, data=[u.to_dict() for u in users])


@admin_bp.put('/users/<int:uid>/toggle')
@admin_required
def toggle_user(uid):
    if uid == g.user_id:
        return jsonify(code=400, msg='不能禁用自己的账号'), 200
    user = db.session.get(User, uid)
    if not user:
        return jsonify(code=404, msg='用户不存在'), 200
    user.is_active = not user.is_active
    db.session.commit()
    return jsonify(code=0, msg=f'已{"启用" if user.is_active else "禁用"} {user.username}',
                   data=user.to_dict())


@admin_bp.delete('/users/<int:uid>')
@admin_required
def delete_user(uid):
    if uid == g.user_id:
        return jsonify(code=400, msg='不能删除自己的账号'), 200
    user = db.session.get(User, uid)
    if not user:
        return jsonify(code=404, msg='用户不存在'), 200
    name = user.username
    db.session.delete(user)     # 级联删除其会话与消息
    db.session.commit()
    return jsonify(code=0, msg=f'已删除 {name} 及其全部数据')


# ─────────────── 系统配置 ───────────────

@admin_bp.get('/config')
@admin_required
def get_all_config():
    """读取全部配置项；Token 只显示前 6 位掩码"""
    data = {}
    for key, label in CONFIG_KEYS.items():
        val = get_config(key)
        if key == 'PROJECT_TOKEN' and val:
            val = val[:6] + '***（已配置，留空则不修改）'
        data[key] = {'label': label, 'value': val}
    return jsonify(code=0, data=data)


@admin_bp.put('/config')
@admin_required
def put_config():
    body = request.get_json(silent=True) or {}
    changed = []
    for key, val in body.items():
        if key not in CONFIG_KEYS:
            continue
        val = (str(val) or '').strip()
        # Token 掩码原样传回 = 不修改
        if key == 'PROJECT_TOKEN' and ('***' in val or not val):
            continue
        set_config(key, val)
        changed.append(key)
    if not changed:
        return jsonify(code=0, data={'msg': '配置无变化（与当前值相同）'})
    return jsonify(code=0, data={'msg': f'已更新：{", ".join(changed)}（立即生效）'})


# ─────────────── 数据统计 ───────────────

@admin_bp.get('/stats')
@admin_required
def stats():
    today = datetime.now().strftime('%Y-%m-%d')
    today_users = User.query.filter(
        db.func.date(User.created_at) == today).count()
    today_convs = Conversation.query.filter(
        db.func.date(Conversation.created_at) == today).count()

    # 每用户提问次数（只统计 role=user 的消息）
    qcount = dict(
        db.session.query(Message.user_id, db.func.count(Message.id))
        .filter(Message.role == 'user')
        .group_by(Message.user_id)
        .all())
    per_user = [{
        'id': u.id,
        'username': u.username,
        'role': u.role,
        'isActive': u.is_active,
        'questionCount': qcount.get(u.id, 0),
    } for u in User.query.order_by(User.created_at.desc()).all()]

    return jsonify(code=0, data={
        'todayUsers': today_users,
        'todayConversations': today_convs,
        'totalUsers': User.query.count(),
        'totalConversations': Conversation.query.count(),
        'totalMessages': Message.query.count(),
        'totalDocuments': Document.query.count(),
        'userQuestionCounts': per_user,
    })


@admin_bp.get('/users/<int:uid>/messages')
@admin_required
def user_messages(uid):
    """查看指定用户的历史消息（最近 100 条，倒序）—— 管理员监督用"""
    user = db.session.get(User, uid)
    if not user:
        return jsonify(code=404, msg='用户不存在'), 200
    msgs = (Message.query.filter_by(user_id=uid)
            .order_by(Message.created_at.desc()).limit(100).all())
    conv_titles = {c.id: c.title for c in Conversation.query.all()}
    return jsonify(code=0, data=[{
        'id': m.id,
        'role': m.role,
        'content': m.content[:200],
        'conversationTitle': conv_titles.get(m.conversation_id, ''),
        'timeCost': m.time_cost or 0,
        'createdAt': m.created_at.strftime('%Y-%m-%d %H:%M'),
    } for m in msgs])


@admin_bp.get('/retrieval-logs')
@admin_required
def retrieval_logs():
    """检索对照审计：前端检索出的知识库块 与 AI 回答逐条对照（最近 100 条）"""
    q = (request.args.get('q') or '').strip()
    query = RetrievalLog.query.order_by(RetrievalLog.created_at.desc())
    if q:
        query = query.filter(RetrievalLog.question.contains(q))
    logs = query.limit(100).all()
    users = {u.id: u.username for u in User.query.all()}
    return jsonify(code=0, data=[l.to_dict(users.get(l.user_id, ''))
                                 for l in logs])
