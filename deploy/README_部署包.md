# AI 对话平台 · 云主机部署包

一套可直接部署到云服务器的完整运行包：前端静态文件 + Flask 后端 + Gunicorn + Nginx 配置 + 一键安装脚本。

> 第一次上线请先看 `deploy/云主机上线操作手册.md`，那份是按「买机器 → 传文件 → 装 → 验收 → 彩排」顺序写的操作流水；
> 本文档偏技术参考，讲清楚每个配置为什么这么设。

## 包含内容

```
ai-chat-cloud/
├── dist/                      前端构建产物（Vue 3 打包结果，约 1.2MB）
├── backend/                   后端源码
│   ├── app.py / auth.py / kb.py / admin.py / routes_chat.py ...
│   ├── requirements.txt       Python 依赖（pywin32 已按平台自动跳过）
│   └── app.db                 SQLite 数据库（含现有账号、会话、知识库 5 份文档 41 个切块）
├── deploy/
│   ├── probe.sh               环境体检脚本（拿到陌生机器先跑，只读不改）
│   ├── install.sh             一键安装脚本（核心）
│   ├── verify.sh              部署后自检脚本（7 组检查逐项打勾）
│   ├── gunicorn.conf.py       生产级 Gunicorn 配置（gthread 模型，适配 SSE）
│   ├── ai-chat.service        systemd 服务单元
│   ├── nginx-ai-chat.conf     站点配置（含 gzip 与 SSE 关闭缓冲）
│   ├── 云主机上线操作手册.md   从买机器到答辩彩排的完整流程（首次上线先看这份）
│   └── README.md              deploy 目录索引
└── README.md                  本文档（技术参考）
```

## 一、五分钟部署

### 1. 上传到服务器

在你 Windows 的 cmd / PowerShell 里执行（把 IP 换成你的云主机公网 IP）：

```
scp -r E:\ai-chat\release\ai-chat-cloud root@你的公网IP:/root/
```

嫌命令行麻烦就用 Xshell 配套的 Xftp、或宝塔面板的文件管理，直接拖拽整个 `ai-chat-cloud` 文件夹到 `/root/`。

### 2. 执行安装

```
ssh root@你的公网IP
cd /root/ai-chat-cloud
bash deploy/install.sh
```

脚本会自动完成 8 步：装系统依赖 → 复制后端 → 建虚拟环境装 Python 包 → 生成随机密钥 → 部署前端 → 启动 systemd 服务 → 配置并重载 Nginx → 自检。全程约 2~4 分钟，最后会打印访问地址和健康检查结果。

重复执行本脚本即为升级：服务器上已有的 `app.db` 会先备份到 `/root/ai-chat-db-*.db` 再保留，账号与知识库不会丢。
只有明确要清空数据时才加参数：`sudo bash deploy/install.sh --fresh`。

### 2.5 部署后自检

```
bash deploy/verify.sh
```

7 组检查（服务、端口、接口、前端、数据库、登录与统计、SSE 流式）逐项打勾，最后给出通过/提示/失败计数，退出码非 0 表示有失败项。

### 3. 开放端口

去**云厂商控制台 → 安全组**，放行 **80 端口**（入方向，0.0.0.0/0）。

然后浏览器打开 `http://你的公网IP` → 用 `admin` 登录。
密码见服务器上的 `/opt/ai-chat/backend/.env` 里 `ADMIN_INIT_PASSWORD=` 那一行（安装脚本随机生成，安装结束时也会打印一次）。

## 二、部署后必做的三件事

| 顺序 | 事项 | 原因 |
|---|---|---|
| 1 | 登录后立刻在「个人中心」改管理员密码 | 初始密码存在服务器 `.env` 里，属于凭证，别外传 |
| 2 | 在「管理后台 → 系统配置」配置模型来源 | 否则提问会报错（见下一节） |
| 3 | 系统配置里重设 Coze Token 或切到本地模型 | 原 Token 已随资源点耗尽失效 |

## 三、模型来源怎么配（关键）

云端服务器访问不到你家里电脑的内网地址 `192.168.1.6`，所以必须在下面三条路里选一条。打包时已把 `MODEL_PROVIDER` 设为 `coze`，避免一启动就去连不通的地址。

### 方案 A：云主机自己也装 Ollama（最推荐，独立可用）

4 核 8G 内存可用 3B 模型；2 核 4G 建议用 1.5B，速度快且内存占用约 1GB：

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:1.5b          # 约 1GB，国内可能被墙，见下方备选
```

然后管理后台填：

| 配置项 | 值 |
|---|---|
| MODEL_PROVIDER | `local` |
| LOCAL_API_BASE | `http://127.0.0.1:11434/v1` |
| LOCAL_MODEL | `qwen2.5:1.5b` |
| LOCAL_API_KEY | 留空 |

Ollama 默认只监听 `127.0.0.1`，**保持默认即可**——后端和它同机，无需对外开放 11434。

若 `ollama pull` 卡在 connection refused（Ollama 模型库走 Cloudflare），改用国内镜像：

```bash
cd ~ && wget -c https://hf-mirror.com/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
printf 'FROM /root/qwen2.5-1.5b-instruct-q4_k_m.gguf\n' > Modelfile
ollama create qwen2.5:1.5b -f Modelfile
```

### 方案 B：继续用 Coze 云端

充值资源点后在管理后台填新的 `PROJECT_TOKEN`，`MODEL_PROVIDER` 保持 `coze`。优点是零本地资源消耗，缺点是依赖外网与积分。

### 方案 C：内网穿透把家里 VM 暴露出去

frp / cpolar 把本机 11434 映射到公网，后台填映射后的地址。**不推荐用于答辩**——多一层依赖，现场网络一抖就演示失败。

## 四、常用运维命令

```bash
systemctl status ai-chat          # 后端状态
journalctl -u ai-chat -f          # 实时日志（排错第一入口）
systemctl restart ai-chat         # 改完后端代码后重启
systemctl restart nginx           # 改 Nginx 配置后重启
nginx -t                          # 校验 Nginx 配置语法
```

代码更新流程：本地改完 → 重新 `npm run build`（前端）或直接改 py（后端）→ 用 scp 覆盖对应文件 → `systemctl restart ai-chat`。

## 五、故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 浏览器打不开，连接超时 | 安全组未放行 80 | 控制台检查入方向规则 |
| 502 Bad Gateway | 后端服务没起来 | `journalctl -u ai-chat -n 50` 看堆栈 |
| 页面能开，登录转圈 | Nginx 到后端不通 | `curl http://127.0.0.1:5000/api/health` 直连测试 |
| 回答整段突然出现、不流式 | SSE 缓冲未关闭 | 确认 nginx 配置含 `proxy_buffering off` 与 `proxy_http_version 1.1` |
| 长回答中途截断 | 超时太短 | gunicorn `timeout` 与 nginx `proxy_read_timeout` 都需 ≥300s（已配好） |
| 上传文件报 413 | 请求体超限 | 检查 nginx `client_max_body_size`（已设 12m） |
| 上传老版 doc/ppt/xls 失败 | Linux 无 Office COM | 云上不支持这三种老格式，请另存为 docx/pptx/xlsx；其余 6 种正常 |
| 提问报「本地模型调用失败」 | 指向了不通的地址 | 后台把 `LOCAL_API_BASE` 改成 `127.0.0.1` 或切回 coze |
| 中文文件名解压乱码 | Windows zip 编码 | 本包内文件名均为英文，如遇乱码用 `unzip -O CP936 xx.zip` |

## 六、手工部署（不使用脚本时）

```bash
apt update && apt install -y python3-venv nginx
mkdir -p /opt/ai-chat /var/www/ai-chat
cp -r backend /opt/ai-chat/ && cp deploy/gunicorn.conf.py /opt/ai-chat/
cp -r dist/* /var/www/ai-chat/
python3 -m venv /opt/ai-chat/venv
/opt/ai-chat/venv/bin/pip install -r /opt/ai-chat/backend/requirements.txt gunicorn \
  -i https://pypi.tuna.tsinghua.edu.cn/simple
chown -R www-data:www-data /opt/ai-chat/backend
cp deploy/ai-chat.service /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now ai-chat
cp deploy/nginx-ai-chat.conf /etc/nginx/sites-available/ai-chat
ln -sf /etc/nginx/sites-available/ai-chat /etc/nginx/sites-enabled/ai-chat
rm -f /etc/nginx/sites-enabled/default && nginx -t && systemctl reload nginx
```

## 七、安全清单

- [ ] 已修改管理员初始密码
- [ ] `.env` 中 `SECRET_KEY` 为随机值（脚本已自动生成 64 位）
- [ ] 安全组只放行 22 / 80（及需要的 443），**不要放行 5000 与 11434**
- [ ] 若启用本地模型，`OLLAMA_HOST` 保持默认 `127.0.0.1`
- [ ] 定期备份 `/opt/ai-chat/backend/app.db`（全部业务数据都在这个文件里）
- [ ] 数据库内含测试账号 `pwdtest*`，可在管理后台删除

## 八、备份与迁移

```bash
# 备份
cp /opt/ai-chat/backend/app.db /root/app.db.$(date +%F)
# 恢复：停服务 → 覆盖 → 启动
systemctl stop ai-chat && cp /root/app.db.2026-11-25 /opt/ai-chat/backend/app.db && systemctl start ai-chat
```

知识库原始文件不入库，`app.db` 中的切块即为检索所用数据，因此**备份 app.db 就等于备份了全部业务数据**。
