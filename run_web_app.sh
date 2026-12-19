#!/bin/sh
# 请先运行 pip install -r requirements_web.txt 安装依赖。
set -e
cd "$(dirname "$0")"
echo '启动课堂座位分配系统，请访问 http://localhost:8501'
exec python3 web_server.py
