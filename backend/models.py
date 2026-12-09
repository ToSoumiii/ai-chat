"""
数据模型：User / Conversation / Message / Document / DocChunk / SystemConfig

设计要点（答辩讲点）：
1. conversation.user_id + message.user_id 双重冗余 —— 消息表可以直接按 user_id 过滤，
   即使会话归属校验遗漏也有第二道防线（纵深防御）
2. conversation.coze_session_id —— 多轮上下文的钥匙，同一个会话固定一个 session_id
3. 密码只存哈希，绝不存明文
4. 知识库：文档与分块分离（一对多），检索以块为单位，命中粒度更细
5. SystemConfig：key/value 键值对，运行时在线修改 Coze 凭证与调用策略，无需重启
"""
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = 'user'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(32), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(16), nullable=False, default='user')    # user / admin
    is_active = db.Column(db.Boolean, nullable=False, default=True)    # 禁用后无法登录
    created_at = db.Column(db.DateTime, default=datetime.now)

    conversations = db.relationship('Conversation', backref='user',
                                    lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'isActive': self.is_active,
            'createdAt': self.created_at.strftime('%Y-%m-%d %H:%M'),
        }


class Conversation(db.Model):
    __tablename__ = 'conversation'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    title = db.Column(db.String(64), nullable=False, default='新对话')
    coze_session_id = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    messages = db.relationship('Message', backref='conversation',
                               lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'cozeSessionId': self.coze_session_id,
            'createdAt': self.created_at.strftime('%m-%d %H:%M'),
            'updatedAt': self.updated_at.strftime('%m-%d %H:%M'),
        }


class Message(db.Model):
    __tablename__ = 'message'

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey('conversation.id'),
                                nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    role = db.Column(db.String(16), nullable=False)          # user / assistant
    content = db.Column(db.Text, nullable=False, default='')
    time_cost = db.Column(db.Integer, default=0)             # 服务端耗时 ms（仅 assistant）
    created_at = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return {
            'id': self.id,
            'role': self.role,
            'content': self.content,
            'timeCost': self.time_cost or 0,
            'createdAt': self.created_at.strftime('%H:%M'),
        }


class Document(db.Model):
    """知识库文档：用户上传的原始文件"""
    __tablename__ = 'document'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    char_count = db.Column(db.Integer, default=0)
    chunk_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.now)

    chunks = db.relationship('DocChunk', backref='document',
                             lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'filename': self.filename,
            'charCount': self.char_count,
            'chunkCount': self.chunk_count,
            'createdAt': self.created_at.strftime('%Y-%m-%d %H:%M'),
        }


class DocChunk(db.Model):
    """文档分块：检索的最小单位（每块约 300 字）"""
    __tablename__ = 'doc_chunk'

    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'),
                            nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)


class SystemConfig(db.Model):
    """系统配置：key/value，后台在线修改，优先级高于 .env"""
    __tablename__ = 'system_config'

    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.Text, nullable=False, default='')
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


class UserModelConfig(db.Model):
    """用户级模型配置：用户可选用「平台模型」或「自己的大模型 API」

    source = platform  ：跟随管理员在系统配置里设置的模型（Coze 或平台本地模型）
    source = custom    ：使用用户自己填写的 OpenAI 兼容 API（Base/Key/Model）
    api_key 只在修改时提交，读取时只返回掩码，前端与数据库都不回显明文
    """
    __tablename__ = 'user_model_config'

    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    source = db.Column(db.String(16), nullable=False, default='platform')
    api_base = db.Column(db.String(255), nullable=False, default='')
    api_key = db.Column(db.String(255), nullable=False, default='')
    model = db.Column(db.String(128), nullable=False, default='')
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    def to_dict(self, with_key_mask=True):
        d = {
            'source': self.source,
            'apiBase': self.api_base,
            'model': self.model,
        }
        if with_key_mask:
            d['hasKey'] = bool(self.api_key)
        return d


class RetrievalLog(db.Model):
    """检索对照审计：每次提问记录「检索命中的知识库块」与「AI 回答」，
    管理员在后台可逐条对照 —— 验证检索是否命中、AI 是否忠实于资料"""
    __tablename__ = 'retrieval_log'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    conversation_id = db.Column(db.Integer, nullable=False, index=True)
    question = db.Column(db.Text, nullable=False)
    # JSON 数组：[{content, score, documentId, documentName}]，检索命中的块与得分
    hits = db.Column(db.Text, nullable=False, default='[]')
    answer = db.Column(db.Text, nullable=False, default='')
    # 模型来源标签：platform:coze / platform:local:<模型名> / custom:<模型名>
    model_source = db.Column(db.String(128), nullable=False, default='')
    time_cost = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)

    def to_dict(self, username=''):
        import json as _json
        try:
            hit_list = _json.loads(self.hits or '[]')
        except ValueError:
            hit_list = []
        return {
            'id': self.id,
            'username': username,
            'question': self.question,
            'hits': hit_list,
            'answer': self.answer,
            'modelSource': self.model_source,
            'timeCost': self.time_cost or 0,
            'createdAt': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
        }
