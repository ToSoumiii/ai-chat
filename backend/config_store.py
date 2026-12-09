"""
系统配置存取：数据库优先，.env 兜底

设计（答辩讲点）：
1. 后台在线修改凭证/超时/重试次数，运行时立即生效，无需改代码重启
2. 数据库没有的 key 自动回落到 .env —— 兼容已有部署方式
3. Token 读取时永远不在日志/响应中明文输出（接口层做掩码）
"""
import os

from models import SystemConfig, db


def get_config(key: str, default: str = '') -> str:
    """读配置：system_config 表 → 环境变量 → default"""
    row = db.session.get(SystemConfig, key)
    if row and row.value:
        return row.value
    return os.environ.get(key, default)


def set_config(key: str, value: str):
    row = db.session.get(SystemConfig, key)
    if row:
        row.value = value
    else:
        db.session.add(SystemConfig(key=key, value=value))
    db.session.commit()
