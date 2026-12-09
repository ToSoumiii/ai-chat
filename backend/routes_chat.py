"""
对话接口：/api/chat —— 流式转发 + 落库 + 知识库注入 + 模型来源可切换

职责边界（架构讲点）：
1. 凭证只存在于服务器（.env 或后台在线配置），前端永远接触不到
2. 后端把上游的流式响应统一转换成同一种 SSE 格式转发给前端，
   前端只认 answer / message_end 两种事件 —— 换模型不用改前端
3. 流结束后把「用户消息 + 完整 AI 回复」一次性写库（流中不写，避免半截消息）
4. 每次请求前校验会话归属，越权直接 403
5. 提问先过本地知识库（通用知识库）检索，并注入锁定提示词：AI 只能依据资料回答
6. 模型来源可切换（MODEL_PROVIDER）：
   - coze ：扣子编程项目部署版，多轮上下文靠上游 session_id
   - local：本地模型（Ollama / vLLM / LM Studio 等 OpenAI 兼容 /v1 接口），
            多轮上下文由后端从数据库取历史消息拼装
"""
import json
import time

import requests
from flask import Blueprint, Response, g, jsonify, request, stream_with_context

from auth import login_required
from config_store import get_config
from kb import assemble_parts, retrieve
from models import Conversation, Message, RetrievalLog, UserModelConfig, db
from utils import new_session_id

chat_bp = Blueprint('chat', __name__, url_prefix='/api')

LOCAL_HISTORY_TURNS = 8      # 本地模型携带的历史消息条数上限


def _sse(obj) -> bytes:
    """按前端约定的格式吐一个事件"""
    return f'data: {json.dumps(obj, ensure_ascii=False)}\n\n'.encode('utf-8')


def _save_answer(conv_id, user_id, content, time_cost):
    """流结束后落库（统一入口，两种模型来源共用）。
    只传 ID 不传 ORM 对象 —— 流式生成时请求上下文可能已结束，对象会脱离会话。"""
    if not content:
        return
    msg = Message(conversation_id=int(conv_id), user_id=int(user_id),
                  role='assistant', content=content, time_cost=time_cost)
    db.session.add(msg)
    conv = db.session.get(Conversation, int(conv_id))
    if conv:
        conv.updated_at = db.func.now()
    db.session.commit()


def _save_retrieval_log(user_id, conv_id, question, hits, answer, label, time_cost):
    """检索对照审计：记录「问题 → 检索命中块 → 来源文档 → AI 回答」全链路，
    管理后台可逐条对照，验证检索命中情况与 AI 是否忠实于资料。
    审计写入失败不影响对话主流程。"""
    try:
        log = RetrievalLog(
            user_id=int(user_id), conversation_id=int(conv_id),
            question=question,
            hits=json.dumps(hits, ensure_ascii=False),
            answer=answer or '', model_source=label or '',
            time_cost=int(time_cost or 0))
        db.session.add(log)
        db.session.commit()
    except Exception as e:
        print(f'[retrieval_log] 写入失败: {e}')
        db.session.rollback()


@chat_bp.post('/chat')
@login_required
def chat():
    data = request.get_json(silent=True) or {}
    conv_id = data.get('conversationId')
    text = (data.get('text') or '').strip()

    if not text:
        return jsonify(code=400, msg='内容不能为空'), 200

    # ── 在线配置（数据库优先，.env 兜底）──
    provider = (get_config('MODEL_PROVIDER', 'coze') or 'coze').strip().lower()
    token = get_config('PROJECT_TOKEN')
    site = get_config('COZE_SITE', 'your-agent.coze.site')
    project_id = get_config('PROJECT_ID')
    local_base = (get_config('LOCAL_API_BASE') or '').strip().rstrip('/')
    local_model = (get_config('LOCAL_MODEL') or '').strip()
    local_key = (get_config('LOCAL_API_KEY') or '').strip()
    try:
        timeout_sec = int(get_config('CHAT_TIMEOUT', '300'))
        retries = max(0, int(get_config('CHAT_RETRIES', '1')))
    except ValueError:
        timeout_sec, retries = 300, 1

    if provider == 'local':
        if not local_base or not local_model:
            return jsonify(code=500, msg='本地模型未配置，请到管理后台「系统配置」填写'
                                         ' LOCAL_API_BASE 与 LOCAL_MODEL'), 200
    else:
        if not token or not project_id:
            return jsonify(code=500, msg='Coze 凭证未配置，请到管理后台「系统配置」填写'), 200

    # ── 用户级模型来源：platform（平台统一模型）或 custom（用户自己的 API）──
    requested_source = (data.get('modelSource') or 'platform').strip().lower()
    umc = UserModelConfig.query.get(g.user_id)
    use_custom = (requested_source == 'custom'
                  and umc is not None and umc.source == 'custom')
    if requested_source == 'custom' and not use_custom:
        return jsonify(code=400, msg='尚未配置自己的模型 API，请在「模型设置」中'
                                     '填写 API 地址与模型名'), 200

    if use_custom:
        # 用户自己的 API 同样按 OpenAI 兼容 /v1/chat/completions 调用
        eff_base = (umc.api_base or '').strip().rstrip('/')
        eff_model = (umc.model or '').strip()
        eff_key = (umc.api_key or '').strip()
        if not eff_base or not eff_model:
            return jsonify(code=400, msg='你的模型 API 配置不完整（缺地址或模型名），'
                                         '请在「模型设置」中补全'), 200
        use_local = True
        model_source_label = f'custom:{eff_model}'
    else:
        use_local = provider == 'local'
        eff_base, eff_model, eff_key = local_base, local_model, local_key
        model_source_label = (f'platform:local:{eff_model}' if use_local
                              else 'platform:coze')

    # ── 归属校验：只允许往自己的会话里发消息 ──
    conv = Conversation.query.get(conv_id) if conv_id else None
    if conv is None or conv.user_id != g.user_id:
        return jsonify(code=403, msg='会话不存在或无权访问'), 200

    # ── 本地模型：先取历史（必须在写当前提问之前取）──
    history = []
    if use_local:
        rows = (Message.query.filter_by(conversation_id=conv.id)
                .order_by(Message.id.desc()).limit(LOCAL_HISTORY_TURNS).all())
        history = [{'role': m.role, 'content': m.content} for m in reversed(rows)]

    # ── 知识库检索 + 锁定提示词（一次检索，两个模型分支共用结果）──
    kb_hits = retrieve(text)
    system_prompt, user_block = assemble_parts(text, kb_hits)
    final_text = f'{system_prompt}\n{user_block}'

    conv_id_int, uid = conv.id, g.user_id     # 生成器里只用纯量，避免 ORM 对象脱离会话

    user_msg = Message(conversation_id=conv.id, user_id=g.user_id,
                       role='user', content=text)
    db.session.add(user_msg)
    # 首条消息自动命名会话
    if conv.title in ('新对话', '') and text:
        conv.title = text[:20]
    db.session.commit()

    # ═══════════ 分支 A：OpenAI 兼容接口（平台本地模型 / 用户自己的 API）═══════════
    if use_local:
        messages = [{'role': 'system', 'content': system_prompt}]
        messages += [m for m in history if m['role'] in ('user', 'assistant')]
        messages.append({'role': 'user', 'content': user_block})

        url = f'{eff_base}/chat/completions'
        headers = {'Content-Type': 'application/json'}
        if eff_key:
            headers['Authorization'] = f'Bearer {eff_key}'
        payload = {'model': eff_model, 'messages': messages,
                   'stream': True, 'temperature': 0.3}

        upstream, last_err = None, ''
        # 平台本地模型通常位于局域网（如 Ollama 虚拟机），必须直连，
        # 不能继承系统 HTTP_PROXY，否则流式响应可能被代理重置连接。
        # 用户自定义 API 仍沿用原请求方式，兼容需要代理的网络环境。
        local_session = None if use_custom else requests.Session()
        if local_session is not None:
            local_session.trust_env = False
        requester = local_session if local_session is not None else requests
        for attempt in range(retries + 1):
            try:
                upstream = requester.post(url, headers=headers, json=payload,
                                          stream=True, timeout=(10, timeout_sec))
                if upstream.status_code == 200:
                    break
                last_err = upstream.text[:300]
                upstream.close()
            except requests.RequestException as e:
                last_err = f'{e.__class__.__name__}: {e}'
            upstream = None

        if upstream is None or upstream.status_code != 200:
            db.session.delete(user_msg)
            db.session.commit()
            return jsonify(code=502, msg=f'模型接口调用失败（{url}，已重试 {retries} 次）：'
                                         f'{last_err}'), 200

        def generate_local():
            started = time.time()
            parts = []
            buffer = ''
            try:
                for chunk in upstream.iter_content(chunk_size=512):
                    if not chunk:
                        continue
                    buffer += chunk.decode('utf-8', 'replace')
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        line = line.strip()
                        if not line.startswith('data:'):
                            continue
                        body = line[5:].strip()
                        if body == '[DONE]':
                            continue
                        try:
                            evt = json.loads(body)
                        except json.JSONDecodeError:
                            continue
                        delta = ((evt.get('choices') or [{}])[0]
                                 .get('delta') or {}).get('content')
                        if delta:
                            parts.append(delta)
                            yield _sse({'type': 'answer',
                                        'content': {'answer': delta}})
            except Exception as e:      # 上游断流等
                yield _sse({'type': 'error',
                            'content': {'error': {'message': str(e)[:200]}}})
            finally:
                # 注意：finally 里不能 yield（客户端断开时会被 GeneratorExit 打断），
                # 落库放这里保证「提前断开也能保存已生成的部分」
                upstream.close()
                cost = int((time.time() - started) * 1000)
                final_answer = ''.join(parts).strip()
                _save_answer(conv_id_int, uid, final_answer, cost)
                _save_retrieval_log(uid, conv_id_int, text, kb_hits,
                                    final_answer, model_source_label, cost)
            # 正常跑完才发结束事件
            yield _sse({'type': 'message_end',
                        'content': {'message_end': {'time_cost_ms': cost}}})

        resp = Response(stream_with_context(generate_local()),
                        mimetype='text/event-stream')
        resp.headers['Cache-Control'] = 'no-cache'
        resp.headers['X-Accel-Buffering'] = 'no'
        return resp

    # ═══════════ 分支 B：扣子云端（stream_run）═══════════
    payload = {
        'content': {'query': {'prompt': [{'type': 'text',
                                          'content': {'text': final_text}}]}},
        'type': 'query',
        'session_id': conv.coze_session_id or new_session_id(),
        'project_id': int(project_id),
    }
    if not conv.coze_session_id:
        conv.coze_session_id = payload['session_id']
        db.session.commit()

    # ── 带重试的发起请求 ──
    upstream, last_err = None, ''
    for attempt in range(retries + 1):
        try:
            upstream = requests.post(
                f'https://{site}/stream_run',
                headers={'Authorization': f'Bearer {token}',
                         'Content-Type': 'application/json'},
                json=payload,
                stream=True,
                timeout=(10, timeout_sec),
            )
            if upstream.status_code == 200:
                break
            last_err = upstream.text[:300]
            upstream.close()
        except requests.RequestException as e:
            last_err = str(e)[:300]
        upstream = None
        if attempt < retries:
            continue

    if upstream is None or upstream.status_code != 200:
        db.session.delete(user_msg)
        db.session.commit()
        code = upstream.status_code if upstream else 502
        return jsonify(code=code,
                       msg=f'智能体接口异常（已重试 {retries} 次）：{last_err}'), 200

    def generate():
        """旁路解析：转发原始 SSE 的同时累计 answer 文本，流结束后落库"""
        answer_parts = []
        time_cost = 0
        buffer = b''
        try:
            for chunk in upstream.iter_content(chunk_size=512):
                if not chunk:
                    continue
                yield chunk                       # 原样转发给前端
                buffer += chunk
                while b'\n\n' in buffer:
                    block, buffer = buffer.split(b'\n\n', 1)
                    line = next((l for l in block.decode('utf-8', 'replace').split('\n')
                                 if l.startswith('data:')), None)
                    if not line:
                        continue
                    try:
                        evt = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    c = evt.get('content') or {}
                    if evt.get('type') == 'answer' and c.get('answer'):
                        answer_parts.append(c['answer'])
                    elif evt.get('type') == 'message_end':
                        time_cost = (c.get('message_end') or {}).get('time_cost_ms', 0)
        finally:
            upstream.close()
            final_answer = ''.join(answer_parts).strip()
            _save_answer(conv_id_int, uid, final_answer, time_cost)
            _save_retrieval_log(uid, conv_id_int, text, kb_hits,
                                final_answer, model_source_label, time_cost)

    resp = Response(stream_with_context(generate()),
                    mimetype='text/event-stream')
    resp.headers['Cache-Control'] = 'no-cache'
    resp.headers['X-Accel-Buffering'] = 'no'   # 生产 Nginx 不缓冲
    return resp
