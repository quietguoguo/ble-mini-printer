#!/usr/bin/env python3
"""喵喵机网页打印服务：输入文字/插入图片，预览后经蓝牙打印。

Linux（小弟）/ macOS（M3）共用，页面端口 8095。依赖 catprint.py 同目录。
Linux 按已知 MAC 直连；macOS 的 CoreBluetooth 不暴露 MAC，
改按广播名（GB01 等前缀）扫描低功耗蓝牙找打印机。
可用环境变量 CAT_PRINTER_ADDRESS 指定地址、CAT_PRINTER_NAME 指定广播名前缀。
"""
import argparse
import asyncio
import base64
import io
import json
import os
import platform
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import catprint
from catprint import WIDTH, frame, image_to_rows, load_font

ADDRESS = os.environ.get("CAT_PRINTER_ADDRESS", "")
NAME = os.environ.get("CAT_PRINTER_NAME", "")
PORT = 8095
ALLOW_SHUTDOWN = False  # 手动启动时 --allow-shutdown 打开；常驻服务不打开
print_lock = threading.Lock()

PAGE = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>喵喵机打印</title>
<style>
body{font-family:sans-serif;max-width:640px;margin:16px auto;padding:0 12px;background:#f6f6f6;color:#222}
h1{font-size:20px}
.block{background:#fff;border:1px solid #ddd;border-radius:10px;padding:10px;margin:10px 0}
textarea{width:100%;box-sizing:border-box;font-size:16px;min-height:70px}
.row{display:flex;gap:8px;align-items:center;margin-top:8px;flex-wrap:wrap}
button{font-size:16px;padding:10px 18px;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
#print{background:#222;color:#fff;border-color:#222;font-size:18px;width:100%;padding:14px}
#shutdown{background:#d70015;color:#fff;border-color:#d70015;width:100%;padding:12px;display:none}
#preview{width:100%;max-width:384px;display:block;margin:12px auto;background:#fff;border:1px solid #ccc;image-rendering:pixelated}
#status{text-align:center;min-height:24px;margin:10px 0}
select,input[type=number]{font-size:15px;padding:6px}
img.thumb{max-width:100%;display:block;margin-top:8px}
.dropzone{border:2px dashed #999;border-radius:12px;padding:36px 16px;text-align:center;
  font-size:19px;color:#444;cursor:pointer;background:#fafafa;margin-top:8px}
.dropzone:hover,.dropzone.drag{border-color:#222;background:#f0f0f0;color:#111}
.dropzone .hint{display:block;font-size:14px;color:#888;margin-top:8px}
input[type=file].hiddenfile{display:none}
.bigbtn{font-size:18px;padding:14px 22px}
#addImageBtn{background:#222;color:#fff;border-color:#222}
.small{font-size:13px;color:#666}
</style></head><body>
<h1>蓝牙打印机</h1>
<div class="row small">支持 GB01 猫机和 YMP-01（WalkPrint），扫描后自动判定型号。</div>
<div id="blocks"></div>
<div class="row">
<button id="addImageBtn" class="bigbtn" onclick="addImage()">＋ 图片</button>
<button class="bigbtn" onclick="addText()">＋ 文字</button>
</div>
<div class="row small">
<label><input type="checkbox" id="dither" checked> 图片抖动（照片开，线条图可关）</label>
<label>浓度 <select id="density">
<option value="12">浅（官方浅档）</option>
<option value="15">中（官方中档）</option>
<option value="18">深（官方深档）</option>
<option value="24" selected>浓（推荐）</option>
<option value="30">最深</option>
</select></label>
<span>只对 YMP-01 有效，越深越黑、打得越慢。</span>
</div>
<img id="preview" alt="预览">
<div id="status"></div>
<div class="row">
<label>打印机 <select id="printer"><option value="">自动（信号最强）</option></select></label>
<button onclick="scanPrinters()">扫描打印机</button>
<span class="small" id="scanHint">连过的会记住并默认选中；附近多台时先扫描再选，别打到别人的机器上。</span>
</div>
<button id="print" onclick="doPrint()">打印</button>
<div class="row small" id="shutdownHint" style="display:none">打完就关掉它，别留着端口一直开着。</div>
<button id="shutdown" onclick="doShutdown()">不用了，关闭页面并终止进程</button>
<script>
const blocksEl=document.getElementById('blocks');
function blockShell(kind){
  const d=document.createElement('div');d.className='block';d.dataset.kind=kind;
  const bar=document.createElement('div');bar.className='row';
  bar.innerHTML='<b>'+(kind==='text'?'文字':'图片')+'</b>';
  const up=document.createElement('button');up.textContent='↑';up.onclick=()=>{if(d.previousElementSibling)blocksEl.insertBefore(d,d.previousElementSibling);refresh()};
  const dn=document.createElement('button');dn.textContent='↓';dn.onclick=()=>{if(d.nextElementSibling)blocksEl.insertBefore(d.nextElementSibling,d);refresh()};
  const del=document.createElement('button');del.textContent='删除';del.onclick=()=>{d.remove();refresh()};
  bar.append(up,dn,del);d.append(bar);blocksEl.append(d);return d;
}
function addText(){
  const d=blockShell('text');
  const ta=document.createElement('textarea');ta.placeholder='输入要打印的文字';ta.oninput=refresh;
  const row=document.createElement('div');row.className='row';
  row.innerHTML='字号 <input type="number" class="size" value="36" min="16" max="96" step="2"> 对齐 <select class="align"><option value="left">左</option><option value="center">中</option><option value="right">右</option></select>';
  row.querySelectorAll('input,select').forEach(e=>e.onchange=refresh);
  d.append(ta,row);refresh();
}
function addImage(){
  const d=blockShell('image');
  const f=document.createElement('input');f.type='file';f.accept='image/*';
  f.className='hiddenfile';
  const zone=document.createElement('div');zone.className='dropzone';
  zone.innerHTML='点这里选择图片<span class="hint">也可以把图片文件拖到这里</span>';
  const img=document.createElement('img');img.className='thumb';
  function loadFile(file){
    if(!file)return;const r=new FileReader();
    r.onload=()=>{d.dataset.data=r.result;img.src=r.result;
      zone.innerHTML='换一张图片<span class="hint">点这里重新选择，或拖新图进来</span>';
      refresh()};
    r.readAsDataURL(file);
  }
  zone.onclick=()=>f.click();
  f.onchange=()=>loadFile(f.files[0]);
  zone.ondragover=e=>{e.preventDefault();zone.classList.add('drag')};
  zone.ondragleave=()=>zone.classList.remove('drag');
  zone.ondrop=e=>{e.preventDefault();zone.classList.remove('drag');
    loadFile(e.dataTransfer.files[0])};
  d.append(zone,f,img);refresh();
}
function collect(){
  const out=[];
  for(const d of blocksEl.children){
    if(d.dataset.kind==='text'){
      const t=d.querySelector('textarea').value;
      if(t.trim())out.push({kind:'text',text:t,size:+d.querySelector('.size').value,align:d.querySelector('.align').value});
    }else if(d.dataset.data){
      out.push({kind:'image',data:d.dataset.data});
    }
  }
  const sel=document.getElementById('printer').value;
  return {blocks:out,dither:document.getElementById('dither').checked,
          printer:sel?JSON.parse(sel):null,
          density:+document.getElementById('density').value};
}
let timer=null;
function refresh(){clearTimeout(timer);timer=setTimeout(preview,400)}
async function preview(){
  const body=collect();
  if(!body.blocks.length){document.getElementById('preview').removeAttribute('src');return}
  const r=await fetch('/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(r.ok){const b=await r.blob();document.getElementById('preview').src=URL.createObjectURL(b)}
}
async function doPrint(){
  const body=collect();const st=document.getElementById('status');const btn=document.getElementById('print');
  if(!body.blocks.length){st.textContent='先写点文字或加张图片';return}
  btn.disabled=true;st.textContent='连接喵喵机打印中……';
  try{
    const r=await fetch('/print',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const j=await r.json();st.textContent=j.message;
  }catch(e){st.textContent='请求失败：'+e}
  btn.disabled=false;
}
document.getElementById('dither').onchange=refresh;
addImage();

async function doShutdown(){
  if(!confirm('确定关闭打印页面并终止进程吗？8095 端口会随之关闭，下次用要重新双击 start_mac.command 启动。'))return;
  const r=await fetch('/shutdown',{method:'POST'});
  const d=await r.json().catch(()=>({}));
  if(r.ok){document.body.innerHTML='<h1>已关闭</h1><p>打印进程已终止，8095 端口已关闭。这个浏览器标签和终端窗口都可以关掉了。下次用重新双击 start_mac.command。</p>';}
  else{alert(d.message||'关闭失败');}
}
fetch('/health').then(r=>r.json()).then(d=>{
  if(d.allow_shutdown){document.getElementById('shutdown').style.display='block';
    document.getElementById('shutdownHint').style.display='block';}
}).catch(()=>{});

function printerLabel(p,tag){
  return (tag?tag+'：':'')+p.name+'（'+(p.kind==='ymp'?'YMP-01':'GB01')+
    (p.rssi!=null?'，信号 '+p.rssi:'')+'）';
}
function addPrinterOption(sel,p,tag){
  const o=document.createElement('option');
  o.value=JSON.stringify({name:p.name,kind:p.kind,address:p.address});
  o.textContent=printerLabel(p,tag);sel.append(o);return o;
}
async function loadRemembered(){
  // 曾经连过的直接列出来并默认选中上次那台，不用扫描就能快速选
  const sel=document.getElementById('printer');
  const hint=document.getElementById('scanHint');
  try{
    const r=await fetch('/printers');const j=await r.json();
    const list=j.printers||[];
    if(list.length){
      list.forEach((p,i)=>addPrinterOption(sel,p,i===0?'上次用过':'记住的'));
      sel.selectedIndex=1;
      hint.textContent='已默认选中上次用过的，确认开机就能直接打；换一台点扫描。';
    }
  }catch(e){}
}
async function scanPrinters(){
  const hint=document.getElementById('scanHint');const sel=document.getElementById('printer');
  const prev=sel.value;
  hint.textContent='扫描中（约 8 秒）……';
  try{
    const r=await fetch('/scan',{method:'POST'});const j=await r.json();
    const scanned=j.printers||[];
    const seen=new Set(scanned.map(p=>p.address));
    sel.innerHTML='<option value="">自动（信号最强）</option>';
    for(const p of scanned)addPrinterOption(sel,p,p.remembered?'记住的':'');
    // 记住但这次没扫到的也留着，可直接试连
    const rr=await fetch('/printers');const remembered=(await rr.json()).printers||[];
    for(const p of remembered)if(!seen.has(p.address))addPrinterOption(sel,p,'记住的·未扫到');
    if(prev)[...sel.options].forEach(o=>{if(o.value===prev)sel.value=prev});
    hint.textContent=scanned.length?
      '扫到 '+scanned.length+' 台，选好再打；不选则自动用信号最强的。':
      (j.message||'没扫到打印机，检查开机和手机 APP 是否占着。记住的仍可直接试连。');
  }catch(e){hint.textContent='扫描失败：'+e}
}
loadRemembered();
</script></body></html>"""


def render_text_block(text, size, align):
    from PIL import Image, ImageDraw
    size = max(12, min(120, int(size or 36)))
    font = load_font(size)
    probe = ImageDraw.Draw(Image.new("1", (WIDTH, 10), 1))
    lines = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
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
        w = probe.textlength(line, font=font)
        x = 4 if align == "left" else (WIDTH - w) / 2 if align == "center" else WIDTH - 4 - w
        draw.text((x, y), line, font=font, fill=0)
        y += line_h
    return img


def render_image_block(data_url, dither):
    from PIL import Image
    raw = base64.b64decode(data_url.split(",", 1)[-1])
    img = Image.open(io.BytesIO(raw)).convert("L")
    if img.width != WIDTH:
        img = img.resize((WIDTH, max(1, round(img.height * WIDTH / img.width))), Image.LANCZOS)
    if dither:
        img = img.point(lambda p: 255 if p > 235 else p)
        return img.convert("1")
    return img.point(lambda p: 255 if p > 160 else 0).convert("1")


def render_job(payload):
    from PIL import Image
    parts = []
    for b in payload.get("blocks", []):
        if b.get("kind") == "text" and b.get("text", "").strip():
            parts.append(render_text_block(b["text"], b.get("size", 36), b.get("align", "left")))
        elif b.get("kind") == "image" and b.get("data"):
            parts.append(render_image_block(b["data"], payload.get("dither", True)))
    if not parts:
        raise ValueError("没有可打印的内容")
    gap = 12
    total_h = sum(p.height for p in parts) + gap * (len(parts) - 1) + 16
    canvas = Image.new("1", (WIDTH, total_h), 1)
    y = 8
    for p in parts:
        canvas.paste(p, (0, y))
        y += p.height + gap
    return canvas


async def send_image(img, selection=None, density=24):
    """返回 (ok, message)。检测缺纸状态通知。"""
    from bleak import BleakClient
    rows = image_to_rows(img, reverse=True)
    state = {"paper_out": False, "low_battery": False}

    def on_notify(_sender, data):
        # 51 78 a3 01 01 00 [状态] [crc] ff；状态 01=缺纸（实测）
        if len(data) >= 7 and data[2] == 0xA3:
            if data[6] & 0x01:
                state["paper_out"] = True

    try:
        kind = os.environ.get("CAT_PRINTER_KIND", "")
        if selection and selection.get("address"):
            # 页面上用户亲手选的那台，不再自动挑
            address = selection["address"]
            dev_name = selection.get("name", "")
            kind = selection.get("kind") or catprint.printer_kind(dev_name)
        elif platform.system() == "Darwin" and not os.environ.get(
                "CAT_PRINTER_ADDRESS"):
            # macOS 不能按 MAC 连接，按广播名扫描并判定型号：
            # GB01 猫机走 AE01 私有协议，YMP-01 走 ESC/POS
            address, kind, dev_name = await catprint.find_printer(
                "", NAME, 10.0)
        elif NAME.startswith("YMP") or kind == "ymp":
            address, kind, dev_name = await catprint.find_printer(
                "", NAME or "YMP", 10.0)
        elif ADDRESS:
            address, dev_name = ADDRESS, ""
        else:
            # 没配置地址就扫描：GB01/YMP-01 按广播名自动判定
            address, kind, dev_name = await catprint.find_printer(
                "", NAME, 10.0)
        if kind == "ymp":
            await catprint.send_image_ymp(img, address, density=density)
            catprint.remember_printer(dev_name or "YMP-01", kind, address)
            return True, f"打印完成（{dev_name or 'YMP-01'}），共 {img.height} 行。"
        async with BleakClient(address, timeout=20.0) as client:
            try:
                await client.start_notify(catprint.NOTIFY_UUID, on_notify)
            except Exception:
                pass

            async def write(data):
                for i in range(0, len(data), 180):
                    await client.write_gatt_char(catprint.WRITE_UUID, data[i:i + 180], response=False)
                    await asyncio.sleep(0.01)

            await write(frame(0xA3, b"\x00"))
            await asyncio.sleep(0.3)
            if state["paper_out"]:
                return False, "喵喵机没纸了，装好纸再打。"
            await write(frame(0xA4, bytes([0x32])))
            await write(frame(0xBE, b"\x00"))
            await write(frame(0xBD, bytes([32])))
            await write(frame(0xAF, struct.pack("<H", 24000)))
            for row in rows:
                await write(frame(0xA2, row))
            await write(frame(0xA1, struct.pack("<H", 100)))
            await asyncio.sleep(max(2.0, len(rows) * 0.02))
    except (Exception, SystemExit) as e:
        return False, f"连不上喵喵机：{e}。检查开机、手机 APP 没占着连接。"
    if state["paper_out"]:
        return False, "打印中途没纸了，装好纸重新打。"
    catprint.remember_printer(dev_name or "GB01", kind or "gb01", address)
    return True, f"打印完成，共 {len(rows)} 行。"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"{self.client_address[0]} {fmt % args}", flush=True)

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/printers":
            self._json(200, {"ok": True,
                             "printers": catprint.load_remembered()})
        elif self.path == "/health":
            self._json(200, {"ok": True, "allow_shutdown": ALLOW_SHUTDOWN})
        else:
            self._json(404, {"ok": False, "message": "not found"})

    def do_POST(self):
        if self.path == "/shutdown":
            if not ALLOW_SHUTDOWN:
                self._json(403, {"ok": False,
                                 "message": "这是常驻服务，页面不允许关闭它。"})
                return
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                self._json(403, {"ok": False, "message": "只能在本机关闭这个页面。"})
                return
            if print_lock.locked():
                self._json(409, {"ok": False,
                                 "message": "正在打印，等它打完再关闭。"})
                return
            self._json(200, {"ok": True, "message": "正在关闭"})
            def _shutdown():
                import time as _time
                _time.sleep(0.5)
                print("页面请求关闭，终止进程，端口随之关闭。", flush=True)
                self.server.shutdown()
            threading.Thread(target=_shutdown, daemon=True).start()
            return
        if self.path == "/scan":
            if print_lock.locked():
                self._json(409, {"ok": False, "printers": [],
                                 "message": "正在打印，等它打完再扫描。"})
                return
            try:
                printers = asyncio.run(catprint.scan_printers(8.0))
            except SystemExit as e:
                printers = []
                scan_error = str(e)
            else:
                scan_error = ""
            if ADDRESS and platform.system() != "Darwin" and not any(
                    p["address"] == ADDRESS for p in printers):
                # Linux 常驻配置的那台始终可选（扫描可能扫不到已连接设备）
                printers.append({"name": "GB01（本机配置）", "kind": "gb01",
                                 "address": ADDRESS, "rssi": None})
            self._json(200, {"ok": True, "printers": printers,
                             "message": scan_error})
            return
        length = int(self.headers.get("Content-Length", 0))
        if length > 30 * 1024 * 1024:
            self._json(413, {"ok": False, "message": "内容太大了"})
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            img = render_job(payload)
        except Exception as e:
            self._json(400, {"ok": False, "message": f"内容处理失败：{e}"})
            return
        if self.path == "/preview":
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            body = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/print":
            if not print_lock.acquire(blocking=False):
                self._json(409, {"ok": False, "message": "正在打印上一份，等它打完。"})
                return
            try:
                ok, message = asyncio.run(send_image(img, payload.get('printer'),
                                            int(payload.get('density') or 24)))
            finally:
                print_lock.release()
            self._json(200 if ok else 502, {"ok": ok, "message": message})
        else:
            self._json(404, {"ok": False, "message": "not found"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="喵喵机网页打印 (Linux/macOS)")
    ap.add_argument("--host", default="0.0.0.0",
                    help="默认 0.0.0.0 局域网可打开；只限本机用 127.0.0.1")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--allow-shutdown", action="store_true",
                    help="页面显示关闭按钮（手动启动用；常驻服务不要开）")
    args = ap.parse_args()
    ALLOW_SHUTDOWN = args.allow_shutdown
    print(f"喵喵机网页打印服务 http://{args.host}:{args.port} "
          f"（{platform.system()}）", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
