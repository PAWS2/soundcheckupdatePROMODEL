# Sound Check: pretend X32 / M32. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.
# A pretend X32 / M32 for testing Sound Check. It follows the published X32 OSC protocol:
# UDP port 10023, /xinfo and /info, /xremote, parameter questions (an address with no value), parameter changes,
# /headamp/000..127, /ch/NN/config/source, /config/routing/IN/..., and /meters/1 as little-endian 32-bit floats.
# Written for the tests only. It never touches the network beyond 127.0.0.1 unless told to.
#
# Control lines on stdin:  down | up | set ADDR VALUE | meter CH DBFS | stats | quit
# Environment: FAKE_X32_MODEL (default X32RACK), FAKE_X32_LOG (a file that gets one JSON line per change received),
#              FAKE_X32_BIND (default 127.0.0.1), FAKE_X32_LIMIT (packets per second before it starts dropping, default 300)
import json, math, os, socket, struct, sys, threading, time
import signal
signal.signal(signal.SIGINT, lambda *a: (print('fake x32 stopped', flush=True), os._exit(0)))   # Ctrl+C stops it cleanly

def pad(b): return b + b"\0" * (4 - len(b) % 4)
def enc(addr, *args):
    tags, data = ",", b""
    for a in args:
        if isinstance(a, bytes): tags += "b"; data += struct.pack(">i", len(a)) + a + b"\0" * (-len(a) % 4)
        elif isinstance(a, str): tags += "s"; data += pad(a.encode())
        elif isinstance(a, int): tags += "i"; data += struct.pack(">i", a)
        else: tags += "f"; data += struct.pack(">f", a)
    return pad(addr.encode()) + pad(tags.encode()) + data
def dec(p):
    def text(i):
        e = p.index(b"\0", i); return p[i:e].decode(errors="replace"), (e // 4 + 1) * 4
    addr, i = text(0); tags, i = text(i); out = []
    for t in tags[1:]:
        if t == "i": out.append(struct.unpack(">i", p[i:i+4])[0]); i += 4
        elif t == "f": out.append(struct.unpack(">f", p[i:i+4])[0]); i += 4
        elif t == "s": s, i = text(i); out.append(s)
    return addr, out

BIND = os.environ.get("FAKE_X32_BIND", "127.0.0.1")
MODEL = os.environ.get("FAKE_X32_MODEL", "X32RACK")
LOG = os.environ.get("FAKE_X32_LOG")
LIMIT = int(os.environ.get("FAKE_X32_LIMIT", "300"))
S = {}
NAMES = ["Lead Vox", "Kick", "Snare", "Bass", "Guitar", "Keys", "Backing", "Overhead"]
for c in range(1, 33):
    b = f"/ch/{c:02}"
    S[b + "/config/name"] = NAMES[c-1] if c <= len(NAMES) else ""
    S[b + "/config/source"] = c
    S[b + "/mix/fader"] = 0.75; S[b + "/mix/on"] = 1; S[b + "/eq/on"] = 1
    S[b + "/preamp/hpon"] = 0; S[b + "/preamp/hpf"] = 0.3
    S[b + "/dyn/on"] = 0; S[b + "/dyn/thr"] = 0.5; S[b + "/dyn/ratio"] = 5
    S[b + "/gate/on"] = 0; S[b + "/gate/thr"] = 0.4; S[b + "/gate/range"] = 0.5
for base, bands, n in (("/ch", 4, 32), ("/auxin", 4, 8), ("/fxrtn", 4, 8), ("/bus", 6, 16), ("/mtx", 6, 6), ("/main/st", 6, 0), ("/main/m", 6, 0)):
    for k in (range(1, n + 1) if n else [None]):
        b = base if k is None else f"{base}/{k:02}"
        if base != "/ch":
            S[b + "/mix/fader"] = 0.75; S[b + "/mix/on"] = 1; S[b + "/eq/on"] = 1
            if base not in ("/main/st", "/main/m"): S[b + "/config/name"] = ""
        for e in range(1, bands + 1):
            S[f"{b}/eq/{e}/type"] = {1: 1, 2: 2, 3: 2}.get(e, 4 if e == bands else 2); S[f"{b}/eq/{e}/f"] = 0.2 + 0.15 * e
            S[f"{b}/eq/{e}/g"] = 0.5; S[f"{b}/eq/{e}/q"] = 0.5
S["/bus/01/config/name"] = "Wedge 1"; S["/bus/02/config/name"] = "Wedge 2"
for i, blk in enumerate(("1-8", "9-16", "17-24", "25-32")): S[f"/config/routing/IN/{blk}"] = i
for i in range(128): S[f"/headamp/{i:03}/gain"] = (20 + (i % 10)) / 72 + 12 / 72 - 12 / 72; S[f"/headamp/{i:03}/phantom"] = 0
for i in range(128): S[f"/headamp/{i:03}/gain"] = round((18 + i % 7 + 12) / 72, 4)      # a different gain on every preamp, so a wrong one shows up
LEVELS = [0.0] * 96            # linear meter values, channels 1-32 first
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind((BIND, 10023)); sock.settimeout(0.05)
up = [True]; meter_clients = {}; remote = {}; stats = {"packets": 0, "dropped": 0, "max_per_s": 0, "sets": 0, "xremote": 0, "meter_requests": 0, "queries": 0}
window = [time.time(), 0]; lock = threading.Lock()

def log(addr, args):
    if LOG:
        with open(LOG, "a") as f: f.write(json.dumps({"t": round(time.time(), 3), "addr": addr, "args": args}) + "\n")

def ctl():
    for line in sys.stdin:
        w = line.split()
        if not w: continue
        if w[0] == "down": up[0] = False
        elif w[0] == "up": up[0] = True
        elif w[0] == "set" and len(w) >= 3:
            v = w[2]
            try: v = int(v)
            except ValueError:
                try: v = float(v)
                except ValueError: pass
            with lock: S[w[1]] = v
        elif w[0] == "meter" and len(w) >= 3:
            LEVELS[int(w[1]) - 1] = 0.0 if float(w[2]) <= -120 else 10 ** (float(w[2]) / 20)
        elif w[0] == "stats": print("STATS " + json.dumps(stats), flush=True)
        elif w[0] == "quit": os._exit(0)
        print("fake x32 ok " + line.strip(), flush=True)
threading.Thread(target=ctl, daemon=True).start()

def meters():
    while True:
        time.sleep(0.05)
        now = time.time()
        if not up[0]: continue
        for a, (t0, name) in list(meter_clients.items()):
            if now - t0 > 10: del meter_clients[a]; continue
            blob = struct.pack("<i", 96) + struct.pack("<96f", *LEVELS)
            sock.sendto(pad(name.encode()) + b",b\0\0" + struct.pack(">i", len(blob)) + blob, a)
threading.Thread(target=meters, daemon=True).start()
print("fake x32 ready", MODEL, flush=True)
while True:
    try: d, a = sock.recvfrom(4096)
    except OSError: continue
    now = time.time()
    if now - window[0] >= 1: stats["max_per_s"] = max(stats["max_per_s"], window[1]); window[:] = [now, 0]
    window[1] += 1; stats["packets"] += 1
    if window[1] > LIMIT: stats["dropped"] += 1; continue          # a real X32 starts losing packets when it is asked too fast
    if not up[0]: continue
    try: addr, args = dec(d)
    except Exception: continue
    if addr == "/xinfo": sock.sendto(enc("/xinfo", BIND, "FakeX32", MODEL, "4.06"), a)
    elif addr == "/info": sock.sendto(enc("/info", "V2.05", "osc-server", "X32", "4.06"), a)
    elif addr == "/xremote": remote[a] = now; stats["xremote"] += 1
    elif addr == "/meters" and args and args[0] == "/meters/1": meter_clients[a] = (now, "/meters/1"); stats["meter_requests"] += 1; stats["meter_args"] = args
    elif args:
        with lock: S[addr] = args[0]
        stats["sets"] += 1; log(addr, args)
    elif addr in S:
        stats["queries"] += 1; v = S[addr]
        sock.sendto(enc(addr, v) if not isinstance(v, float) else enc(addr, float(v)), a)
