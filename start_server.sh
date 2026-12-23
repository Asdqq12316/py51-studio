#!/usr/bin/env sh
# py51 Studio 内网 Web 服务（Linux/macOS 源码启动；仅依赖 Python 3 标准库）
# 用法：./start_server.sh --host 0.0.0.0 --port 8765 [--token 口令]
# 若需完全自带 Python 的离线二进制，可在 Linux 上用 PyInstaller 按 py51Studio.spec 打包。
cd "$(dirname "$0")" || exit 1
exec python3 -m py51 serve "$@"
