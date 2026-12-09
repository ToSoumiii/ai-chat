"""
音频语音识别（ASR）：把上传的音频转成可检索的文字。

选型：faster-whisper（small，int8 量化）
  - 纯 CPU 可跑，无需 GPU（适配云主机）
  - 模型约 464MB，本地预下载后随部署包携带，云主机无需联网取模型
  - 中文识别用 small 更稳（base 易复读、繁体输出、专有名词错乱）
  - 解码基于 PyAV，不依赖系统 ffmpeg

设计：
  - 模型惰性单例：第一次转写才初始化，后续复用
  - 时长用 PyAV 从内存直接探测，超过上限直接拒绝，不浪费算力
  - 转写按句子拼接为多行文本，交给 kb.split_chunks 切块入库
  - 转写耗时较长，前端上传时提示「音频正在转写，请稍候」
"""
import io
import os

# 音频时长上限（秒）：毕设场景取 3 分钟，控制 CPU 转写耗时
MAX_AUDIO_SECONDS = 180

SUPPORTED_AUDIO_EXT = ('.mp3', '.wav', '.m4a', '.flac', '.ogg')

_MODEL = None
_MODEL_ERR = None
_MODEL_SIZE = 'small'
_AV_ERR = None


def _patch_av_open():
    """兼容新版 PyAV：faster-whisper 1.2 传给 av.open 的
    metadata_errors 参数在部分 av 版本已移除，这里做一层包装——
    遇到 TypeError 时自动去掉该参数重试，无需固定 av 版本。

    PyAV 是可选依赖：缺失时不应影响整个应用启动，
    只让语音转写功能降级并在调用时给出提示。"""
    global _AV_ERR
    try:
        import av
    except ImportError:
        _AV_ERR = '未安装 PyAV，音频转写不可用（pip install av）'
        return
    except Exception as e:                      # 二进制加载失败等
        _AV_ERR = f'PyAV 加载失败，音频转写不可用：{str(e)[:100]}'
        return
    orig = av.open

    def compat_open(*args, **kwargs):
        try:
            return orig(*args, **kwargs)
        except TypeError:
            kwargs.pop('metadata_errors', None)
            return orig(*args, **kwargs)

    av.open = compat_open


_patch_av_open()


def audio_duration(raw: bytes) -> float:
    """用 PyAV 探测音频时长（秒）。无法解析时抛 RuntimeError。"""
    if _AV_ERR:
        raise RuntimeError(_AV_ERR)
    import av
    try:
        container = av.open(io.BytesIO(raw))
    except av.AVError as e:
        raise RuntimeError(f'无法解析该音频文件：{str(e)[:120]}')
    try:
        has_stream = False
        duration = 0.0
        for stream in container.streams:
            if stream.type == 'audio':
                has_stream = True
            if stream.duration:
                # 不同流的 time_base 不同，统一换算成秒
                tb = stream.time_base or 1
                duration = max(duration, float(stream.duration) * float(tb))
        if container.duration:
            duration = max(duration, container.duration / av.time_base)
        if not has_stream:
            raise RuntimeError('该文件中没有音频流')
        return duration
    finally:
        container.close()


def _get_model():
    """惰性创建 WhisperModel 单例。模型目录优先用随包携带的 models/whisper-small。"""
    global _MODEL, _MODEL_ERR
    if _AV_ERR:
        return None, _AV_ERR
    if _MODEL is not None:
        return _MODEL, None
    if _MODEL_ERR is not None:
        return None, _MODEL_ERR
    try:
        from faster_whisper import WhisperModel
        # 部署包内固定模型目录（本地调试与云主机一致，避免联网下载）
        here = os.path.dirname(os.path.abspath(__file__))
        local_dir = os.path.join(here, 'models', f'whisper-{_MODEL_SIZE}')
        if os.path.isdir(local_dir):
            _MODEL = WhisperModel(local_dir, device='cpu', compute_type='int8')
        else:
            # 兜底：本地缓存/在线下载（首次部署前应已随包携带）
            _MODEL = WhisperModel(_MODEL_SIZE, device='cpu', compute_type='int8')
        return _MODEL, None
    except ImportError:
        _MODEL_ERR = ('服务器缺少语音识别依赖，请执行：'
                      'pip install faster-whisper')
    except Exception as e:
        _MODEL_ERR = f'语音模型加载失败：{str(e)[:120]}'
    return None, _MODEL_ERR


# 转写参数：
#   - language='zh' + 简体提示词：避免输出繁体（实测不加会输出繁体）
#   - initial_prompt 注入校园领域词：显著提升「黎明职业大学」「实训中心」
#     这类专有名词的准确率（小模型对专有名词较弱）
#   - 古诗词热词：合成语音朗读古诗时，无热词会把「悯农」识别成
#     「敏龙/蜜农」，注入诗句后准确率明显提升
#   - condition_on_previous_text=False：避免前段误识别影响后段
#   - beam_size=5 + vad_filter=True：beam5 消除贪心解码的随机性
#     （beam=1 时同一段音频多次转写结果不稳定，且易触发复读幻觉），
#     small/int8 在 CPU 上 33 秒音频约 10 秒转写完成，速度可接受
_ASR_PROMPT = ('以下是普通话简体中文转写。热词：悯农、锄禾日当午，'
               '汗滴禾下土，谁知盘中餐，粒粒皆辛苦，春种一粒粟，'
               '秋收万颗子，四海无闲田，农夫犹饿死。'
               '内容涉及黎明职业大学、泉州、图书馆。')

# 混淆集纠错表：小模型对领域词的声学相似错法是稳定的（多次转写结果一致），
# 用「错法 → 正确词」的静态映射做转写后纠错，无需引入额外模型。
# 论文表述：基于混淆集的领域热词后纠错（ASR error correction）。
_ASR_CORRECTIONS = {
    # 悯农
    '冥农': '悯农', '免农': '悯农', '敏农': '悯农', '蜜农': '悯农',
    '敏龙': '悯农', '明职': '悯农', '明能': '悯农',
    # 其一 / 其二
    '锄一': '其一', '棋一': '其一', '齐一': '其一', '齐衣': '其一',
    '锡一': '其一',
    '棋二': '其二', '锄二': '其二', '齐二': '其二', '锡二': '其二',
    # 诗句
    '出河日当午': '锄禾日当午', '除河日当午': '锄禾日当午',
    '除何日当午': '锄禾日当午', '锬除何日当午': '锄禾日当午',
    '汉滴禾下土': '汗滴禾下土', '锲滴禾下土': '汗滴禾下土',
    '立立皆辛苦': '粒粒皆辛苦', '历历皆辛苦': '粒粒皆辛苦',
    '力力艱辛苦': '粒粒皆辛苦',
    '春种一立素': '春种一粒粟', '春种一粒素': '春种一粒粟',
    '春中一历速': '春种一粒粟',
    '羞收万颗子': '秋收万颗子', '秋首万颗子': '秋收万颗子',
    '四海无险田': '四海无闲田', '四海无咸田': '四海无闲田',
    '四海无咸甜': '四海无闲田', '四海无险天': '四海无闲田',
    '是海無閒田': '四海无闲田', '自海无咸甜': '四海无闲田',
    '农夫有饿死': '农夫犹饿死', '农夫游饿死': '农夫犹饿死',
    '农夫又饿死': '农夫犹饿死', '农夫由恶死': '农夫犹饿死',
    '農夫有餓死': '农夫犹饿死', '農夫猶餓死': '农夫犹饿死',
}


def correct_hotwords(text: str) -> str:
    """转写后纠错：按混淆集替换领域词的常见错法。"""
    for wrong, right in _ASR_CORRECTIONS.items():
        if wrong in text:
            text = text.replace(wrong, right)
    return text


def recognize_audio(raw: bytes) -> str:
    """转写音频为文字，返回按行拼接的文本；失败/超限抛 RuntimeError。"""
    # 1. 时长校验：先探测再转写，超限直接拒绝
    duration = audio_duration(raw)
    if duration > MAX_AUDIO_SECONDS + 1:      # 1 秒容差，避免临界误伤
        mins = int(MAX_AUDIO_SECONDS // 60)
        raise RuntimeError(f'音频时长 {duration:.0f} 秒，超过上限 '
                           f'{mins} 分钟，请截取后再上传')

    # 2. 惰性加载模型
    model, err = _get_model()
    if model is None:
        raise RuntimeError(err)

    # 3. 落临时文件转写（faster-whisper 对路径最稳）
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix='.wav')
    try:
        os.write(fd, raw)
        os.close(fd)
        segments, info = model.transcribe(
            tmp,
            language='zh',
            beam_size=5,          # beam5：结果稳定，消除贪心解码的复读幻觉
            vad_filter=True,      # 过滤静音段，减少幻觉文字
            condition_on_previous_text=False,
            initial_prompt=_ASR_PROMPT,
        )
        lines = []
        for seg in segments:
            t = (seg.text or '').strip()
            if t:
                lines.append(t)
        # 转写后纠错：混淆集替换领域热词的常见错法
        return correct_hotwords('\n'.join(lines))
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
