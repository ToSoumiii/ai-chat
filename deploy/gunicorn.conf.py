"""Gunicorn 生产配置 —— 专为 SSE 流式对话调优

关键点：
1. worker_class = gthread：Flask 是同步框架，SSE 会长时间占住连接；
   纯 sync worker 会被长连接堵死，改成线程模型后单进程可并行处理多路流。
2. timeout = 300：必须大于后端 CHAT_TIMEOUT(120s) + 上游重试时间，
   否则 gunicorn 会提前杀掉正在流式输出的请求。
3. 只监听 127.0.0.1：外网访问统一由 Nginx 代理，5000 端口不对公网暴露。
"""
bind = '127.0.0.1:5000'
workers = 2
worker_class = 'gthread'
threads = 8
timeout = 300
graceful_timeout = 30
keepalive = 5

accesslog = '-'
errorlog = '-'
loglevel = 'info'
