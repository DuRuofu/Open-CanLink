#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"
python=.venv/bin/python

prepare() {
    "$python" -c 'import serial, PySide6.QtWidgets' 2>/dev/null && return 0
    echo "首次启动，正在准备上位机运行环境…"
    if command -v uv >/dev/null; then
        uv sync --locked --no-dev --inexact
    elif python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
        python3 -m venv .venv && "$python" -m pip install pyserial==3.5 PySide6==6.9.1
    else
        echo "请先安装 uv 或 Python 3.12 及以上版本。"
        return 1
    fi
}

if ! prepare || ! "$python" main.py; then
    echo "启动失败，请检查上方提示。"
    if [ -t 0 ]; then read -r -p "按回车键退出…"; fi
    exit 1
fi
