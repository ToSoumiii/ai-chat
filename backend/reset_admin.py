"""重置管理员密码（命令行工具）

用法（在项目根目录执行）：

    python backend/reset_admin.py                # 随机生成一个新密码
    python backend/reset_admin.py 你的新密码       # 指定新密码（至少 6 位）

说明：
    - 只修改 admin 账号的密码，不动其他数据
    - 云主机上执行时，注意用运行服务的同一个 Python 环境
      （如 /opt/ai-chat/.venv/bin/python backend/reset_admin.py 新密码）
"""
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from models import User, db  # noqa: E402


def main():
    new_pwd = sys.argv[1] if len(sys.argv) > 1 else None

    app = create_app()
    with app.app_context():
        user = User.query.filter_by(username='admin').first()
        if not user:
            print('未找到 admin 账号。请先启动一次后端（python app.py）自动创建。')
            return 1

        if not new_pwd:
            new_pwd = secrets.token_urlsafe(12)
            print(f'未指定密码，已随机生成：{new_pwd}')

        if len(new_pwd) < 6:
            print('密码至少 6 位，已取消。')
            return 1

        user.password_hash = generate_password_hash(new_pwd)
        db.session.commit()
        print('✅ 管理员密码已更新（账号：admin）')
        print('   请立刻用新密码登录验证；此密码不会出现在任何日志或代码里。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
