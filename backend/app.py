"""Flask 应用入口（工厂模式）

启动：python app.py        （开发，端口 5000）
生产：gunicorn -w 2 -b 127.0.0.1:5000 app:app
"""
import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.security import generate_password_hash

from models import User, db

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))


def _migrate(app):
    """轻量迁移：给已存在的 user 表补齐新增列（SQLite 无 ADD COLUMN IF NOT EXISTS）"""
    with app.app_context():
        cols = {r[1] for r in db.session.execute(db.text('PRAGMA table_info(user)'))}
        if not cols:
            return    # 表还不存在（全新数据库），交给 create_all 创建
        if 'role' not in cols:
            db.session.execute(db.text(
                "ALTER TABLE user ADD COLUMN role VARCHAR(16) DEFAULT 'user' NOT NULL"))
        if 'is_active' not in cols:
            db.session.execute(db.text(
                'ALTER TABLE user ADD COLUMN is_active BOOLEAN DEFAULT 1 NOT NULL'))
        db.session.commit()


def _seed_admin(app):
    """初始化管理员账号（已存在则跳过）

    初始密码取值优先级：
      1. 环境变量 ADMIN_INIT_PASSWORD（部署时可在 .env 中指定）
      2. 未指定则随机生成，仅在启动日志中打印一次

    仓库中不保存任何固定密码，每个部署实例的初始密码都不同。
    """
    with app.app_context():
        if User.query.filter_by(username='admin').first():
            return

        init_pwd = (os.environ.get('ADMIN_INIT_PASSWORD') or '').strip()
        generated = not init_pwd
        if generated:
            init_pwd = secrets.token_urlsafe(12)

        db.session.add(User(username='admin',
                            password_hash=generate_password_hash(init_pwd),
                            role='admin'))
        db.session.commit()

        print('=' * 58)
        print('[init] 已创建管理员账号：admin')
        if generated:
            print(f'[init] 初始密码（随机生成，只显示这一次）：{init_pwd}')
        else:
            print('[init] 初始密码取自环境变量 ADMIN_INIT_PASSWORD')
        print('[init] 登录后请立即修改密码。忘记密码时运行：')
        print('       python backend/reset_admin.py 新密码')
        print('=' * 58)


def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-change-me')
    app.config['SQLALCHEMY_DATABASE_URI'] = (
        os.environ.get('DATABASE_URI_OVERRIDE')
        or 'sqlite:///' + os.path.join(os.path.dirname(__file__), 'app.db'))
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['MAX_CONTENT_LENGTH'] = 12 * 1024 * 1024   # 上传上限 12MB（知识库文件 10MB + 余量）

    db.init_app(app)
    CORS(app)

    _migrate(app)

    from admin import admin_bp
    from auth import auth_bp
    from kb import kb_bp
    from routes_chat import chat_bp
    from routes_conv import conv_bp
    from routes_me import me_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(conv_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(kb_bp)
    app.register_blueprint(me_bp)
    app.register_blueprint(admin_bp)

    with app.app_context():
        # 多 worker 并发启动时可能同时建表，"already exists" 属正常竞争，忽略即可
        try:
            db.create_all()
        except Exception as e:
            if 'already exists' not in str(e):
                raise

    _seed_admin(app)

    @app.errorhandler(Exception)
    def on_error(e):
        # 统一兜底：任何未捕获异常都返回 JSON，前端不会拿到 HTML 报错页
        app.logger.exception(e)
        return jsonify(code=500, msg=f'服务器内部错误：{e}'), 200

    @app.errorhandler(413)
    def on_too_large(e):
        return jsonify(code=413, msg='上传文件过大（上限 2MB）'), 200

    @app.get('/api/health')
    def health():
        return jsonify(code=0, msg='ok')

    return app


app = create_app()

if __name__ == '__main__':
    # threaded=True：SSE 长连接会占住线程，必须开多线程
    app.run(host='127.0.0.1', port=5000, threaded=True)
