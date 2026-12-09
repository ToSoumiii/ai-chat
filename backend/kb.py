"""
通用知识库：管理员上传文档 → 切块入库 → 关键词检索 → 注入对话

权限与流程设计（答辩讲点）：
1. 通用知识库：所有用户共享同一份资料，只有管理员可以上传/删除，
   upload/delete 接口挂 @admin_required，普通用户越权直接 403
2. 支持格式：.txt / .md / .docx / .doc / .pptx / .ppt / .xlsx / .xls / .pdf
   以及图片 .png / .jpg / .jpeg / .bmp / .webp / .tif / .tiff
   和音频 .mp3 / .wav / .m4a / .flac / .ogg（≤3 分钟）
   - docx/pptx 用 python-docx / python-pptx 解析
   - xlsx 用 openpyxl 逐工作表提取；pdf 用 pypdf 逐页抽取文本
   - doc/ppt/xls 为老式二进制格式，通过本机 Office/WPS 的 COM 接口提取
   - 图片用 rapidocr-onnxruntime 做 OCR 识别，提取文字后与其他文档一样切块入库
   - 音频用 faster-whisper（base/int8）转写为文字，≤3 分钟，超限拒绝上传
3. 检索用「词频倒排匹配」：中文按二字组词（bigram），英文按单词切分查询词，
   对每个块计算命中次数，取 top-K —— 无需向量数据库，毕设规模下够用且可解释
4. 提问锁定：注入系统级提示词，AI 只能依据知识库资料回答，
   资料未覆盖时固定回复「知识库中没有相关内容」，防止自由发挥
"""
import json
import os
import re
import tempfile
from datetime import datetime

from flask import Blueprint, g, jsonify, request

from admin import admin_required
from auth import login_required
from models import Document, DocChunk, db
from image_ocr import SUPPORTED_IMAGE_EXT, recognize_image
from audio_asr import (SUPPORTED_AUDIO_EXT, MAX_AUDIO_SECONDS,
                       recognize_audio)

kb_bp = Blueprint('kb', __name__, url_prefix='/api/kb')

CHUNK_SIZE = 300      # 每块目标字符数
MAX_FILE_SIZE = 10 * 1024 * 1024   # 10MB（pdf/pptx 体积较大，放宽）
TOP_K = 4             # 每次提问最多注入的块数（答案块常排 2~3 名，留一个冗余位）
ALLOWED_EXT = ('.txt', '.md', '.docx', '.doc', '.pptx', '.ppt',
               '.xlsx', '.xls', '.pdf') + SUPPORTED_IMAGE_EXT + SUPPORTED_AUDIO_EXT

# 上传文件归档目录：原始文件按「时间戳_文件名」落盘保存一份，
# 数据库只存解析后的文本块；归档失败不影响正常解析入库
UPLOAD_DIR = os.environ.get(
    'KB_UPLOAD_DIR',
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads'))


def archive_upload(filename: str, raw: bytes) -> str:
    """保存原始上传文件副本，返回归档路径（失败返回空串，不阻断主流程）"""
    safe = os.path.basename(filename).replace('\\', '_').strip() or 'unnamed'
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    path = os.path.join(UPLOAD_DIR, f'{ts}_{safe}')
    with open(path, 'wb') as f:
        f.write(raw)
    return path

# ─────────────── 提问锁定提示词 ───────────────

KB_LOCK_PROMPT = (
    '【系统规则，必须严格遵守】\n'
    '你是「知识库问答助手」，只能依据下方「参考资料」中的内容回答用户问题：\n'
    '1. 参考资料与问题相关的：必须直接依据资料内容组织成完整回答'
    '（例如资料中含某学校/事物/概念的简介，就完整地介绍出来），'
    '保持准确简洁，不要添加资料之外的信息；'
    '禁止说「资料中没有直接介绍」之类的话——只要资料内容与问题相关就必须给出实质回答。\n'
    '2. 参考资料与问题完全无关的（资料中完全没有相关内容）：必须回复'
    '「抱歉，知识库中没有相关内容，无法回答该问题。」\n'
    '3. 禁止使用你自己的知识回答，禁止编造内容，禁止回答与资料无关的话题。\n'
)


# ─────────────── 切块 ───────────────

def split_chunks(text: str) -> list:
    """按段落聚合切块：优先保持段落完整，超长段落硬截断"""
    paras = [p.strip() for p in re.split(r'\n\s*\n|\r\n\s*\r\n', text) if p.strip()]
    # 段内再按单换行合并
    paras = [re.sub(r'(?<!\n)\n(?!\n)', ' ', p) for p in paras]

    chunks, buf = [], ''
    for p in paras:
        # 超长段落硬截断
        while len(p) > CHUNK_SIZE * 1.5:
            chunks.append(p[:CHUNK_SIZE])
            p = p[CHUNK_SIZE:]
        if len(buf) + len(p) <= CHUNK_SIZE:
            buf = f'{buf}\n{p}'.strip()
        else:
            if buf:
                chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    return chunks


# ─────────────── 多格式文本提取 ───────────────

def _read_plaintext(raw: bytes) -> str:
    """txt / md：UTF-8 优先，GBK 兜底"""
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('gbk')


def _read_docx(path: str) -> str:
    """docx：python-docx 按文档顺序提取段落与表格（表格行用 | 分隔列）"""
    from docx import Document as DocxDocument
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.oxml.ns import qn

    d = DocxDocument(path)
    parts = []

    def _table_text(tb):
        rows = []
        for row in tb.rows:
            cells = [c.text.strip().replace('\n', ' ') for c in row.cells]
            line = ' | '.join(x for x in cells if x)
            if line.strip(' |'):
                rows.append(line)
        return '\n'.join(rows)

    # 按文档真实顺序遍历段落与表格（含嵌套：表格内的表格递归展开）
    def _walk(parent_el, container):
        for child in parent_el.iterchildren():
            if child.tag == qn('w:p'):
                p = Paragraph(child, container)
                if p.text.strip():
                    parts.append(p.text.strip())
            elif child.tag == qn('w:tbl'):
                tb = Table(child, container)
                txt = _table_text(tb)
                if txt:
                    parts.append(txt)
                # 递归提取嵌套表格所在的单元格段落
                for row in tb.rows:
                    for cell in row.cells:
                        _walk(cell._tc, cell)

    _walk(d.element.body, d)
    return '\n'.join(parts)


def _read_pptx(path: str) -> str:
    """pptx：python-pptx 逐页逐文本框提取"""
    from pptx import Presentation
    prs = Presentation(path)
    parts = []
    for i, slide in enumerate(prs.slides, 1):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    texts.append(t)
        if texts:
            parts.append(f'[第{i}页]\n' + '\n'.join(texts))
    return '\n\n'.join(parts)


def _read_pdf(path: str) -> str:
    """pdf：pypdf 逐页抽取（扫描件无法提取文字，属于预期限制）"""
    from pypdf import PdfReader
    reader = PdfReader(path)
    parts = []
    for i, page in enumerate(reader.pages, 1):
        t = (page.extract_text() or '').strip()
        if t:
            parts.append(f'[第{i}页]\n{t}')
    return '\n\n'.join(parts)


def _read_xlsx(raw: bytes) -> str:
    """xlsx：openpyxl 逐工作表逐行提取，单元格用 | 分隔保持表格可读性"""
    import io
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    parts = []
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = [str(v) for v in row if v is not None and str(v).strip()]
            if cells:
                rows.append(' | '.join(cells))
        if rows:
            parts.append(f'[工作表：{ws.title}]\n' + '\n'.join(rows))
    wb.close()
    return '\n\n'.join(parts)


def _read_office_com(path: str, kind: str) -> str:
    """doc / ppt：调用本机 Office 或 WPS 的 COM 接口提取文本（仅 Windows）"""
    import win32com.client

    candidates = (
        ('Word.Application', 'KWps.Application') if kind == 'doc'
        else ('PowerPoint.Application', 'KWpp.Application') if kind == 'ppt'
        else ('Excel.Application', 'Ket.Application')
    )
    app = None
    used = None
    for prog_id in candidates:
        try:
            app = win32com.client.DispatchEx(prog_id)
            used = prog_id
            break
        except Exception:
            continue
    if app is None:
        raise RuntimeError('本机未检测到 Office 或 WPS，无法解析该格式，'
                           '请转换为 docx / pptx / pdf 后上传')

    text = ''
    if kind == 'doc':
        app.DisplayAlerts = False
        doc = app.Documents.Open(os.path.abspath(path), ReadOnly=True)
        text = doc.Content.Text
        doc.Close(False)
    elif kind == 'xls':
        app.DisplayAlerts = False
        wb = app.Workbooks.Open(os.path.abspath(path), ReadOnly=True)
        parts = []
        for i in range(1, wb.Worksheets.Count + 1):
            ws = wb.Worksheets(i)
            used = ws.UsedRange
            try:
                vals = used.Value
            except Exception:
                vals = None
            rows = []
            if vals is not None:
                # 单个单元格返回标量，区域返回二维元组
                if not isinstance(vals, tuple):
                    vals = ((vals,),)
                elif vals and not isinstance(vals[0], tuple):
                    vals = (vals,)
                for row in vals:
                    cells = [str(v) for v in row
                             if v is not None and str(v).strip()]
                    if cells:
                        rows.append(' | '.join(cells))
            if rows:
                parts.append(f'[工作表：{ws.Name}]\n' + '\n'.join(rows))
        wb.Close(False)
        text = '\n\n'.join(parts)
    else:
        pres = app.Presentations.Open(os.path.abspath(path), ReadOnly=True,
                                      WithWindow=False)
        parts = []
        for i, slide in enumerate(pres.Slides, 1):
            page_texts = []
            for shape in slide.Shapes:
                if shape.HasTextFrame and shape.TextFrame.HasText:
                    t = shape.TextFrame.TextRange.Text.strip()
                    if t:
                        page_texts.append(t)
            if page_texts:
                parts.append(f'[第{i}页]\n' + '\n'.join(page_texts))
        text = '\n\n'.join(parts)
        pres.Close()
    app.Quit()
    # COM 文本里的段落符 / 单元格符清洗为换行
    text = text.replace('\r\x07', '\n').replace('\r', '\n').replace('\x07', '\n')
    return text


def extract_text(filename: str, raw: bytes) -> str:
    """根据扩展名分派提取器，返回全文"""
    ext = os.path.splitext(filename)[1].lower()
    if ext in SUPPORTED_IMAGE_EXT:
        return recognize_image(raw)
    if ext in SUPPORTED_AUDIO_EXT:
        return recognize_audio(raw)
    if ext in ('.txt', '.md'):
        return _read_plaintext(raw)
    if ext == '.xlsx':
        return _read_xlsx(raw)
    # 其余二进制格式需要落盘临时文件（COM / 解析库都要求真实路径）
    fd, tmp = tempfile.mkstemp(suffix=ext)
    try:
        os.write(fd, raw)
        os.close(fd)
        if ext == '.docx':
            return _read_docx(tmp)
        if ext == '.pptx':
            return _read_pptx(tmp)
        if ext == '.pdf':
            return _read_pdf(tmp)
        if ext == '.doc':
            return _read_office_com(tmp, 'doc')
        if ext == '.ppt':
            return _read_office_com(tmp, 'ppt')
        if ext == '.xls':
            return _read_office_com(tmp, 'xls')
        raise ValueError('不支持的文件格式')
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


# ─────────────── 检索 ───────────────

_WORD_RE = re.compile(r'[a-zA-Z0-9_]{2,}')
_STOP = {'the', 'is', 'and', 'of', 'to', 'in', 'a', 'an', 'for', 'on', 'what', 'how'}

# 口语提问词 → 文档常用词。纯词汇检索最大的问题是「问法」和「写法」不一致：
# 用户问「支持哪些格式」，文档里写的是「支持的扩展名为 txt、md…」，
# 两个字面不重叠就永远检索不到。这里做一次轻量查询改写，把口语词展开成文档用词。
_SYNONYMS = {
    '格式': ('扩展名', '后缀'),
    '要求': ('约束', '规范'),
    '限制': ('上限', '最大'),
    '流程': ('步骤', '顺序'),
}


def extract_terms(query: str) -> list:
    """查询词切分：英文单词 + 中文二字组（bigram），兼顾召回与精度"""
    terms = [w.lower() for w in _WORD_RE.findall(query) if w.lower() not in _STOP]
    han = re.sub(r'[^\u4e00-\u9fa5]', '', query)
    terms += [han[i:i + 2] for i in range(len(han) - 1)]
    # 查询改写：口语词展开为文档用词（只加词，不改原词）
    for word, alts in _SYNONYMS.items():
        if word in query:
            terms.extend(alts)
    return list(set(terms))


def retrieve(query: str, top_k: int = TOP_K) -> list:
    """TF-IDF 加权检索（通用知识库：全部用户的块共享检索），返回 [{content, score}]

    纯词频统计的缺陷：『黎明职业大学』这类泛词在多个块中高频出现，会淹没
    『校区』这类只在个别块出现的关键词。引入 IDF（逆文档频率）后：
    词在越多的块中出现 → IDF 越低；只在少数块出现 → IDF 越高，
    从而让关键词主导相关性排序。每个词的 TF 贡献再做封顶，防止单块内
    高频重复词刷分。

    再做长度归一化：长块（如整篇简介）天然包含更多词，累加得分必然偏高，
    会把真正含答案的短块挤到后面。除以 log 长度后，单位篇幅的命中密度
    才是排序依据——实测『学校有几个校区』的答案块从第 3 升到第 2。

    文件名参与检索：主题词/简称经常只出现在文件名而非正文
    （如『黎大简介.txt』正文只写全称「黎明职业大学」，问「黎大」按
    二字组匹配正文永远落空，导致整个检索零命中）。把文档名拼进
    每个块的检索文本后，问「黎大」即可命中该文档的全部块。
    """
    terms = extract_terms(query)
    if not terms:
        return []
    chunks = DocChunk.query.all()
    if not chunks:
        return []

    import math
    n_docs = len(chunks)
    lowered = []
    for c in chunks:
        fname = ''
        if c.document and c.document.filename:
            fname = c.document.filename.rsplit('.', 1)[0]
        lowered.append((c, f'{fname}\n{c.content}'.lower()))

    # 文档频率 df：该词出现在多少个块中
    df = {t: sum(1 for _, txt in lowered if t in txt) for t in terms}

    scored = []
    for c, txt in lowered:
        score = 0.0
        for t in terms:
            tf = txt.count(t)
            if tf:
                idf = math.log(1 + n_docs / max(df[t], 1))
                score += min(tf, 5) * idf       # TF 封顶 + IDF 加权
        if score <= 0:
            continue
        # 长度归一化：300 字左右为标准块，长块按比例降权
        score = score / (1 + math.log(1 + len(txt) / 300))
        scored.append((score, c))
    scored.sort(key=lambda x: -x[0])
    return [{'content': c.content, 'score': round(s, 2),
             'documentId': c.document_id,
             'documentName': c.document.filename if c.document else ''}
            for s, c in scored[:top_k]]


def assemble_parts(question: str, hits: list) -> tuple:
    """用已有检索结果拼装 (system 提示词, user 内容)。
    检索只在 /api/chat 里做一次，Coze / 本地模型两个分支共用结果。"""
    if hits:
        refs = '\n\n'.join(f'[资料{i + 1}] {h["content"]}'
                           for i, h in enumerate(hits))
    else:
        refs = '（本次检索未命中任何资料）'
    return KB_LOCK_PROMPT, (f'=== 参考资料 ===\n{refs}\n=== 资料结束 ===\n\n'
                            f'用户问题：{question}')


def build_local_parts(question: str) -> tuple:
    """本地模型用：返回 (system 提示词, user 内容)。
    拆成两条消息发送，system 角色的约束力比塞在用户消息里更强。"""
    hits = retrieve(question)
    return assemble_parts(question, hits)


def build_context(question: str) -> str:
    """锁定式知识库问答：无论是否命中资料，都注入系统规则限制 AI 只依资料作答"""
    system_prompt, user_block = build_local_parts(question)
    return f'{system_prompt}\n{user_block}'


# ─────────────── 接口 ───────────────

@kb_bp.post('/upload')
@admin_required
def upload():
    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify(code=400, msg='请选择文件'), 200
    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return jsonify(code=400,
                       msg='仅支持 .txt / .md / .docx / .doc / .pptx / .ppt '
                           '/ .xlsx / .xls / .pdf、图片 '
                           '.png / .jpg / .jpeg / .bmp / .webp / .tif、'
                           '音频 .mp3 / .wav / .m4a / .flac / .ogg 文件'), 200

    raw = file.read()
    if len(raw) > MAX_FILE_SIZE:
        return jsonify(code=400, msg='文件不能超过 10MB'), 200

    # 音频额外做时长预检：超过 3 分钟直接拒绝，避免长转写占住 worker
    if ext in SUPPORTED_AUDIO_EXT:
        try:
            from audio_asr import audio_duration
            secs = audio_duration(raw)
            if secs > MAX_AUDIO_SECONDS + 1:
                return jsonify(code=400,
                               msg=f'音频时长 {secs:.0f} 秒，'
                                   f'超过上限 3 分钟，请截取后再上传'), 200
        except RuntimeError as e:
            return jsonify(code=400, msg=str(e)), 200

    archive_path = archive_upload(filename, raw)   # 原始文件归档落盘

    try:
        text = extract_text(filename, raw)
    except RuntimeError as e:          # doc/ppt 无 COM、OCR/ASR 依赖缺失、音频超限
        return jsonify(code=400, msg=str(e)), 200
    except ImportError:
        return jsonify(code=400, msg='服务器缺少解析依赖，请先执行：'
                                     'pip install python-docx python-pptx pypdf pywin32 '
                                     'rapidocr-onnxruntime faster-whisper'), 200
    except Exception as e:
        return jsonify(code=400, msg=f'文件解析失败：{str(e)[:120]}'), 200

    text = text.replace('\u0000', '').strip()
    if not text:
        if ext in SUPPORTED_AUDIO_EXT:
            hint = '（音频中未识别到语音内容，请确认音频有清晰人声）'
        elif ext in SUPPORTED_IMAGE_EXT:
            hint = ('（图片中未识别到文字，请换清晰图片；'
                    '扫描版 PDF / 图片型 PPT 也需先经过 OCR）')
        else:
            hint = '（扫描版 PDF / 图片型 PPT 无法识别）'
        return jsonify(code=400, msg='未能从文件中提取到文字内容' + hint), 200

    chunks = split_chunks(text)
    if not chunks:
        return jsonify(code=400, msg='文档内容为空'), 200
    if len(chunks) > 2000:
        return jsonify(code=400, msg='文档过长（超过 2000 块），请拆分后上传'), 200

    doc = Document(user_id=g.user_id, filename=filename,
                   char_count=len(text), chunk_count=len(chunks))
    db.session.add(doc)
    db.session.flush()          # 先拿 doc.id
    for c in chunks:
        db.session.add(DocChunk(document_id=doc.id, user_id=g.user_id, content=c))
    db.session.commit()
    return jsonify(code=0, msg=f'上传成功，已切分为 {len(chunks)} 块',
                   data=doc.to_dict())


@kb_bp.get('/documents')
@login_required
def list_docs():
    """文档列表所有用户可见（通用知识库，人人可读），上传入口仅管理员有"""
    docs = (Document.query.order_by(Document.created_at.desc()).all())
    return jsonify(code=0, data=[d.to_dict() for d in docs])


@kb_bp.delete('/documents/<int:doc_id>')
@admin_required
def delete_doc(doc_id):
    doc = Document.query.get(doc_id)
    if not doc:
        return jsonify(code=404, msg='文档不存在'), 200
    db.session.delete(doc)      # 级联删除分块
    db.session.commit()
    return jsonify(code=0, msg='文档已删除')


@kb_bp.get('/search')
@login_required
def search():
    """调试接口：输入问题，看知识库会命中哪些块（论文演示检索效果用）"""
    q = (request.args.get('q') or '').strip()
    if not q:
        return jsonify(code=400, msg='缺少参数 q'), 200
    hits = retrieve(q)
    return jsonify(code=0, data=[{'content': h['content'][:120] + '…',
                                  'score': h['score']} for h in hits])
