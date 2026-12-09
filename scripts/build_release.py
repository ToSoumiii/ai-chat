"""一键生成云主机部署包

用法（在项目根目录或任意位置执行均可）：
    python scripts/build_release.py              # 重新构建前端 + 出包
    python scripts/build_release.py --skip-build # 跳过 npm build，直接用现有 dist
    python scripts/build_release.py --with-db    # 连本地 app.db 数据一起打包（默认带）

产物：
    release/ai-chat-cloud/        解压后的目录（可直接 scp 上传）
    release/ai-chat-cloud.zip     压缩包
"""
import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'release'
STAGE = RELEASE / 'ai-chat-cloud'
ZIP_PATH = RELEASE / 'ai-chat-cloud.zip'

# 后端只带运行必需文件，测试脚本与缓存不进包
BACKEND_SKIP_PREFIX = ('test_',)
BACKEND_SKIP_DIRS = {'__pycache__', '.pytest_cache', '.testvenv', '.ocrvenv',
                     'venv', '.venv', 'uploads'}

# 部署模板：deploy/ 下的源文件 → 包内 deploy/ 的文件名
DEPLOY_FILES = [
    ('install.sh', 'install.sh'),
    ('verify.sh', 'verify.sh'),
    ('probe.sh', 'probe.sh'),
    ('gunicorn.conf.py', 'gunicorn.conf.py'),
    ('ai-chat.service', 'ai-chat.service'),
    ('nginx-ai-chat.conf', 'nginx-ai-chat.conf'),
    ('云主机上线操作手册.md', '云主机上线操作手册.md'),
    ('部署目录说明.md', 'README.md'),   # deploy/ 内部索引，避免与根 README 重名内容
]
ROOT_README = ('README_部署包.md', 'README.md')   # 部署包根目录的总说明

# 云端数据库默认配置：模型走 coze（token 失效时不至于一启动就连不通的内网地址），
# 本地模型地址指向同机回环，方便在云上一键切换
DB_OVERRIDES = {
    'MODEL_PROVIDER': 'coze',
    'LOCAL_API_BASE': 'http://127.0.0.1:11434/v1',
    'LOCAL_MODEL': 'qwen2.5:1.5b',
    'LOCAL_API_KEY': '',
}


def log(msg):
    print(f'  {msg}')


def step(msg):
    print(f'\n[{msg}]')


def run_npm_build():
    npm = shutil.which('npm') or shutil.which('npm.cmd')
    if not npm:
        sys.exit('未找到 npm，请先安装 Node.js 或加 --skip-build 参数')
    log('执行 npm run build（约 10~30 秒）')
    subprocess.run([npm, 'run', 'build'], cwd=ROOT, check=True,
                   shell=(os.name == 'nt'))


def copy_backend(with_db):
    src_dir = ROOT / 'backend'
    dst_dir = STAGE / 'backend'
    dst_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for item in sorted(src_dir.iterdir()):
        if item.is_dir():
            if item.name in BACKEND_SKIP_DIRS:
                continue
            shutil.copytree(item, dst_dir / item.name, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(
                                '__pycache__', '*.pyc', 'whisper-base'))
            continue
        name = item.name
        if name.startswith(BACKEND_SKIP_PREFIX):
            continue          # test_*.py 不进生产包
        if name == '.env':
            continue          # 密钥由 install.sh 在服务器上随机生成
        if name == 'app.db' and not with_db:
            continue
        shutil.copy2(item, dst_dir / name)
        count += 1
    log(f'后端文件 {count} 个 → backend/')
    return (dst_dir / 'app.db').exists()


def patch_db(db_path):
    """把包内数据库的模型配置改成云端安全值，其余业务数据原样保留"""
    if not db_path.exists():
        log('包内无 app.db，跳过配置修正（首次启动会自动建库）')
        return
    conn = sqlite3.connect(str(db_path))
    try:
        tables = {r[0] for r in conn.execute(
            "select name from sqlite_master where type='table'")}
        if 'system_config' not in tables:
            log('包内数据库无 system_config 表，跳过')
            return
        for k, v in DB_OVERRIDES.items():
            cur = conn.execute('update system_config set value=? where key=?', (v, k))
            if cur.rowcount == 0:
                conn.execute('insert into system_config(key,value) values(?,?)', (k, v))
        conn.commit()
        rows = list(conn.execute(
            'select key,value from system_config order by key'))
        log('包内模型配置：' + ', '.join(f'{k}={v or "(空)"}' for k, v in rows
                                   if k.startswith(('MODEL_', 'LOCAL_'))))
        for t in ('user', 'conversation', 'message', 'document', 'doc_chunk'):
            if t in tables:
                n = conn.execute(f'select count(*) from "{t}"').fetchone()[0]
                log(f'  {t}: {n} 条')
    finally:
        conn.close()


def copy_dist():
    src = ROOT / 'dist'
    if not src.exists():
        sys.exit('找不到 dist 目录，请先 npm run build')
    dst = STAGE / 'dist'
    shutil.copytree(src, dst, dirs_exist_ok=True)
    size = sum(f.stat().st_size for f in dst.rglob('*') if f.is_file())
    log(f'前端 → dist/  {size / 1048576:.2f} MB')


def copy_deploy():
    dst = STAGE / 'deploy'
    dst.mkdir(parents=True, exist_ok=True)
    for src_name, dst_name in DEPLOY_FILES:
        src = ROOT / 'deploy' / src_name
        if not src.exists():
            sys.exit(f'缺少部署模板：deploy/{src_name}（请先补上再出包）')
        shutil.copy2(src, dst / dst_name)
    # 安装脚本统一 LF 换行，避免在 Linux 上出现 \r 报错
    for f in dst.iterdir():
        if f.suffix in ('.sh', '.conf', '.py', '.service', '.md'):
            data = f.read_bytes().replace(b'\r\n', b'\n')
            f.write_bytes(data)
    log(f'部署模板 {len(DEPLOY_FILES)} 个 → deploy/')

    # 根目录总说明
    shutil.copy2(ROOT / 'deploy' / ROOT_README[0], STAGE / ROOT_README[1])
    log('总说明 → README.md')


def build_zip():
    # 'w' 模式会直接截断重建，无需先删除旧 zip
    n = 0
    with zipfile.ZipFile(ZIP_PATH, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, _dirs, files in os.walk(STAGE):
            for f in sorted(files):
                p = Path(root) / f
                z.write(p, Path(STAGE.name) / p.relative_to(STAGE))
                n += 1
    log(f'打包 {n} 个文件 → release/{ZIP_PATH.name}  '
        f'{ZIP_PATH.stat().st_size / 1048576:.2f} MB')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-build', action='store_true', help='跳过 npm run build')
    ap.add_argument('--no-db', action='store_true', help='不带 app.db（纯净空库）')
    ap.add_argument('--no-clean', action='store_true',
                    help='不删除已有 release 目录，直接覆盖写入（受保护环境用）')
    args = ap.parse_args()

    print('=' * 60)
    print(' AI 对话平台 · 云主机部署包构建')
    print('=' * 60)

    step('1/6 准备输出目录')
    if args.no_clean:
        STAGE.mkdir(parents=True, exist_ok=True)
        log(f'增量模式：保留已有文件，直接覆盖 {STAGE}')
    else:
        if STAGE.exists():
            shutil.rmtree(STAGE)
        STAGE.mkdir(parents=True)
        log(f'已清空 {STAGE}')

    step('2/6 构建前端')
    if args.skip_build:
        log('已跳过（使用现有 dist）')
    else:
        run_npm_build()

    step('3/6 复制前端构建产物')
    copy_dist()

    step('4/6 复制后端代码')
    has_db = copy_backend(with_db=not args.no_db)

    step('5/6 修正包内数据库配置')
    if has_db:
        patch_db(STAGE / 'backend' / 'app.db')
    else:
        log('未打包数据库')

    step('6/6 复制部署模板并压缩')
    copy_deploy()
    build_zip()

    print('\n' + '=' * 60)
    print(' 构建完成')
    print(f' 目录：{STAGE}')
    print(f' 压缩包：{ZIP_PATH}')
    print(' 下一步：scp -r release/ai-chat-cloud root@公网IP:/root/')
    print('=' * 60)


if __name__ == '__main__':
    main()
