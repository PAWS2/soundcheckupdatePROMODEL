#!/usr/bin/env python3
"""Sound Check 1.0 (build 1). Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.
Stagehand: remote control for X Air (XR12/16/18, X18, MR12/18) and X32 / M32 mixers, with feedback detection and auto-EQ.
Install:  pip install numpy sounddevice
Run:      python stagehand_mixer.py 192.168.1.1 XR18   (mixer IP, then XR12, XR16, XR18, X18, MR12, MR18, X32 or M32)
          python stagehand_mixer.py demo XR12          (no mixer needed)
"""
VERSION, BUILD = "1.0", 1
COPYRIGHT = "Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved."
BUILT_BY = "Darren Morgan"
import gzip
import json, math, os, secrets, socket, struct, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
try:
    import sounddevice as sd
except (ImportError, OSError):
    sd = None

LAN = "--lan" in sys.argv   # allow an iPhone or iPad on the same Wi-Fi
if LAN: sys.argv.remove("--lan")
_ALPHA = "abcdefghjkmnpqrstuvwxyz23456789"       # no look-alike letters, easy to type on an iPad
KEY = "".join(secrets.choice(_ALPHA) for _ in range(8))
SHARING = LAN                                     # can be switched on and off from the page (Share button)
MIXER = sys.argv[1] if len(sys.argv) > 1 else "demo"
MIC = MIXER == "mic"              # no mixer at all: just listen with a microphone
DEMO = MIXER in ("demo", "mic")
PORT, RATE, N = 8765, 48000, 8192
NL = 32768                  # a longer window for the low bands, so 20 to 80 Hz are measured properly
MODELS = {"XR12": (12, 2), "XR16": (16, 4), "XR18": (16, 6), "X18": (16, 6),
          "MR12": (12, 2), "MR18": (16, 6),
          "X32": (32, 16), "M32": (32, 16)}   # (channels, buses)
X32_MODELS = ("X32", "M32")     # "X32" stands for the whole family (Standard, Compact, Producer, Rack, Core); "M32" for the Midas M32 range
MODEL = sys.argv[2].upper() if len(sys.argv) > 2 else "XR18"
if MODEL not in MODELS: sys.exit("Model must be one of: " + ", ".join(MODELS))
CHANNELS, BUSES = MODELS[MODEL]
X32 = MODEL in X32_MODELS
FAMILY = "x32" if X32 else "xair"
OSC_PORT = 10023 if X32 else 10024      # the port the mixer listens on for OSC messages
GAP = 0.005 if X32 else 0.004           # seconds between questions to the mixer (the X32 copes with about 200 a second)
FAST = 0.005 if X32 else 0.003          # the same, for the short bulk reads and writes
MICS = 32 if X32 else {"XR12": 4, "MR12": 4, "XR16": 8}.get(MODEL, 16)    # channels that can have a mic preamp behind them
STRIPS = {f"ch{i:02}": (f"/ch/{i:02}", 4) for i in range(1, CHANNELS+1)}
if X32:      # X32 and M32 number buses and returns with two digits, and call the main mix /main/st
    STRIPS.update({f"aux{i}": (f"/auxin/{i:02}", 4) for i in range(1, 9)})
    STRIPS.update({f"fx{i}": (f"/fxrtn/{i:02}", 4) for i in range(1, 9)})
    STRIPS.update({f"bus{i}": (f"/bus/{i:02}", 6) for i in range(1, BUSES+1)})
    STRIPS.update({f"mtx{i}": (f"/mtx/{i:02}", 6) for i in range(1, 7)})
    STRIPS["lr"] = ("/main/st", 6)
    STRIPS["mono"] = ("/main/m", 6)
else:
    STRIPS.update({f"bus{i}": (f"/bus/{i}", 6) for i in range(1, BUSES+1)})
    STRIPS["lr"] = ("/lr", 6)

# ---------- OSC ----------
def pad(b): return b + b"\0" * (4 - len(b) % 4)

def encode(addr, *args):
    tags, data = ",", b""
    for a in args:
        if isinstance(a, str): tags, data = tags + "s", data + pad(a.encode())
        elif isinstance(a, int): tags, data = tags + "i", data + struct.pack(">i", a)
        else: tags, data = tags + "f", data + struct.pack(">f", a)
    return pad(addr.encode()) + pad(tags.encode()) + data

def decode(p):
    def text(i):
        end = p.index(b"\0", i)
        return p[i:end].decode(errors="replace"), (end // 4 + 1) * 4
    addr, i = text(0)
    tags, i = text(i)
    out = []
    for t in tags[1:]:
        if t in "if":
            out.append(struct.unpack(">" + t, p[i:i+4])[0]); i += 4
        elif t == "s":
            s, i = text(i); out.append(s)
        elif t == "b":
            n = struct.unpack(">i", p[i:i+4])[0]; out.append(p[i+4:i+4+n]); i += 4 + (n+3)//4*4
    return addr, out

state, lock = {}, threading.Lock()
last_rx = [0.0]   # when the mixer last sent anything
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("", 0))

READONLY = False   # soundcheck.py turns this on: queries only, never settings

def send(addr, *args):
    if args and READONLY: raise ValueError("Listen-only: make this change yourself on the mixer or in X32-Edit." if X32 else "Listen-only: make this change yourself in X Air Edit.")
    if args:
        with lock: state[addr] = args[0]
    if not DEMO: sock.sendto(encode(addr, *args), (MIXER, OSC_PORT))

def send_raw(addr, *args):
    """Sends a message without keeping a copy of it in state (used for meter requests)."""
    sock.sendto(encode(addr, *args), (MIXER, OSC_PORT))

conn = {"state": "demo" if DEMO else "connecting", "ip": "" if DEMO else MIXER, "name": "", "model": "", "lost": None}

def canon_model(raw, family=None):
    """The model name this app uses: XR18 and so on, or X32 / M32 for every mixer of those families."""
    r = "".join(c for c in str(raw).upper() if c.isalnum())
    if r.startswith("M32"): return "M32"
    if r.startswith("X32") or family == "x32": return "X32"
    return r

def discover(timeout=1.6, targets=None):
    """Looks for mixers on the network. X Air mixers answer a broadcast /xinfo on port 10024, X32 and M32 on port 10023."""
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.bind(("", 0)); s.settimeout(0.2)
        if targets is None:
            targets = os.environ.get("SOUNDCHECK_DISCOVER", "").split(",") if os.environ.get("SOUNDCHECK_DISCOVER") else ["255.255.255.255"]
            ip = None if os.environ.get("SOUNDCHECK_DISCOVER") else lan_ip()
            if ip: targets.append(ip.rsplit(".", 1)[0] + ".255")
        pkt, end, sent = encode("/xinfo"), time.time() + timeout, 0.0
        while time.time() < end:
            if time.time() - sent > 0.5:
                for t in targets:
                    for port in (10024, 10023):
                        try: s.sendto(pkt, (t, port))
                        except OSError: pass
                sent = time.time()
            try:
                data, (src, sport) = s.recvfrom(4096); a, args = decode(data)
            except (OSError, ValueError, struct.error, IndexError): continue
            if a == "/xinfo":
                fam = "x32" if sport == 10023 else "xair"
                raw = args[2] if len(args) > 2 else ""
                found[(src, fam)] = {"ip": src, "name": args[1] if len(args) > 1 else "", "model": canon_model(raw, fam), "label": str(raw), "family": fam}
    finally: s.close()
    return list(found.values())

def listen():
    while True:
        try:
            addr, args = decode(sock.recv(4096))
            last_rx[0] = time.time()
            if addr == "/xinfo" and len(args) >= 3: conn.update(name=args[1], model=canon_model(args[2], FAMILY))
            if args:
                with lock: state[addr] = args[0]
        except (OSError, ValueError, struct.error):
            time.sleep(0.05)

# ---------- things that differ between X Air and X32 / M32 ----------
ROUTE_BLOCKS = [f"/config/routing/IN/{a}-{a+7}" for a in (1, 9, 17, 25)]   # X32: where inputs 1-8, 9-16, 17-24 and 25-32 come from

def extra_keys():
    """X32 only: the questions that tell us which preamp is behind each channel."""
    if not X32: return []
    return [f"/ch/{i:02}/config/source" for i in range(1, CHANNELS+1)] + ROUTE_BLOCKS

def headamp(ch):
    """The mixer address of the preamp gain behind channel ch (1 to 32), or None when there is none we can find.
    X Air: the head amp has the channel's number. X32: the channel takes In 1 to 32, the input routing says whether that is a
    local mic input or a stage box on AES50 A or B, and the head amp number follows from that (0-31 local, 32-79 AES50 A, 80-127 AES50 B)."""
    if ch < 1 or ch > MICS: return None
    if not X32: return f"/headamp/{ch:02}/gain"
    src, blk = state.get(f"/ch/{ch:02}/config/source"), None
    try: src = int(src)
    except (TypeError, ValueError): return None
    if not 1 <= src <= 32: return None
    blk = state.get(ROUTE_BLOCKS[(src - 1) // 8])
    try: blk, pos = int(blk), (src - 1) % 8
    except (TypeError, ValueError): return None
    if 0 <= blk <= 3: idx = blk * 8 + pos
    elif 4 <= blk <= 9: idx = 32 + (blk - 4) * 8 + pos
    elif 10 <= blk <= 15: idx = 80 + (blk - 10) * 8 + pos
    else: return None
    return f"/headamp/{idx:03}/gain"

def headamp_problem(ch):
    """In plain words, why channel ch has no preamp gain we can read."""
    if not X32 or ch < 1 or ch > MICS: return "Auto gain works on mic preamp channels only."
    try: src = int(state.get(f"/ch/{ch:02}/config/source"))
    except (TypeError, ValueError): return "Sound Check has not read this channel's input from the mixer yet. Wait a few seconds and try again."
    if src == 0: return "This channel's input is switched off on the mixer."
    if not 1 <= src <= 32: return "This channel is fed from a USB, aux, effects or bus source, so it has no mic preamp gain to check."
    if state.get(ROUTE_BLOCKS[(src - 1) // 8]) is None: return "Sound Check has not read the mixer's input routing yet. Wait a few seconds and try again."
    return "This channel's input comes from a card or user routing, not a mic preamp, so there is no gain to check here."

def headamp_channel(addr):
    """Which channel a head amp address belongs to, or None."""
    if not X32:
        try: return int(addr.split("/")[2])
        except (IndexError, ValueError): return None
    return next((c for c in range(1, CHANNELS + 1) if headamp(c) == addr), None)

def refresh_routing(ch, wait=0.5):
    """X32: asks the mixer again where channel ch gets its signal from, so a change made on the mixer is not missed."""
    if not X32 or DEMO: return
    src = f"/ch/{ch:02}/config/source"
    for a in (src, *ROUTE_BLOCKS): send(a); time.sleep(GAP)
    end = time.time() + wait
    while time.time() < end: time.sleep(0.05)

def request_meters():
    """Asks the mixer for its input meters. The mixer keeps sending them for about 10 seconds."""
    if X32: send_raw("/meters", "/meters/1", 0, 0, 0)
    else: send_raw("/meters", "/meters/1")

def meter_db(blob, ch):
    """Input level of channel ch (1 to 32) in dBFS from the mixer's last /meters/1 message, or None if it is not there.
    X Air sends whole numbers in 1/256 dB. X32 sends 32-bit decimals as a plain level, where 1.0 is full scale."""
    if not X32:
        return struct.unpack_from("<h", blob, 4 + 2*(ch-1))[0] / 256 if len(blob) >= 4 + 2*ch else None
    if len(blob) < 4 + 4*ch: return None
    v = struct.unpack_from("<f", blob, 4 + 4*(ch-1))[0]
    if not (v == v) or v < 0 or v > 100: return None          # not a number, or nonsense
    return -128.0 if v < 1e-6 else max(-128.0, round(20 * math.log10(v), 1))

def params(strip):
    base, bands = STRIPS[strip]
    keys = [f"{base}/mix/fader", f"{base}/mix/on", f"{base}/config/name", f"{base}/eq/on"]
    return keys + [f"{base}/eq/{b}/{k}" for b in range(1, bands+1) for k in ("type", "f", "g", "q")]

def resync():
    send("/xremote")
    for a in extra_keys(): send(a); time.sleep(GAP)
    for strip in STRIPS:
        for a in params(strip): send(a); time.sleep(GAP)

def watchdog():
    """Notices when the mixer goes quiet, keeps asking, looks for it again, and re-reads everything when it is back."""
    global MIXER
    searched = 0.0
    while True:
        time.sleep(2)
        silent = time.time() - last_rx[0]
        if silent < 6:
            was = conn["state"]
            conn["state"], conn["lost"] = "connected", None      # say so first: reading everything again takes about 8 seconds on an X32
            if was == "searching": resync()
            continue
        if conn["state"] == "connected": conn["state"], conn["lost"] = "searching", time.time()
        elif conn["state"] == "connecting" and silent < 1e8: pass
        try: send("/xremote"); send("/xinfo")
        except Exception: pass
        if conn["state"] == "searching" and silent > 10 and time.time() - searched > 8:
            searched = time.time()
            try: found = [d for d in discover(1.2) if d.get("family", FAMILY) == FAMILY]
            except Exception: continue
            same = [d for d in found if conn["name"] and d["name"] == conn["name"]] or ([d for d in found if d["model"] == MODEL] if len(found) == 1 else [])
            if len(same) == 1 and same[0]["ip"] != MIXER:
                print(f"Found the mixer again at {same[0]['ip']} (it was {MIXER}).")
                MIXER = conn["ip"] = same[0]["ip"]; send("/xremote"); send("/xinfo")

def keepalive():
    while True:
        send("/xremote"); time.sleep(8)

# ---------- EQ scaling ----------
def f_to_x(f): return min(1, max(0, math.log(f/20) / math.log(1000)))
def x_to_f(x): return 20 * 1000 ** x
def q_to_x(q): return min(1, max(0, math.log(10/q) / math.log(10/0.3)))

EXTRA = {}     # more POST actions, added by soundcheck.py
LOOPBACK_ONLY = set()   # POST paths that only the computer itself may use
history = []   # one list of (address, old value) per applied change

def apply_cuts(strip, cuts):
    base, bands = STRIPS[strip]
    if not DEMO and any(f"{base}/eq/{b}/{k}" not in state
                        for b in range(1, bands+1) for k in ("type", "f", "g", "q")):
        for a in params(strip): send(a); time.sleep(GAP)
        raise ValueError("Still reading this channel's EQ from the mixer. Try again in a second.")
    undo, used = [], set()
    def put(addr, val):
        undo.append((addr, state.get(addr))); send(addr, val)
    for c in cuts:
        f, depth, q = float(c["f"]), max(-9.0, min(0.0, float(c["g"]))), float(c["q"])
        choice = None
        # Reuse a band already cutting near this frequency, else take a flat one.
        for b in range(bands, 0, -1):
            p = f"{base}/eq/{b}"
            gain = state.get(p+"/g", 0.5)*30 - 15
            near = abs(math.log2(x_to_f(state.get(p+"/f", 0.5)) / f)) < 0.17
            if b not in used and near and gain < -0.5 and state.get(p+"/type") == 2:
                choice, depth = b, max(-12.0, gain + depth/2); break
        if choice is None:
            choice = next((b for b in range(bands, 0, -1) if b not in used
                           and abs(state.get(f"{base}/eq/{b}/g", 0.5) - 0.5) < 0.02
                           and state.get(f"{base}/eq/{b}/type", 2) not in (0, 5)), None)
        if choice is None: break
        used.add(choice)
        p = f"{base}/eq/{choice}"
        put(p+"/type", 2); put(p+"/f", f_to_x(f)); put(p+"/g", (depth+15)/30); put(p+"/q", q_to_x(q))
    if not used: raise ValueError("No free EQ band. Flatten one on the mixer first.")
    put(f"{base}/eq/on", 1)
    history.append(undo)
    return len(used)

# ---------- Audio analysis ----------
RING_DB, RING_SECS = 22, 1.0   # how sharp a peak must be, and for how many seconds, to count as ringing
HOP = 0.05                     # a new analysis frame at most every 50 ms (20 per second)
LIVE_TAU, AVG_TAU = 0.125, 3.0 # live trace response and averaging time, seconds (AVG_TAU 0 = average since reset)
DISP = -3.0103                 # a sine's peak is shown as its RMS level, so a 94 dB SPL calibrator reads 94
audio = {"buf": np.zeros(NL), "on": False}
track, spectrum_avg = {}, None
freqs = np.fft.rfftfreq(N, 1/RATE)
freqsL = np.fft.rfftfreq(NL, 1/RATE)
_win, _winL = np.hanning(N), np.hanning(NL)
BAND_NOM = [20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
            2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000]
BAND_C = 1000 * 2.0 ** (np.arange(-17, 14) / 3)      # exact 1/3-octave centres

def _weights(f):
    """Power weights for A and C weighting (IEC 61672 curves)."""
    f2 = np.maximum(f, 1e-3) ** 2
    ra = 12194**2 * f2**2 / ((f2 + 20.6**2) * np.sqrt((f2 + 107.7**2) * (f2 + 737.9**2)) * (f2 + 12194**2))
    rc = 12194**2 * f2 / ((f2 + 20.6**2) * (f2 + 12194**2))
    return (ra * 10 ** (2.0 / 20)) ** 2, (rc * 10 ** (0.06 / 20)) ** 2
WA2, WC2 = _weights(freqs)
_sel = (freqs >= 10) & (freqs < 20000)

def _fresh():
    return {"last": 0.0, "dt": 0.0, "live": None, "liveL": None, "avg": None, "avgL": None, "T_avg": 0.0,
            "fz": None, "fa": None, "fc": None, "sa": None, "E": [0.0, 0.0, 0.0], "T": 0.0,
            "amax": None, "peak": 0.0, "bins": []}
S = _fresh()
cal = {"offset": None, "limit": None, "mic": None, "micS": None, "micL": None}

def reset_state():
    """Forget the averages, the level history and the feedback tracking."""
    global spectrum_avg, track
    spectrum_avg, track = None, {}
    S.clear(); S.update(_fresh())
    try: loud.reset()
    except NameError: pass

def set_cal(d):
    """Calibration from the page: dB SPL offset, optional limit, optional microphone correction curve."""
    cal["offset"] = None if d.get("offset") is None else float(d["offset"])
    cal["limit"] = None if d.get("limit") is None else float(d["limit"])
    pts = d.get("mic")
    if pts and len(pts) >= 2:
        pf = np.array([p[0] for p in pts], float); pd = np.array([p[1] for p in pts], float)
        o = np.argsort(pf); pf, pd = pf[o], pd[o]
        cal["micS"] = 10 ** (-np.interp(freqs, pf, pd) / 20)     # the microphone's own deviation is taken back out
        cal["micL"] = 10 ** (-np.interp(freqsL, pf, pd) / 20)
    else:
        cal["micS"] = cal["micL"] = None
    cal["mic"] = pts or None

GRID = np.geomspace(20, 20000, 400)        # the frequencies every graph line is drawn at
_edge = np.sqrt(GRID[:-1] * GRID[1:]); _half = (GRID[1] / GRID[0]) ** 0.5
_lo = np.searchsorted(freqs, np.r_[GRID[0] / _half, _edge])
_hi = np.searchsorted(freqs, np.r_[_edge, GRID[-1] * _half])

def to_grid(arr):
    """Put a spectrum on the graph grid without losing narrow peaks: each point takes the loudest bin in its slice."""
    out = np.interp(GRID, freqs, arr)
    for i in range(len(GRID)):
        if _hi[i] > _lo[i]: out[i] = max(out[i], arr[_lo[i]:_hi[i]].max())
    return out

# ---------- Loudness (ITU-R BS.1770-4 / EBU R128), true peak ----------
class Loudness:
    """LUFS (momentary, short-term, integrated) and true peak of the input being listened to.
    K-weighting is applied with an impulse-response filter, so only numpy is needed."""
    TAPS, NF = 4096, 16384
    def __init__(self, rate):
        self.rate, self.lock = int(rate), threading.Lock()
        self.hop = int(round(self.rate * 0.1))
        self.h = self._kweight_ir(self.rate)
        self.H = np.fft.rfft(self.h, self.NF)
        n = np.arange(-48, 49)
        self.tpk = np.sinc(n / 4.0) * np.kaiser(97, 8.0)        # 4x oversampling filter for the true peak
        self.reset(False)
    @staticmethod
    def _coef(rate):
        def shelf():
            f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
            K = math.tan(math.pi * f0 / rate); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416
            a0 = 1 + K / Q + K * K
            return ([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0],
                    [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
        def high():
            f0, Q = 38.13547087602444, 0.5003270373238773
            K = math.tan(math.pi * f0 / rate); a0 = 1 + K / Q + K * K
            return ([1, -2, 1], [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
        return shelf(), high()
    @classmethod
    def _kweight_ir(cls, rate):
        x = np.zeros(cls.TAPS); x[0] = 1.0
        for b, a in cls._coef(rate):
            y = np.zeros_like(x); z1 = z2 = 0.0
            for i in range(len(x)):                                    # transposed direct form II
                v = x[i]; o = b[0] * v + z1
                z1 = b[1] * v - a[1] * o + z2; z2 = b[2] * v - a[2] * o
                y[i] = o
            x = y
        return x
    def reset(self, stereo=None):
        with getattr(self, "lock", threading.Lock()):
            if stereo is not None: self.stereo = stereo
            elif not hasattr(self, "stereo"): self.stereo = False
            nch = 2 if self.stereo else 1
            self.pend = [np.zeros(0) for _ in range(nch)]
            self.hist = [np.zeros(self.TAPS - 1) for _ in range(nch)]
            self.tail = [np.zeros(96) for _ in range(nch)]
            self.z = []; self.hc = np.zeros(800); self.hs = np.zeros(800)
            self.tp = 0.0; self.secs = 0.0
    def feed(self, L, R=None):
        st = R is not None and len(R) > 0
        if st != self.stereo: self.reset(st)
        with self.lock:
            xs = [np.asarray(L, float)] + ([np.asarray(R, float)] if st else [])
            n = min(len(x) for x in xs); xs = [x[-n:] for x in xs]
            for c, x in enumerate(xs): self.pend[c] = np.concatenate((self.pend[c], x))
            while len(self.pend[0]) >= self.hop: self._hop()
    def _hop(self):
        e = 0.0
        for c in range(len(self.pend)):
            x = self.pend[c][:self.hop]; self.pend[c] = self.pend[c][self.hop:]
            win = np.concatenate((self.hist[c], x)); self.hist[c] = win[-(self.TAPS - 1):]
            y = np.fft.irfft(np.fft.rfft(win, self.NF) * self.H, self.NF)[self.TAPS - 1:self.TAPS - 1 + self.hop]
            e += float(np.mean(y * y))
            seg = np.concatenate((self.tail[c], x)); up = np.zeros(4 * len(seg)); up[::4] = seg
            tp = float(np.max(np.abs(np.convolve(up, self.tpk, "same")[4 * 48:4 * (len(seg) - 48)])))   # only where all 48 neighbours exist
            self.tp = max(self.tp, tp, float(np.max(np.abs(x))))
            self.tail[c] = seg[-96:]
        self.z.append(e); self.secs += self.hop / self.rate
        if len(self.z) > 30: self.z.pop(0)
        if len(self.z) >= 4:
            ms = float(np.mean(self.z[-4:])); l = -0.691 + 10 * math.log10(ms + 1e-18)
            if l > -70:
                k = min(799, int((l + 70) * 10)); self.hc[k] += 1; self.hs[k] += ms
    def values(self):
        with self.lock:
            lu = lambda ms: round(-0.691 + 10 * math.log10(ms + 1e-18), 1)
            m = lu(float(np.mean(self.z[-4:]))) if len(self.z) >= 4 else None
            s = lu(float(np.mean(self.z))) if len(self.z) >= 30 else None
            i = None
            if self.hc.sum() > 0:
                thr = -0.691 + 10 * math.log10(self.hs.sum() / self.hc.sum() + 1e-18) - 10
                k0 = max(0, int(math.ceil((thr + 70) * 10)))
                if self.hc[k0:].sum() > 0: i = lu(self.hs[k0:].sum() / self.hc[k0:].sum())
            tp = round(20 * math.log10(self.tp + 1e-9), 1) if self.tp > 0 else None
            return {"stereo": self.stereo, "m": m, "s": s, "i": i, "tp": tp, "secs": round(self.secs, 1)}

loud = Loudness(RATE)

def start_audio(device, channel):
    if sd is None: raise ValueError("Audio needs: pip install sounddevice")
    if audio.get("stream"): audio["stream"].close()
    try: have = int(sd.query_devices(device, "input")["max_input_channels"])
    except Exception: have = channel + 1
    stereo = have >= channel + 2                     # the next input is used as the right channel of the level meter
    def cb(data, frames, t, status):
        audio["buf"] = np.concatenate((audio["buf"][frames:], data[:, channel]))[-NL:]
        audio["L"] = np.concatenate((audio.get("L", np.zeros(0)), data[:, channel]))[-14400:]
        audio["R"] = np.concatenate((audio.get("R", np.zeros(0)), data[:, channel+1]))[-14400:] if stereo else None
        try: loud.feed(data[:, channel], data[:, channel+1] if stereo else None)
        except Exception: pass
    audio["stream"] = sd.InputStream(device=device, channels=channel+(2 if stereo else 1), samplerate=RATE,
                                     blocksize=2048, callback=cb)
    reset_state()
    audio["stream"].start(); audio["on"] = True

cache, alock = [0, None], threading.Lock()

def analyse():
    with alock:
        if time.time() - cache[0] >= HOP or S["avg"] is None:
            cache[:] = time.time(), _analyse()
        return cache[1]

def _ema(old, new, dt, tau):
    if old is None or dt <= 0: return new.copy() if isinstance(new, np.ndarray) else new
    return old + (1 - math.exp(-dt / tau)) * (new - old)

def _analyse():
    """One analysis frame. Returns (spectrum in dB, feedback suspects). Everything else is kept in S."""
    global spectrum_avg, track
    if not (audio["on"] or (DEMO and not MIC)) and S["live"] is not None:
        return S["ret"]                                   # not listening: keep what we had, do not count silence as sound
    now = time.time()
    dt = now - S["last"] if S["last"] else 0.0
    if dt > 1.0: dt = 1.0; track = {}                     # a gap in the polling: start feedback tracking again
    S["last"], S["dt"] = now, dt
    buf = audio["buf"]
    if DEMO and not MIC and not audio["on"]:
        t = np.arange(NL) / RATE
        buf = np.random.randn(NL) * 0.01 + 0.25 * np.sin(2 * np.pi * 2480 * t)
    amp = np.abs(np.fft.rfft(buf[-N:] * _win)) / (N / 4)
    ampL = np.abs(np.fft.rfft(buf * _winL)) / (NL / 4)
    if cal["micS"] is not None: amp = amp * cal["micS"]; ampL = ampL * cal["micL"]
    db = 20 * np.log10(amp + 1e-9)
    pw, pwL = amp ** 2, ampL ** 2
    S["live"], S["liveL"] = _ema(S["live"], pw, dt, LIVE_TAU), _ema(S["liveL"], pwL, dt, LIVE_TAU)
    if AVG_TAU > 0:
        S["avg"], S["avgL"] = _ema(S["avg"], pw, dt, AVG_TAU), _ema(S["avgL"], pwL, dt, AVG_TAU)
    elif S["avg"] is None or dt <= 0:
        S["avg"], S["avgL"], S["T_avg"] = pw.copy(), pwL.copy(), 0.0
    else:                                               # a plain average of everything since reset
        S["T_avg"] += dt; w = dt / S["T_avg"]
        S["avg"] = S["avg"] + w * (pw - S["avg"]); S["avgL"] = S["avgL"] + w * (pwL - S["avgL"])
    spectrum_avg = 10 * np.log10(S["avg"] + 1e-18)
    # levels (mean square, 10 Hz to 20 kHz; Hann window noise bandwidth is 1.5 bins; two for peak to RMS)
    ms = [pw[_sel].sum() / 3.0, (pw * WA2)[_sel].sum() / 3.0, (pw * WC2)[_sel].sum() / 3.0]
    S["fz"], S["fa"], S["fc"] = _ema(S["fz"], ms[0], dt, 0.125), _ema(S["fa"], ms[1], dt, 0.125), _ema(S["fc"], ms[2], dt, 0.125)
    S["sa"] = _ema(S["sa"], ms[1], dt, 1.0)
    af = 10 * math.log10(S["fa"] + 1e-18)
    if S["amax"] is None or af > S["amax"]: S["amax"] = af
    n = max(1, int(dt * RATE) + 1) if dt > 0 else int(HOP * RATE)
    S["peak"] = max(S["peak"], float(np.max(np.abs(buf[-n:]))))
    if dt > 0:
        for k in range(3): S["E"][k] += ms[k] * dt
        S["T"] += dt
        sec = int(now)
        if S["bins"] and S["bins"][-1][0] == sec: S["bins"][-1][1] += ms[1] * dt; S["bins"][-1][2] += dt
        else: S["bins"].append([sec, ms[1] * dt, dt])
        while S["bins"] and S["bins"][0][0] < sec - 900: S["bins"].pop(0)
    # feedback suspects: narrow peaks that stay put for RING_SECS
    new = {}
    for i in range(12, int(12000*N/RATE)):
        if db[i] < -55 or db[i] < db[i-1] or db[i] <= db[i+1]: continue
        around = np.r_[db[i-12:i-3], db[i+4:i+13]]
        if db[i] - np.median(around) < RING_DB: continue
        # Ringing has no strong second harmonic, unlike most voices and instruments.
        if 2*i+2 < len(db) and db[2*i-2:2*i+3].max() > db[i]-20: continue
        old = next((track[k] for k in range(i-1, i+2) if k in track), None)
        new[i] = now if old is None else old
    track = new
    ring = [{"f": round(float(freqs[i])), "db": round(float(db[i] + DISP)), "g": -6, "q": 8}
            for i, since in track.items() if now - since >= RING_SECS]
    S["ret"] = db, sorted(ring, key=lambda r: -r["db"])[:3]
    return S["ret"]

def live_db():
    """The live trace in dB, as shown on the graph."""
    return 10 * np.log10(S["live"] + 1e-18) + DISP

def bands(kind):
    """31 one-third-octave band levels (dB re full scale, RMS). Low bands come from the long window."""
    p, pL = (S["live"], S["liveL"]) if kind == "live" else (S["avg"], S["avgL"])
    if p is None: return []
    cs, csL = np.r_[0, np.cumsum(p)], np.r_[0, np.cumsum(pL)]
    out = []
    for c, nom in zip(BAND_C, BAND_NOM):
        lo, hi = c / 2 ** (1/6), c * 2 ** (1/6)
        f, cc = (freqsL, csL) if c < 400 else (freqs, cs)
        i0, i1 = int(np.searchsorted(f, lo)), int(np.searchsorted(f, hi))
        i1 = max(i1, i0 + 1)
        out.append({"f": nom, "db": round(float(10 * np.log10((cc[min(i1, len(cc) - 1)] - cc[i0]) / 3.0 + 1e-18)), 1)})
    return out

def levels():
    """Broadband levels in dB re full scale (RMS). The page adds the calibration offset to turn them into dB SPL."""
    if S["fz"] is None: return None
    d = lambda v: round(10 * math.log10(v + 1e-18), 1)
    T = S["T"]; Ta = sum(b[2] for b in S["bins"]); Ea = sum(b[1] for b in S["bins"])
    b = bands("live")
    return {"zf": d(S["fz"]), "af": d(S["fa"]), "cf": d(S["fc"]), "as": d(S["sa"]),
            "zeq": d(S["E"][0] / T) if T > 0 else None, "aeq": d(S["E"][1] / T) if T > 0 else None,
            "ceq": d(S["E"][2] / T) if T > 0 else None, "aeq15": d(Ea / Ta) if Ta > 0 else None,
            "amax": round(S["amax"], 1), "peak": round(20 * math.log10(S["peak"] + 1e-9), 1), "secs": round(T, 1),
            "b1k": b[17]["db"] if b else None}

TARGETS = {  # (frequency, relative dB) shape points
    "vocal":  [(100, -8), (250, 0), (1000, 0), (3500, 1), (8000, -4), (12000, -9)],
    "speech": [(100, -12), (250, -1), (1000, 0), (3000, 1), (8000, -7), (12000, -12)],
    "full":   [(60, 6), (200, 2), (1000, 0), (4000, -3), (12000, -8)],
}

def auto_eq(target):
    """Compare the averaged spectrum with a target shape and suggest up to 3 cuts."""
    if spectrum_avg is None or (not audio["on"] and (not DEMO or MIC)):
        raise ValueError("Start listening first, then play or speak for 10 seconds.")
    centres = 100 * 2 ** (np.arange(0, 41) / 6)          # 100 Hz to 10 kHz
    power = 10 ** (spectrum_avg/10)
    level = np.array([10*np.log10(power[(freqs >= c/1.12) & (freqs < c*1.12)].mean()) for c in centres])
    if level.max() < -75: raise ValueError("The signal is too quiet to judge.")
    pts = TARGETS[target]
    want = np.interp(np.log(centres), np.log([p[0] for p in pts]), [p[1] for p in pts])
    # Pink-noise correction: a balanced mix falls about 3 dB per octave per FFT bin.
    excess = level + 3*np.log2(centres/1000) - want
    excess -= np.median(excess)
    cuts = []
    for _ in range(3):
        i = int(np.argmax(excess))
        if excess[i] < 3: break
        cuts.append({"f": round(float(centres[i])), "g": -round(float(min(6, excess[i]*0.6)), 1), "q": 2})
        excess[max(0, i-5):i+6] = 0
    return cuts

# ---------- Web UI ----------
PAGE = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Stagehand</title><style>
:root{--bg:#20262b;--panel:#2c343a;--ink:#edf1f2;--tape:#e9dfa8;--hot:#ff6b5e;--ok:#5fc6b8}
body{margin:0;padding:16px;background:var(--bg);color:var(--ink);font:15px system-ui,sans-serif}
h1{font-size:20px}h2{font-size:16px;margin:20px 0 8px}
button,select,input{font:inherit;padding:7px 10px;border-radius:4px;border:1px solid #66737c;background:var(--panel);color:var(--ink)}
button{cursor:pointer}.sel{border-color:var(--ok);background:#285650}.s:last-child{position:sticky;right:0;outline:2px solid var(--hot)}
.muted{background:var(--hot);color:#111}
#strips{display:flex;gap:6px;overflow-x:auto;padding-bottom:8px}
.s{flex:0 0 66px;background:var(--panel);padding:6px;text-align:center;border-radius:4px}
.s input{writing-mode:vertical-lr;direction:rtl;height:180px;padding:0}
.s .n{display:block;width:100%;background:var(--tape);color:#222;font:13px "Comic Sans MS",cursive;padding:4px 0;overflow:hidden;white-space:nowrap}
.s button{width:100%;margin-top:4px;padding:4px}
canvas{width:100%;height:190px;background:#161a1e;border-radius:4px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}#msg{color:var(--tape);min-height:1.4em}
</style>
<h1>Stagehand</h1><div id=msg></div><div id=strips></div>
<h2>Listen</h2><div class=row><select id=dev></select><label>Input <input id=chn type=number min=1 value=1 style=width:4em></label>
<button onclick="api('listen',{device:+dev.value,channel:chn.value-1}).then(()=>say('Listening'))">Start listening</button></div>
<canvas id=cv width=900 height=190></canvas>
<p>Cuts go to <b id=target>ch01</b>. Tap a channel name to change it.</p>
<h2>Feedback</h2><div id=fb class=row></div>
<h2>Auto EQ</h2><div class=row><select id=shape><option value=vocal>Sung vocal<option value=speech>Speech<option value=full>Full mix</select>
<button onclick="suggest()">Suggest EQ</button><span id=sug></span></div>
<button onclick="api('undo',{}).then(()=>say('Last change undone'))">Undo last EQ change</button>
<script>
let sel='ch01',busy=false,cuts=[],seen='';
const $=id=>document.getElementById(id),say=t=>msg.textContent=t;
async function api(path,body){const r=await fetch('/api/'+path,body&&{method:'POST',headers:{'X-Stagehand':'1','Content-Type':'application/json'},body:JSON.stringify(body)});
const j=await r.json();if(j.error){say(j.error);throw j.error}return j}
const label=c=>c.map(x=>x.f+' Hz '+x.g+' dB').join(', ');
function apply(c){api('apply',{strip:sel,cuts:c}).then(j=>say('Applied '+j.count+' cut(s) to '+sel))}
async function suggest(){cuts=(await api('suggest',{target:shape.value})).cuts;sug.textContent='';
if(!cuts.length){sug.textContent='No cuts needed.';return}
const b=document.createElement('button');b.textContent='Apply '+label(cuts);b.onclick=()=>apply(cuts);sug.append(b)}
function build(list){for(const s of list){const d=document.createElement('div');d.className='s';d.id=s.id;
d.innerHTML='<button class=n></button><input type=range min=0 max=1 step=0.005><button class=m>Mute</button>';
const [n,f,m]=d.children;
n.onclick=()=>{sel=s.id;$('target').textContent=sel;api('select',{strip:sel})};
f.oninput=()=>api('set',{strip:s.id,key:'fader',value:+f.value});
m.onclick=()=>api('set',{strip:s.id,key:'on',value:m.classList.contains('muted')?1:0});$('strips').append(d)}}
async function tick(){if(busy)return;busy=true;try{const j=await api('state');if(!strips.children.length)build(j.strips);
for(const s of j.strips){const [n,f,m]=$(s.id).children;n.textContent=s.name||s.id;n.title=s.id;$(s.id).classList.toggle('sel',s.id==sel);
if(document.activeElement!==f)f.value=s.fader;m.classList.toggle('muted',!s.on)}
const g=cv.getContext('2d');g.clearRect(0,0,900,190);g.strokeStyle='#5fc6b8';g.beginPath();
j.spectrum.forEach((v,i)=>g.lineTo(i*900/(j.spectrum.length-1),-v*2));g.stroke();
g.fillStyle='#8d9aa3';for(const h of[100,1000,10000])g.fillText(h+' Hz',Math.log(h/20)/Math.log(1000)*900,185);
const k=j.ring.map(r=>r.f).join();if(k!==seen){seen=k;fb.textContent=k?'':'No ringing detected.';
for(const r of j.ring){const b=document.createElement('button');b.className='muted';b.textContent='Cut '+r.f+' Hz';b.onclick=()=>apply([r]);fb.append(b)}}
}finally{busy=false}}
api('devices').then(j=>j.devices.forEach(d=>dev.add(new Option(d[1],d[0]))));
setInterval(tick,250);
</script>"""

GZ_PAGES = {}     # page text -> squeezed copy (made once, the page does not change while Sound Check runs)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, data, kind="application/json"):
        body = data.encode() if isinstance(data, str) else json.dumps(data).encode()
        gz = False
        if kind == "text/html" and len(body) > 4000 and "gzip" in self.headers.get("Accept-Encoding", "").lower():
            try:     # R22: the big page is squeezed once (about a quarter of the size), which helps a slow Wi-Fi or a phone hotspot
                z = GZ_PAGES.get(body)
                if z is None:
                    z = gzip.compress(body, 6)
                    if len(GZ_PAGES) < 4: GZ_PAGES[body] = z      # only the few fixed pages are kept, never a page made for one request
                body, gz = z, True
            except Exception:
                pass
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        if gz: self.send_header("Content-Encoding", "gzip")
        if kind == "text/html": self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def loopback(self): return self.client_address[0] in ("127.0.0.1", "::1")

    def has_key(self): return f"key={KEY}" in self.headers.get("Cookie", "")

    def local(self):   # block other websites and other devices from driving the mixer
        if self.loopback():
            return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or (SHARING and self.has_key())
        return SHARING and self.has_key()

    def page(self, title, body, code=200):
        html = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                "<body style='font:17px system-ui;background:#0f1418;color:#e6edf1;max-width:30em;margin:12vh auto;padding:0 18px'>"
                f"<h2 style='color:#5fc6b8'>Sound Check</h2><h3>{title}</h3>{body}").encode()
        self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html))); self.end_headers(); self.wfile.write(html)

    def do_GET(self):
        if self.path.split("?")[0] == "/hello":      # connection test, no data and no key needed
            return self.page("It works", "<p>This device can reach Sound Check on the computer.</p>" + ("<p>Now open the full link shown in the Share box, or type the code on the next page.</p>" if SHARING else "<p>Sharing is switched off. On the computer, open Share at the top of Sound Check and switch it on.</p>"))
        if self.path.startswith("/?k="):
            if SHARING and self.path[4:].strip().lower() == KEY:
                self.send_response(303)
                self.send_header("Set-Cookie", f"key={KEY}; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400" + ("; Secure" if hasattr(self.connection, "getpeercert") else ""))
                self.send_header("Location", "/")
                return self.end_headers()
            if not self.loopback():
                return self.page("Wrong code", "<p>That code is not right. Look at the Share box on the computer and try again.</p><p><a style=color:#5fc6b8 href=/>Back</a></p>", 403)
        if not self.local():
            if self.loopback(): return self.send_error(403)
            if not SHARING: return self.page("Sharing is off", "<p>On the computer, open <b>Share</b> at the top of Sound Check and switch it on, then reload this page.</p>", 403)
            return self.page("Enter the code", "<p>Type the code shown in the <b>Share</b> box on the computer.</p>"
                "<form onsubmit=\"location='/?k='+encodeURIComponent(c.value.trim());return false\"><input id=c autofocus autocapitalize=off autocorrect=off style='font:24px monospace;width:9em;padding:8px;border-radius:8px'> "
                "<button style='font:20px system-ui;padding:8px 16px;border-radius:8px'>Open</button></form>", 401)
        if self.path == "/": return self.reply(PAGE, "text/html")
        if self.path == "/api/devices":
            found = sd.query_devices() if sd else []
            return self.reply({"devices": [(i, d["name"]) for i, d in enumerate(found) if d["max_input_channels"]]})
        db, ring = analyse()
        with lock:
            strips = [{"id": k, "name": state.get(b+"/config/name", ""),
                       "fader": state.get(b+"/mix/fader", 0), "on": state.get(b+"/mix/on", 1)}
                      for k, (b, _) in STRIPS.items()]
            for x, (b, n) in zip(strips, STRIPS.values()):
                x["eq"] = [[round(x_to_f(state.get(f"{b}/eq/{i}/f", 0.5))), round(state.get(f"{b}/eq/{i}/g", 0.5)*30-15, 1)]
                           for i in range(1, n+1)]
        self.reply({"strips": strips, "ring": ring, "spectrum": to_grid(live_db()).tolist()})

    def do_POST(self):
        if not self.local() or self.headers.get("X-Stagehand") != "1": return self.send_error(403)
        try:
            if self.path in LOOPBACK_ONLY and not self.loopback(): raise ValueError("This can only be done on the computer running Sound Check.")
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = {}
            if self.path == "/api/share":
                if not self.loopback(): raise ValueError("Sharing is controlled from the computer running Sound Check.")
                global SHARING
                if "on" in d:
                    SHARING = bool(d["on"])
                    if SHARING: tls_start()
                    else: tls_stop()
                out = share_info()
            elif self.path == "/api/reset": reset_state()
            if self.path == "/api/set":
                base = STRIPS[d["strip"]][0]
                if d["key"] == "fader": send(base+"/mix/fader", float(max(0, min(1, d["value"]))))
                else: send(base+"/mix/on", int(bool(d["value"])))
            elif self.path == "/api/select":
                for a in params(d["strip"]): send(a)
            elif self.path == "/api/listen": start_audio(int(d["device"]), int(d["channel"]))
            elif self.path == "/api/suggest": out["cuts"] = auto_eq(d["target"])
            elif self.path == "/api/apply": out["count"] = apply_cuts(d["strip"], d["cuts"])
            elif self.path in EXTRA: out = EXTRA[self.path](d)
            elif self.path == "/api/undo":
                if not history: raise ValueError("Nothing to undo.")
                for addr, val in reversed(history.pop()):
                    if val is not None: send(addr, val)
                    elif DEMO: state.pop(addr, None)
            self.reply(out)
        except Exception as e:
            self.reply({"error": str(e)})

def lan_ips():
    """Every address this computer has on a network (wired and Wi-Fi), the likely one first."""
    def good(ip): return bool(ip) and not ip.startswith(("127.", "0.", "169.254."))
    out = []
    def add(ip):
        if good(ip) and ip not in out: out.append(ip)
    add(lan_ip(None if DEMO else MIXER))
    if sys.platform == "darwin":
        for i in range(0, 10):
            try: add(subprocess.run(["ipconfig", "getifaddr", f"en{i}"], capture_output=True, text=True, timeout=2).stdout.strip())
            except Exception: pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]: add(ip)
    except OSError: pass
    return out

# ---------- the secure (https) address ----------
# Safari (iPad and iPhone) only lets a page use the device's own microphone on an https address. Sound Check makes its own
# certificate for that, on this computer, so Safari first says the connection is "not private" and the person taps through once.
TLS = {"server": None, "port": 0, "error": ""}

def make_cert(ips, host):
    """Returns (certificate file, key file) for the secure address, or None when it cannot be made. The certificate is reused
    while it still covers every address this computer has now (and has more than 60 days left); otherwise a new one is made."""
    try:
        import ipaddress, datetime
        from cryptography import x509
        from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except Exception as e:
        TLS["error"] = "The secure address needs a part that is not installed here (" + str(e)[:60] + ")."
        return None
    try:
        d = os.path.join(os.path.expanduser("~"), "SoundCheck", "certificate")
        cp, kp = os.path.join(d, "soundcheck-cert.pem"), os.path.join(d, "soundcheck-key.pem")
        want = sorted(set(ips) | {"127.0.0.1"})
        utc = datetime.timezone.utc
        try:
            if os.path.exists(cp) and os.path.exists(kp):
                old = x509.load_pem_x509_certificate(open(cp, "rb").read())
                have = {str(a) for a in old.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)}
                end = getattr(old, "not_valid_after_utc", None) or old.not_valid_after.replace(tzinfo=utc)
                if set(want) <= have and (end - datetime.datetime.now(utc)).days > 60: return cp, kp
        except Exception: pass
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Sound Check")])
        now = datetime.datetime.now(utc)
        sans = [x509.IPAddress(ipaddress.ip_address(i)) for i in want]
        for h in sorted({host, "localhost"}):
            try: sans.append(x509.DNSName(h))
            except Exception: pass
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=800))
                .add_extension(x509.SubjectAlternativeName(sans), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False,
                                             key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .sign(key, hashes.SHA256()))
        os.makedirs(d, exist_ok=True)
        fd = os.open(kp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f: f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        with open(cp, "wb") as f: f.write(cert.public_bytes(serialization.Encoding.PEM))
        return cp, kp
    except Exception as e:
        TLS["error"] = "The secure address could not be set up (" + str(e)[:80] + ")."
        return None

def tls_start():
    """Starts the secure address on the next free port after the normal one. True when it is running."""
    if TLS["server"]: return True
    if os.environ.get("SOUNDCHECK_LOCAL_ONLY"): return False
    try:
        import ssl
        files = make_cert(lan_ips(), socket.gethostname())
        if not files: return False
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(files[0], files[1])
    except Exception as e:
        TLS["error"] = "The secure address could not be set up (" + str(e)[:80] + ")."
        return False

    class TLSServer(ThreadingHTTPServer):
        daemon_threads = True
        def finish_request(self, request, client_address):      # the handshake happens here, in this connection's own thread, so one slow browser cannot hold up the others
            try:
                request.settimeout(15)
                tls = ctx.wrap_socket(request, server_side=True)
                tls.settimeout(60)
            except (ssl.SSLError, OSError):
                return
            try: self.RequestHandlerClass(tls, client_address, self)
            finally:
                try: tls.close()
                except OSError: pass
        def handle_error(self, request, client_address): pass    # a browser that turns back at the certificate warning is not an error

    for port in range(PORT + 1, PORT + 12):
        try: srv = TLSServer(("0.0.0.0", port), Handler)
        except OSError: continue
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True).start()
        TLS.update(server=srv, port=port, error="")
        return True
    TLS["error"] = "No free port for the secure address."
    return False

def tls_stop():
    srv = TLS.get("server")
    if not srv: return
    TLS["server"] = None
    def close():
        try: srv.shutdown(); srv.server_close()
        except Exception: pass
    threading.Thread(target=close, daemon=True).start()

def share_info():
    ips, host = lan_ips(), socket.gethostname()
    urls = [f"http://{ip}:{PORT}/?k={KEY}" for ip in ips]
    if host.endswith(".local"): urls.append(f"http://{host}:{PORT}/?k={KEY}")
    secure = []
    if TLS.get("server"):
        secure = [f"https://{ip}:{TLS['port']}/?k={KEY}" for ip in ips]
        if host.endswith(".local"): secure.append(f"https://{host}:{TLS['port']}/?k={KEY}")
    return {"on": SHARING, "code": KEY, "port": PORT, "ips": ips, "host": host, "urls": urls,
            "secure": secure, "secure_port": TLS.get("port", 0), "secure_error": "" if secure or not SHARING else TLS.get("error", "")}

def lan_ip(target=None):
    """This computer's address on the local network. Works with no internet, and in demo mode."""
    def good(ip): return bool(ip) and not ip.startswith(("127.", "0.", "169.254."))
    for t in [x for x in (target, "8.8.8.8", "10.255.255.255", "192.168.255.255") if x]:
        try:
            p = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); p.connect((t, 9)); ip = p.getsockname()[0]; p.close()
            if good(ip): return ip
        except OSError: pass
    if sys.platform == "darwin":                      # Wi-Fi is usually en0, sometimes en1
        for ifc in ("en0", "en1", "en2"):
            try:
                ip = subprocess.run(["ipconfig", "getifaddr", ifc], capture_output=True, text=True, timeout=3).stdout.strip()
                if good(ip): return ip
            except Exception: pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if good(ip): return ip
    except OSError: pass
    return None

def initial_read():
    """Asks the mixer for everything it has. Runs in the background: the page opens straight away and fills in as the answers
    arrive. Names, faders and on/off for every strip come first (the page is useful after about half a second), the EQ details after."""
    try:
        if X32: 
            for a in extra_keys(): send(a); time.sleep(GAP)       # which preamp is behind which channel
        for strip in STRIPS:
            for a in params(strip)[:4]: send(a); time.sleep(GAP)
        for strip in STRIPS:
            for a in params(strip)[4:]: send(a); time.sleep(GAP)
        time.sleep(0.5)
        if not state: print("WARNING: the mixer has not replied. Check its IP address and your Wi-Fi.", flush=True)
    except Exception as e:
        print("Reading the mixer stopped early:", e, flush=True)

def run():
    global PORT
    print(f"Sound Check version {VERSION} (build {BUILD}). Built by {BUILT_BY}.\n{COPYRIGHT}\n")
    for PORT in range(8765, 8785):
        try:
            with socket.create_connection(("127.0.0.1", PORT), 0.2): continue   # already in use
        except OSError: pass
        try:
            server = ThreadingHTTPServer(("127.0.0.1" if os.environ.get("SOUNDCHECK_LOCAL_ONLY") else "0.0.0.0", PORT), Handler); break
        except OSError: continue
    else: sys.exit("No free port. Close other copies of this app and try again.")
    if MIXER in ("find", "auto"):
        kind = "X32 or M32" if X32 else "X Air"
        print(f"Looking for {kind} mixers on this network...")
        every = discover(3.0)
        found = [d for d in every if d["family"] == FAMILY]
        if not found:
            if every:
                d = every[0]; other = "an X32 or M32" if d["family"] == "x32" else "an X Air"
                sys.exit(f"The mixer that answered ({d['name'] or d['label'] or d['model']}) is {other} mixer, but you chose {MODEL}. Start Sound Check again and choose the matching model.")
            sys.exit(f"No {kind} mixer answered. Check that the mixer is on and on the same Wi-Fi or network as this computer, then try again or type its IP address.")
        if len(found) > 1: print("Found several mixers, using the first: " + ", ".join(f"{d['name'] or d['model']} ({d['ip']})" for d in found))
        globals()["MIXER"] = found[0]["ip"]; conn.update(ip=found[0]["ip"], name=found[0]["name"], model=found[0]["model"])
        print(f"Using {found[0]['name'] or found[0]['model']} at {found[0]['ip']}")
    if not DEMO:
        try: socket.gethostbyname(MIXER); send("/xinfo")
        except OSError: sys.exit(f"Can't reach {MIXER}. Check the IP address, Wi-Fi and Local Network permission.")
    if not DEMO:
        for target in (listen, keepalive, watchdog):
            threading.Thread(target=target, daemon=True).start()
        threading.Thread(target=initial_read, daemon=True).start()    # the page opens at once and fills in as the mixer answers
    url = f"http://127.0.0.1:{PORT}"
    if LAN:
        info = share_info()
        MAC = "Mac" if sys.platform == "darwin" else "computer"
        print(f"\nOn your iPhone or iPad (same router or Wi-Fi as this {MAC}), open one of these in Safari:")
        for u in info["urls"] or [f"http://THIS-COMPUTER-ADDRESS:{PORT}/?k={KEY}"]: print("   " + u)
        print(f"   or open  http://{(info['ips'] or ['THIS-COMPUTER-ADDRESS'])[0]}:{PORT}  and type the code  {KEY}")
        if tls_start():
            info = share_info()
            print("For the iPad's own microphone (optional), open the secure address instead. Safari says the connection is not private\nbecause Sound Check made its own certificate. Tap Show Details, then visit this website:")
            for u in info["secure"]: print("   " + u)
        FW = {"darwin": "if macOS asks 'Do you want SoundCheck to accept incoming network connections?' click Allow.",
              "win32": "if Windows Defender Firewall asks, tick Private networks and click Allow access."}.get(sys.platform, "if your firewall blocks it, allow incoming connections on the port above (for example: sudo ufw allow " + str(PORT) + "/tcp).")
        print(f"If it does not open: the iPad must be on the same network as this {MAC} (not a Guest Wi-Fi), and {FW}")
        print("You can test with  /hello  on the same address.")
        print("You can also switch sharing on and off with the Share button at the top of the page.\n")
        url = f"http://127.0.0.1:{PORT}"
    print(url)
    if not os.environ.get("SOUNDCHECK_NO_BROWSER"):
        try:
            if sys.platform == "darwin": subprocess.run(["open", url], timeout=5)   # works where Python's own launcher fails
            else: webbrowser.open(url)
        except Exception: pass
    server.serve_forever()

if __name__ == "__main__":
    run()
