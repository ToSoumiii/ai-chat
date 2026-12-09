#!/usr/bin/env bash
# ============================================================
#  AI 对话平台 · 云主机一键部署脚本
#  适用：Ubuntu 20.04 / 22.04 / 24.04（Debian 11/12 同理）
#
#  用法（在包根目录执行，二选一）：
#      sudo bash deploy/install.sh          # 首次部署；已有数据库会自动保留
#      sudo bash deploy/install.sh --fresh  # 覆盖安装，丢弃服务器上的旧数据
#
#  目录约定：
#      /opt/ai-chat          后端代码 + venv
#      /opt/ai-chat/backend  应用与 app.db
#      /var/www/ai-chat      前端静态文件
# ============================================================
set -euo pipefail

# 脚本位于 <包>/deploy/install.sh，因此包根目录是它的上一级
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_DIR="$(cd "$DEPLOY_DIR/.." && pwd)"

APP_DIR=/opt/ai-chat
WEB_DIR=/var/www/ai-chat
DB_BAK=""
KEEP_DB=0
FRESH=0

for arg in "$@"; do
    case "$arg" in
        --fresh) FRESH=1 ;;
        -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
        *) echo "未知参数：$arg（可用：--fresh）"; exit 1 ;;
    esac
done

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
info() { echo -e "${GREEN}[OK]${NC} $*"; }
step() { echo -e "\n${YELLOW}▶ $*${NC}"; }
warn() { echo -e "${YELLOW}[注意]${NC} $*"; }
fail() { echo -e "${RED}[失败]${NC} $*"; exit 1; }

# ---------- 后端端口选择 ----------
# 默认 5000；若被其他服务占用（信创/麒麟机器常有预装 Python 服务占 5000），自动改用 5001
BACKEND_PORT=5000
if ss -lnt 2>/dev/null | grep -qE ':(5000)\s'; then
    OWNER=$(ss -lntp 2>/dev/null | grep -E ':(5000)\s' | grep -oP '(?<="\()[^"]+' | head -1 || true)
    warn "5000 端口已被占用（进程：${OWNER:-未知}），后端自动改用 5001"
    BACKEND_PORT=5001
fi

# ---------- 前置检查 ----------
[ "$(id -u)" -eq 0 ] || fail "请用 root 运行：sudo bash deploy/install.sh"
[ -d "$PKG_DIR/dist" ] || fail "找不到 $PKG_DIR/dist，请确认在解压后的 ai-chat-cloud 包内执行"
[ -d "$PKG_DIR/backend" ] || fail "找不到 $PKG_DIR/backend，包不完整"
command -v apt-get >/dev/null || fail "本脚本仅支持 Debian/Ubuntu，其他发行版请参考 README 手工部署"

if ss -lntp 2>/dev/null | grep -qE ':(80)\s'; then
    warn "80 端口已被占用，可能是已装过 Web 服务（如 Apache/宝塔）"
    ss -lntp | grep -E ':(80)\s' || true
    warn "若冲突请先停止占用进程，或改 deploy/nginx-ai-chat.conf 的 listen 端口"
fi

echo "============================================================"
echo " AI 对话平台 · 云主机部署"
echo " 包目录：$PKG_DIR"
echo " 模式  ：$([ $FRESH -eq 1 ] && echo '覆盖安装（丢弃旧数据）' || echo '保留旧数据')"
echo "============================================================"

# ---------- 1. 系统依赖 ----------
step "1/8 安装系统依赖（python3-venv / nginx / curl / OCR图形库）"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
# libgl1 + libglib2.0-0：opencv-python 无图形界面服务器运行必需，缺了图片OCR会报 libGL.so.1 错误
apt-get install -y -qq python3 python3-venv python3-pip nginx curl ca-certificates libgl1 libglib2.0-0 >/dev/null
info "系统依赖就绪：$(python3 --version)（含图片 OCR 所需图形库）"

# ---------- 2. 备份并部署后端 ----------
step "2/8 部署后端到 $APP_DIR"
mkdir -p "$APP_DIR" "$WEB_DIR"

if [ -f "$APP_DIR/backend/app.db" ] && [ "$FRESH" -eq 0 ]; then
    DB_BAK="/root/ai-chat-db-$(date +%Y%m%d_%H%M%S).db"
    cp "$APP_DIR/backend/app.db" "$DB_BAK"
    KEEP_DB=1
    info "发现已有数据库，已备份到 $DB_BAK（本次安装保留该数据）"
fi

if systemctl is-active --quiet ai-chat 2>/dev/null; then
    systemctl stop ai-chat
    info "已停止旧的后端服务"
fi

rm -rf "$APP_DIR/backend"
cp -r "$PKG_DIR/backend" "$APP_DIR/backend"
rm -rf "$APP_DIR/backend/__pycache__"
cp "$DEPLOY_DIR/gunicorn.conf.py" "$APP_DIR/gunicorn.conf.py"
sed -i "s/127\.0\.0\.1:5000/127.0.0.1:${BACKEND_PORT}/" "$APP_DIR/gunicorn.conf.py"

if [ "$KEEP_DB" -eq 1 ]; then
    cp "$DB_BAK" "$APP_DIR/backend/app.db"
    info "已恢复原有数据库（账号/会话/知识库均保留）"
else
    info "后端代码已复制（使用包内数据库）"
fi

# ---------- 3. Python 环境 ----------
step "3/8 创建虚拟环境并安装依赖（清华源，约 1~3 分钟）"
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
    python3 -m venv "$APP_DIR/venv" || fail "创建虚拟环境失败，请确认已安装 python3-venv"
fi
"$APP_DIR/venv/bin/pip" install -q --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/backend/requirements.txt" \
    -i https://pypi.tuna.tsinghua.edu.cn/simple || fail "Python 依赖安装失败，检查服务器网络"
"$APP_DIR/venv/bin/pip" install -q gunicorn -i https://pypi.tuna.tsinghua.edu.cn/simple
info "依赖安装完成（pywin32 在 Linux 自动跳过；doc/ppt/xls 老格式不支持解析；图片已支持 OCR；音频≤3分钟支持语音转文字）"

# ---------- 4. 运行配置 ----------
step "4/8 生成运行配置"
if [ ! -f "$APP_DIR/backend/.env" ]; then
    SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
    ADMIN_PWD=$(python3 -c "import secrets; print(secrets.token_urlsafe(12))")
    cat > "$APP_DIR/backend/.env" <<EOF
# 生产环境配置（由 install.sh 生成，请勿提交到代码库）
SECRET_KEY=$SECRET
# 首次启动创建 admin 账号时使用的初始密码（随机生成，每台机器不同）
ADMIN_INIT_PASSWORD=$ADMIN_PWD
# 兜底值，实际以管理后台「系统配置」为准
MODEL_PROVIDER=coze
EOF
    chmod 600 "$APP_DIR/backend/.env"
    info "已生成 .env（随机 SECRET_KEY 与管理员初始密码）"
else
    info ".env 已存在，保留原配置"
    ADMIN_PWD=$(grep -E '^ADMIN_INIT_PASSWORD=' "$APP_DIR/backend/.env" 2>/dev/null | cut -d= -f2-)
fi

# ---------- 5. 前端 ----------
step "5/8 部署前端到 $WEB_DIR"
rm -rf "${WEB_DIR:?}"/*
cp -r "$PKG_DIR/dist"/* "$WEB_DIR"/
info "前端已部署：$(du -sh "$WEB_DIR" | cut -f1)"

# ---------- 6. 权限与服务 ----------
step "6/8 配置 systemd 服务"
chown -R www-data:www-data "$APP_DIR/backend"
chmod 755 "$APP_DIR"
[ -f "$APP_DIR/backend/app.db" ] && chown www-data:www-data "$APP_DIR/backend/app.db"
cp "$DEPLOY_DIR/ai-chat.service" /etc/systemd/system/ai-chat.service
systemctl daemon-reload
systemctl enable ai-chat >/dev/null 2>&1
systemctl restart ai-chat
sleep 3
if ! systemctl is-active --quiet ai-chat; then
    echo "--- 服务启动失败，最近 30 行日志 ---"
    journalctl -u ai-chat -n 30 --no-pager
    fail "后端服务未能启动，请把上面日志发我"
fi
info "后端已启动（127.0.0.1:${BACKEND_PORT}，仅本机监听，由 Nginx 对外）"

# ---------- 7. Nginx ----------
step "7/8 配置 Nginx 站点"
cp "$DEPLOY_DIR/nginx-ai-chat.conf" /etc/nginx/sites-available/ai-chat
sed -i "s/127\.0\.0\.1:5000/127.0.0.1:${BACKEND_PORT}/" /etc/nginx/sites-available/ai-chat
ln -sf /etc/nginx/sites-available/ai-chat /etc/nginx/sites-enabled/ai-chat
# 只在存在默认站点时移除，避免 rm 报错中断脚本
[ -e /etc/nginx/sites-enabled/default ] && rm -f /etc/nginx/sites-enabled/default
nginx -t >/dev/null 2>&1 || { nginx -t; fail "Nginx 配置校验失败"; }
systemctl reload nginx
info "Nginx 已生效"

# ---------- 8. 自检 ----------
step "8/8 部署自检"
if [ -x "$DEPLOY_DIR/verify.sh" ] || [ -f "$DEPLOY_DIR/verify.sh" ]; then
    bash "$DEPLOY_DIR/verify.sh" || warn "自检有异常项，请查看上面输出"
else
    sleep 1
    echo "  后端直连：$(curl -s -m 5 http://127.0.0.1:5000/api/health || echo 无响应)"
    echo "  经 Nginx：$(curl -s -m 5 http://127.0.0.1/api/health || echo 无响应)"
fi

IP=$(curl -s -m 3 https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')
echo ""
echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN} 部署完成！浏览器访问： http://${IP}${NC}"
if [ -n "${ADMIN_PWD:-}" ]; then
    echo -e "${GREEN} 管理员账号：admin${NC}"
    echo -e "${GREEN} 管理密码：${ADMIN_PWD}${NC}"
    echo -e "${GREEN} （已写入 backend/.env，登录后请立即修改）${NC}"
else
    echo -e "${GREEN} 管理员账号：admin${NC}"
    echo -e "${GREEN} 管理密码：见 backend/.env 的 ADMIN_INIT_PASSWORD${NC}"
    echo -e "${GREEN}          或查看日志 journalctl -u ai-chat | grep 初始密码${NC}"
fi
echo -e "${GREEN}════════════════════════════════════════════════════════${NC}"
echo ""
echo "常用命令："
echo "  查看状态    systemctl status ai-chat"
echo "  实时日志    journalctl -u ai-chat -f"
echo "  重启后端    systemctl restart ai-chat"
echo "  完整自检    bash $DEPLOY_DIR/verify.sh"
echo ""
warn "必须到云厂商控制台安全组放行 80 端口，否则外网仍然打不开。"
[ -n "$DB_BAK" ] && echo "旧数据备份：$DB_BAK"
