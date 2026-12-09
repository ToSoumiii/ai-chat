"""用户个人级接口：/api/me —— 用户自选模型 API

设计要点：
1. 每个用户一条 user_model_config 记录（主键 = user_id，天然一对一）
2. api_key 只写不读：GET 只返回 hasKey 布尔值（前端显示「已保存」），
   PUT 时 apiKey 为空/缺省表示不修改 —— 接口层面杜绝明文泄露
3. source=custom 时校验 api_base 必须是 http(s) 地址，model 必填；
   保存成功后前端提问带上 modelSource=custom 即走用户自己的 API
"""
import re

from flask import Blueprint, g, jsonify, request

from auth import login_required
from models import UserModelConfig, db

me_bp = Blueprint('me', __name__, url_prefix='/api/me')

_HTTP_RE = re.compile(r'^https?://.+')


def _get_or_init():
    cfg = UserModelConfig.query.get(g.user_id)
    if cfg is None:
        cfg = UserModelConfig(user_id=g.user_id)
        db.session.add(cfg)
        db.session.commit()
    return cfg


@me_bp.get('/model-config')
@login_required
def get_model_config():
    cfg = _get_or_init()
    return jsonify(code=0, data=cfg.to_dict())


@me_bp.put('/model-config')
@login_required
def put_model_config():
    data = request.get_json(silent=True) or {}
    source = (data.get('source') or 'platform').strip().lower()
    if source not in ('platform', 'custom'):
        return jsonify(code=400, msg='source 仅支持 platform / custom'), 200

    cfg = _get_or_init()
    cfg.source = source

    if source == 'custom':
        api_base = (data.get('apiBase') or '').strip().rstrip('/')
        model = (data.get('model') or '').strip()
        if not _HTTP_RE.match(api_base):
            return jsonify(code=400, msg='API 地址必须以 http:// 或 https:// 开头'), 200
        if not model:
            return jsonify(code=400, msg='请填写模型名称（须与服务端实际模型名一致）'), 200
        cfg.api_base = api_base
        cfg.model = model
        # Key 留空 = 不修改（首次保存时可填）
        new_key = (data.get('apiKey') or '').strip()
        if new_key:
            cfg.api_key = new_key
        elif not cfg.api_key:
            cfg.api_key = ''      # 无鉴权的本地服务（如 Ollama）允许为空

    db.session.commit()
    return jsonify(code=0, msg='模型配置已保存', data=cfg.to_dict())
