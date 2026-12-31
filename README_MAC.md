# 喵喵机打印 — macOS 用法

与天猫魔投配网工具一致的用法：都在 `~/tools/daily/` 下，Mac 上双击启动、页面操作、用完点关闭按钮终止进程。

- 目录：`~/tools/daily/cat-printer/`（魔投在 `~/tools/daily/motou-ble-pair/`）
- 启动：双击 `start_mac.command`，自动建 `.venv`、装 bleak+Pillow、打开 http://127.0.0.1:8095/ （魔投页面是 8094）
- 蓝牙权限：从终端 App 启动，首次弹窗点允许；SSH 启动拿不到权限。
- 找打印机：macOS 的 CoreBluetooth 不暴露 MAC，页面按广播名 GB01 等前缀扫描低功耗蓝牙；Linux 版按已知 MAC 直连。可用环境变量 `CAT_PRINTER_NAME` 指定广播名前缀。
- 关闭：打完点页面上的「不用了，关闭页面并终止进程」，8095 端口随进程关闭。也可以在终端窗口按 Ctrl+C。
- 命令行：`./catprint.sh scan` 扫设备，`./catprint.sh test` 打测试纸。

小弟上是常驻服务 `gb01-printweb`（8095，局域网可打开），那份不显示关闭按钮；Mac 上是手动启动、只绑本机，带关闭按钮。

## 两种打印机自动判定

- GB01 猫机（家里那台，App 为精准学习/iPrint）：AE01 私有协议。
- YMP-01（另一款，App 为 WalkPrint，紫色 Mini Printer）：ISSC 透传服务 + ESC/POS 位图，浓度命令 1D 49 F0，图像旋转 180 度。

页面和命令行扫描时按广播名自动判定型号，不用改配置。两台同时在附近时选信号最强的；想指定一台，设环境变量 CAT_PRINTER_NAME=YMP 或 GB01。
- 附近多台打印机：页面点「扫描打印机」会列出全部（名字、型号、信号强弱），选好再打；不选则自动用信号最强的。命令行自动选时也会先列出全部候选，指定用 --name 全名或 --address。
- 曾经连过的快速选择：成功打印后记到工具目录 printers.json（每台机器各一份，不同步）。页面打开默认选中上次用过的，不用扫描直接打；扫描列表里记住的会标注，没扫到的记住项也能直接试连。命令行加 --last 跳过扫描用上次那台。
