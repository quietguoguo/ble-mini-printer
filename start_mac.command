#!/bin/zsh
# 双击启动喵喵机打印页面（macOS，8095 端口）
# 从终端 App 启动是为了拿到蓝牙权限；首次运行弹窗请点允许。
# 打完在页面上点「不用了，关闭页面并终止进程」，别留着端口开着。
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "首次运行：建虚拟环境并安装 bleak、Pillow ..."
  /opt/homebrew/bin/python3.12 -m venv .venv || python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi
(sleep 1; open http://127.0.0.1:8095/) &
echo "打印页面: http://127.0.0.1:8095/"
echo "打完请在页面上点关闭按钮终止进程（或在此窗口按 Ctrl+C）。"
exec .venv/bin/python printweb.py --host 127.0.0.1 --allow-shutdown
