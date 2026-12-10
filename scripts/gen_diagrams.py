# -*- coding: utf-8 -*-
"""生成 README 用的技术示意图（系统架构 / RAG 流程 / 多模态处理）。

纯 Python + Pillow 绘制，不依赖任何外部模型或网络。
生成的图片为抽象示意图，不含任何真实界面、域名、账号或个人信息。

用法：
    python scripts/gen_diagrams.py

输出：
    docs/screenshots/architecture.png
    docs/screenshots/rag-flow.png
    docs/screenshots/multimodal-flow.png
"""
import math
import os
from PIL import Image, ImageDraw, ImageFont

DPR = 2  # 2 倍绘制后缩小，抗锯齿
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "docs", "screenshots")


def _font_path(bold=False):
    candidates = ([
        r"C:\Windows\Fonts\msyhbd.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ] if bold else [
        r"C:\Windows\Fonts\msyh.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ])
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[-1]


_FONT_CACHE = {}


def F(size, bold=False):
    key = (size, bold)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(_font_path(bold), size * DPR)
    return _FONT_CACHE[key]


def new_canvas(w, h, bg="#FFFFFF"):
    im = Image.new("RGB", (w * DPR, h * DPR), bg)
    return im, ImageDraw.Draw(im)


def save(im, name):
    w, h = im.size
    im = im.resize((w // DPR, h // DPR), Image.LANCZOS)
    path = os.path.join(OUT_DIR, name)
    im.save(path, "PNG", optimize=True)
    print("生成:", path, im.size)


def P(x, y):
    return (int(x * DPR), int(y * DPR))


def rbox(d, x1, y1, x2, y2, fill, outline=None, width=2, radius=12):
    kw = dict(fill=fill)
    if outline:
        kw["outline"] = outline
        kw["width"] = max(1, int(width * DPR))
    d.rounded_rectangle((int(x1 * DPR), int(y1 * DPR),
                         int(x2 * DPR), int(y2 * DPR)),
                        radius=int(radius * DPR), **kw)


def ctext(d, cx, cy, s, font, fill):
    bb = d.textbbox((0, 0), s, font=font)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    d.text((cx * DPR - w / 2, cy * DPR - h / 2 - bb[1]), s, font=font, fill=fill)


def ltext(d, x, y, s, font, fill, anchor="lt"):
    bb = d.textbbox((0, 0), s, font=font)
    oy = -bb[1] if "t" in anchor else 0
    d.text((int(x * DPR), int(y * DPR) + oy), s, font=font, fill=fill)


def arrow(d, x1, y1, x2, y2, color="#94A3B8", width=3, head=10):
    d.line([P(x1, y1), P(x2, y2)], fill=color, width=max(1, int(width * DPR)))
    ang = math.atan2(y2 - y1, x2 - x1)
    a1 = ang + math.pi - 0.5
    a2 = ang + math.pi + 0.5
    p1 = (x2 + head * math.cos(a1), y2 + head * math.sin(a1))
    p2 = (x2 + head * math.cos(a2), y2 + head * math.sin(a2))
    d.polygon([P(x2, y2), P(*p1), P(*p2)], fill=color)


def dash_arrow(d, x1, y1, x2, y2, color="#94A3B8", width=2, head=9, dash=8, gap=6):
    dist = math.hypot(x2 - x1, y2 - y1)
    ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
    pos = 0.0
    while pos < dist - head:
        seg = min(dash, dist - head - pos)
        d.line([P(x1 + ux * pos, y1 + uy * pos),
                P(x1 + ux * (pos + seg), y1 + uy * (pos + seg))],
               fill=color, width=max(1, int(width * DPR)))
        pos += dash + gap
    ang = math.atan2(y2 - y1, x2 - x1)
    a1, a2 = ang + math.pi - 0.5, ang + math.pi + 0.5
    d.polygon([P(x2, y2),
               P(x2 + head * math.cos(a1), y2 + head * math.sin(a1)),
               P(x2 + head * math.cos(a2), y2 + head * math.sin(a2))], fill=color)


INK = "#1E293B"
SUB = "#64748B"
FAINT = "#94A3B8"
PANEL = "#F8FAFC"

C = {
    "blue":    ("#3B82F6", "#DBEAFE"),
    "indigo":  ("#4F46E5", "#E0E7FF"),
    "cyan":    ("#0891B2", "#CFFAFE"),
    "purple":  ("#7C3AED", "#EDE9FE"),
    "green":   ("#059669", "#D1FAE5"),
    "amber":   ("#D97706", "#FEF3C7"),
}


def header(d, title, subtitle, w):
    ctext(d, w / 2, 40, title, F(30, True), INK)
    ctext(d, w / 2, 76, subtitle, F(15), SUB)


def pill(d, cx, cy, w, h, title, sub, tone):
    strong, soft = C[tone]
    rbox(d, cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, soft, strong, 2, 12)
    if sub:
        ctext(d, cx, cy - 11, title, F(16, True), strong)
        ctext(d, cx, cy + 13, sub, F(12), SUB)
    else:
        ctext(d, cx, cy, title, F(16, True), strong)


def layer_label(d, x, y, text, tone):
    strong, soft = C[tone]
    rbox(d, x, y - 15, x + 74, y + 15, soft, None, radius=15)
    ctext(d, x + 37, y, text, F(13, True), strong)


def diagram_architecture():
    W, H = 1200, 780
    im, d = new_canvas(W, H)
    header(d, "系统架构", "前后端分离 · 本地多模态 · Coze 云端生成", W)

    layer_label(d, 30, 130, "访问端", "blue")
    pill(d, 470, 130, 220, 62, "桌面浏览器", "", "blue")
    pill(d, 730, 130, 220, 62, "手机浏览器", "", "blue")
    arrow(d, 600, 164, 600, 190)

    layer_label(d, 30, 225, "前端", "blue")
    rbox(d, 330, 190, 870, 262, C["blue"][1], C["blue"][0], 2, 14)
    ctext(d, 600, 212, "Vue 3 · Vite · Element Plus", F(18, True), C["blue"][0])
    ctext(d, 600, 240, "SSE 流式渲染 · 会话/知识库管理 · 响应式布局", F(13), SUB)
    arrow(d, 600, 262, 600, 288)

    layer_label(d, 30, 315, "网关", "cyan")
    pill(d, 470, 315, 220, 62, "Vite 代理 /api", "开发环境", "cyan")
    pill(d, 730, 315, 220, 62, "Nginx 反向代理", "生产环境", "cyan")
    arrow(d, 600, 349, 600, 375)

    layer_label(d, 30, 435, "后端", "indigo")
    rbox(d, 130, 375, 1070, 500, C["indigo"][1], C["indigo"][0], 2, 14)
    ctext(d, 600, 397, "Flask · Gunicorn · SQLite", F(18, True), C["indigo"][0])
    mods = [("鉴权 auth", "JWT · PBKDF2"), ("对话 chat", "SSE 透传"),
            ("知识库 kb", "TF-IDF 检索"), ("多模态 multimodal", "OCR · ASR")]
    bw, gap, x0 = 205, 14, 153
    for i, (t, s) in enumerate(mods):
        x = x0 + i * (bw + gap)
        rbox(d, x, 418, x + bw, 484, "#FFFFFF", C["indigo"][0], 1.5, 10)
        ctext(d, x + bw / 2, 440, t, F(14, True), INK)
        ctext(d, x + bw / 2, 464, s, F(11.5), SUB)
    arrow(d, 600, 500, 600, 526)

    layer_label(d, 30, 585, "数据/能力", "purple")
    caps = [
        ("SQLite", "用户 · 会话 · 消息 · 文档", "green"),
        ("TF-IDF 检索", "二字组 · Top-4 召回", "cyan"),
        ("本地多模态", "rapidocr · Whisper small", "indigo"),
        ("Coze 云端", "大模型生成 · Token 仅存 .env", "purple"),
    ]
    bw, gap, x0 = 232, 16, 112
    for i, (t, s, tone) in enumerate(caps):
        x = x0 + i * (bw + gap)
        pill(d, x + bw / 2, 585, bw, 76, t, s, tone)

    ctext(d, W / 2, 700,
          "所有业务查询按 user_id 强制隔离 · 密钥 / 数据库 / 模型权重均不进入版本库",
          F(13), SUB)
    ctext(d, W / 2, 735,
          "图 1  系统分层架构示意图（非实际界面）", F(11), FAINT)
    save(im, "architecture.png")


def diagram_rag():
    W, H = 1200, 600
    im, d = new_canvas(W, H)
    header(d, "知识库问答流程（RAG）", "上传即入库 · 提问先检索 · 答案有出处", W)

    ctext(d, 60, 122, "① 入库流程", F(16, True), C["green"][0])
    up = [("上传文档", "txt/docx/pdf/…", "green"),
          ("文本提取", "去噪 · 清洗", "green"),
          ("切分切片", "按段落分块", "green"),
          ("TF-IDF 索引", "二字组加权", "cyan"),
          ("存入 SQLite", "document 表", "blue")]
    bw, gap, x0, y, bh = 196, 30, 60, 150, 78
    for i, (t, s, tone) in enumerate(up):
        x = x0 + i * (bw + gap)
        pill(d, x + bw / 2, y + bh / 2, bw, bh, t, s, tone)
        if i < len(up) - 1:
            arrow(d, x + bw + 4, y + bh / 2, x + bw + gap - 4, y + bh / 2)

    ctext(d, 60, 300, "② 问答流程", F(16, True), C["purple"][0])
    qa = [("用户提问", "", "blue"),
          ("相关度计算", "TF-IDF 打分", "cyan"),
          ("Top-4 召回", "文档名加权", "cyan"),
          ("拼接提示词", "问题 + 片段", "amber"),
          ("Coze 生成", "stream_run", "purple"),
          ("SSE 流式返回", "逐字输出", "indigo")]
    bw, gap, x0, y, bh = 165, 18, 60, 330, 78
    for i, (t, s, tone) in enumerate(qa):
        x = x0 + i * (bw + gap)
        pill(d, x + bw / 2, y + bh / 2, bw, bh, t, s, tone)
        if i < len(qa) - 1:
            arrow(d, x + bw + 2, y + bh / 2, x + bw + gap - 2, y + bh / 2)

    # 从「存入 SQLite」(入库末节点) 底部中心，指向「相关度计算」(问答检索节点) 顶部中心
    idx_last_cx = 60 + 4 * (196 + 30) + 196 / 2   # = 1062
    qa_calc_cx = 60 + 1 * (165 + 18) + 165 / 2     # = 325.5
    dash_arrow(d, idx_last_cx, 228, qa_calc_cx, 330,
               color="#CBD5E1", width=2, head=9)
    ctext(d, W / 2, 452,
          "检索使用入库时建立的索引：文档名参与权重、长度归一化抑制长文、中文二字组提升召回",
          F(13), SUB)
    ctext(d, W / 2, 520, "图 2  RAG 知识库问答流程图（抽象示意）", F(11), FAINT)
    save(im, "rag-flow.png")


def diagram_multimodal():
    W, H = 1200, 640
    im, d = new_canvas(W, H)
    header(d, "多模态输入处理", "图片与音频均在后端本地解析，云端只负责生成回答", W)

    def branch(cx, inp, proc, out, tone, title):
        ctext(d, cx, 122, title, F(16, True), C[tone][0])
        pill(d, cx, 165, 400, 62, inp[0], inp[1], tone)
        arrow(d, cx, 196, cx, 226)
        pill(d, cx, 262, 400, 72, proc[0], proc[1], tone)
        arrow(d, cx, 298, cx, 328)
        pill(d, cx, 364, 400, 62, out[0], out[1], tone)

    branch(320, ("图片 · .png/.jpg", "≤ 10MB"),
           ("rapidocr 本地 OCR", "PP-OCRv4 · 16MB · CPU"),
           ("文字内容", "参与后续问答"), "amber", "图片输入")
    branch(880, ("音频 · .mp3/.wav", "≤ 10MB · ≤ 180s"),
           ("faster-whisper small", "int8 量化 · CPU 推理"),
           ("文字内容", "混淆集纠错"), "cyan", "音频输入")

    arrow(d, 320, 395, 600, 466, color="#CBD5E1")
    arrow(d, 880, 395, 600, 466, color="#CBD5E1")
    rbox(d, 340, 466, 860, 538, C["purple"][1], C["purple"][0], 2, 14)
    ctext(d, 600, 490, "文字提问 → 知识库增强（Top-4）→ Coze 生成回答", F(15, True), C["purple"][0])
    ctext(d, 600, 518, "本地多模态只产出文字，不向云端上传原图 / 原音频", F(11.5), SUB)

    ctext(d, W / 2, 585, "图 3  多模态输入处理流程图（抽象示意）", F(11), FAINT)
    save(im, "multimodal-flow.png")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    diagram_architecture()
    diagram_rag()
    diagram_multimodal()
    print("全部完成")
