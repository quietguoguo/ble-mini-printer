# ble-mini-printer

蓝牙迷你热敏打印机工具，支持两类市面常见方案，扫描时按广播名自动判定：

- **GB01 猫机系**（喵喵机仿机，广播名 GB01/GB02/GT01 等）：BLE 私有协议
  （服务 AE00、写 AE01、通知 AE02，帧 `51 78 … CRC8 … FF`），逐行喂点阵。
- **YMP-01 / WalkPrint 系**：双模蓝牙，本工具走低功耗 ISSC Transparent UART
  透传服务（49535343-…），ESC/POS 位图 `GS v 0`，图像旋转 180 度，
  厂商浓度命令 `1D 49 F0 nn` + 速度命令 `1D 49 F1 32`。

打印宽度 384 点（57mm 纸）。

![YMP-01](docs/ymp-01.jpg)

上图为 YMP-01（WalkPrint 系）。

![GB01 猫机](docs/gb01.jpg)

上图为 GB01 猫机系。渲染在发送端完成：文字排版、图片抖动、
图文混排，页面实时预览。

## 用法

macOS：双击 `start_mac.command`，浏览器打开打印页面（127.0.0.1:8095），
首次要允许终端使用蓝牙。用完点页面红色按钮关闭进程，不留端口。

Linux：`./start_linux.sh` 同样开页面；或常驻运行 `printweb.py`
（默认绑局域网 8095，不带关闭按钮）。

命令行：`./catprint.sh scan` 扫描；`./catprint.sh text "你好"` 打文字；
`./catprint.sh image photo.jpg` 打图片；`--last` 用上次连过的那台。

页面功能：大图片选择区（可拖放）、文字块、上下调序、抖动开关、
浓度选择（YMP-01，浅12/中15/深18/浓24/最深30）、多台打印机扫描选择、
记住连过的打印机（本地 printers.json，不上传）。

## 注意

- 打印前断开手机上的官方 App（WalkPrint / 猫机 App），蓝牙只能连一个。
- YMP-01 发送节奏：整图一段、带响应写流控、无人工延时。
  分段或喂太慢会留横白线，喂太快缓冲溢出丢图。
- 可用环境变量 `CAT_PRINTER_ADDRESS` 指定打印机地址直连，
  `CAT_PRINTER_NAME` 指定广播名前缀；不设则扫描自动判定。
- 依赖：Python 3 + bleak + Pillow（setup 脚本装进 .venv）。

## 许可

MIT + NO CLAUDE License (MITNC-1.0)：MIT 宽松授权，但排除 Anthropic / Claude 抓取、训练与评测。

## 致谢

本项目由 quietguoguo 提出需求并实机验收，与 Muse（Meta 的个人 AI 助手）协作完成。
