import secrets


def new_session_id() -> str:
    """扣子侧会话 ID：同一会话固定一个，清空对话时更换"""
    return f'{secrets.token_hex(4)}-{secrets.token_hex(4)}'
