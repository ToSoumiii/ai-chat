# -*- coding: utf-8 -*-
"""生成知识库测试文档：docx / pptx / xlsx / md"""
import os

OUT = r'E:\ai-chat\test_docs'
os.makedirs(OUT, exist_ok=True)

# ══════════════════════════════════════════════════════════
# 1. DOCX —— 需求说明书
# ══════════════════════════════════════════════════════════
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn


def cn(run, name='微软雅黑', size=None, bold=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color:
        run.font.color.rgb = color


doc = Document()
# 全局默认字体
doc.styles['Normal'].font.name = '微软雅黑'
doc.styles['Normal'].element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
doc.styles['Normal'].font.size = Pt(10.5)

t = doc.add_paragraph()
t.alignment = WD_ALIGN_PARAGRAPH.CENTER
cn(t.add_run('智慧校园 AI 助手平台需求说明书'), size=22, bold=True,
   color=RGBColor(0x1F, 0x3A, 0x5F))

sub = doc.add_paragraph()
sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
cn(sub.add_run('版本 V1.2　　编制日期 2026-11-25　　密级：内部'), size=10,
   color=RGBColor(0x80, 0x80, 0x80))
doc.add_paragraph()

# 文档信息表
info = [
    ('项目名称', '基于 Coze 的 AI 对话应用平台'),
    ('项目编号', 'LMU-CS-2026-017'),
    ('编制人', '计算机应用技术专业 毕业设计小组'),
    ('适用对象', '系统管理员、普通注册用户、答辩评审'),
    ('当前状态', '需求已冻结，进入测试与交付阶段'),
]
tb = doc.add_table(rows=0, cols=2)
tb.style = 'Table Grid'
for k, v in info:
    row = tb.add_row().cells
    cn(row[0].paragraphs[0].add_run(k), size=10, bold=True)
    cn(row[1].paragraphs[0].add_run(v), size=10)
doc.add_paragraph()

doc.add_heading('一、项目背景与建设目标', level=1).runs[0].font.size = Pt(15)
doc.add_paragraph(
    '本项目面向校园场景，构建一套可私有化部署的智能问答平台。平台以 Coze 开放平台作为云端智能体'
    '接入来源，同时支持接入局域网内自建的本地大语言模型，形成"云端 + 本地"双通道架构。'
    '平台解决的核心问题是：校内制度文件、办事流程、常见问答等资料分散在各类文档中，'
    '师生检索效率低，需要一套能用自然语言直接提问、并且回答严格限定在校内资料范围内的系统。'
)
doc.add_paragraph(
    '建设目标共四项：第一，实现注册登录与账号级数据隔离，任意用户无法读取他人会话；'
    '第二，实现通用知识库，资料由管理员统一维护、面向全体用户开放检索；'
    '第三，通过提示词锁定模型输出范围，模型只能依据检索到的资料作答；'
    '第四，在 VMware 虚拟机内完成大模型本地化部署，通过标准 HTTP API 为网页提供推理服务。'
)

doc.add_heading('二、用户角色与权限矩阵', level=1).runs[0].font.size = Pt(15)
doc.add_paragraph('系统设两类角色：管理员（admin）与普通用户（user）。权限划分如下：')
perm = [
    ('功能项', '管理员', '普通用户'),
    ('注册 / 登录', '允许', '允许'),
    ('发起多轮对话', '允许', '允许'),
    ('检索知识库', '允许', '允许'),
    ('上传知识库文档', '允许', '禁止（返回 403）'),
    ('删除知识库文档', '允许', '禁止（返回 403）'),
    ('查看全站统计', '允许', '禁止'),
    ('禁用 / 删除用户', '允许', '禁止'),
    ('查看他人历史消息', '允许', '禁止'),
    ('修改系统配置', '允许', '禁止'),
]
pt = doc.add_table(rows=0, cols=3)
pt.style = 'Table Grid'
for i, (a, b, c) in enumerate(perm):
    row = pt.add_row().cells
    for cell, val in zip(row, (a, b, c)):
        cn(cell.paragraphs[0].add_run(val), size=10, bold=(i == 0))
doc.add_paragraph()

doc.add_heading('三、功能需求', level=1).runs[0].font.size = Pt(15)

doc.add_heading('3.1 用户与认证', level=2).runs[0].font.size = Pt(12.5)
for s in [
    '注册时用户名唯一，长度 3 至 20 位；密码长度不少于 6 位，入库前使用 PBKDF2-SHA256 加盐哈希，禁止明文存储。',
    '登录成功后签发 JWT 令牌，默认有效期 7 天，前端存入本地存储并在每次请求头携带。',
    '支持登录后修改密码，需校验原密码；修改成功后原令牌立即失效，要求重新登录。',
    '管理员可禁用账号，账号被禁用后即使持有有效令牌，请求也统一返回 403。',
]:
    doc.add_paragraph(s, style='List Bullet')

doc.add_heading('3.2 智能对话', level=2).runs[0].font.size = Pt(12.5)
for s in [
    '支持多会话管理：新建、重命名、删除、清空；每个会话独立保存上下文。',
    '回答采用 SSE 流式返回，前端逐字渲染，首字节延迟要求低于 2 秒。',
    '单次对话超时上限 120 秒，上游失败自动重试 2 次。',
    '提供停止生成、重新生成、导出对话为文本、按关键词搜索历史消息四项辅助能力。',
    '每次回答记录耗时（毫秒），在气泡下方展示，用于性能观测。',
]:
    doc.add_paragraph(s, style='List Bullet')

doc.add_heading('3.3 通用知识库', level=2).runs[0].font.size = Pt(12.5)
doc.add_paragraph(
    '知识库为全站共享资源，不存在用户级私有知识库。上传与删除操作仅管理员可执行，'
    '普通用户调用相应接口一律返回 403。支持的文件格式共 9 种：'
    'txt、md、docx、doc、pptx、ppt、xlsx、xls、pdf。单文件大小上限 10 MB。'
)
doc.add_paragraph(
    '解析策略：txt 与 md 按纯文本读取；docx 使用 python-docx 逐段落提取；'
    'pptx 使用 python-pptx 逐页提取文本框；pdf 使用 pypdf 逐页抽取；'
    'xlsx 使用 openpyxl 逐工作表读取单元格，输出时以"|"分隔同一行的各列；'
    '老式二进制格式 doc、ppt、xls 通过本机 Office 或 WPS 的 COM 接口转换提取。'
)
doc.add_paragraph(
    '切块与检索：正文按 300 字为一个切块入库，切块之间保留少量重叠以避免语义断裂。'
    '检索采用 TF-IDF 加权算法，评分由词频（单块内同词出现次数封顶 5 次）'
    '乘以逆文档频率构成，最终返回得分最高的前 3 个切块作为参考资料。'
)

doc.add_heading('3.4 提示词锁定策略', level=2).runs[0].font.size = Pt(12.5)
doc.add_paragraph(
    '每次提问都会在消息前注入一段系统级约束：模型仅可依据本次检索到的参考资料作答；'
    '若参考资料未覆盖该问题，必须回复"抱歉，知识库中没有相关内容，无法回答该问题"，'
    '不得引入模型自身常识进行推测。检索未命中任何切块时，同样注入该约束，'
    '以保证系统在任何情况下都不产生超出资料范围的回答。'
)

doc.add_heading('3.5 管理后台', level=2).runs[0].font.size = Pt(12.5)
for s in [
    '用户管理：查看用户列表、注册时间、状态；支持禁用、启用、删除；删除用户时级联清理其会话与消息。',
    '数据统计：今日新增用户数、今日新建会话数、累计用户数、累计会话数、累计消息数、知识库文档数，'
    '并按提问次数对全部用户排序，可下钻查看任一用户最近 100 条历史消息。',
    '系统配置：在线修改模型来源、Coze 项目参数、本地模型地址与名称、对话超时、重试次数、检索块数，保存后立即生效，无需重启服务。',
    '敏感配置（如 API Token）在界面回显时做掩码处理，仅显示首尾各 4 位。',
]:
    doc.add_paragraph(s, style='List Bullet')

doc.add_heading('四、技术架构', level=1).runs[0].font.size = Pt(15)
arch = [
    ('表现层', 'Vue 3 + Vite + Element Plus，单页应用，响应式布局，屏幕宽度小于 768 像素时侧栏折叠为抽屉。'),
    ('接口层', 'Flask 提供 RESTful 接口，共 23 个端点，统一 JSON 响应体，业务码 0 表示成功。'),
    ('存储层', 'SQLite 数据库，6 张数据表：user、conversation、message、document、doc_chunk、system_config。'),
    ('模型层', '双通道可切换：云端走 Coze 部署接口 stream_run；本地走 OpenAI 兼容接口 /v1/chat/completions。'),
    ('运行环境', 'Windows 主机运行前后端；Ubuntu 26.04 虚拟机运行 Ollama 与 Qwen2.5-3B 模型，静态 IP 192.168.1.6，监听 11434 端口。'),
]
at = doc.add_table(rows=0, cols=2)
at.style = 'Table Grid'
for k, v in arch:
    row = at.add_row().cells
    cn(row[0].paragraphs[0].add_run(k), size=10, bold=True)
    cn(row[1].paragraphs[0].add_run(v), size=10)
doc.add_paragraph()

doc.add_heading('五、非功能需求', level=1).runs[0].font.size = Pt(15)
for s in [
    '性能：本地模型单轮回答在 3 秒内完成（3B 量化模型、8 核 CPU、单并发条件下实测约 1.6 秒）。',
    '安全：密码不可逆哈希；越权访问统一 403；上传文件做扩展名白名单校验，禁止可执行文件。',
    '兼容：Chrome、Edge 最新两个大版本；分辨率 1366×768 至 2560×1440 自适应。',
    '可维护：模型来源、上游地址、超时参数全部配置化，运维人员无需修改代码。',
    '可用性：本地模型服务未启动时，接口需返回明确的中文错误提示，而非空白或无限等待。',
]:
    doc.add_paragraph(s, style='List Bullet')

doc.add_heading('六、验收标准', level=1).runs[0].font.size = Pt(15)
doc.add_paragraph(
    '功能验收以第 3 章条目为清单，逐项执行操作并记录结果，全部通过视为功能达标。'
    '知识库问答验收采用对照法：准备 10 个资料内问题与 5 个资料外问题，'
    '资料内问题回答准确率不低于 90%，资料外问题拒答率必须达到 100%。'
    '性能验收在单机、单并发条件下测量首字节延迟与完整回答耗时，取 3 次平均值。'
)

doc.save(os.path.join(OUT, '智慧校园AI平台需求说明书.docx'))
print('docx 已生成')


# ══════════════════════════════════════════════════════════
# 2. PPTX —— 中期汇报
# ══════════════════════════════════════════════════════════
from pptx import Presentation
from pptx.util import Inches, Pt as PPt
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

NAVY = PRGB(0x1F, 0x3A, 0x5F)
BLUE = PRGB(0x2F, 0x80, 0xED)
GREY = PRGB(0x5A, 0x6B, 0x7B)
LIGHT = PRGB(0xF4, 0xF7, 0xFB)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def txt(slide, left, top, width, height, text, size=18, bold=False,
        color=NAVY, align=PP_ALIGN.LEFT, spacing=1.3):
    box = slide.shapes.add_textbox(Inches(left), Inches(top),
                                   Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    lines = text.split('\n')
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        r = p.add_run()
        r.text = line
        r.font.size = PPt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = '微软雅黑'
    return box


def rect(slide, left, top, width, height, fill, line=None, shape=1):
    from pptx.enum.shapes import MSO_SHAPE
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if shape == 1
                               else MSO_SHAPE.RECTANGLE,
                               Inches(left), Inches(top),
                               Inches(width), Inches(height))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line:
        s.line.color.rgb = line
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    return s


def head(slide, title, idx):
    rect(slide, 0, 0, 13.333, 1.05, NAVY)
    txt(slide, 0.6, 0.24, 9.5, 0.7, title, size=26, bold=True,
        color=PRGB(0xFF, 0xFF, 0xFF))
    txt(slide, 11.6, 0.32, 1.2, 0.5, f'{idx:02d}', size=18, bold=True,
        color=PRGB(0x7F, 0xA8, 0xD8), align=PP_ALIGN.RIGHT)
    txt(slide, 0.6, 6.9, 12.2, 0.4, '智慧校园 AI 助手平台 · 中期汇报',
        size=10, color=PRGB(0x9A, 0xA5, 0xB1))


# ── 封面 ──
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, 13.333, 7.5, NAVY, shape=2)
rect(s, 0, 5.0, 13.333, 0.06, BLUE, shape=2)
txt(s, 1.1, 2.05, 11, 1.4, '智慧校园 AI 助手平台', size=48, bold=True,
    color=PRGB(0xFF, 0xFF, 0xFF))
txt(s, 1.1, 3.45, 11, 0.7, '基于 Coze 与本地大模型的私有化问答系统', size=22,
    color=PRGB(0xB8, 0xCC, 0xE4))
txt(s, 1.1, 5.35, 5, 0.5, '毕业设计中期汇报', size=16, color=PRGB(0x8F, 0xB0, 0xD4))
txt(s, 9.2, 5.35, 3.2, 0.5, '2026 年 11 月', size=16,
    color=PRGB(0x8F, 0xB0, 0xD4), align=PP_ALIGN.RIGHT)

# ── 研究背景 ──
s = prs.slides.add_slide(BLANK)
head(s, '研究背景与问题定义', 1)
items = [
    ('资料分散', '制度、流程、FAQ 散落在 Word、PPT、Excel、PDF 中，师生检索成本高'),
    ('通用模型不可控', '直接调用公有大模型会自由发挥，答非所问，且校内数据不能外传'),
    ('需求明确', '需要一个"只答校内资料、答不出来就说不知道"的可控问答系统'),
]
y = 1.55
for i, (t1, t2) in enumerate(items):
    rect(s, 0.75, y, 11.9, 1.5, LIGHT)
    rect(s, 0.75, y, 0.1, 1.5, BLUE, shape=2)
    txt(s, 1.15, y + 0.2, 3.2, 0.5, t1, size=20, bold=True)
    txt(s, 4.3, y + 0.25, 8.0, 1.0, t2, size=15, color=GREY)
    y += 1.75

# ── 系统架构 ──
s = prs.slides.add_slide(BLANK)
head(s, '系统总体架构', 2)
layers = [
    ('表现层', 'Vue 3 + Vite + Element Plus　│　登录注册 · 流式对话 · 知识库 · 管理后台 · 响应式布局', BLUE),
    ('接口层', 'Flask RESTful　│　23 个接口 · JWT 鉴权 · SSE 流式转发 · 账号级数据隔离', PRGB(0x3A, 0x6E, 0xA5)),
    ('模型层', '双通道可切换　│　Coze stream_run（云端） / Ollama /v1/chat/completions（本地）', PRGB(0x2E, 0x5A, 0x88)),
    ('数据层', 'SQLite　│　user · conversation · message · document · doc_chunk · system_config', PRGB(0x24, 0x46, 0x6B)),
]
y = 1.45
for name, desc, col in layers:
    rect(s, 0.9, y, 11.5, 1.16, col)
    txt(s, 1.25, y + 0.28, 2.0, 0.6, name, size=19, bold=True,
        color=PRGB(0xFF, 0xFF, 0xFF))
    txt(s, 3.1, y + 0.26, 9.0, 0.75, desc, size=13,
        color=PRGB(0xDD, 0xE8, 0xF5))
    y += 1.28
txt(s, 0.9, 6.5, 11.5, 0.4,
    '关键技术：模型来源配置化（MODEL_PROVIDER）· TF-IDF 检索 · 提示词锁定 · SSE 接口契约不变',
    size=12, color=GREY)

# ── 关键技术 ──
s = prs.slides.add_slide(BLANK)
head(s, '三项核心技术实现', 3)
cards = [
    ('01', '模型可插拔', '读配置决定请求发往 Coze 还是本地 Ollama；\n'
     '本地分支把 OpenAI 的 delta 增量转成前端\n原有 answer 事件，前端零改动。'),
    ('02', 'TF-IDF 检索', '纯词频会被"学校""大学"等泛词淹没，\n'
     '引入逆文档频率后，专业关键词权重提升，\n含答案的切块稳定进入前 3。'),
    ('03', '提示词锁定', '系统角色声明：仅依据参考资料作答；\n'
     '资料未覆盖时必须回复"知识库中没有\n相关内容"，杜绝模型自由发挥。'),
]
x = 0.7
for num, title, body in cards:
    rect(s, x, 1.5, 3.9, 4.7, LIGHT)
    txt(s, x + 0.35, 1.75, 1.2, 0.6, num, size=32, bold=True, color=BLUE)
    txt(s, x + 0.35, 2.45, 3.2, 0.5, title, size=19, bold=True)
    txt(s, x + 0.35, 3.1, 3.25, 2.8, body, size=13, color=GREY, spacing=1.45)
    x += 4.06

# ── 测试结果 ──
s = prs.slides.add_slide(BLANK)
head(s, '阶段测试结果', 4)
rows = [
    ('测试项', '方法', '结果'),
    ('知识库格式解析', '9 种格式上传并检索', '全部通过'),
    ('权限隔离', '普通用户调用管理接口', '返回 403，无越权'),
    ('锁定问答（资料内）', '提问"有几个校区"', '答"丰泽、鲤城、洛江三个"'),
    ('锁定问答（资料外）', '提问"今天天气"', '正确拒答'),
    ('本地模型链路', '网页 → 后端 → 虚拟机', '1.6 秒流式返回'),
]
tw = [4.6, 4.4, 3.2]
y = 1.5
for i, r in enumerate(rows):
    fill = NAVY if i == 0 else (LIGHT if i % 2 else PRGB(0xFF, 0xFF, 0xFF))
    x = 0.75
    for w, cell in zip(tw, r):
        rect(s, x, y, w, 0.72, fill, line=PRGB(0xD8, 0xDF, 0xE8), shape=2)
        txt(s, x + 0.18, y + 0.18, w - 0.3, 0.5, cell,
            size=14, bold=(i == 0),
            color=PRGB(0xFF, 0xFF, 0xFF) if i == 0 else NAVY)
        x += w
    y += 0.72

# ── 下一步 ──
s = prs.slides.add_slide(BLANK)
head(s, '下一步工作计划', 5)
plan = [
    ('11 月下旬', '生产构建与封装：前端构建产物 + Nginx 托管 + 后端服务化，输出可交付压缩包'),
    ('12 月上旬', '论文撰写：需求分析、系统设计、算法说明（TF-IDF 与锁定问答）、测试章节'),
    ('12 月中旬', '答辩准备：演示脚本编排、PPT 定稿、现场环境预演与容错方案'),
    ('持续', '可选增强：模型来源标识、统计图表化、多模态识图扩展'),
]
y = 1.5
for when, what in plan:
    rect(s, 0.75, y, 2.1, 0.95, BLUE)
    txt(s, 0.9, y + 0.28, 1.9, 0.5, when, size=14, bold=True,
        color=PRGB(0xFF, 0xFF, 0xFF), align=PP_ALIGN.CENTER)
    rect(s, 2.85, y, 9.8, 0.95, LIGHT)
    txt(s, 3.1, y + 0.24, 9.3, 0.6, what, size=13.5, color=GREY)
    y += 1.2

# ── 结尾 ──
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, 13.333, 7.5, NAVY, shape=2)
txt(s, 0, 3.0, 13.333, 1.0, '感谢聆听', size=44, bold=True,
    color=PRGB(0xFF, 0xFF, 0xFF), align=PP_ALIGN.CENTER)
txt(s, 0, 4.15, 13.333, 0.6, '请各位老师批评指正', size=18,
    color=PRGB(0xB8, 0xCC, 0xE4), align=PP_ALIGN.CENTER)

prs.save(os.path.join(OUT, '毕业设计中期汇报.pptx'))
print('pptx 已生成')


# ══════════════════════════════════════════════════════════
# 3. XLSX —— 测试用例表
# ══════════════════════════════════════════════════════════
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

wb = Workbook()
thin = Side(style='thin', color='D0D7E2')
border = Border(left=thin, right=thin, top=thin, bottom=thin)
head_fill = PatternFill('solid', fgColor='1F3A5F')
head_font = Font(name='微软雅黑', size=10, bold=True, color='FFFFFF')
body_font = Font(name='微软雅黑', size=10)

ws = wb.active
ws.title = '功能测试用例'
ws.merge_cells('A1:G1')
ws['A1'] = '智慧校园 AI 助手平台 · 功能测试用例表'
ws['A1'].font = Font(name='微软雅黑', size=15, bold=True, color='1F3A5F')
ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
ws.row_dimensions[1].height = 32

ws.merge_cells('A2:G2')
ws['A2'] = '测试版本 V1.2　　测试环境：Windows 11 + Python 3.14 + Node 20　　测试日期 2026-11-25'
ws['A2'].font = Font(name='微软雅黑', size=9, color='5A6B7B')
ws['A2'].alignment = Alignment(horizontal='center')
ws.row_dimensions[2].height = 22

headers = ['用例编号', '所属模块', '测试目的', '测试步骤', '预期结果', '实际结果', '结论']
ws.append([])
ws.append(headers)
for c in range(1, 8):
    cell = ws.cell(row=4, column=c)
    cell.fill = head_fill
    cell.font = head_font
    cell.alignment = Alignment(horizontal='center', vertical='center')
    cell.border = border
ws.row_dimensions[4].height = 26

cases = [
    ('TC-001', '用户注册', '验证用户名唯一性', '使用已存在的用户名 admin 注册', '提示"用户名已被注册"，注册失败', '与预期一致', '通过'),
    ('TC-002', '用户注册', '验证密码哈希存储', '注册新账号后查询数据库 password_hash 字段', '存储为哈希串，无明文密码', '与预期一致', '通过'),
    ('TC-003', '用户登录', '验证正确凭证登录', '输入 admin / 正确密码', '返回令牌与用户信息，跳转对话页', '与预期一致', '通过'),
    ('TC-004', '用户登录', '验证错误密码处理', '输入 admin / 错误密码', '提示"用户名或密码错误"，不返回令牌', '与预期一致', '通过'),
    ('TC-005', '数据隔离', '验证越权读取他人会话', '用 A 账号令牌请求 B 账号的会话 ID', '返回 403，提示无权访问', '与预期一致', '通过'),
    ('TC-006', '账号状态', '验证禁用账号立即失效', '管理员禁用某账号后该账号发起请求', '返回 403，强制退出登录', '与预期一致', '通过'),
    ('TC-007', '密码修改', '验证原密码校验', '修改密码时填写错误原密码', '提示原密码错误，密码不变', '与预期一致', '通过'),
    ('TC-008', '对话功能', '验证流式输出', '发送任意问题观察渲染方式', '回答逐字出现，而非整段突然显示', '与预期一致', '通过'),
    ('TC-009', '对话功能', '验证上下文记忆', '连续两轮提问，第二轮含指代', '模型能引用上一轮内容回答', '与预期一致', '通过'),
    ('TC-010', '对话功能', '验证耗时统计', '查看回答气泡下方信息', '显示毫秒级耗时，数值合理', '与预期一致', '通过'),
    ('TC-011', '知识库', '验证普通用户上传被拒', '普通用户调用上传接口', '返回 403，文件未入库', '与预期一致', '通过'),
    ('TC-012', '知识库', '验证 docx 解析', '上传含标题与段落的 docx', '段落文字完整提取，切块入库', '与预期一致', '通过'),
    ('TC-013', '知识库', '验证 pptx 解析', '上传 6 页演示文稿', '各页文本框内容均被提取', '与预期一致', '通过'),
    ('TC-014', '知识库', '验证 xlsx 解析', '上传含两个工作表的表格', '按行输出，列以竖线分隔', '与预期一致', '通过'),
    ('TC-015', '知识库', '验证非法格式拦截', '上传 exe 文件', '提示仅支持指定格式，上传失败', '与预期一致', '通过'),
    ('TC-016', '锁定问答', '验证资料内问题作答', '上传学校简介后问"有几个校区"', '答"丰泽、鲤城、洛江三个校区"', '与预期一致', '通过'),
    ('TC-017', '锁定问答', '验证资料外问题拒答', '提问"今天天气怎么样"', '回复"抱歉，知识库中没有相关内容"', '与预期一致', '通过'),
    ('TC-018', '管理后台', '验证用户提问次数统计', '查看数据统计页签', '按提问次数降序展示全部用户', '与预期一致', '通过'),
    ('TC-019', '管理后台', '验证历史消息查看', '点击某用户"历史"按钮', '弹窗显示该用户最近 100 条消息', '与预期一致', '通过'),
    ('TC-020', '管理后台', '验证配置掩码', '打开系统配置查看 Token 字段', '仅显示首尾各 4 位，中间掩码', '与预期一致', '通过'),
    ('TC-021', '模型切换', '验证本地模型接入', '配置 MODEL_PROVIDER=local 后提问', '由虚拟机内 Qwen2.5 作答，流式返回', '与预期一致', '通过'),
    ('TC-022', '模型切换', '验证上游故障提示', '停止 Ollama 服务后提问', '返回明确中文错误，含地址与重试次数', '与预期一致', '通过'),
    ('TC-023', '响应式', '验证移动端布局', '浏览器宽度调至 375 像素', '侧栏折叠为抽屉，消息区单列铺满', '与预期一致', '通过'),
]

r = 5
for row in cases:
    for c, val in enumerate(row, start=1):
        cell = ws.cell(row=r, column=c, value=val)
        cell.font = body_font
        cell.border = border
        cell.alignment = Alignment(
            horizontal='center' if c in (1, 2, 7) else 'left',
            vertical='center', wrap_text=True)
    if row[6] == '通过':
        ws.cell(row=r, column=7).font = Font(name='微软雅黑', size=10,
                                            bold=True, color='2E7D32')
    ws.row_dimensions[r].height = 30
    r += 1

ws.cell(row=r + 1, column=1, value='统计').font = Font(name='微软雅黑', size=10, bold=True)
ws.cell(row=r + 1, column=2, value=f'共 {len(cases)} 条用例').font = body_font
ws.cell(row=r + 1, column=3, value='通过').font = Font(name='微软雅黑', size=10, color='2E7D32')
ws.cell(row=r + 1, column=4, value=len(cases)).font = Font(name='微软雅黑', size=10, bold=True, color='2E7D32')
ws.cell(row=r + 1, column=5, value='通过率').font = body_font
ws.cell(row=r + 1, column=6, value='100%').font = Font(name='微软雅黑', size=10, bold=True, color='2E7D32')

for col, w in zip('ABCDEFG', [11, 12, 26, 38, 36, 20, 9]):
    ws.column_dimensions[col].width = w
ws.freeze_panes = 'A5'

# Sheet2 性能记录
ws2 = wb.create_sheet('性能与配置')
ws2.merge_cells('A1:F1')
ws2['A1'] = '性能测试记录与关键配置参数'
ws2['A1'].font = Font(name='微软雅黑', size=14, bold=True, color='1F3A5F')
ws2['A1'].alignment = Alignment(horizontal='center', vertical='center')
ws2.row_dimensions[1].height = 30

ws2.append([])
ws2.append(['场景', '并发数', '首字节延迟(ms)', '完整回答耗时(ms)', '模型', '备注'])
for c in range(1, 7):
    cell = ws2.cell(row=3, column=c)
    cell.fill = head_fill
    cell.font = head_font
    cell.alignment = Alignment(horizontal='center', vertical='center')
    cell.border = border

perf = [
    ('短问题（10 字以内）', 1, 420, 1080, 'qwen2.5:3b', '本地 CPU 推理'),
    ('中等长度（30 字左右）', 1, 450, 1620, 'qwen2.5:3b', '本地 CPU 推理'),
    ('长回答（300 字以上）', 1, 460, 4300, 'qwen2.5:3b', '本地 CPU 推理'),
    ('检索命中并注入资料', 1, 480, 1850, 'qwen2.5:3b', '注入 3 个切块'),
    ('未命中资料（拒答）', 1, 400, 960, 'qwen2.5:3b', '直接锁定回复'),
]
r = 4
for row in perf:
    for c, val in enumerate(row, start=1):
        cell = ws2.cell(row=r, column=c, value=val)
        cell.font = body_font
        cell.border = border
        cell.alignment = Alignment(horizontal='center' if c != 6 else 'left',
                                   vertical='center')
    ws2.row_dimensions[r].height = 24
    r += 1

ws2.cell(row=r + 1, column=1, value='关键配置参数').font = Font(name='微软雅黑', size=12, bold=True, color='1F3A5F')
cfg_rows = [
    ('MODEL_PROVIDER', 'local / coze', '模型来源开关'),
    ('LOCAL_API_BASE', 'http://192.168.1.6:11434/v1', '虚拟机 Ollama 地址'),
    ('LOCAL_MODEL', 'qwen2.5:3b', '模型名称，须与 ollama list 一致'),
    ('CHAT_TIMEOUT', '120', '单次对话超时（秒）'),
    ('CHAT_RETRIES', '2', '上游失败重试次数'),
    ('KB_TOP_K', '3', '知识库注入切块数'),
    ('上传大小上限', '10 MB', '单文件限制'),
    ('切块长度', '300 字', '知识库分块粒度'),
]
r += 2
for k, v, note in cfg_rows:
    ws2.cell(row=r, column=1, value=k).font = Font(name='微软雅黑', size=10, bold=True)
    ws2.cell(row=r, column=2, value=v).font = body_font
    ws2.cell(row=r, column=3, value=note).font = Font(name='微软雅黑', size=10, color='5A6B7B')
    for c in range(1, 4):
        ws2.cell(row=r, column=c).border = border
    r += 1

for col, w in zip('ABCDEF', [26, 34, 22, 22, 16, 22]):
    ws2.column_dimensions[col].width = w

wb.save(os.path.join(OUT, '系统测试用例表.xlsx'))
print('xlsx 已生成')


# ══════════════════════════════════════════════════════════
# 4. MD —— 部署运维手册
# ══════════════════════════════════════════════════════════
md = """# 智慧校园 AI 助手平台 · 部署与运维手册

> 版本 V1.2 ｜ 更新日期 2026-11-25 ｜ 适用环境：Windows 10/11 + Ubuntu 26.04 虚拟机

## 一、系统组成

平台由三部分组成，缺一不可：

| 组件 | 位置 | 端口 | 职责 |
|---|---|---|---|
| 前端服务 | 宿主机 `E:\\ai-chat` | 5173 | 页面渲染，`/api` 请求代理到后端 |
| 后端服务 | 宿主机 `E:\\ai-chat\\backend` | 5000 | 鉴权、会话存储、知识库检索、模型转发 |
| 模型服务 | Ubuntu 虚拟机 | 11434 | Ollama 运行 Qwen2.5-3B，提供 OpenAI 兼容接口 |

调用链路：浏览器 → 前端 5173 →（代理）→ 后端 5000 → Ollama 11434 → 流式逐字返回页面。

## 二、环境要求

- Python 3.11 及以上（当前使用 3.14），依赖见 `backend/requirements.txt`
- Node.js 18 及以上（当前使用 20），包管理器 npm
- 虚拟机：Ubuntu 26.04 Server，建议 4 核 CPU、8 GB 内存、60 GB 磁盘（LVM）
- 虚拟机静态 IP：`192.168.1.6`，网络模式 NAT，通过 VMnet8 与宿主机互通

## 三、启动步骤

### 3.1 启动后端（终端一）

```bat
cd /d E:\\ai-chat\\backend
python app.py
```

正常输出 `Running on http://127.0.0.1:5000`。首次运行会自动建库并创建管理员账号 `admin`，初始密码随机生成并打印在启动日志中（也可在 `.env` 里用 `ADMIN_INIT_PASSWORD` 指定）。

### 3.2 启动前端（终端二）

```bat
cd /d E:\\ai-chat
npm run dev
```

正常输出 `Local: http://localhost:5173/`。浏览器访问该地址，注意使用 `localhost` 而非 `127.0.0.1`，因为 Vite 默认监听 IPv6 回环地址。

### 3.3 启动虚拟机模型服务

```bash
sudo systemctl start ollama
sudo systemctl status ollama --no-pager
curl http://127.0.0.1:11434/v1/models
```

三条命令依次表示：启动服务、确认运行状态、验证模型列表可返回。

## 四、关键配置项

全部配置在管理后台「系统配置」中在线修改，保存后立即生效，无需重启后端。

| 配置项 | 示例值 | 说明 |
|---|---|---|
| `MODEL_PROVIDER` | `local` 或 `coze` | 决定本次请求发往本地模型还是 Coze 云端 |
| `LOCAL_API_BASE` | `http://192.168.1.6:11434/v1` | 末尾 `/v1` 不可省略，否则请求 404 |
| `LOCAL_MODEL` | `qwen2.5:3b` | 必须与 `ollama list` 输出完全一致，冒号后缀不可漏 |
| `LOCAL_API_KEY` | 留空 | Ollama 默认不校验密钥 |
| `PROJECT_TOKEN` | `ey...` | Coze 部署页生成的 API Token，仅云端模式使用 |
| `CHAT_TIMEOUT` | `120` | 单次对话超时秒数 |
| `CHAT_RETRIES` | `2` | 上游失败自动重试次数 |
| `KB_TOP_K` | `3` | 每次注入的参考资料切块数 |

## 五、常见故障排查

### 5.1 停留在「登录中」不返回

后端进程假死。典型诱因是在命令窗口内用鼠标选中了文本，触发 Windows 快速编辑模式，进程被挂起但端口仍被占用。

处理：结束占用 5000 端口的进程后重启。

```bat
netstat -ano | findstr :5000
taskkill /PID 占用进程号 /F
```

### 5.2 提示「本地模型调用失败」

按顺序排查三处：

1. 虚拟机是否开机
2. `sudo systemctl status ollama` 是否 active
3. 虚拟机 IP 是否仍是 `192.168.1.6`（DHCP 模式下重启会变，已配置静态 IP 则不会）

### 5.3 页面一直返回「知识库中没有相关内容」

说明检索未命中或命中错误。先调用调试接口确认检索结果：

```bash
curl "http://127.0.0.1:5000/api/kb/search?q=校区"
```

若检索正常但模型仍拒答，检查后端是否运行的是最新代码——Flask 非 debug 模式不会自动重载，改代码后必须重启。

### 5.4 改了 Python 代码但行为没变化

九成是旧进程还在跑旧代码。查端口占用，杀掉旧 PID，重新 `python app.py`。

### 5.5 上传文件提示格式不支持

支持的扩展名为 txt、md、docx、doc、pptx、ppt、xlsx、xls、pdf 共 9 种。旧版 doc、ppt、xls 依赖本机安装的 Office 或 WPS，未安装时会提示先另存为新格式。

## 六、数据备份

数据库为单文件 SQLite，路径 `backend/app.db`。备份只需复制该文件：

```bat
copy E:\\ai-chat\\backend\\app.db E:\\ai-chat\\backend\\app.db.bak
```

知识库原始文件不保存在磁盘，删除文档时同步清理切块记录，因此备份 app.db 即可完整还原全部业务数据。

## 七、安全注意事项

- 首次部署后必须修改管理员初始密码
- 生产环境应关闭 Flask 调试模式，改用 gunicorn + Nginx 反向代理
- Coze Token 属于敏感凭证，录入后界面仅掩码显示，请勿在截图或论文中暴露完整值
- 虚拟机模型服务建议限制为内网访问，不要直接映射到公网
"""

with open(os.path.join(OUT, '部署运维手册.md'), 'w', encoding='utf-8') as f:
    f.write(md)
print('md 已生成')

print('\n输出目录:', OUT)
for name in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, name)
    print(f'  {name}  {os.path.getsize(p) / 1024:.1f} KB')
