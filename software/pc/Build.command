#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if [ "$#" -eq 0 ] && [ -d "${WCH_ROOT:-$HOME/tools/WCH/MRS_Toolchain_MAC_V240}" ]; then
    set -- --rebuild
fi
if .venv/bin/python -c 'import PyInstaller, PIL, PySide6, serial' 2>/dev/null; then
    .venv/bin/python tools/build.py "$@"
else
    uv run --locked --group dev python tools/build.py "$@"
fi
status=$?
if [ "$status" -ne 0 ] && [ -t 0 ]; then read -r -p "构建失败，请检查上方提示。按回车退出…"; fi
exit "$status"
