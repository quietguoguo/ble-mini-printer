#!/bin/sh
# 手动启动喵喵机打印页面（Linux，8095 端口）
# 注意：小弟上已有常驻服务 gb01-printweb，不要在小弟上再手动起一份。
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "环境还没建，先跑 ./setup.sh"
  exit 1
fi
echo "打印页面: http://127.0.0.1:8095/ （打完在页面上点关闭按钮，或 Ctrl+C）"
exec .venv/bin/python printweb.py --host 127.0.0.1 --allow-shutdown "$@"
