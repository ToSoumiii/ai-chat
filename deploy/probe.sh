#!/usr/bin/env bash
# ============================================================
#  AI 对话平台 · 云主机环境体检（只读，不改任何配置）
#  用途：拿到一台陌生的 Ubuntu（老师/学校/公司给的），先跑这个
#  用法：bash probe.sh        或        sh probe.sh
#  输出：9 组信息 + 末尾建议，可直接整段复制发给别人看
# ============================================================
set -u

line() { printf '%s\n' "------------------------------------------------------------"; }
sec()  { printf '\n\033[1m[%s] %s\033[0m\n' "$1" "$2"; }
kv()   { printf '  %-14s %s\n' "$1" "$2"; }
ok()   { printf '  \033[0;32m✔\033[0m %s\n' "$*"; }
no()   { printf '  \033[0;31m✘\033[0m %s\n' "$*"; }
warn() { printf '  \033[1;33m!\033[0m %s\n' "$*"; }

# ---------- 采集 ----------
OS_NAME="未知"; OS_VER=""; OS_ID=""
[ -r /etc/os-release ] && . /etc/os-release 2>/dev/null && {
    OS_NAME=${NAME:-未知}; OS_VER=${VERSION_ID:-}; OS_ID=${ID:-}
}
ARCH=$(uname -m 2>/dev/null)
KERNEL=$(uname -r 2>/dev/null)

CPU=$(nproc 2>/dev/null || echo '?')
MEM_TOTAL=$(awk '/MemTotal/{printf "%.1f", $2/1048576}' /proc/meminfo 2>/dev/null || echo '?')
MEM_AVAIL=$(awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo 2>/dev/null || echo '?')
DISK_TOTAL=$(df -h / 2>/dev/null | awk 'NR==2{print $2}')
DISK_FREE=$(df -h / 2>/dev/null | awk 'NR==2{print $4}')
DISK_FREE_GB=$(df -BG / 2>/dev/null | awk 'NR==2{gsub("G","",$4); print $4}')

IS_ROOT=0; [ "$(id -u)" -eq 0 ] && IS_ROOT=1
SUDO_OK=0
if [ "$IS_ROOT" -eq 1 ]; then SUDO_OK=1
elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then SUDO_OK=1
elif command -v sudo >/dev/null 2>&1; then SUDO_OK=2; fi   # 2 = 有 sudo 但需要密码

PUB_IP=$(curl -s -m 6 https://ifconfig.me 2>/dev/null || curl -s -m 6 https://api.ipify.org 2>/dev/null || echo '')
[ -z "$PUB_IP" ] && PUB_IP=$(curl -s -m 6 http://ip.3322.net 2>/dev/null || echo '获取失败')
LOC_IP=$(hostname -I 2>/dev/null | awk '{print $1}')

PY_VER=$(python3 -V 2>&1 | awk '{print $2}')
PY_OK=0; python3 -c 'import venv' >/dev/null 2>&1 && PY_OK=1
PIP_OK=0; python3 -m pip --version >/dev/null 2>&1 && PIP_OK=1

NGINX_V="未安装"
command -v nginx >/dev/null 2>&1 && NGINX_V=$(nginx -v 2>&1 | sed 's#.*/##')

echo "============================================================"
echo " 云主机环境体检报告    $(date '+%Y-%m-%d %H:%M:%S')"
echo "============================================================"

sec 1 "操作系统"
kv "发行版" "$OS_NAME $OS_VER"
kv "架构" "$ARCH"
kv "内核" "$KERNEL"
case "$OS_ID" in
    ubuntu) ok "Ubuntu 系，可用本项目的一键部署脚本" ;;
    debian) ok "Debian 系，脚本同样适用" ;;
    *)      no "非 Debian/Ubuntu（$OS_ID），一键脚本不适用，需手工适配" ;;
esac
if [ -n "$OS_VER" ]; then
    case "$OS_VER" in
        20.04|22.04|24.04|26.04) ok "版本 $OS_VER 在脚本支持范围内" ;;
        18.04) warn "18.04 已停止维护，Python 与 Nginx 偏旧，可能装不上新依赖" ;;
        *)     warn "版本 $OS_VER 未在测试范围内，装完需重点跑自检" ;;
    esac
fi

sec 2 "硬件资源"
kv "CPU" "${CPU} 核"
kv "内存" "总 ${MEM_TOTAL}G / 可用 ${MEM_AVAIL}G"
kv "根分区" "总 ${DISK_TOTAL} / 可用 ${DISK_FREE}"
if [ -n "${DISK_FREE_GB:-}" ] && [ "$DISK_FREE_GB" -lt 8 ] 2>/dev/null; then
    no "可用磁盘不足 8G，装依赖+上传文件会吃紧，建议先清理或扩容"
elif [ -n "${DISK_FREE_GB:-}" ]; then
    ok "磁盘空间够用"
fi
MEM_INT=$(printf '%.0f' "${MEM_TOTAL:-0}" 2>/dev/null || echo 0)
if [ "${MEM_INT:-0}" -ge 7 ] 2>/dev/null; then
    ok "内存充足，可在云上跑 qwen2.5:3b"
elif [ "${MEM_INT:-0}" -ge 4 ] 2>/dev/null; then
    ok "内存够跑 qwen2.5:1.5b（约 1GB）"
else
    warn "内存偏小，不建议在云上跑模型，走 Coze 或外部模型接口"
fi

sec 3 "权限"
if [ "$IS_ROOT" -eq 1 ]; then
    ok "当前是 root"
elif [ "$SUDO_OK" -eq 1 ]; then
    ok "当前非 root，但 sudo 免密可用"
elif [ "$SUDO_OK" -eq 2 ]; then
    warn "当前非 root，sudo 需要输入密码 —— 安装时用 sudo bash deploy/install.sh 并输密码即可"
else
    no "既不是 root 也没有 sudo，无法安装系统服务；需要请机器管理员协助"
fi
kv "当前用户" "$(whoami)"

sec 4 "网络"
kv "公网出口 IP" "$PUB_IP"
kv "本机网卡 IP" "$LOC_IP"
if [ -z "$PUB_IP" ] || [ "$PUB_IP" = "获取失败" ]; then
    warn "取不到公网出口 IP：可能是纯内网机器，或禁止出网。外网访问要靠学校网络或内网穿透"
elif [ "$PUB_IP" = "$LOC_IP" ]; then
    ok "公网 IP 与网卡 IP 一致（直接绑定公网，最简单）"
else
    ok "经 NAT 映射（云主机常态）：外网用 $PUB_IP 访问，机器内看到 $LOC_IP"
fi
kv "默认网关" "$(ip route 2>/dev/null | awk '/^default/{print $3; exit}')"

sec 5 "端口占用（80 最关键）"
SS_OUT=$(ss -lntp 2>/dev/null || netstat -lntp 2>/dev/null || true)
if [ -z "$SS_OUT" ]; then
    warn "无法读取端口列表（缺 ss/netstat）"
else
    PORT80=$(printf '%s\n' "$SS_OUT" | awk '$4 ~ /:80$/')
    if [ -z "$PORT80" ]; then
        ok "80 端口空闲，Nginx 可直接用"
    else
        no "80 端口已被占用：$(printf '%s' "$PORT80" | awk '{print $4, $6}' | head -1)"
        warn "需先停掉占用它的服务，或把站点改到 8080 等其他端口"
    fi
    for p in 5000 11434 443; do
        HIT=$(printf '%s\n' "$SS_OUT" | awk -v p=":$p\$" '$4 ~ p')
        [ -n "$HIT" ] && kv "$p" "已被占用（$(printf '%s' "$HIT" | awk '{print $6}' | head -1)）" \
                      || kv "$p" "空闲"
    done
fi

sec 6 "已装服务（会影响安装方式）"
for name in nginx apache2 httpd docker mysql redis-server; do
    if command -v "$name" >/dev/null 2>&1; then
        kv "$name" "已安装（$(command -v "$name")）"
    fi
done
kv "nginx 版本" "$NGINX_V"
[ -d /www/server/panel ] && no "检测到宝塔面板：它自带 Nginx，别用本项目的 Nginx 配置直接覆盖，会打架"
[ -d /www/server/panel ] || ok "未检测到宝塔面板"
if command -v docker >/dev/null 2>&1; then
    warn "装了 Docker：本方案用 systemd 部署，不冲突，但别把 80 端口给容器占着"
fi

sec 7 "Python 环境"
kv "python3" "${PY_VER:-未安装}"
[ "$PY_OK" -eq 1 ] && ok "venv 模块可用" || no "venv 不可用，需先 apt install python3-venv"
[ "$PIP_OK" -eq 1 ] && ok "pip 可用" || warn "pip 不可用（脚本会在 venv 内安装，通常不影响）"

sec 8 "出网连通性（决定能不能装依赖/跑模型）"
check_url() {
    local label=$1 url=$2
    if curl -s -m 8 -o /dev/null -w '%{http_code}' "$url" 2>/dev/null | grep -qE '^[23]'; then
        ok "$label 可达"
    else
        no "$label 不通（装依赖或调用模型会失败）"
    fi
}
check_url "PyPI 清华源" "https://pypi.tuna.tsinghua.edu.cn/simple/"
check_url "Ubuntu 软件源" "http://archive.ubuntu.com/ubuntu/"
check_url "Coze 开放平台" "https://api.coze.cn/"
check_url "HuggingFace 镜像" "https://hf-mirror.com/"

sec 9 "防火墙"
if command -v ufw >/dev/null 2>&1; then
    UF=$(ufw status 2>/dev/null | head -1)
    kv "ufw" "${UF:-未知}"
    printf '%s' "${UF:-}" | grep -qi active && warn "ufw 已启用，需放行 80：ufw allow 80/tcp" || ok "ufw 未启用（云主机一般用安全组控制）"
else
    kv "ufw" "未安装（云主机一般用安全组控制）"
fi

line
cat <<'TIP'

【怎么读这份报告】

  1. 版本是 20.04/22.04/24.04 → 直接按《云主机上线操作手册》走，脚本都支持
  2. 非 root 但有 sudo      → 所有安装命令前加 sudo，其余不变
  3. 80 端口被占用          → 先决定：停掉它，或把站点改到 8080（改 nginx 配置即可）
  4. 有公网 IP              → 装完直接 http://公网IP 访问
     取不到公网 IP          → 这台机器可能只有内网，需学校网络内访问或做内网穿透
  5. 内存 < 4G             → 不要在云上跑模型，用 Coze 或已有模型接口
  6. 检测到宝塔            → 不要用本项目的 nginx 配置，改用宝塔「网站」功能指向 /var/www/ai-chat

  最后一定要做的一步（脚本测不出来）：
  装完后用手机 4G 流量（不是校园 WiFi）打开 http://公网IP，
  能开 = 安全组/防火墙都通了；打不开 = 安全组没放行 80，找机器管理员开。

TIP
