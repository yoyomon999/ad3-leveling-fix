#!/usr/bin/env python3
"""AD3 Status: a READ-ONLY status page for the FlashForge Adventurer 3.

Run:   python3 ad3_status.py --ip 192.168.x.x     then open http://localhost:8765
       python3 ad3_status.py --ip 192.168.x.x --once   prints one status reading and exits

Printer IP, in order: --ip on the command line, then env var AD3_PRINTER_IP, then a file
printer_ip.txt next to this script (one line, not tracked by git). With none of those, this
prints how to find the IP and exits.

SAFETY: this program can only send the read-only commands in READ_ONLY below.
It never moves, heats, pauses, cancels or sends files. Any other command is refused
in code (send() raises). It polls at most once every MIN_INTERVAL seconds and always
releases the printer's network control (~M602) straight after reading.

Protocol: FlashForge text commands over TCP port 8899, each followed by \\r\\n.
"""
import json
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PRINTER_PORT = 8899
WEB_PORT = 8765
MIN_INTERVAL = 2           # seconds between printer readings; one reading takes ~0.2 s, so the link is busy ~10% of the time

READ_ONLY = {
    "~M601 S1",  # take network control (required before other commands)
    "~M115",     # machine info: name, firmware, serial, build volume
    "~M119",     # status: READY / BUILDING_FROM_SD / PAUSED..., current file, LED
    "~M27",      # print progress
    "~M105",     # temperatures (current / target)
    "~M114",     # head position
    "~M661",     # list the files stored on the printer (read-only listing)
    "~M602",     # release network control
}
FILES_INTERVAL = 60        # re-read the file list at most once a minute
HISTORY_SECONDS = 15 * 60  # temperature graph length
STATE_FILE = os.path.join(HERE, ".print_state.json")
IP_FILE = os.path.join(HERE, "printer_ip.txt")


def find_printer_ip():
    for a in sys.argv[1:]:
        if a == "--ip":
            i = sys.argv.index(a)
            if i + 1 < len(sys.argv):
                return sys.argv[i + 1]
        elif a.startswith("--ip="):
            return a.split("=", 1)[1]
    if os.environ.get("AD3_PRINTER_IP"):
        return os.environ["AD3_PRINTER_IP"]
    if os.path.exists(IP_FILE):
        with open(IP_FILE) as f:
            ip = f.read().strip()
        if ip:
            return ip
    sys.exit(
        "Set your printer's IP: python3 ad3_status.py --ip 192.168.x.x\n"
        "(find it on the printer: Tools -> About, then swipe to the page showing \"IP Address\")\n"
        "Or save it once: echo 192.168.x.x > printer_ip.txt   (that file isn't tracked by git)\n"
        "Or: export AD3_PRINTER_IP=192.168.x.x"
    )


PRINTER_IP = find_printer_ip()


def send(sock, cmd, drain=False):
    """drain=True: keep reading until the printer goes quiet (for binary replies like the file list)."""
    if cmd not in READ_ONLY:
        raise PermissionError(f"refusing to send {cmd!r}: not a read-only command")
    sock.sendall((cmd + "\r\n").encode())
    if drain:
        sock.settimeout(1.0)
        out = b""
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                d = sock.recv(65536)
            except socket.timeout:
                break
            if not d:
                break
            out += d
        return out.decode("latin-1")
    sock.settimeout(3)
    out = b""
    deadline = time.time() + 4
    while time.time() < deadline:
        try:
            d = sock.recv(4096)
        except socket.timeout:
            break
        if not d:
            break
        out += d
        if out.rstrip().endswith(b"ok"):
            break
    return out.decode(errors="replace")


def parse(raw):
    s = {}
    m119 = raw.get("~M119", "")
    for key, pat in (("machine_status", r"MachineStatus:\s*(\S+)"), ("move_mode", r"MoveMode:\s*(\S+)"),
                     ("current_file", r"CurrentFile:\s*(.*)"), ("led", r"LED:\s*(\d)")):
        m = re.search(pat, m119)
        if m:
            s[key] = m.group(1).strip()
    m = re.search(r"Endstop:\s*(.*)", m119)
    if m:
        s["endstops"] = m.group(1).strip()
    m = re.search(r"byte\s*(\d+)\s*/\s*(\d+)", raw.get("~M27", ""))
    if m:
        done, total = int(m.group(1)), int(m.group(2))
        s["progress"] = round(100 * done / total, 1) if total else None
    t = raw.get("~M105", "")
    m = re.search(r"T0:\s*([\d.]+)\s*/\s*([\d.]+)", t)
    if m:
        s["nozzle"], s["nozzle_target"] = float(m.group(1)), float(m.group(2))
    m = re.search(r"B:\s*([\d.]+)\s*/\s*([\d.]+)", t)
    if m:
        s["bed"], s["bed_target"] = float(m.group(1)), float(m.group(2))
    p = raw.get("~M114", "")
    pos = {k: float(v) for k, v in re.findall(r"\b([XYZ]):\s*(-?[\d.]+)", p)}
    if pos:
        s["position"] = pos
    info = raw.get("~M115", "")
    for key, pat in (("machine_type", r"Machine Type:\s*(.*)"), ("machine_name", r"Machine Name:\s*(.*)"),
                     ("firmware", r"Firmware:\s*(.*)"), ("serial", r"SN:\s*(.*)"),
                     ("build_volume", r"X:\s*(\d+)\s*Y:\s*(\d+)\s*Z:\s*(\d+)")):
        m = re.search(pat, info)
        if m:
            s[key] = "x".join(m.groups()) if key == "build_volume" else m.group(1).strip()
    return s


_cache = {"time": 0, "data": None}
_static = {}
_lock = threading.Lock()


def read_printer():
    """One read-only session. Always releases control, even after an error."""
    raw = {}
    with socket.create_connection((PRINTER_IP, PRINTER_PORT), timeout=5) as sock:
        try:
            raw["~M601 S1"] = send(sock, "~M601 S1")
            cmds = ("~M119", "~M27", "~M105", "~M114")
            if "~M115" not in _static:          # machine info never changes: read it once
                cmds = ("~M115",) + cmds
            for cmd in cmds:
                raw[cmd] = send(sock, cmd)
            if time.time() - _static.get("files_time", 0) >= FILES_INTERVAL:
                listing = send(sock, "~M661", drain=True)
                _static["files"] = [n for n in re.findall(r"/data/([^\x00-\x1f/]+?\.(?:gcode|gx|g))", listing)]
                _static["files_time"] = time.time()
        finally:
            try:
                send(sock, "~M602")
            except Exception:
                pass
    if "~M115" in raw:
        _static["~M115"] = raw["~M115"]
    raw.setdefault("~M115", _static.get("~M115", ""))
    data = parse(raw)
    data["raw"] = raw
    data["files"] = _static.get("files", [])
    return data


# ---- print timing and temperature history (worked out on this computer, nothing extra sent) ----
def _load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


_track = _load_state()
_track.setdefault("samples", [])
_temps = []          # (t, nozzle, bed, nozzle_target, bed_target)
_last_status = {"value": None}


def _save_state():
    try:
        with open(STATE_FILE, "w") as f:
            json.dump({k: _track.get(k) for k in ("file", "start", "start_known", "samples", "finished", "duration")}, f)
    except Exception:
        pass


def track(data, now):
    st = data.get("machine_status") or ""
    f = data.get("current_file") or ""
    p = data.get("progress")
    printing = st.startswith("BUILDING") or "PAUS" in st
    prev = _last_status["value"]
    if printing and f and f != _track.get("file"):
        # a different file is printing: a new print. Its start is only known if we saw it begin.
        known = prev is not None and not (prev.startswith("BUILDING") or "PAUS" in prev)
        _track.update(file=f, start=now if known else None, start_known=known, samples=[], finished=False, duration=None)
        _save_state()
    if printing and p is not None:
        smp = _track["samples"]
        if not smp or smp[-1][1] != p or now - smp[-1][0] >= 60:
            smp.append([now, p])
            del smp[:-400]
            _save_state()
    if prev and (prev.startswith("BUILDING") or "PAUS" in prev) and st == "READY" and not _track.get("finished"):
        _track["finished"] = True
        if _track.get("start"):
            _track["duration"] = now - _track["start"]
        _save_state()
    _last_status["value"] = st

    # time elapsed / left
    out = {"print_file": _track.get("file"), "finished": _track.get("finished", False)}
    rate = None
    smp = _track["samples"]
    if printing and p is not None:
        if _track.get("start") and p >= 3 and now - _track["start"] > 120:
            rate = p / (now - _track["start"])                       # whole-print average
        elif len(smp) >= 2:
            t0, p0 = smp[0]
            if p - p0 >= 2 and now - t0 >= 120:
                rate = (p - p0) / (now - t0)                          # since this page started watching
        if _track.get("start"):
            out["elapsed"] = now - _track["start"]
            out["elapsed_exact"] = True
        elif rate:
            out["elapsed"] = p / rate
            out["elapsed_exact"] = False
        if rate:
            out["remaining"] = (100 - p) / rate
            out["finish_at"] = time.strftime("%I:%M %p", time.localtime(now + out["remaining"])).lstrip("0")
    elif _track.get("finished") and _track.get("duration"):
        out["last_duration"] = _track["duration"]

    # temperature history
    if data.get("nozzle") is not None:
        if not _temps or now - _temps[-1][0] >= 6:
            _temps.append((now, data["nozzle"], data.get("bed"), data.get("nozzle_target"), data.get("bed_target")))
        while _temps and now - _temps[0][0] > HISTORY_SECONDS:
            _temps.pop(0)
    out["temps"] = [[round(t - now), n, b, nt, bt] for t, n, b, nt, bt in _temps]
    return out


def status():
    with _lock:
        now = time.time()
        if _cache["data"] is None or now - _cache["time"] >= MIN_INTERVAL:
            try:
                data = read_printer()
                data["ok"] = True
                data.update(track(data, now))
            except Exception as e:
                data = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            data["read_at"] = time.strftime("%I:%M:%S %p").lstrip("0")
            _cache.update(time=now, data=data)
        out = dict(_cache["data"])
        out["next_read_in"] = max(0, round(MIN_INTERVAL - (time.time() - _cache["time"])))
        return out


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Adventurer 3 status</title>
<style>
body{font-family:-apple-system,Helvetica,sans-serif;background:#16181c;color:#e8e8e8;margin:0;padding:24px}
h1{font-size:20px;margin:0 0 4px}.sub{color:#9aa0a6;font-size:13px;margin-bottom:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(200px,100%),1fr));gap:14px;max-width:960px}
@media (max-width:500px){body{padding:12px}ul.files{columns:1}}
.card{background:#22252b;border-radius:12px;padding:16px}.label{color:#9aa0a6;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.big{font-size:30px;font-weight:600;margin-top:6px}.small{font-size:14px;margin-top:6px;word-break:break-all}
.bar{height:12px;background:#33373f;border-radius:6px;overflow:hidden;margin-top:10px}.fill{height:100%;background:#e07a3a;width:0}
.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-weight:600;font-size:14px;margin-top:8px}
.printing{background:#1f4d2e;color:#7ee2a0}.ready{background:#203a5c;color:#8ec5ff}.other{background:#4d3a1f;color:#ffc66e}.err{background:#5c2020;color:#ff9b9b}
.wide{grid-column:1/-1}.muted{color:#9aa0a6;font-size:12px}
ul.files{list-style:none;padding:0;margin:8px 0 0;columns:2;font-size:13px}ul.files li{padding:2px 0;break-inside:avoid}ul.files li.cur{color:#e07a3a;font-weight:600}
svg text{fill:#9aa0a6;font-size:10px}details{margin-top:8px}pre{white-space:pre-wrap;font-size:12px;color:#b0b4ba}
.note{color:#7d838a;font-size:12px;margin-top:18px;max-width:960px}
</style></head><body>
<h1>Adventurer 3 <a href="/bed" style="font-size:13px;color:#8ec5ff;margin-left:10px;text-decoration:none">Bed test →</a></h1><div class="sub" id="sub">connecting…</div>
<div class="grid">
 <div class="card"><div class="label">Status</div><div id="status" class="badge other">…</div></div>
 <div class="card"><div class="label">Progress</div><div class="big" id="prog">–</div><div class="bar"><div class="fill" id="fill"></div></div></div>
 <div class="card"><div class="label">Nozzle</div><div class="big" id="noz">–</div><div class="small" id="nozt"></div></div>
 <div class="card"><div class="label">Bed</div><div class="big" id="bed">–</div><div class="small" id="bedt"></div></div>
 <div class="card"><div class="label">Elapsed</div><div class="big" id="elapsed">–</div><div class="small muted" id="elnote"></div></div>
 <div class="card"><div class="label">Time left</div><div class="big" id="left">–</div><div class="small muted" id="leftnote"></div></div>
 <div class="card wide"><div class="label">File</div><div class="small" id="file">–</div></div>
 <div class="card wide"><div class="label">Temperature, last 15 min</div><div id="chart"></div>
  <div class="small muted"><span style="color:#e07a3a">&#9644;</span> nozzle &nbsp; <span style="color:#6ab0ff">&#9644;</span> bed &nbsp; dashed = target</div></div>
 <div class="card"><div class="label">Head position</div><div class="small" id="pos">–</div></div>
 <div class="card"><div class="label">Printer</div><div class="small" id="info">–</div></div>
 <div class="card wide"><div class="label">Files on the printer (<span id="fcount">0</span>)</div><ul class="files" id="files"></ul></div>
 <div class="card wide"><details><summary class="label">Raw replies</summary><pre id="raw"></pre></details></div>
</div>
<div class="note">Read-only: this page only reads status. It can't move, heat, pause or cancel the printer. Use the printer's touchscreen for that. It reads the printer every 2 s.</div>
<script>
function dur(sec){if(sec==null)return'–';sec=Math.max(0,Math.round(sec));const h=Math.floor(sec/3600),m=Math.floor(sec%3600/60);return h?`${h}h ${String(m).padStart(2,'0')}m`:`${m}m`}
function chart(t){const W=900,H=170,L=34,R=8,T=8,B=20;if(!t||t.length<2)return'<div class="small muted">collecting readings…</div>';
 const xs=t.map(r=>r[0]);const x0=Math.min(-60,Math.min(...xs));let hi=0;t.forEach(r=>{hi=Math.max(hi,r[1]||0,r[2]||0,r[3]||0,r[4]||0)});hi=Math.ceil((hi+10)/50)*50;
 const X=v=>L+(v-x0)/(0-x0)*(W-L-R),Y=v=>T+(1-v/hi)*(H-T-B);
 const line=(i,c,d)=>'<polyline fill="none" stroke="'+c+'" stroke-width="2"'+(d?' stroke-dasharray="5 4" opacity=".6"':'')+' points="'+t.filter(r=>r[i]!=null).map(r=>X(r[0])+','+Y(r[i])).join(' ')+'"/>';
 let g='';for(let v=0;v<=hi;v+=50){g+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="#33373f"/><text x="2" y="${Y(v)+3}">${v}°</text>`}
 g+=`<text x="${L}" y="${H-4}">${Math.round(-x0/60)} min ago</text><text x="${W-R-22}" y="${H-4}">now</text>`;
 return `<svg viewBox="0 0 ${W} ${H}" width="100%">${g}${line(3,'#e07a3a',1)}${line(4,'#6ab0ff',1)}${line(1,'#e07a3a')}${line(2,'#6ab0ff')}</svg>`}
function cls(s){if(!s)return'other';if(s.startsWith('BUILDING'))return'printing';if(s==='READY')return'ready';return'other'}
async function tick(){
 try{const r=await fetch('/api/status');const d=await r.json();
  if(!d.ok){document.getElementById('status').className='badge err';document.getElementById('status').textContent='Not reachable';
   document.getElementById('sub').textContent='Last try '+d.read_at+': '+d.error;return}
  const st=d.machine_status||'?';const b=document.getElementById('status');b.className='badge '+cls(st);
  b.textContent=st.replace('BUILDING_FROM_SD','PRINTING').replace(/_/g,' ');
    const p=d.progress;document.getElementById('prog').textContent=(p==null?'–':p+'%');document.getElementById('fill').style.width=(p||0)+'%';
  document.getElementById('noz').textContent=(d.nozzle!=null?d.nozzle+' °C':'–');document.getElementById('nozt').textContent=(d.nozzle_target!=null?'target '+d.nozzle_target+' °C':'');
  document.getElementById('bed').textContent=(d.bed!=null?d.bed+' °C':'–');document.getElementById('bedt').textContent=(d.bed_target!=null?'target '+d.bed_target+' °C':'');
  document.getElementById('file').textContent=d.current_file||'(none)';
  const el=document.getElementById('elapsed'),en=document.getElementById('elnote'),lf=document.getElementById('left'),ln=document.getElementById('leftnote');
  if(st.startsWith('BUILDING')||st.includes('PAUS')){
   el.textContent=(d.elapsed!=null?(d.elapsed_exact?'':'~')+dur(d.elapsed):'–');
   en.textContent=d.elapsed==null?'page opened mid-print: estimating once progress moves 2%':(d.elapsed_exact?'since the print started':'estimated from the print speed');
   lf.textContent=(d.remaining!=null?'~'+dur(d.remaining):'–');
   ln.textContent=d.remaining!=null?('done around '+d.finish_at+' (rough; progress is by file size)'):'estimating once progress moves 2%';
  }else{el.textContent=d.last_duration?dur(d.last_duration):'–';en.textContent=d.last_duration?'last print took':'not printing';lf.textContent='–';ln.textContent=''}
  document.getElementById('chart').innerHTML=chart(d.temps);
  const fl=d.files||[];document.getElementById('fcount').textContent=fl.length;
  document.getElementById('files').innerHTML=fl.map(f=>'<li'+(f===d.current_file?' class="cur"':'')+'>'+f.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))+(f===d.current_file?'  ← printing':'')+'</li>').join('');
  const pos=d.position;document.getElementById('pos').textContent=pos?('X '+pos.X+'  Y '+pos.Y+'  Z '+pos.Z):'–';
  document.getElementById('info').textContent=[d.machine_type,d.firmware?('firmware '+d.firmware):'',d.build_volume?('build '+d.build_volume+' mm'):''].filter(Boolean).join(' · ')||'–';
  document.getElementById('raw').textContent=Object.entries(d.raw||{}).map(([k,v])=>k+'\n'+v.trim()).join('\n\n');
  document.getElementById('sub').textContent='Read at '+d.read_at+' · next reading in ~'+d.next_read_in+' s';
 }catch(e){document.getElementById('sub').textContent='Status page server not responding'}
}
tick();setInterval(tick,2000);
</script></body></html>"""


BED_TESTS = os.path.join(HERE, "bed_tests.json")
MESH_FILE = os.environ.get("AD3_MESH") or os.path.join(HERE, "ad3_mesh.json")


def load_bed_tests():
    try:
        with open(BED_TESTS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def load_mesh():
    try:
        with open(MESH_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_bed_test(payload):
    r = payload.get("ratings")
    layout = payload.get("layout", "5x5")
    n = {"5x5": 5, "4x4": 4, "7x7": 7}.get(layout)
    if n is None:
        raise ValueError("unknown layout")
    if not (isinstance(r, list) and len(r) == n and all(isinstance(row, list) and len(row) == n for row in r)
            and all(v in (-3, -2, -1, 0, 1, 2, 3) for row in r for v in row)):
        raise ValueError(f"ratings must be {n} rows of {n} values from -3 to 3")
    tests = load_bed_tests()
    entry = {
        "round": len(tests) + 1,
        "saved_at": time.strftime("%Y-%m-%d ") + time.strftime("%I:%M %p").lstrip("0"),
        "file": str(payload.get("file", ""))[:200],
        "note": str(payload.get("note", ""))[:1000],
        "ratings": r,                       # rows back -> front, columns left -> right; -3 very close .. 0 good .. +3 very far
        "scale": "-3..3",
        "layout": layout,                   # 5x5: squares at -60..60 step 30; 4x4: in-between squares at -45..45 step 30; 7x7: brim patches at -60..60 step 20
        "coords": {"5x5": [-60, -30, 0, 30, 60], "4x4": [-45, -15, 15, 45], "7x7": [-60, -40, -20, 0, 20, 40, 60]}[layout],
        "map_used": load_mesh(),
    }
    tests.append(entry)
    tmp = BED_TESTS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(tests, f, indent=1)
    os.replace(tmp, BED_TESTS)
    return entry


BED_PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AD3 bed test</title>
<style>
body{font-family:-apple-system,Helvetica,sans-serif;background:#16181c;color:#e8e8e8;margin:0;padding:16px;max-width:760px;box-sizing:border-box}
h1{font-size:20px;margin:0 0 4px}a{color:#8ec5ff;text-decoration:none}.sub{color:#9aa0a6;font-size:13px;margin-bottom:16px}
.card{background:#22252b;border-radius:12px;padding:16px;margin-bottom:14px}
.label{color:#9aa0a6;font-size:12px;text-transform:uppercase;letter-spacing:.04em;margin-bottom:8px}
.plate{display:grid;gap:6px;width:100%;max-width:420px}
.tabs{display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap}.tab{border:1px solid #3a3f48;background:#16181c;color:#e8e8e8;border-radius:8px;padding:8px 12px;font-size:14px;cursor:pointer}
.tab.on{background:#e07a3a;border-color:#e07a3a;color:#fff;font-weight:600}
.sq{aspect-ratio:1;border-radius:8px;border:2px solid #3a3f48;background:#2b2f36;color:#e8e8e8;font-size:13px;cursor:pointer;
 display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:2px;min-width:0;overflow:hidden;font-size:11px;line-height:1.15;text-align:center}
.sq .m{font-size:11px;color:#9aa0a6}.sq.sel{border-color:#e8e8e8}
.lv{border:0;border-radius:8px;padding:10px 0;font-size:13px;font-weight:600;cursor:pointer;color:#fff;flex:1;min-width:64px}
.scale{display:flex;gap:6px;max-width:560px;margin-top:12px;flex-wrap:wrap}
.dir{color:#7d838a;font-size:11px;max-width:420px;display:flex;justify-content:space-between;gap:6px;margin:6px 0}
.btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
button.b{border:0;border-radius:8px;padding:10px 16px;font-size:15px;font-weight:600;cursor:pointer}
.bc{background:#c0392b;color:#fff}.bg{background:#2e8b57;color:#fff}.bf{background:#2f6fb3;color:#fff}.bs{background:#e07a3a;color:#fff}.bx{background:#3a3f48;color:#e8e8e8}
input,textarea{width:100%;box-sizing:border-box;background:#16181c;color:#e8e8e8;border:1px solid #3a3f48;border-radius:8px;padding:8px;font:inherit;margin-top:4px}
.hist{display:grid;gap:3px;margin:6px 0}.hc{width:22px;height:22px;line-height:22px!important;border-radius:4px;background:#2b2f36;font-size:11px;text-align:center;line-height:18px}
.hc.c{background:#c0392b}.hc.f{background:#2f6fb3}.hc.g{background:#2e8b57}.muted{color:#9aa0a6;font-size:12px}#msg{margin-top:10px;font-size:14px}
</style></head><body>
<h1>Bed test <a href="/" style="font-size:13px;margin-left:10px">← status</a></h1>
<div class="sub">Click a square, then pick how close or far it is, from <b>very close</b> to <b>very far</b>. Squares you don't mark count as good. Save once per test print. Nothing is sent to the printer.</div>
<div class="card">
 <div class="label">This test print</div>
 <div class="tabs"><button class="tab on" id="t5" onclick="setLayout('5x5')">25 squares (5×5)</button><button class="tab" id="t4" onclick="setLayout('4x4')">16 in-between (4×4)</button><button class="tab" id="t7" onclick="setLayout('7x7')">49 brim patches (7×7)</button></div>
 <div class="dir"><span>back-left</span><span>BACK of the plate</span><span>back-right</span></div>
 <div class="plate" id="plate"></div>
 <div class="dir"><span>front-left</span><span>FRONT (door side)</span><span>front-right</span></div>
 <div class="btns">
  <button class="b bx" onclick="clearAll()">Clear all</button>
 </div>
 <div class="scale" id="scale"></div>
 <div class="dir" style="max-width:560px"><span>← closer (thin, see-through, rough)</span><span>farther (gaps, loose) →</span></div>
 <div style="margin-top:12px" class="muted">File printed (optional)<input id="file" placeholder="5x5 mesh test (25 squares) SILK"></div>
 <div style="margin-top:8px" class="muted">Notes (optional)<textarea id="note" rows="2" placeholder="e.g. clicked on the purge line"></textarea></div>
 <div class="btns"><button class="b bs" onclick="save()">Save this test</button></div>
 <div id="msg"></div>
 <div class="muted" style="margin-top:10px">Small number on each square = how much the current map raises the nozzle there (mm).</div>
</div>
<div class="card"><div class="label">Saved tests</div><div id="hist" class="muted">none yet</div></div>
<script>
let L='5x5', N=5, R, G, sel=null, mesh=null;
const COORDS={'5x5':[-60,-30,0,30,60],'4x4':[-45,-15,15,45],'7x7':[-60,-40,-20,0,20,40,60]};
const PH={'5x5':'5x5 mesh test (25 squares) SILK','4x4':'in-between test (16 squares) SILK','7x7':'7x7 brim test (49 spots) SILK'};
const HL={'5x5':'25 squares · ','4x4':'16 in-between · ','7x7':'49 brim patches · '};
function blank(){R=[...Array(N)].map(()=>Array(N).fill(0));G=[...Array(N)].map(()=>Array(N).fill(0));sel=null}
function setLayout(l){L=l;N=COORDS[l].length;blank();for(const k of ['5x5','4x4','7x7'])document.getElementById('t'+k[0]).className='tab'+(l===k?' on':'');
 document.getElementById('file').placeholder=PH[l];document.getElementById('plate').style.maxWidth=N>5?'560px':'420px';draw()}
function meshAt(x,y){if(!mesh||!mesh.z)return null;const X=mesh.xs,Y=mesh.ys,Z=mesh.z;
 // bilinear between map points, so spots that sit between them (7x7) still show a value
 const seg=(a,v)=>{for(let k=0;k<a.length-1;k++){const lo=Math.min(a[k],a[k+1]),hi=Math.max(a[k],a[k+1]);if(v>=lo&&v<=hi)return[k,(v-a[k])/(a[k+1]-a[k])]}return null};
 const sx=seg(X,x),sy=seg(Y,y);if(!sx||!sy)return null;const[i,u]=sx,[j,w]=sy;
 return Z[j][i]*(1-u)*(1-w)+Z[j][i+1]*u*(1-w)+Z[j+1][i]*(1-u)*w+Z[j+1][i+1]*u*w}
blank();
const LV={'-3':'very close','-2':'close','-1':'a bit close','0':'good','1':'a bit far','2':'far','3':'very far'};
const SHORT={'-3':'−3','-2':'−2','-1':'−1','0':'·','1':'+1','2':'+2','3':'+3'};
function col(v){if(v===0)return['#2b2f36','#3a3f48'];const a=[0,.35,.65,1][Math.abs(v)];
 const mix=(c1,c2)=>'#'+[0,2,4].map(k=>Math.round(parseInt(c1.substr(k,2),16)*(1-a)+parseInt(c2.substr(k,2),16)*a).toString(16).padStart(2,'0')).join('');
 return v<0?[mix('2b2f36','c0392b'),mix('3a3f48','ff9b9b')]:[mix('2b2f36','2f6fb3'),mix('3a3f48','8ec5ff')]}
function drawScale(){document.getElementById('scale').innerHTML=[-3,-2,-1,0,1,2,3].map(v=>{const c=v===0?'#2e8b57':col(v)[0];
 return '<button class="lv" style="background:'+c+'" onclick="mark('+v+')">'+LV[String(v)]+'</button>'}).join('')}
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function draw(){const p=document.getElementById('plate');p.innerHTML='';p.style.gridTemplateColumns='repeat('+N+',minmax(0,1fr))';const C=COORDS[L];
 for(let j=0;j<N;j++)for(let i=0;i<N;i++){const v=R[j][i];const b=document.createElement('button');
  b.className='sq'+(sel&&sel[0]===j&&sel[1]===i?' sel':'');const cc=(v===0&&G[j][i])?['#1f4d2e','#7ee2a0']:col(v);b.style.background=cc[0];if(!(sel&&sel[0]===j&&sel[1]===i))b.style.borderColor=cc[1];
  const mv=meshAt(C[i],C[C.length-1-j]);
  b.innerHTML='<span>'+(v===0?(G[j][i]?'good':'·'):LV[String(v)])+'</span>'+(mv!=null?'<span class="m">'+(mv>=0?'+':'')+mv.toFixed(2)+'</span>':'');
  b.onclick=()=>{sel=[j,i];draw()};p.appendChild(b)}}
function mark(v){if(!sel){msg('Click a square first');return}R[sel[0]][sel[1]]=v;G[sel[0]][sel[1]]=(v===0)?1:0;draw()}
function clearAll(){blank();draw()}
function msg(t){document.getElementById('msg').textContent=t}
async function save(){
 try{const r=await fetch('/api/bedtests',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({layout:L,ratings:R,file:document.getElementById('file').value,note:document.getElementById('note').value})});
  const d=await r.json();if(!d.ok){msg('Not saved: '+d.error);return}
  msg('Saved as test #'+d.entry.round+' at '+d.entry.saved_at+'.');clearAll();document.getElementById('note').value='';load()}
 catch(e){msg('Not saved: page server not responding')}}
async function load(){
 const d=await (await fetch('/api/bedtests')).json();mesh=d.mesh;draw();
 const h=document.getElementById('hist');if(!d.tests.length){h.textContent='none yet';return}
 h.innerHTML=d.tests.slice().reverse().map(t=>{let g='';for(const row of t.ratings)for(const v of row)g+='<div class="hc" style="background:'+(v===0?'#2e8b57':col(v)[0])+'">'+(v===0?'':SHORT[String(v)])+'</div>';
  const nc=t.ratings.flat().filter(v=>v<0).length,nf=t.ratings.flat().filter(v=>v>0).length;
  return '<div style="margin-bottom:12px"><b>#'+t.round+'</b> · '+esc(t.saved_at)+(t.file?' · '+esc(t.file):'')+'<div class="hist" style="grid-template-columns:repeat('+t.ratings.length+',22px)">'+g+'</div>'+(HL[t.layout]||'25 squares · ')+nc+' too close, '+nf+' too far'+(t.note?'<br>'+esc(t.note):'')+'</div>'}).join('')}
drawScale();draw();load();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.startswith("/api/bedtests"):
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > 100000:
                    raise ValueError("too large")
                entry = save_bed_test(json.loads(self.rfile.read(n) or b"{}"))
                out = {"ok": True, "entry": entry}
            except Exception as ex:
                out = {"ok": False, "error": str(ex)}
            self._send(200, json.dumps(out).encode(), "application/json")
        else:
            self.send_error(404)

    def do_GET(self):
        if self.path.startswith("/api/status"):
            body = json.dumps(status()).encode()
            ctype = "application/json"
        elif self.path in ("/", "/index.html"):
            body = PAGE.encode()
            ctype = "text/html; charset=utf-8"
        elif self.path in ("/bed", "/bed/"):
            body = BED_PAGE.encode()
            ctype = "text/html; charset=utf-8"
        elif self.path.startswith("/api/bedtests"):
            body = json.dumps({"tests": load_bed_tests(), "mesh": load_mesh()}).encode()
            ctype = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    if "--once" in sys.argv:
        d = status()
        d.pop("raw", None)
        print(json.dumps(d, indent=2))
        sys.exit(0)
    port = WEB_PORT
    for a in sys.argv[1:]:
        if a.isdigit():
            port = int(a)
    print(f"AD3 status page (read-only): http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
