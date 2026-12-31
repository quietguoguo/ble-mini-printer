#!/usr/bin/env python3
"""蓝牙热敏打印机跨平台工具：GB01 系猫机 + YMP-01（WalkPrint）。

适用：蓝牙广播名 GB01/GB02/GB03/GT01/YT01/MX05/MX06/MX08/MX10 等
      「猫机」系 BLE 热敏打印机（官方 APP 为 iPrint / Tiny Print / 精准学习等）。
GB01 协议：BLE 服务 AE00/AE30，写特征 AE01，通知特征 AE02；
      帧格式 51 78 [命令] 00 [长度 LE16] [payload] [CRC-8] FF，CRC 只算 payload。
YMP-01 协议（另一款，App 为 WalkPrint）：ISSC Transparent UART 服务
      49535343-fe7d-...，写 49535343-8841-...，通知 49535343-1e4d-...；
      走 ESC/POS 位图 GS v 0，厂商浓度命令 1D 49 F0 nn（nn 5-30），
      图像需旋转 180 度，发送节流约 3KB/s（浓度 18 时）。
      扫描时按广播名自动判定型号，两种打印机共用同一套渲染。
依赖：bleak + Pillow（见 requirements.txt，setup 脚本会装进 .venv）。
"""
import argparse
import asyncio
import json
import pathlib
import time
import os
import struct
import sys
import textwrap

WIDTH = 384               # 打印头点数
ROW_BYTES = WIDTH // 8    # 48
WRITE_UUID = "0000ae01-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000ae02-0000-1000-8000-00805f9b34fb"
# 其他型号若特征 UUID 不同，用 --write-uuid / --notify-uuid 覆盖
NAME_PREFIXES = ("GB01", "GB02", "GB03", "GT01", "GT02", "YT01",
                 "MX05", "MX06", "MX08", "MX10", "X5", "SC03")
YMP_NAME_PREFIXES = ("YMP",)
YMP_WRITE_UUID = "49535343-8841-43f4-a8d4-ecbe34729bb3"
YMP_NOTIFY_UUID = "49535343-1e4d-4bd9-ba61-23c647249616"


def printer_kind(name: str) -> str:
    """按广播名判定型号：'ymp' / 'gb01' / ''（不认识）。"""
    if name.startswith(YMP_NAME_PREFIXES):
        return "ymp"
    if name.startswith(NAME_PREFIXES):
        return "gb01"
    return ""

# CRC-8（多项式 0x07，初值 0），与官方 APP 抓包一致
_CRC_TABLE = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = ((_c << 1) ^ 0x07) & 0xFF if _c & 0x80 else (_c << 1) & 0xFF
    _CRC_TABLE.append(_c)


def crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc = _CRC_TABLE[(crc ^ b) & 0xFF]
    return crc


def frame(cmd: int, payload: bytes = b"") -> bytes:
    return (bytes([0x51, 0x78, cmd, 0x00]) + struct.pack("<H", len(payload))
            + payload + bytes([crc8(payload), 0xFF]))


def reverse_bits(byte: int) -> int:
    return int(f"{byte:08b}"[::-1], 2)


# ---------------------------------------------------------------- 渲染

FONT_CANDIDATES = [
    # Windows
    r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc",
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(size: int, font_path: str = ""):
    from PIL import ImageFont
    candidates = ([font_path] if font_path else []) + FONT_CANDIDATES
    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    print("警告：没找到中文字体，中文可能打不出来，可用 --font 指定字体文件", file=sys.stderr)
    return ImageFont.load_default()


def render_text(text: str, size: int = 32, font_path: str = ""):
    from PIL import Image, ImageDraw
    font = load_font(size, font_path)
    probe = ImageDraw.Draw(Image.new("1", (WIDTH, 10), 1))
    lines = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        # 按像素宽度折行（中英文混排都行）
        cur = ""
        for ch in paragraph:
            if probe.textlength(cur + ch, font=font) > WIDTH - 8 and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
    line_h = int(size * 1.35)
    img = Image.new("1", (WIDTH, max(line_h * len(lines) + 8, line_h)), 1)
    draw = ImageDraw.Draw(img)
    y = 4
    for line in lines:
        draw.text((4, y), line, font=font, fill=0)
        y += line_h
    return img


def render_test(font_path: str = ""):
    """不对称测试图：一眼看出镜像、位序、浓度问题。"""
    from PIL import Image, ImageDraw
    img = Image.new("1", (WIDTH, 300), 1)
    d = ImageDraw.Draw(img)
    big = load_font(44, font_path)
    mid = load_font(30, font_path)
    small = load_font(22, font_path)
    d.text((8, 6), "GB01 测试", font=big, fill=0)
    d.text((8, 62), "1234567890", font=mid, fill=0)
    # 向右的箭头：镜像了会朝左
    d.polygon([(20, 118), (250, 118), (250, 104), (330, 134),
               (250, 164), (250, 150), (20, 150)], fill=0)
    d.text((8, 176), "左 LEFT ----> 右", font=small, fill=0)
    # 棋盘格：看糊不糊、缺不缺行
    for r in range(4):
        for c in range(24):
            if (r + c) % 2 == 0:
                d.rectangle([8 + c * 15, 212 + r * 15,
                             8 + c * 15 + 13, 212 + r * 15 + 13], fill=0)
    d.rectangle([0, 0, WIDTH - 1, 299], outline=0, width=2)
    return img


def render_energy_section(energy: int, font_path: str = "", label: str = ""):
    """一段：标号 + 实心黑条，专看大面积黑发不发花。"""
    from PIL import Image, ImageDraw
    img = Image.new("1", (WIDTH, 86), 1)
    d = ImageDraw.Draw(img)
    d.text((8, 2), label or f"energy {energy}", font=load_font(28, font_path), fill=0)
    d.rectangle([8, 40, WIDTH - 9, 78], fill=0)
    return img


def load_image(path: str, dither: bool = True, threshold: int = 160,
               rotate: int = 0, invert: bool = False, white_clamp: int = 235):
    from PIL import Image, ImageOps
    img = Image.open(path).convert("L")
    if rotate:
        img = img.rotate(-rotate, expand=True)
    if invert:
        img = ImageOps.invert(img)
    if img.width != WIDTH:
        h = max(1, round(img.height * WIDTH / img.width))
        img = img.resize((WIDTH, h), Image.LANCZOS)
    if dither:
        if white_clamp < 255:
            img = img.point(lambda p: 255 if p > white_clamp else p)
        return img.convert("1")  # Floyd-Steinberg 抖动
    return img.point(lambda p: 255 if p > threshold else 0).convert("1")


def image_to_rows(img, reverse: bool = False):
    """1bpp 图像 -> 每行 48 字节，MSB first，1=打黑点。"""
    if img.width != WIDTH:
        from PIL import Image
        canvas = Image.new("1", (WIDTH, img.height), 1)
        canvas.paste(img, (0, 0))
        img = canvas
    px = img.load()
    rows = []
    for y in range(img.height):
        row = bytearray(ROW_BYTES)
        for x in range(WIDTH):
            if px[x, y] == 0:  # 黑
                row[x // 8] |= 1 << (7 - x % 8)
        if reverse:
            row = bytearray(reverse_bits(b) for b in row)
        rows.append(bytes(row))
    # 去掉尾部全白行，省纸省时间
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


# ---------------------------------------------------------------- 蓝牙

async def find_device(address: str = "", name: str = "", timeout: float = 10.0):
    from bleak import BleakScanner
    if address:
        return address
    print(f"扫描蓝牙中（{timeout:.0f} 秒）……手机 APP 若连着打印机请先断开")
    devices = await BleakScanner.discover(timeout=timeout)
    for dev in devices:
        dev_name = dev.name or ""
        if name and dev_name.startswith(name):
            print(f"找到 {dev_name}  {dev.address}")
            return dev.address
        if not name and dev_name.startswith(NAME_PREFIXES):
            print(f"找到 {dev_name}  {dev.address}")
            return dev.address
    seen = ", ".join(sorted({d.name for d in devices if d.name})) or "（无命名设备）"
    raise SystemExit(f"没扫到打印机。附近设备：{seen}\n"
                     "检查：打印机开机、手机 APP 已断开、距离别太远。")





# ---------------------------------------------------------- 记住连过的打印机
# 成功打印后记到工具目录 printers.json（每台机器各一份，不同步、不上传）。
# 页面打开就把记住的列在最前面并默认选中上次那台，不用每次扫描等 8 秒；
# 选中记住的直接按地址连接。macOS 的设备 UUID 在同一台 Mac 上稳定。
MEMORY_FILE = pathlib.Path(__file__).resolve().parent / "printers.json"


def load_remembered():
    try:
        data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        return [d for d in data if d.get("address")]
    except Exception:
        return []


def remember_printer(name: str, kind: str, address: str):
    if not address:
        return
    items = [d for d in load_remembered() if d.get("address") != address]
    items.insert(0, {"name": name or kind or "打印机", "kind": kind,
                     "address": address, "last_used": int(time.time())})
    try:
        tmp = MEMORY_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(items[:10], ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(MEMORY_FILE)
    except Exception as e:
        print(f"记住打印机失败（不影响打印）：{e}")


async def scan_printers(timeout: float = 8.0):
    """扫附近所有认识的打印机，返回 [{name, kind, address, rssi}]，信号强在前。"""
    from bleak import BleakScanner
    try:
        devices = await BleakScanner.discover(timeout=timeout)
    except Exception as exc:
        raise SystemExit(
            f"蓝牙扫描失败：{exc}\n"
            "macOS 若报未授权：从终端 App 启动并允许蓝牙权限，SSH 启动拿不到权限。")
    remembered = {d["address"] for d in load_remembered()}
    found = []
    for dev in devices:
        kind = printer_kind(dev.name or "")
        if kind:
            found.append({"name": dev.name, "kind": kind,
                          "address": dev.address,
                          "rssi": getattr(dev, "rssi", None),
                          "remembered": dev.address in remembered})
    found.sort(key=lambda x: x["rssi"] if x["rssi"] is not None else -999,
               reverse=True)
    return found


async def find_printer(address: str = "", name: str = "",
                       timeout: float = 10.0):
    """扫描并判定型号，返回 (address, kind, dev_name)。"""
    from bleak import BleakScanner
    if address and name:
        return address, printer_kind(name) or "gb01", name
    print(f"扫描蓝牙中（{timeout:.0f} 秒）……手机 APP 若连着打印机请先断开")
    try:
        devices = await BleakScanner.discover(timeout=timeout)
    except Exception as exc:
        raise SystemExit(
            f"蓝牙扫描失败：{exc}\n"
            "macOS 若报未授权：从终端 App 启动并允许蓝牙权限，SSH 启动拿不到权限。")
    candidates = []
    for dev in devices:
        dev_name = dev.name or ""
        kind = printer_kind(dev_name)
        if address and dev.address == address:
            return dev.address, kind or "gb01", dev_name
        if name and dev_name.startswith(name):
            candidates.append((dev, kind or "gb01"))
        elif not name and kind:
            candidates.append((dev, kind))
    if candidates:
        # 信号最强的优先；同名多台时靠距离区分
        candidates.sort(key=lambda x: getattr(x[0], "rssi", -999) or -999,
                        reverse=True)
        dev, kind = candidates[0]
        if len(candidates) > 1:
            print(f"附近有 {len(candidates)} 台打印机：")
            for d, k in candidates:
                print(f"  {d.name}  {d.address}  {k}  "
                      f"信号 {getattr(d, 'rssi', '?')}")
            print("自动选信号最强的一台；要指定用 --name 全名或 --address。")
        print(f"找到 {dev.name}  {dev.address}  型号判定: {kind}")
        return dev.address, kind, dev.name or ""
    if address:
        return address, "gb01", name
    seen = ", ".join(sorted({d.name for d in devices if d.name})) or "（无命名设备）"
    raise SystemExit(f"没扫到打印机。附近设备：{seen}\n"
                     "检查：打印机开机、手机 APP 已断开、距离别太远。")


def escpos_bands(img, density: int = 24, rotate: bool = True,
                 band_rows: int = 100000):
    """1bpp 图像 -> YMP-01 ESC/POS 分段载荷列表。

    整图一次 GS v 0 塞进去容易撑爆打印机小缓冲，图片越高越明显
    （实测打印不完整）。整图一段发完（分段会在段间留白线，实测有）；靠节流+带响应写防溢出。
    """
    from PIL import Image
    if img.width != WIDTH:
        canvas = Image.new("1", (WIDTH, img.height), 1)
        canvas.paste(img, (0, 0))
        img = canvas
    if rotate:
        img = img.rotate(180)
    # 官方 WalkPrint 预设（2026-12-31 反编译 AppConst/PrintTask 核实）：
    # 新款机浓度浅12/中15/深18 配速度命令 1D 49 F1 32（0x32=50）；
    # 旧款 5/10/15 配 1D 49 F1 1E。官方走经典蓝牙串口 500 字节分包、
    # 靠链路流控匀速；我们走 BLE 透传，靠带响应写模拟流控。
    bands = [bytes([0x1B, 0x40])                     # ESC @ 初始化
             + bytes([0x1D, 0x49, 0xF0, density])    # 厂商浓度命令
             + bytes([0x1D, 0x49, 0xF1, 0x32])]      # 厂商速度命令（官方新款预设）
    for y in range(0, img.height, band_rows):
        band = img.crop((0, y, WIDTH, min(y + band_rows, img.height)))
        # PIL 1 模式 0=黑，ESC/POS 1=黑，反转
        raster = bytes(~b & 0xFF for b in band.tobytes())
        header = bytes([0x1D, 0x76, 0x30, 0x00,
                        ROW_BYTES & 0xFF, (ROW_BYTES >> 8) & 0xFF,
                        band.height & 0xFF, (band.height >> 8) & 0xFF])
        bands.append(header + raster)
    bands.append(bytes([0x1B, 0x64, 0x0A]) + bytes([0x0A] * 4))  # 走纸过撕纸口，别吐太多空白
    return bands


def escpos_payload(img, density: int = 24, rotate: bool = True) -> bytes:
    return b"".join(escpos_bands(img, density=density, rotate=rotate))


async def send_image_ymp(img, address: str, density: int = 24):
    """YMP-01 打印一张 1bpp 图。

    带响应写时不加人工延时、靠响应本身节流（人工延时+响应叠加会喂太慢、打印头断粮留白线）；无响应写时 180 字节/40ms。整图一段发送，
    写特征支持带响应写时用带响应写做流控——发太快会溢出丢数据，
    表现为图片打一半没了。
    """
    from bleak import BleakClient
    bands = escpos_bands(img, density=density)
    total = sum(len(b) for b in bands)
    async with BleakClient(address, timeout=20.0) as client:
        use_response = False
        try:
            char = client.services.get_characteristic(YMP_WRITE_UUID)
            use_response = bool(char and "write" in char.properties)
        except Exception:
            pass
        print(f"已连接 {address}（YMP-01），发送 {total} 字节"
              f"（{len(bands) - 2} 段，带响应写={use_response}）……")
        chunk = 180
        delay = 0 if use_response else 0.04
        for band in bands:
            for i in range(0, len(band), chunk):
                await client.write_gatt_char(
                    YMP_WRITE_UUID, band[i:i + chunk],
                    response=use_response)
                await asyncio.sleep(delay)
            await asyncio.sleep(0.15)
        await asyncio.sleep(3)
    print("完成，已断开。")

def rows_to_image(rows, reverse: bool = True):
    """GB01 行数据 -> 1bpp 图像（YMP 分支复用同一份渲染时用）。"""
    from PIL import Image
    img = Image.new("1", (WIDTH, max(1, len(rows))), 1)
    px = img.load()
    for y, row in enumerate(rows):
        if reverse:
            row = bytes(reverse_bits(b) for b in row)
        for x in range(WIDTH):
            if row[x // 8] >> (7 - x % 8) & 1:
                px[x, y] = 0
    return img


async def send_rows(rows, args, segments=None):
    # segments: [(energy, rows), ...] 分段改能量；None 则整段用 args.energy
    if segments is None:
        segments = [(args.energy, rows)]
    from bleak import BleakClient
    if getattr(args, "last", False) and not args.address:
        remembered = load_remembered()
        if not remembered:
            raise SystemExit("还没记住任何打印机，先正常打一次或扫描选择。")
        last = remembered[0]
        args.address, args.name = last["address"], last.get("name", "")
        print(f"用上次连过的：{args.name}（{last.get('kind', '')}），跳过扫描。")
    address, kind, _dev_name = await find_printer(
        args.address, args.name, args.scan_timeout)
    if kind == "ymp":
        all_rows = [row for seg in segments for row in seg[-1]]
        img = rows_to_image(all_rows, reverse=args.reverse_bits)
        await send_image_ymp(img, address)
        remember_printer(_dev_name, kind, address)
        return

    def on_notify(_sender, data):
        print(f"  打印机通知：{data.hex(' ')}")

    async with BleakClient(address, timeout=20.0) as client:
        print(f"已连接 {address}")
        try:
            await client.start_notify(args.notify_uuid, on_notify)
        except Exception as e:
            print(f"  订阅通知失败（不影响打印）：{e}")

        async def write(data: bytes):
            for i in range(0, len(data), args.chunk):
                await client.write_gatt_char(args.write_uuid, data[i:i + args.chunk],
                                             response=False)
                await asyncio.sleep(args.delay)

        # 标准时序：查状态 -> 质量 -> 能量(浓度) -> 绘图模式 -> 速度 -> 逐行 -> 走纸
        await write(frame(0xA3, b"\x00"))
        await asyncio.sleep(0.3)
        await write(frame(0xA4, bytes([args.quality])))
        await write(frame(0xBE, b"\x00"))
        total = sum(len(seg[-1]) for seg in segments)
        print(f"发送 {total} 行……")
        for seg in segments:
            energy, seg_rows = seg[0], seg[-1]
            speed = seg[1] if len(seg) > 2 else args.speed
            await write(frame(0xBD, bytes([speed])))
            await write(frame(0xAF, struct.pack("<H", energy)))
            for row in seg_rows:
                await write(frame(0xA2, row))
        await write(frame(0xA1, struct.pack("<H", args.feed)))
        # 等机器把缓冲打完再断开，断太早会截尾
        await asyncio.sleep(max(2.0, total * 0.02))
    remember_printer(_dev_name, kind, address)
    print("完成，已断开。")


async def scan_only(args):
    from bleak import BleakScanner
    print(f"扫描蓝牙中（{args.scan_timeout:.0f} 秒）……")
    try:
        devices = await BleakScanner.discover(timeout=args.scan_timeout)
    except Exception as exc:
        raise SystemExit(
            f"蓝牙扫描失败：{exc}\n"
            "macOS 若报未授权：从终端 App 启动并允许蓝牙权限，SSH 启动拿不到权限。")
    for dev in sorted(devices, key=lambda d: d.name or ""):
        kind = printer_kind(dev.name or "")
        mark = f" <-- {kind} 打印机" if kind else ""
        if dev.address in {d["address"] for d in load_remembered()}:
            mark += "（记住的）"
        print(f"{dev.address}  {dev.name or '(无名)'}{mark}")


# ---------------------------------------------------------------- 入口

def main():
    p = argparse.ArgumentParser(description="蓝牙热敏打印机工具（GB01 猫机 / YMP-01 WalkPrint，自动判定）")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan", help="只扫描附近蓝牙设备")
    sub.add_parser("test", help="打一条测试纸（测镜像/浓度）")
    sub.add_parser("energy-test", help="能量阶梯测试：一段条比浓度，挑最黑不糊的")
    sub.add_parser("speed-test", help="速度阶梯测试：比哪档速度实心黑最实")
    t = sub.add_parser("text", help="打文字")
    t.add_argument("content", help="要打的文字，\\n 换行")
    t.add_argument("--size", type=int, default=32, help="字号（默认 32）")
    im = sub.add_parser("image", help="打图片")
    im.add_argument("path", help="图片路径")
    im.add_argument("--no-dither", action="store_true", help="不用抖动，纯阈值")
    im.add_argument("--threshold", type=int, default=160)
    im.add_argument("--rotate", type=int, default=0, help="旋转角度 90/180/270")
    im.add_argument("--invert", action="store_true", help="黑白反转")
    im.add_argument("--white-clamp", type=int, default=235,
                    help="抖动前把亮于此值的像素变纯白，去背景噪点（默认 235，255=关）")
    f = sub.add_parser("file", help="打文本文件（.txt/.md）")
    f.add_argument("path", help="文本文件路径")
    f.add_argument("--size", type=int, default=32, help="字号（默认 32）")

    for sp in sub.choices.values():
        sp.add_argument("--address", default="", help="打印机蓝牙地址（不填自动扫）")
        sp.add_argument("--last", action="store_true",
                        help="直接用上次连过的打印机，跳过扫描")
        sp.add_argument("--name", default="", help="按广播名前缀找，如 GB01")
        sp.add_argument("--energy", type=int, default=24000,
                        help="浓度/能量 1-65535（默认 24000，实测再加对实心黑帮助不大）")
        sp.add_argument("--speed", type=int, default=32, help="速度（默认 32）")
        sp.add_argument("--quality", type=lambda s: int(s, 0), default=0x32,
                        help="质量档（默认 0x32）")
        sp.add_argument("--feed", type=int, default=100, help="打完走纸步数（默认 100）")
        sp.add_argument("--chunk", type=int, default=180, help="BLE 分块字节（默认 180）")
        sp.add_argument("--delay", type=float, default=0.01, help="分块间隔秒（默认 0.01）")
        sp.add_argument("--scan-timeout", type=float, default=10.0)
        sp.add_argument("--reverse-bits", action="store_true", default=True,
                        help="每字节位反转（GB01 实测需要，默认开）")
        sp.add_argument("--no-reverse-bits", action="store_false", dest="reverse_bits",
                        help="关掉位反转（其他型号字正常时用）")
        sp.add_argument("--font", default="", help="指定字体文件路径")
        sp.add_argument("--width", type=int, default=384,
                        help="打印头点数（默认 384；576 点型号填 576）")
        sp.add_argument("--write-uuid", default=WRITE_UUID, help="写特征 UUID")
        sp.add_argument("--notify-uuid", default=NOTIFY_UUID, help="通知特征 UUID")
        sp.add_argument("--dry-run", action="store_true",
                        help="只生成预览图 preview.png，不连接打印机")
    args = p.parse_args()
    global WIDTH, ROW_BYTES
    WIDTH = args.width
    ROW_BYTES = WIDTH // 8

    if args.cmd == "scan":
        asyncio.run(scan_only(args))
        return
    if args.cmd == "energy-test":
        energies = [16000, 20000, 24000, 28000, 32000, 40000]
        segments = []
        from PIL import Image
        preview = Image.new("1", (WIDTH, 86 * len(energies)), 1)
        for i, e in enumerate(energies):
            sec = render_energy_section(e, args.font)
            preview.paste(sec, (0, i * 86))
            segments.append((e, image_to_rows(sec, reverse=args.reverse_bits)))
        preview.save("preview.png")
        print(f"预览图 preview.png（{preview.width}x{preview.height}）")
        if args.dry_run:
            print("dry-run：不连接打印机。")
            return
        asyncio.run(send_rows([], args, segments=segments))
        return
    if args.cmd == "speed-test":
        speeds = [8, 16, 24, 32, 48, 64]
        segments = []
        from PIL import Image
        preview = Image.new("1", (WIDTH, 86 * len(speeds)), 1)
        for i, sp in enumerate(speeds):
            sec = render_energy_section(0, args.font, label=f"speed {sp}")
            preview.paste(sec, (0, i * 86))
            segments.append((24000, sp, image_to_rows(sec, reverse=args.reverse_bits)))
        preview.save("preview.png")
        print(f"预览图 preview.png（{preview.width}x{preview.height}）")
        if args.dry_run:
            print("dry-run：不连接打印机。")
            return
        asyncio.run(send_rows([], args, segments=segments))
        return
    if args.cmd == "test":
        img = render_test(args.font)
    elif args.cmd == "text":
        img = render_text(args.content.replace("\\n", "\n"), args.size, args.font)
    elif args.cmd == "file":
        with open(args.path, encoding="utf-8") as fh:
            img = render_text(fh.read().rstrip(), args.size, args.font)
    else:
        img = load_image(args.path, dither=not args.no_dither,
                         threshold=args.threshold, rotate=args.rotate,
                         invert=args.invert, white_clamp=args.white_clamp)

    img.save("preview.png")
    print(f"预览图 preview.png（{img.width}x{img.height}）")
    if args.dry_run:
        print("dry-run：不连接打印机。")
        return
    rows = image_to_rows(img, reverse=args.reverse_bits)
    asyncio.run(send_rows(rows, args))


if __name__ == "__main__":
    main()
