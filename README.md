# ai-chat · 智慧校园 AI 问答平台

> 一个面向校园场景的多模态知识库问答系统。支持文字对话、截图识别、语音提问、文档知识库检索，前后端完整可部署。

基于 Coze（扣子）云端的智能体服务，前端不接触任何密钥，所有账号数据入库并按用户隔离。

```
浏览器 ──> Vite 代理(/api) ──> Flask 后端 ──┬── SQLite（user / conversation / message / document）
                                           ├── 本地检索（TF-IDF，知识库切片召回）
                                           ├── 本地多模态（OCR 识图 / Whisper 语音转写）
                                           └── Coze stream_run（Token 仅存于后端 .env）
```

<p align="center">
  <img src="docs/screenshots/architecture.png" alt="系统架构图" width="100%">
</p>

---

## 界面预览

<table>
<tr>
<td width="68%"><img src="docs/screenshots/home-desktop.jpg" alt="桌面端对话界面" width="100%"><br><sub>桌面端 · 对话 / 知识库 / 管理后台</sub></td>
<td width="32%" valign="top"><img src="docs/screenshots/home-mobile.jpg" alt="手机端对话界面" width="205"><br><sub>手机端 · 响应式布局</sub></td>
</tr>
</table>

> 截图中的域名、账号与知识库内容均已做脱敏处理，仅用于展示界面布局。

---

## 功能特性

**对话**
- SSE 流式输出，逐字打字效果，支持中途停止、重新生成
- 多轮上下文，由服务端维护并随会话重置
- 会话管理：新建、切换、重命名（首条消息自动命名）、删除、搜索
- 消息操作：复制、删除、导出 Markdown、显示真实耗时与字数

**多模态输入**
- **图片识别**：上传截图/照片，本地 OCR 提取文字后参与问答，不依赖云端视觉模型
- **语音提问**：上传录音自动转写为文字，针对校园词汇与古诗词做了混淆集纠错

| 类型 | 格式 | 限制 |
|---|---|---|
| 文档 | `.txt` `.md` `.docx` `.doc` `.pptx` `.ppt` `.xlsx` `.xls` `.pdf` | 单文件 ≤ 10MB |
| 图片 | `.png` `.jpg` `.jpeg` `.bmp` `.webp` `.tif` `.tiff` | 单文件 ≤ 10MB |
| 音频 | `.mp3` `.wav` `.m4a` `.flac` `.ogg` | 单文件 ≤ 10MB，时长 ≤ 180 秒 |

<p align="center">
  <img src="docs/screenshots/multimodal-flow.png" alt="多模态输入处理流程" width="100%">
</p>

**知识库问答**
- 上传文档入库，自动切片、去噪、建立索引
- 提问时按 TF-IDF 相关度召回 Top-4 片段，拼接进提示词后再交给大模型
- 文档名参与检索权重，支持中文二字组切分与长度归一化

<p align="center">
  <img src="docs/screenshots/rag-flow.png" alt="知识库问答流程（RAG）" width="100%">
</p>

**账号与安全**
- 注册 / 登录 / 退出，密码 PBKDF2 哈希存储
- JWT（7 天有效期），前端 localStorage 持久化，刷新不掉线
- 所有业务查询强制 `user_id` 过滤，单人操作二次校验归属，越权返回 403
- 密钥、数据库、模型、虚拟环境全部不纳入版本库

---

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | Vue 3 · Vite · Element Plus · marked |
| 后端 | Flask 3 · Flask-SQLAlchemy · Gunicorn |
| 数据库 | SQLite（零配置，单文件） |
| 鉴权 | itsdangerous JWT + werkzeug PBKDF2 |
| 对话 | Coze OpenAPI `stream_run`（SSE 透传） |
| OCR | rapidocr-onnxruntime（模型随 pip 包，无需额外下载） |
| 语音 | faster-whisper `small` + int8 量化（CPU 可跑，首次加载约 10 秒） |
| 检索 | 自实现 TF-IDF + 中文二字组 + 混淆集纠错 |

---

## 目录结构

```
ai-chat/
├── backend/                 Flask 服务端
│   ├── app.py               入口、蓝图注册、上传体积限制
│   ├── auth.py              注册登录、JWT、@login_required
│   ├── models.py            ORM 模型（user / conversation / message / document）
│   ├── routes_chat.py       流式对话接口（SSE）
│   ├── routes_conv.py       会话与消息 CRUD
│   ├── routes_me.py         当前用户信息
│   ├── kb.py                知识库：解析、切片、检索、入库
│   ├── image_ocr.py         图片 OCR
│   ├── audio_asr.py         语音转写 + 热词 + 混淆集纠错
│   ├── admin.py             管理端辅助脚本
│   ├── requirements.txt     Python 依赖
│   ├── .env.example         环境变量模板
│   └── models/              语音模型目录（不入库，需自行下载）
├── src/                     前端源码
│   ├── App.vue              主界面（会话列表 + 聊天区 + 输入区）
│   ├── api/backend.js       接口封装（含 SSE 读取）
│   └── main.js / style.css
├── deploy/                  部署资料
│   ├── install.sh           一键安装脚本
│   ├── nginx-ai-chat.conf   Nginx 站点配置（含 SSE 关闭缓冲）
│   ├── ai-chat.service      systemd 服务
│   ├── gunicorn.conf.py     Gunicorn 配置
│   ├── verify.sh            部署自检
│   └── *.md                 部署指南 / 云主机上线手册 / 本地模型指南
├── scripts/                 辅助脚本（发布打包、TTS 生成、接口自检）
├── .env.example             环境变量模板
├── package.json
└── vite.config.js           开发代理：/api → 127.0.0.1:5000
```

> 知识库测试文档、语音样本等个人资料未包含在仓库中（已在 `.gitignore` 排除）。
> 需要验证功能时，可自行上传任意 `.txt` / `.docx` / `.pdf`，或一段 1 分钟内的中文录音。

---

## 快速开始

### 0. 前置环境

| 软件 | 版本 | 说明 |
|---|---|---|
| Python | 3.10 ~ 3.12 | 建议 3.12 |
| Node.js | 20 或以上 | Vite 8 要求 |
| Git | 任意较新版本 | 用于克隆 |

### 1. 克隆代码

```bash
git clone https://github.com/ToSoumiii/ai-chat.git
cd ai-chat
```

### 2. 安装后端依赖

```bash
# 建议使用虚拟环境，避免污染全局
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r backend/requirements.txt
```

> `faster-whisper` 会拉入 `ctranslate2`、`av` 等二进制依赖，约 300MB，安装需要几分钟。

### 3. 下载语音模型（**必须**，仓库未包含）

`faster-whisper small` 模型约 464MB，超过 GitHub 单文件限制，未随仓库提供。放到 `backend/models/whisper-small/`，目录内需包含 `config.json`、`model.bin`、`tokenizer.json`、`vocabulary.txt`。

国内网络建议走镜像下载：

```bash
pip install -U huggingface_hub
set HF_ENDPOINT=https://hf-mirror.com          # Windows cmd
# export HF_ENDPOINT=https://hf-mirror.com    # macOS / Linux

hf download Systran/faster-whisper-small --local-dir backend/models/whisper-small
```

若该目录不存在，程序会退化为按名称 `small` 从 HuggingFace 在线拉取（国内通常失败）。

### 4. 配置环境变量

```bash
# Windows
copy backend\.env.example backend\.env
# macOS / Linux
cp backend/.env.example backend/.env
```

编辑 `backend/.env`：

| 变量 | 必填 | 说明 |
|---|---|---|
| `PROJECT_ID` | ✅ | Coze 项目 ID，见部署页调用示例 |
| `PROJECT_TOKEN` | ✅ | Coze 部署页「管理 API Token」生成的令牌（`ey` 开头，只显示一次） |
| `COZE_SITE` | ✅ | 智能体部署域名，形如 `xxxx.coze.site` |
| `SECRET_KEY` | ✅ | JWT 签名密钥，上线前改成随机长字符串 |
| `ADMIN_INIT_PASSWORD` | ⬜ | 首次启动创建 `admin` 账号时的初始密码。**留空则随机生成**，只在启动日志里打印一次（推荐） |

> 仓库中不含任何固定密码。首次启动时后台会自动创建管理员账号：
> - 已配置 `ADMIN_INIT_PASSWORD` → 用该值登录
> - 未配置 → **随机生成**，在终端日志里打印（形如 `[init] 初始密码（随机生成，只显示这一次）：xxxx`），记下来即可
>
> 忘记密码时：`python backend/reset_admin.py 新密码`

> 没有 Coze 项目时对话功能无法使用；图片识别、语音转写、知识库检索均为本地能力，可单独验证。

### 5. 安装前端依赖

```bash
npm install
```

### 6. 启动（两个终端）

```bash
# 终端 1：后端
cd backend
python app.py                 # http://127.0.0.1:5000

# 终端 2：项目根目录
npm run dev                   # http://localhost:5173
```

打开 `http://localhost:5173` → 注册账号（用户名 2~20 字符，密码 ≥ 6 位）→ 开始对话。

若需要进入管理后台（用户管理 / 参数配置 / 统计），用 `admin` 账号登录，密码见首次启动时的终端输出。

---

## 生产部署

`deploy/` 提供完整方案，思路为 **Gunicorn + Nginx + systemd**：

```bash
gunicorn -c deploy/gunicorn.conf.py app:app        # 后端仅监听 127.0.0.1:5000
npm run build                                       # 前端产物在 dist/
```

Nginx 负责静态站点与 `/api` 反代。**SSE 必须关闭缓冲**，否则打字机效果会变成一次性输出：

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:5000;
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 300s;
    proxy_set_header X-Accel-Buffering no;
}
```

详细步骤见 `deploy/部署指南.md` 与 `deploy/云主机上线操作手册.md`。

---

## 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/register` · `/api/auth/login` | 注册 / 登录，返回 JWT |
| GET | `/api/auth/me` | 当前用户 |
| GET / POST | `/api/conversations` | 会话列表 / 新建 |
| PUT / DELETE | `/api/conversations/<id>` | 重命名 / 删除（校验归属） |
| POST | `/api/conversations/<id>/clear` | 清空消息并重置上下文 |
| GET | `/api/conversations/<id>/messages` | 历史消息 |
| DELETE | `/api/messages/<id>` | 删除单条消息 |
| POST | `/api/chat` | 流式对话（SSE） |
| GET / POST | `/api/kb/documents` | 知识库文档列表 / 上传 |
| DELETE | `/api/kb/documents/<id>` | 删除文档 |

除注册登录外，所有接口需在请求头携带 `Authorization: Bearer <token>`。

---

## 常见问题

**Q：对话气泡显示「智能体接口异常（HTTP 401）」**
`PROJECT_TOKEN` 失效或填错。到 Coze 部署页重新生成令牌，粘贴进 `backend/.env` 后重启后端。

**Q：语音识别不准，出现「敏龙」「冥农」之类错词**
确认 `backend/models/whisper-small/` 存在（不是 `whisper-base`），且后端已重启。项目内置 30+ 组混淆集纠错，覆盖校园与古诗词常见误识别。

**Q：第一次上传语音后卡了十几秒**
正常。模型首次加载进内存约 10 秒，之后同一进程内复用。

**Q：git 推送报 `CRYPT_E_NO_REVOCATION_CHECK` 或证书错误**
本机或网络存在 HTTPS 中间层（安全软件、校园网审计）。临时方案：
```bash
git config http.sslVerify false
```

**Q：前端能打开但接口全 404**
Vite 代理未生效。确认 `vite.config.js` 中 `/api` 指向 `http://127.0.0.1:5000`，且后端已启动。

**Q：忘记管理员密码了怎么办**

```bash
python backend/reset_admin.py 新密码
# 或留空自动生成随机密码
python backend/reset_admin.py
```

云主机上用服务所在的 Python 环境执行，例如 `/opt/ai-chat/.venv/bin/python backend/reset_admin.py 新密码`。

**Q：知识库上传文档后提问仍答非所问**
确认文档已成功解析（列表能看到切片数量）；单篇过短（< 200 字）时检索命中率会下降。

---

## 隐私与安全

本仓库**不包含**任何密钥、用户数据与模型权重：

- `backend/.env`（含 Coze Token）— 已排除
- `backend/app.db`（含注册用户与聊天记录）— 已排除
- `backend/models/`（605MB 模型）— 已排除
- 各虚拟环境（`.ocrvenv` / `.testvenv` / `.venv`）与 `node_modules` — 已排除
- `release/` 打包产物 — 已排除

克隆后请自行创建 `.env` 并填入自己的凭证，切勿把真实 Token 提交到公开仓库。

---

## 已知限制

- 语音识别为 CPU 推理，接近 180 秒的长音频转写约需 20~40 秒
- 检索为 TF-IDF 词面匹配，不理解语义，同义改写可能召回失败
- SQLite 适合单机与毕设规模，高并发场景需换 PostgreSQL / MySQL
- 未做多租户，知识库全局共享（会话数据按用户隔离）

---

## License

本项目用于课程设计与毕业设计演示。如需商用请自行评估第三方依赖（Coze API、faster-whisper、rapidocr）的授权条款。
