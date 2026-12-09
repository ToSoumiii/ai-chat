"""
会话与消息接口 —— 账号隔离的核心实现

隔离铁律（答辩必讲）：
1. 列表查询：永远 filter_by(user_id=g.user_id)，user_id 来自 token 而非请求参数，
   前端伪造 user_id 无效
2. 单条操作：先按 id 查记录，再二次校验 record.user_id == g.user_id，
   不相等返回 403（越权访问演示点）
"""
from flask import Blueprint, g, jsonify, request

from auth import login_required
from models import Conversation, Message, db
from utils import new_session_id

conv_bp = Blueprint('conversation', __name__, url_prefix='/api')


def _get_own_conversation(conv_id):
    """取出会话并校验归属；不属于自己的返回 None（调用方回 403/404）"""
    conv = Conversation.query.get(conv_id)
    if not conv:
        return None
    if conv.user_id != g.user_id:
        return None
    return conv


@conv_bp.get('/conversations')
@login_required
def list_conversations():
    rows = (Conversation.query
            .filter_by(user_id=g.user_id)
            .order_by(Conversation.updated_at.desc())
            .all())
    return jsonify(code=0, data=[c.to_dict() for c in rows])


@conv_bp.post('/conversations')
@login_required
def create_conversation():
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '新对话').strip()[:32]
    conv = Conversation(user_id=g.user_id,
                        title=title or '新对话',
                        coze_session_id=new_session_id())
    db.session.add(conv)
    db.session.commit()
    return jsonify(code=0, data=conv.to_dict())


@conv_bp.put('/conversations/<int:conv_id>')
@login_required
def rename_conversation(conv_id):
    conv = _get_own_conversation(conv_id)
    if not conv:
        return jsonify(code=403, msg='会话不存在或无权访问'), 200
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()[:32]
    if title:
        conv.title = title
        db.session.commit()
    return jsonify(code=0, data=conv.to_dict())


@conv_bp.delete('/conversations/<int:conv_id>')
@login_required
def delete_conversation(conv_id):
    conv = _get_own_conversation(conv_id)
    if not conv:
        return jsonify(code=403, msg='会话不存在或无权访问'), 200
    # 消息通过 relationship cascade 自动级联删除
    db.session.delete(conv)
    db.session.commit()
    return jsonify(code=0, msg='已删除')


@conv_bp.post('/conversations/<int:conv_id>/clear')
@login_required
def clear_conversation(conv_id):
    """清空对话：删消息 + 重置扣子侧 session（上下文一并清掉）"""
    conv = _get_own_conversation(conv_id)
    if not conv:
        return jsonify(code=403, msg='会话不存在或无权访问'), 200
    Message.query.filter_by(conversation_id=conv.id).delete()
    conv.coze_session_id = new_session_id()
    db.session.commit()
    return jsonify(code=0, msg='已清空', data=conv.to_dict())


@conv_bp.get('/conversations/<int:conv_id>/messages')
@login_required
def list_messages(conv_id):
    conv = _get_own_conversation(conv_id)
    if not conv:
        return jsonify(code=403, msg='会话不存在或无权访问'), 200
    rows = (Message.query
            .filter_by(conversation_id=conv.id)
            .order_by(Message.id.asc())
            .all())
    return jsonify(code=0, data=[m.to_dict() for m in rows])


@conv_bp.delete('/messages/<int:msg_id>')
@login_required
def delete_message(msg_id):
    msg = Message.query.get(msg_id)
    if not msg:
        return jsonify(code=404, msg='消息不存在'), 200
    if msg.user_id != g.user_id:
        return jsonify(code=403, msg='无权删除他人的消息'), 200
    db.session.delete(msg)
    db.session.commit()
    return jsonify(code=0, msg='已删除')
