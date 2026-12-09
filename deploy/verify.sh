#!/usr/bin/env bash
# ============================================================
#  AI 对话平台 · 部署后自检脚本
#  用途：部署完（或答辩前彩排）跑一遍，逐项确认服务真的可用
#  用法：bash deploy/verify.sh
#  退出码：0 全部通过（可含提示项）；1 存在失败项
# ============================================================
set -uo pipefail

BASE=${BASE:-http://127.0.0.1}
# 后端端口：从部署配置读取（install.sh 可能因 5000 被占而自动改用 5001）
PORT=$(grep -oP "bind\s*=\s*'127\.0\.0\.1:\K[0-9]+" /opt/ai-chat/gunicorn.conf.py 2>/dev/null || echo 5000)
PASS=0; WARN=0; FAIL=0
G='\033[0;32m'; Y='\033[1;33m'; R='\033[0;31m'; B='\033[1m'; NC='\033[0m'

ok()   { echo -e "  ${G}✔${NC} $*"; PASS=$((PASS+1)); }
tip()  { echo -e "  ${Y}!${NC} $*"; WARN=$((WARN+1)); }
bad()  { echo -e "  ${R}✘${NC} $*"; FAIL=$((FAIL+1)); }
head_() { echo -e "\n${B}$*${NC}"; }

jget() { python3 -c "import sys,json;d=json.load(sys.stdin);print($1)" 2>/dev/null; }

head_ "1. 后端服务"
if systemctl is-active --quiet ai-chat; then
    ok "ai-chat 服务运行中（运行 $(systemctl show -p ActiveEnterTimestamp --value ai-chat | cut -d' ' -f2-3)）"
else
    bad "ai-chat 服务未运行 → journalctl -u ai-chat -n 50 --no-pager"
fi
if systemctl is-enabled --quiet ai-chat 2>/dev/null; then
    ok "已设置开机自启"
else
    tip "未设置开机自启 → systemctl enable ai-chat"
fi

head_ "2. 端口监听"
LISTEN=$(ss -lntp 2>/dev/null | grep ":${PORT}" || true)
if [ -z "$LISTEN" ]; then
    bad "${PORT} 端口无监听（后端没起来或已崩溃）"
elif echo "$LISTEN" | grep -q "127.0.0.1:${PORT}"; then
    ok "后端仅监听 127.0.0.1:${PORT}（未对公网暴露，安全）"
else
    tip "${PORT} 端口监听在非回环地址：$(echo "$LISTEN" | awk '{print $4}')"
fi

head_ "3. 接口连通"
H1=$(curl -s -m 5 "$BASE:${PORT}/api/health" 2>/dev/null || true)
if echo "$H1" | grep -q '"code"'; then
    ok "直连 ${PORT}：$H1"
else
    bad "直连 ${PORT} /api/health 异常：${H1:-无响应}（可能端口被其他服务占用）"
fi

H2=$(curl -s -m 5 "$BASE/api/health" 2>/dev/null || true)
if echo "$H2" | grep -q '"code"'; then
    ok "经 Nginx 代理：$H2"
else
    bad "经 Nginx 无正常响应：${H2:-无响应}（nginx -t / systemctl status nginx）"
fi

head_ "4. 前端页面"
CODE=$(curl -s -o /dev/null -w '%{http_code}' -m 5 "$BASE/" 2>/dev/null || echo 000)
[ "$CODE" = "200" ] && ok "首页 HTTP 200" || bad "首页 HTTP $CODE"

HTML=$(curl -s -m 5 "$BASE/" 2>/dev/null || true)
if echo "$HTML" | grep -q 'id="app"'; then
    ok "首页 HTML 正常（含挂载点 #app）"
else
    bad "首页内容异常，dist 可能没复制到 /var/www/ai-chat"
fi

JS=$(echo "$HTML" | grep -o '/assets/[^"]*\.js' | head -1)
if [ -n "$JS" ]; then
    CJS=$(curl -s -o /dev/null -w '%{http_code}' -m 8 "$BASE$JS")
    [ "$CJS" = "200" ] && ok "前端 JS 可访问（$JS）" || bad "前端 JS $CJS（$JS）"
else
    tip "未从首页解析到 JS 路径，跳过静态资源检查"
fi

head_ "5. 数据库与权限"
DB=/opt/ai-chat/backend/app.db
if [ -f "$DB" ]; then
    ok "app.db 存在（$(du -h "$DB" | cut -f1)）"
    if [ "$(id -u)" -ne 0 ]; then
        tip "非 root 运行，跳过写入权限检查（建议 sudo bash verify.sh）"
    elif sudo -u www-data test -w "$DB" 2>/dev/null; then
        ok "www-data 对 app.db 有写权限"
    else
        bad "www-data 无法写 app.db → chown www-data:www-data $DB"
    fi
    U=$(python3 -c "
import sqlite3;c=sqlite3.connect('$DB')
print(c.execute('select count(*) from user').fetchone()[0])" 2>/dev/null || echo '?')
    D=$(python3 -c "
import sqlite3;c=sqlite3.connect('$DB')
print(c.execute('select count(*) from document').fetchone()[0])" 2>/dev/null || echo '?')
    ok "已有账号 $U 个、知识库文档 $D 份"
else
    bad "找不到 $DB"
fi

head_ "6. 业务接口（用 admin 登录）"
# 初始密码取自 backend/.env（install.sh 随机生成），也可用 ADMIN_PWD 覆盖
ADMIN_PWD=${ADMIN_PWD:-$(grep -E '^ADMIN_INIT_PASSWORD=' /opt/ai-chat/backend/.env 2>/dev/null | cut -d= -f2-)}
LOGIN=$(curl -s -m 8 -X POST "$BASE/api/auth/login" \
    -H 'Content-Type: application/json' \
    -d "{\"username\":\"admin\",\"password\":\"${ADMIN_PWD}\"}" 2>/dev/null || true)
TOKEN=$(echo "$LOGIN" | jget "d['data']['token']")
if [ -n "$TOKEN" ]; then
    ok "管理员登录成功（仍在用初始密码，请尽快修改）"
else
    CODE_L=$(echo "$LOGIN" | jget "d.get('code')")
    if [ "$CODE_L" = "400" ]; then
        tip "初始密码已修改，跳过登录相关检查（可用 ADMIN_PWD 环境变量指定密码重测）"
    else
        bad "登录接口异常：${LOGIN:-无响应}"
    fi
fi

if [ -n "${TOKEN:-}" ]; then
    AUTH="Authorization: Bearer $TOKEN"
    STATS=$(curl -s -m 8 "$BASE/api/admin/stats" -H "$AUTH" 2>/dev/null || true)
    [ "$(echo "$STATS" | jget "d['code']")" = "0" ] \
        && ok "统计接口正常" || bad "统计接口异常：${STATS:0:120}"

    CFG=$(curl -s -m 8 "$BASE/api/admin/config" -H "$AUTH" 2>/dev/null || true)
    PROV=$(echo "$CFG" | jget "d['data'].get('MODEL_PROVIDER',{}).get('value')")
    [ -n "$PROV" ] && ok "当前模型来源：$PROV" || tip "未读到模型配置"

    head_ "7. SSE 流式通道"
    CONV=$(curl -s -m 8 -X POST "$BASE/api/conversations" -H "$AUTH" \
        -H 'Content-Type: application/json' -d '{"title":"部署自检"}' 2>/dev/null || true)
    CID=$(echo "$CONV" | jget "d['data']['id']")
    if [ -z "$CID" ]; then
        bad "创建测试会话失败：${CONV:0:120}"
    else
        CTRL=$(mktemp)
        curl -s -N -m 45 -D "$CTRL" -o /tmp/_verify_sse.txt \
            -X POST "$BASE/api/chat" -H "$AUTH" \
            -H 'Content-Type: application/json' \
            -d "{\"conversationId\":$CID,\"text\":\"你好\"}" 2>/dev/null || true
        CT=$(grep -i '^content-type' "$CTRL" | tr -d '\r' || true)
        if echo "$CT" | grep -qi 'text/event-stream'; then
            N=$(grep -c '^data:' /tmp/_verify_sse.txt 2>/dev/null || echo 0)
            if [ "$N" -ge 2 ]; then
                ok "SSE 流式正常（收到 $N 个事件）"
                grep -q 'message_end' /tmp/_verify_sse.txt \
                    && ok "流正常结束（message_end）" || tip "未收到 message_end，可能被中断"
            else
                tip "收到 $N 个事件（上游模型报错，但 SSE 通道本身可用）"
            fi
            head -c 200 /tmp/_verify_sse.txt | sed 's/^/      /'
            echo
        elif grep -qE '凭证未配置|凭证缺失|模型未配置' /tmp/_verify_sse.txt 2>/dev/null; then
            tip "模型未配置，SSE 未实际验证 → 管理后台「系统配置」填模型来源后再跑一次"
            head -c 200 /tmp/_verify_sse.txt | sed 's/^/      /'
            echo
        else
            bad "响应不是 event-stream，SSE 通道异常（检查 nginx proxy_buffering off）"
            head -c 200 /tmp/_verify_sse.txt | sed 's/^/      /'
            echo
        fi
        rm -f "$CTRL" /tmp/_verify_sse.txt
        curl -s -m 8 -X DELETE "$BASE/api/conversations/$CID" -H "$AUTH" >/dev/null 2>&1
        ok "已清理测试会话"
    fi
fi

echo ""
echo -e "${B}════════ 自检结果 ════════${NC}"
echo -e "  通过 ${G}$PASS${NC}   提示 ${Y}$WARN${NC}   失败 ${R}$FAIL${NC}"
if [ "$FAIL" -gt 0 ]; then
    echo -e "  ${R}存在失败项，按上面提示逐条处理${NC}"
    exit 1
fi
echo -e "  ${G}核心链路正常${NC}"
echo ""
echo "  外网访问仍需确认：云厂商安全组已放行 80 端口"
echo "  浏览器实测：$(curl -s -m 3 https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')"
exit 0
