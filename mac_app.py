"""Sound Check 1.0 (build 1). Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.
Double-click starter: asks the questions, then runs Sound Check."""
import sys, os, re, json, html, secrets, socket, struct, subprocess, threading, time, webbrowser, urllib.request
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
try: sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows consoles are not UTF-8 by default
except Exception: pass
COMPUTER = "Mac" if sys.platform == "darwin" else "computer"

models = ("XR12", "XR16", "XR18", "X18", "MR12", "MR18", "X32", "M32")
LABELS = {"X32": "X32 (Standard, Compact, Producer, Rack or Core) - beta", "M32": "M32 (Midas M32, M32R or M32C) - beta"}
REVISION = "R22"
TITLE = "Sound Check (" + REVISION + ")"

def _osc(addr):
    a = addr.encode() + b"\0"; a += b"\0" * (-len(a) % 4); t = b",\0\0\0"; return a + t

def _canon(raw, fam):
    """The model name Sound Check uses: XR18 and so on, or X32 / M32 for every mixer of those families."""
    r = "".join(c for c in str(raw).upper() if c.isalnum())
    if r.startswith("M32"): return "M32"
    if r.startswith("X32") or fam == "x32": return "X32"
    return r

def find_mixers(seconds=3.0):
    """Asks every X Air, X32 and M32 mixer on the network to say who it is (X Air answers on port 10024, X32 and M32 on 10023)."""
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.bind(("", 0)); s.settimeout(0.2)
    targets = os.environ.get("SOUNDCHECK_DISCOVER", "255.255.255.255").split(",")
    try:
        p = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); p.connect(("10.255.255.255", 9)); ip = p.getsockname()[0]; p.close()
        if not ip.startswith(("127.", "169.254.")) and "SOUNDCHECK_DISCOVER" not in os.environ: targets.append(ip.rsplit(".", 1)[0] + ".255")
    except OSError: pass
    end, sent = time.time() + seconds, 0.0
    while time.time() < end:
        if time.time() - sent > 0.5:
            for t in targets:
                for port in (10024, 10023):
                    try: s.sendto(_osc("/xinfo"), (t, port))
                    except OSError: pass
            sent = time.time()
        try: data, (src, sport) = s.recvfrom(4096)
        except OSError: continue
        if not data.startswith(b"/xinfo"): continue
        try:
            def text(i):
                e = data.index(b"\0", i); return data[i:e].decode(errors="replace"), (e // 4 + 1) * 4
            _, i = text(0); tags, i = text(i); strs = []
            for t in tags[1:]:
                if t != "s": break
                v, i = text(i); strs.append(v)
        except ValueError: continue
        fam = "x32" if sport == 10023 else "xair"; raw = strs[2] if len(strs) > 2 else ""
        found[(src, fam)] = {"ip": src, "name": strs[1] if len(strs) > 1 else "", "model": _canon(raw, fam), "label": raw, "family": fam}
    s.close()
    return list(found.values())


# ---------- the start menu: a page in your browser, nothing to type in the Terminal window ----------
LAST = os.path.join(os.path.expanduser("~"), "SoundCheck", "last_start.json")

def load_last():
    try:
        with open(LAST) as f: return json.load(f)
    except Exception: return {}

def save_last(d):
    try:
        os.makedirs(os.path.dirname(LAST), exist_ok=True)
        with open(LAST, "w") as f: json.dump(d, f)
    except Exception: pass

def good_ip(t):
    p = str(t).strip().split(".")
    return len(p) == 4 and all(x.isdigit() and len(x) <= 3 and 0 <= int(x) <= 255 for x in p)

CHOOSER_PAGE = r"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta name=sc-chooser content=1><title>Sound Check</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#161a1e;color:#e6ecef;font:17px/1.4 -apple-system,system-ui,sans-serif}
main{max-width:640px;margin:0 auto;padding:28px 18px 40px}h1{margin:0 0 4px;font-size:30px}h1 small{font-size:14px;color:#8d9aa3;font-weight:400}
.sub{color:#8d9aa3;margin:0 0 18px}.warn{background:#4a3d12;border:1px solid #b8962e;color:#ffe9a8;border-radius:10px;padding:10px 14px;margin:0 0 16px;font-size:15px}
.card{display:block;background:#1f252a;border:2px solid #2c353c;border-radius:14px;padding:14px 16px;margin:0 0 12px;cursor:pointer}
.card.on{border-color:#5fc6b8;background:#22302f}.card b{font-size:19px}.card span.d{display:block;color:#9fb0b8;font-size:15px;margin-top:2px}
.card input[type=radio]{margin-right:10px;transform:scale(1.3)}.more{margin:10px 0 2px 30px;display:none}.card.on .more{display:block}
input[type=text],select{font:inherit;padding:9px 10px;border-radius:8px;border:1px solid #3a464e;background:#12161a;color:#e6ecef;width:100%;max-width:300px}
button{font:inherit;font-weight:600;padding:10px 18px;border-radius:10px;border:0;background:#2c353c;color:#e6ecef;cursor:pointer}
button.go{background:#5fc6b8;color:#0c1a18;font-size:20px;padding:14px 26px;margin-top:8px;width:100%}button:disabled{opacity:.5}
.row{margin:8px 0}.err{color:#ff8b80;margin-top:10px;min-height:1.2em}.mix{display:block;margin:6px 0;cursor:pointer}.foot{color:#6e7b84;font-size:12px;margin-top:26px}
label.chk{display:block;margin:16px 2px 6px;cursor:pointer}label.chk input{transform:scale(1.3);margin-right:10px}
</style></head><body><main id=m>
<h1>Sound Check <small>@@REV@@</small></h1><p class=sub>How do you want to start?</p>@@WARN@@
<label class=card id=c_demo><input type=radio name=mode value=demo><b>Demo</b><span class=d>Try it with no mixer. Nothing can be changed.</span></label>
<label class=card id=c_mic><input type=radio name=mode value=mic><b>Microphone only</b><span class=d>Check the sound in the room with this computer's microphone. No mixer needed.</span></label>
<label class=card id=c_find><input type=radio name=mode value=find><b>Find my mixer for me</b><span class=d>Searches the Wi-Fi or network for an X Air, X32 or M32 mixer.</span>
 <div class=more><button type=button id=sb>Search the network (3 seconds)</button><div id=found class=row></div></div></label>
<label class=card id=c_ip><input type=radio name=mode value=ip><b>I know my mixer's IP address</b><span class=d>Shown on the mixer under Setup, then Network.</span>
 <div class=more><input type=text id=ip placeholder="for example 192.168.1.50" autocomplete=off autocapitalize=off></div></label>
<div class=card id=modelbox style="display:none;cursor:default"><b>Which mixer model?</b><div class=row><select id=model></select></div></div>
<label class=chk><input type=checkbox id=phone>Also show it on my iPad, iPhone or Android phone (they must be on the same Wi-Fi)</label>
<button class=go id=go>Start Sound Check</button><div class=err id=err></div>
<div class=foot>@@KEEPFOOT@@<br>@@NOTICE@@</div>
</main><script>
const T="@@TOKEN@@",LAST=@@LAST@@,MODELS=@@MODELS@@,LABELS=@@LABELS@@;let found=[];
const $=id=>document.getElementById(id),modes=['demo','mic','find','ip'];
for(const m of MODELS)$('model').add(new Option(LABELS[m]||m,m));
$('model').value=MODELS.includes(LAST.model)?LAST.model:'XR18';$('ip').value=LAST.ip||'';$('phone').checked=LAST.phone!==false;
function sel(){const m=document.querySelector('input[name=mode]:checked').value;for(const k of modes)$('c_'+k).classList.toggle('on',k==m);
 $('modelbox').style.display=(m=='ip'||(m=='find'&&found.length&&!pickModel()))?'block':'none';$('err').textContent=''}
function pickModel(){const r=document.querySelector('input[name=mx]:checked');return r&&MODELS.includes(found[+r.value].model)?found[+r.value].model:''}
document.querySelectorAll('input[name=mode]').forEach(r=>{r.checked=r.value==(modes.includes(LAST.mode)?LAST.mode:'demo');r.onchange=sel});sel();
$('sb').onclick=async e=>{e.preventDefault();e.stopPropagation();$('sb').disabled=true;$('found').textContent='Searching...';
 try{found=(await (await fetch('/find?t='+T)).json()).found||[]}catch(x){found=[]}$('sb').disabled=false;const f=$('found');f.textContent='';
 if(!found.length){f.textContent='No mixer answered. Check that the mixer is on and on the same Wi-Fi or network as this computer, then search again.';sel();return}
 found.forEach((d,i)=>{const l=document.createElement('label');l.className='mix';const r=document.createElement('input');r.type='radio';r.name='mx';r.value=i;r.checked=i==0;r.onchange=sel;
  l.append(r,' '+(d.name||d.label||d.model||'Mixer')+'  ('+d.ip+')'+((d.label||d.model)?' '+(d.label||d.model):''));f.append(l)});sel()};
$('go').onclick=async()=>{const m=document.querySelector('input[name=mode]:checked').value;let ip='',model=$('model').value;
 if(m=='ip'){ip=$('ip').value.trim();if(!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)){$('err').textContent='That does not look like an IP address. It is four numbers with dots, for example 192.168.1.50.';return}}
 if(m=='find'){const r=document.querySelector('input[name=mx]:checked');if(!r){$('err').textContent='Press Search the network first, then pick your mixer.';return}ip=found[+r.value].ip;model=pickModel()||model}
 $('go').disabled=true;$('err').textContent='';
 try{const j=await (await fetch('/go',{method:'POST',body:JSON.stringify({t:T,mode:m,ip:ip,model:model,phone:$('phone').checked})})).json();
  if(j.error){$('err').textContent=j.error;$('go').disabled=false;return}}catch(x){$('err').textContent='Could not send that. Try again.';$('go').disabled=false;return}
 $('m').innerHTML='<h1>Starting Sound Check...</h1><p class=sub>This page switches to Sound Check by itself in a few seconds.@@KEEPSENT@@</p><p id=slow class=sub></p>';
 const t0=Date.now();for(;;){await new Promise(r=>setTimeout(r,250));
  try{const t=await (await fetch('/?p='+Date.now(),{cache:'no-store'})).text();if(t.indexOf('sc-chooser')<0){location.replace('/');return}}catch(x){}
  if(Date.now()-t0>45000)$('slow').textContent='@@SLOWMSG@@'}};
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    page = ""; token = ""; box = None; done = None; port = 0
    def log_message(self, *a): pass
    def send(self, body, kind, code=200):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", kind + "; charset=utf-8"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def host_ok(self): return self.headers.get("Host") in (f"127.0.0.1:{self.port}", f"localhost:{self.port}")
    def do_GET(self):
        if not self.host_ok(): return self.send("Not allowed", "text/plain", 403)
        u = urlparse(self.path)
        if u.path == "/find":
            if parse_qs(u.query).get("t", [""])[0] != self.token: return self.send("{}", "application/json", 403)
            try: found = find_mixers()
            except Exception: found = []
            return self.send(json.dumps({"found": found}), "application/json")
        self.send(self.page, "text/html")
    def do_POST(self):
        if not self.host_ok() or self.path != "/go": return self.send("{}", "application/json", 403)
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if d.get("t") != self.token: raise ValueError("This page is out of date. Reload it.")
            mode = d.get("mode"); ip = "demo"; model = "XR18"
            if mode == "mic": ip = "mic"
            elif mode in ("find", "ip"):
                ip = str(d.get("ip", "")).strip(); model = str(d.get("model", "")).upper()
                if not good_ip(ip): raise ValueError("That does not look like an IP address.")
                if model not in models: raise ValueError("Pick the mixer model.")
            elif mode != "demo": raise ValueError("Pick one of the choices.")
        except ValueError as e: return self.send(json.dumps({"error": str(e)}), "application/json")
        except Exception: return self.send(json.dumps({"error": "Could not read that. Reload the page."}), "application/json")
        save_last({"mode": mode, "ip": ip if mode == "ip" else load_last().get("ip", ""), "model": model if mode in ("ip", "find") else load_last().get("model", ""), "phone": bool(d.get("phone"))})
        self.box.update(ip=ip, model=model, phone=bool(d.get("phone")))
        self.send(json.dumps({"ok": True}), "application/json"); self.done.set()

def warm_up():
    """While the start page is on screen, load the slow parts of Sound Check (the maths and sound libraries), so they are ready when it starts."""
    for name in ("numpy", "sounddevice"):
        try: __import__(name)
        except BaseException: pass

def choose(open_browser=True, notice=""):
    """Shows the start page in the browser. Returns (ip, model, phone), or None if no browser could be opened."""
    token = secrets.token_hex(8); done = threading.Event(); box = {}
    others = 0; srv = None
    for p in range(8765, 8785):
        try:
            with socket.create_connection(("127.0.0.1", p), 0.2): others += 1; continue      # already in use
        except OSError: pass
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), Handler); port = p; break
        except OSError: continue
    if srv is None: return None
    # The Mac app has no window to keep open (HEADLESS). On Windows the console is a black window, elsewhere a Terminal window.
    win = "black window" if sys.platform == "win32" else "Terminal window"
    if HEADLESS:
        keepfoot = "When you have finished, press Quit in Sound Check."; keepsent = ""
        slow = "This is taking a while. If Sound Check cannot reach the mixer, check its IP address and Wi-Fi, then open Sound Check again."
        oldcopy = "If you ever see an old page, press Quit in it, then open Sound Check again."
    else:
        keepfoot = "Keep the " + win + " open while you use Sound Check. Closing it quits the app."; keepsent = " Keep the " + win + " open."
        slow = "This is taking a while. Look at the " + win + " for a message. If it says it cannot reach the mixer, check its IP address and Wi-Fi, then open Sound Check again."
        oldcopy = "If you ever see an old page, close the old " + win + "s and open Sound Check again."
    warn = ('<div class=warn>Another copy of Sound Check seems to be open already. ' + oldcopy + '</div>') if others else ""
    Handler.page = (CHOOSER_PAGE.replace("@@REV@@", REVISION).replace("@@WARN@@", warn).replace("@@TOKEN@@", token)
                    .replace("@@LAST@@", json.dumps(load_last()).replace("</", "<\\/")).replace("@@MODELS@@", json.dumps(list(models))).replace("@@LABELS@@", json.dumps(LABELS))
                    .replace("@@KEEPFOOT@@", keepfoot).replace("@@KEEPSENT@@", keepsent).replace("@@SLOWMSG@@", slow).replace("@@NOTICE@@", notice))
    Handler.token, Handler.box, Handler.done, Handler.port = token, box, done, port
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    threading.Thread(target=warm_up, daemon=True).start()      # load the slow parts while the person is choosing
    url = f"http://127.0.0.1:{port}"
    global CHOOSER_PORT
    CHOOSER_PORT = port
    if open_browser and not open_url(url):
        srv.shutdown(); srv.server_close(); return None
    print("The start page is open in your browser. Choose how to start there.")
    print("If you cannot see it, open this address in Safari or Chrome:  " + url)
    try:
        while not done.wait(0.1): pass
    except KeyboardInterrupt:
        srv.shutdown(); srv.server_close(); raise
    time.sleep(0.12)                                  # let the page get its answer (it was sent before this point)
    srv.shutdown(); srv.server_close()
    return box["ip"], box["model"], box["phone"]


HEADLESS = bool(os.environ.get("SOUNDCHECK_HEADLESS"))      # started by double-clicking the Mac app: no Terminal window, no typing
CHOOSER_PORT = None

def open_url(url):
    """Opens a page in the person's own browser. True if it worked."""
    try:
        if sys.platform == "darwin": return subprocess.run(["open", url], timeout=8).returncode == 0
        return bool(webbrowser.open(url))
    except Exception: return False

def find_running():
    """Is Sound Check (this same revision) already open? Returns (port, 'app' or 'chooser'), or None."""
    for p in range(8765, 8785):
        try:
            with socket.create_connection(("127.0.0.1", p), 0.2): pass
        except OSError: continue
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{p}/api/ping", data=b"{}", headers={"X-Stagehand": "1"}, method="POST")
            with urllib.request.urlopen(req, timeout=1.5) as r: j = json.loads(r.read())
            if j.get("app") == "soundcheck" and j.get("rev") == REVISION: return p, "app"
        except Exception: pass
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/", timeout=1.5) as r:
                if b"sc-chooser" in r.read(4000): return p, "chooser"
        except Exception: pass
    return None

def serve_message(title, text, seconds=180):
    """If Sound Check cannot start, show why in the browser page that is waiting (there is no Terminal window to read)."""
    page = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Sound Check</title>"
            "<body style='margin:0;background:#161a1e;color:#e6ecef;font:18px/1.45 -apple-system,system-ui,sans-serif'><main style='max-width:620px;margin:40px auto;padding:0 18px'>"
            f"<h1>{html.escape(title)}</h1><p>{html.escape(text)}</p><p style='color:#9fb0b8'>Close this tab. To try again, open Sound Check again.</p></main>").encode()
    class M(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(page))); self.end_headers(); self.wfile.write(page)
    srv = None
    for p in ([CHOOSER_PORT] if CHOOSER_PORT else []) + list(range(8765, 8785)):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), M); break
        except OSError: continue
    if srv is None: return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(seconds)
    srv.shutdown(); srv.server_close()

# ---------- the old way: typing in the window (used when boxes are not possible) ----------
def ask_text():
    print("No mixer to hand? Type  mic  to do a quick sound check with this "+COMPUTER+"'s microphone, or press Return for the demo.")
    print("Type  find  to search the network for your mixer automatically.")
    while True:
        ip = input("Mixer IP address (or find, or mic, or Return for demo): ").strip() or "demo"
        model = "XR18"
        if ip.lower() in ("find", "auto"):
            print("Searching for X Air, X32 and M32 mixers (3 seconds)...")
            found = find_mixers()
            if not found:
                print("No mixer answered. Check that the mixer is on and on the same Wi-Fi or network as this "+COMPUTER+". You can also type its IP address."); continue
            if len(found) == 1: pick = found[0]
            else:
                for i, d in enumerate(found, 1): print(f"  {i}. {d['name'] or d['model']}  {d['ip']}")
                n = input("Which one? Type its number: ").strip()
                pick = found[int(n) - 1] if n.isdigit() and 1 <= int(n) <= len(found) else found[0]
            ip, model = pick["ip"], pick["model"] if pick["model"] in models else ""
            print(f"Found {pick['name'] or pick['model']} at {ip}.")
        elif ip not in ("demo", "mic"): model = ""
        break
    if ip not in ("demo", "mic"):
        while model not in models:
            model = input(f"Mixer model {', '.join(models)}: ").strip().upper()
    phone = input("Show it on an iPad, iPhone or Android device too? Press Return for yes, or type n for no: ").strip().lower() not in ("n", "no")
    return ip, model, phone

def main():
    res = None; paged = False
    if HEADLESS:
        try: sys.stdout.reconfigure(line_buffering=True); sys.stderr.reconfigure(line_buffering=True)
        except Exception: pass
        print("Sound Check " + REVISION + " starting (no window mode).")
        run = find_running()
        if run:
            print("Sound Check is already open on port", run[0], "- showing it again.")
            open_url(f"http://127.0.0.1:{run[0]}"); sys.exit(0)
    # A person at the computer gets the start page. The build test feeds answers by pipe, so it uses the typed questions.
    if HEADLESS or (sys.stdin.isatty() and not os.environ.get("SOUNDCHECK_TEXT") and not os.environ.get("SOUNDCHECK_NO_BROWSER")):
        if not HEADLESS: print("Sound Check " + REVISION + ". Built by Darren Morgan.")
        try: res = choose(open_browser=not os.environ.get("SOUNDCHECK_NO_BROWSER"), notice="Sound Check version 1.0 (build 1). Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.")
        except KeyboardInterrupt: print("Closed. Goodbye."); sys.exit(0)
        except Exception as e: print("Could not show the start page (" + str(e)[:80] + ")."); res = None
        if res: paged = True; os.environ["SOUNDCHECK_NO_BROWSER"] = "1"      # the open start page switches to Sound Check by itself
        elif HEADLESS: print("No start page possible, starting the demo."); res = ("demo", "XR18", False)
    if res is None: res = ask_text()
    ip, model, phone = res
    sys.argv = ["soundcheck", ip, model] + (["--lan"] if phone else [])
    if not HEADLESS: print("Keep this window open. Close it to quit.")
    try: import soundcheck
    except (SystemExit, Exception) as e:
        why = (str(e.code) if e.code not in (None, 0) else "") if isinstance(e, SystemExit) else str(e)
        if why: print(why)
        if paged and why: serve_message("Sound Check could not start", why)
        raise

if __name__ == "__main__": main()
