"""
图片文字识别（OCR）：把上传的图片转成可检索的文字。

选型：rapidocr-onnxruntime
  - 纯 CPU 可跑，无需 GPU（适配云主机）
  - 模型随 pip 包内置，部署时无需额外下载模型文件
  - 中英文识别准确率高，单图约 2~3 秒
  - 跨平台（Windows 本地调试 / Linux 云主机）

设计：
  - 引擎惰性单例：第一次识别才初始化，后续复用，避免每次上传都加载模型
  - 识别结果按行拼接为多行文本，交给 kb.split_chunks 切块入库
  - 未识别到文字时返回空串，由上层给出「图片中未识别到文字」提示
"""
import os
import tempfile

_engine = None
_engine_err = None

SUPPORTED_IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tif', '.tiff')


def _get_engine():
    """惰性创建 RapidOCR 单例。返回 (engine, error_msg)"""
    global _engine, _engine_err
    if _engine is not None:
        return _engine, None
    if _engine_err is not None:
        return None, _engine_err
    try:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
        return _engine, None
    except ImportError:
        _engine_err = ('服务器缺少 OCR 依赖，请执行：'
                       'pip install rapidocr-onnxruntime')
    except Exception as e:
        _engine_err = f'OCR 引擎初始化失败：{str(e)[:120]}'
    return None, _engine_err


def recognize_image(raw: bytes) -> str:
    """识别图片中的文字，返回按行拼接的文本；失败抛 RuntimeError。"""
    engine, err = _get_engine()
    if engine is None:
        raise RuntimeError(err)

    # RapidOCR 接受文件路径 / numpy 数组 / bytes，这里用临时文件最稳
    fd, tmp = tempfile.mkstemp(suffix='.png')
    try:
        os.write(fd, raw)
        os.close(fd)
        result, _ = engine(tmp)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass

    if not result:
        return ''
    # result: [([四点坐标], 文本, 置信度), ...]
    lines = [item[1].strip() for item in result if len(item) >= 2 and item[1].strip()]
    return '\n'.join(lines)
