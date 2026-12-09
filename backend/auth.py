"""
注册 / 登录 / 鉴权

安全设计（答辩讲点）：
1. 密码用 werkzeug 的 PBKDF2 哈希存储，校验用 check_password_hash
2. 登录成功签发带过期时间的签名 token（itsdangerous），有效期 7 天
3. @login_required 装饰器统一解析 token，把 user_id 注入 flask.g
4. 所有业务接口必须过这个装饰器 —— 账号隔离的第一道关
"""
import os
from functools import wraps

from flask import Blueprint, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, TimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from models import User, db

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

_serializer = TimedSerializer(
    os.environ.get('SECRET_KEY', 'dev-secret-change-me'),
    salt='ai-chat-auth'
)
TOKEN_MAX_AGE = 7 * 24 * 3600  # 7 天


def make_token(user_id: int) -> str:
    return _serializer.dumps({'uid': user_id})


def login_required(fn):
    """解析 Authorization: Bearer <token>，失败返回 401；被禁用的账号立即失效"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Bearer '):
            return jsonify(code=401, msg='未登录或凭证缺失'), 401
        try:
            payload = _serializer.loads(header[7:], max_age=TOKEN_MAX_AGE)
        except SignatureExpired:
            return jsonify(code=401, msg='登录已过期，请重新登录'), 401
        except BadSignature:
            return jsonify(code=401, msg='凭证无效'), 401
        g.user_id = payload.get('uid')
        if not g.user_id:
            return jsonify(code=401, msg='凭证无效'), 401
        user = User.query.get(g.user_id)
        if not user or not user.is_active:
            return jsonify(code=401, msg='账号已被禁用或删除'), 401
        g.user_role = user.role
        return fn(*args, **kwargs)
    return wrapper


@auth_bp.post('/register')
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''

    if not (2 <= len(username) <= 20):
        return jsonify(code=400, msg='用户名长度需在 2~20 个字符之间'), 200
    if len(password) < 6:
        return jsonify(code=400, msg='密码至少 6 位'), 200
    if User.query.filter_by(username=username).first():
        return jsonify(code=400, msg='用户名已被占用'), 200

    user = User(username=username,
                password_hash=generate_password_hash(password))
    db.session.add(user)
    db.session.commit()
    return jsonify(code=0, msg='注册成功',
                   data={'token': make_token(user.id), 'username': user.username,
                         'role': user.role})


@auth_bp.post('/login')
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''

    user = User.query.filter_by(username=username).first()
    # 用户不存在与密码错误的提示保持一致，避免枚举用户名（安全细节）
    if not user or not check_password_hash(user.password_hash, password):
        return jsonify(code=400, msg='用户名或密码错误'), 200
    if not user.is_active:
        return jsonify(code=403, msg='该账号已被禁用，请联系管理员'), 200

    return jsonify(code=0, msg='登录成功',
                   data={'token': make_token(user.id), 'username': user.username,
                         'role': user.role})


@auth_bp.get('/me')
@login_required
def me():
    user = User.query.get(g.user_id)
    if not user:
        return jsonify(code=401, msg='用户不存在'), 401
    return jsonify(code=0, data={'id': user.id, 'username': user.username})


@auth_bp.put('/password')
@login_required
def change_password():
    """修改密码：必须验证原密码，防止 token 泄露后被恶意改密"""
    data = request.get_json(silent=True) or {}
    old_pwd = data.get('oldPassword') or ''
    new_pwd = data.get('newPassword') or ''

    if len(new_pwd) < 6:
        return jsonify(code=400, msg='新密码至少 6 位'), 200
    if new_pwd == old_pwd:
        return jsonify(code=400, msg='新密码不能与原密码相同'), 200

    user = User.query.get(g.user_id)
    if not user or not check_password_hash(user.password_hash, old_pwd):
        return jsonify(code=400, msg='原密码不正确'), 200

    user.password_hash = generate_password_hash(new_pwd)
    db.session.commit()
    return jsonify(code=0, msg='密码修改成功，请重新登录')
