#!/usr/bin/env bash
# Linux / macOS 一键建环境：.venv + bleak + Pillow（需要网络下载）
# 系统缺 python3-venv（ensurepip）时自动下载 uv 独立版来建环境，不用 sudo。
set -e
cd "$(dirname "$0")"

PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then
    echo "没找到 python3。请先装 Python 3.9+："
    echo "  Ubuntu/Debian: sudo apt install python3 python3-venv python3-pip"
    echo "  macOS:         brew install python3   （或去 python.org 下载）"
    exit 1
fi
echo "使用 $PY ($("$PY" --version 2>&1))"

install_deps_with_pip() {
    echo "安装依赖（bleak、Pillow）..."
    .venv/bin/python -m pip install --upgrade pip -q
    .venv/bin/python -m pip install -r requirements.txt
}

install_with_uv() {
    # 下载 uv 独立二进制到 .tools/，用它建 venv 并装依赖
    if [ ! -x .tools/uv ]; then
        case "$(uname -s)-$(uname -m)" in
            Linux-x86_64)   UV_PKG=uv-x86_64-unknown-linux-gnu ;;
            Linux-aarch64)  UV_PKG=uv-aarch64-unknown-linux-gnu ;;
            Darwin-arm64)   UV_PKG=uv-aarch64-apple-darwin ;;
            Darwin-x86_64)  UV_PKG=uv-x86_64-apple-darwin ;;
            *) echo "不支持的平台 $(uname -s)-$(uname -m)，请手动装 python3-venv"; exit 1 ;;
        esac
        echo "下载 uv（$UV_PKG）..."
        mkdir -p .tools
        curl -LsSf "https://github.com/astral-sh/uv/releases/latest/download/$UV_PKG.tar.gz" \
            | tar xz -C .tools --strip-components=1
    fi
    echo "用 uv 创建虚拟环境 .venv ..."
    rm -rf .venv
    .tools/uv venv .venv --python "$PY"
    echo "安装依赖（bleak、Pillow）..."
    .tools/uv pip install --python .venv/bin/python -r requirements.txt
}

if [ -x .venv/bin/python ] && .venv/bin/python -c "import bleak, PIL" 2>/dev/null; then
    echo ".venv 已就绪，跳过安装。"
elif "$PY" -m venv .venv 2>/dev/null && [ -x .venv/bin/pip ]; then
    echo "已创建虚拟环境 .venv"
    install_deps_with_pip
else
    echo "系统 venv 不可用（多半缺 python3-venv 包），改用 uv 方案，不用 sudo。"
    install_with_uv
fi

.venv/bin/python -c "import bleak, PIL; print('验证通过：bleak + Pillow 可用')"

if [ "$(uname)" = "Linux" ]; then
    echo
    echo "Linux 提醒：蓝牙要靠 BlueZ，确认服务在跑：systemctl status bluetooth"
    echo "普通用户一般可直接用；扫不到先看 README 排障节。"
fi
if [ "$(uname)" = "Darwin" ]; then
    echo
    echo "macOS 提醒：首次运行终端会弹蓝牙权限请求，要点允许"
    echo "（系统设置 -> 隐私与安全性 -> 蓝牙，确认终端在名单里）。"
fi

echo
echo "装好了。试试："
echo "  ./catprint.sh scan     # 扫附近设备（先断开手机 APP）"
echo "  ./catprint.sh test     # 打一条测试纸"
