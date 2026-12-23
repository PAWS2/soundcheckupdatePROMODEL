#!/usr/bin/env python3
"""Sound Check 1.0 (build 1). Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.
Sound Check: spectrum, EQ advice, feedback detection, meters, room check and saved sounds,
to run beside X Air Edit or X32-Edit. Keep stagehand_mixer.py in the same folder.
Usage: python soundcheck.py MIXER_IP XR18  (or: demo XR18). Models: XR12 XR16 XR18 X18 MR12 MR18 X32 M32"""
import json, math, re, struct, threading, time
from pathlib import Path
import numpy as np
import stagehand_mixer as m

if not m.X32: m.STRIPS.update({f"fx{i}": (f"/rtn/{i}", 4) for i in range(1, 5)})     # the X32 list already has its own effect returns
m.READONLY = True          # switched off only by the "Allow changes" box, and only to load a saved sound
SIM = m.DEMO and not m.MIC      # simulated sound and results: demo only, never when a real microphone is used
MICS = m.MICS
SAVES = Path.home() / "SoundCheck"
XS = m.GRID                                # the 400 frequencies every graph line uses
ROOM_SECS = 30
TYPE_NAMES = {0: "Low cut", 1: "Low shelf", 2: "Peak", 3: "VEQ", 4: "High shelf", 5: "High cut"}
RATIOS = [1.1, 1.3, 1.5, 2, 2.5, 3, 4, 5, 7, 10, 20, 100]

def r1(a): return [round(float(x), 1) for x in a]

# ---------- demo mode: pretend settings so every screen has something to show ----------
if m.DEMO and not m.MIC:
    for i, nm in enumerate(["Lead Vox", "Kick", "Snare", "Bass", "Guitar", "Keys", "Backing", "Overhead"], 1):
        m.state[f"/ch/{i:02}/config/name"] = nm
    m.state.update({"/ch/01/eq/on": 1, "/ch/01/eq/1/type": 0, "/ch/01/eq/1/f": m.f_to_x(100),
                    "/ch/01/eq/2/type": 2, "/ch/01/eq/2/f": m.f_to_x(250), "/ch/01/eq/2/g": (-4 + 15) / 30,
                    "/ch/01/eq/2/q": m.q_to_x(2)})
    if m.X32:                                            # a demo X32 has its usual routing: channel n takes In n from the local inputs
        for i in range(1, 33): m.state[f"/ch/{i:02}/config/source"] = i
        for a in m.ROUTE_BLOCKS: m.state[a] = m.ROUTE_BLOCKS.index(a)

# ---------- gain ----------
def gain_check(d):
    """Watch a channel's input meter for 8 s and suggest a preamp gain for -12 dBFS peaks."""
    ch = int(d["strip"][2:]) if d["strip"].startswith("ch") else 99
    if ch > MICS: raise ValueError("Auto gain works on mic preamp channels only.")
    if m.MIC: raise ValueError("Auto gain needs a mixer, so it is not available in microphone-only mode.")
    m.refresh_routing(ch)                                # X32: find out which preamp is behind this channel right now
    addr = m.headamp(ch)
    if not addr: raise ValueError(m.headamp_problem(ch))
    if m.DEMO:                                           # the demo singer gets louder as the gain goes up
        m.state.setdefault(addr, 32/72); peak = -18.0 + (m.state[addr]*72 - 12 - 20)
    else:
        m.send(addr); m.state.pop("/meters/1", None); peak = -128.0
        for i in range(160):
            if i % 100 == 0: m.request_meters()
            time.sleep(0.05)
            p = m.meter_db(m.state.get("/meters/1", b""), ch)
            if p is not None: peak = max(peak, p)
    if addr not in m.state or peak <= -127: raise ValueError("No meter or gain reading from the mixer.")
    if peak < -50: raise ValueError("Too quiet. Check the source, cable and input, then try again.")
    now = m.state[addr]*72 - 12
    new = max(-12, min(60, now + max(-12, min(6, -12 - peak))))
    out = {"peak": round(peak), "now": round(now, 1), "new": round(new, 1)}
    if m.X32: out["note"] = "X32 support is still in beta. Compare this peak with the channel meter on the mixer before you trust the suggestion."
    return out

# ---------- EQ maths (used to draw curves and previews) ----------
def biquad(kind, f, g, q, w):
    """Response in dB of one EQ band (kind as on the mixer: 0 low cut, 1 low shelf, 2 peak,
    3 VEQ, 4 high shelf, 5 high cut) at the frequencies in w."""
    fs = m.RATE
    A = 10 ** (g / 40)
    w0 = 2 * math.pi * min(f, fs * 0.45) / fs
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2 * max(q, 0.1))
    if kind in (2, 3):
        b = (1 + alpha*A, -2*cw, 1 - alpha*A); a = (1 + alpha/A, -2*cw, 1 - alpha/A)
    elif kind in (1, 4):
        sq = 2 * math.sqrt(A) * alpha
        if kind == 1:
            b = (A*((A+1) - (A-1)*cw + sq), 2*A*((A-1) - (A+1)*cw), A*((A+1) - (A-1)*cw - sq))
            a = ((A+1) + (A-1)*cw + sq, -2*((A-1) + (A+1)*cw), (A+1) + (A-1)*cw - sq)
        else:
            b = (A*((A+1) + (A-1)*cw + sq), -2*A*((A-1) + (A+1)*cw), A*((A+1) + (A-1)*cw - sq))
            a = ((A+1) - (A-1)*cw + sq, 2*((A-1) - (A+1)*cw), (A+1) - (A-1)*cw - sq)
    else:                                     # low cut (high pass) or high cut (low pass)
        alpha = sw / (2 * 0.707)
        if kind == 0: b = ((1 + cw)/2, -(1 + cw), (1 + cw)/2)
        else: b = ((1 - cw)/2, 1 - cw, (1 - cw)/2)
        a = (1 + alpha, -2*cw, 1 - alpha)
    z = np.exp(-1j * 2 * np.pi * np.asarray(w, float) / fs)
    h = (b[0] + b[1]*z + b[2]*z**2) / (a[0] + a[1]*z + a[2]*z**2)
    return 20 * np.log10(np.abs(h) + 1e-9)

def eq_curve(strip, get=lambda a, d: m.state.get(a, d)):
    """The channel's combined EQ response, read from the mixer's current settings."""
    base, bands = m.STRIPS[strip]
    total = np.zeros(len(XS))
    if not get(f"{base}/eq/on", 1): return total
    for i in range(1, bands + 1):
        p = f"{base}/eq/{i}"
        kind = int(get(p + "/type", 2))
        f = m.x_to_f(get(p + "/f", 0.5)); g = get(p + "/g", 0.5) * 30 - 15
        q = 10 * (0.3 / 10) ** get(p + "/q", 0.5)
        if kind in (0, 5):
            if (kind == 0 and f > 25) or (kind == 5 and f < 18000): total += biquad(kind, f, 0, 0.707, XS)
        elif abs(g) >= 0.1: total += biquad(kind, f, g, q, XS)
    return total

def preview(d):
    """The combined effect of the suggested changes, so the graph can show before and after."""
    tot = np.zeros(len(XS))
    for c in d.get("cuts", [])[:8]:
        if c.get("kind") == "hpf": tot += biquad(0, float(c["f"]), 0, 0.707, XS)
        else: tot += biquad(2, float(c["f"]), float(c["g"]), float(c["q"]), XS)
    return {"curve": r1(tot)}

def third_octave(avg):
    out = []
    for c in 1000 * 2 ** (np.arange(-14, 13) / 3):          # 40 Hz to 16 kHz
        sel = (m.freqs >= c / 2 ** (1/6)) & (m.freqs < c * 2 ** (1/6))
        if not sel.any():
            sel = np.zeros(len(m.freqs), bool); sel[int(np.argmin(abs(m.freqs - c)))] = True
        out.append({"f": round(float(c)), "db": round(float(10 * np.log10((10 ** (avg[sel] / 10)).mean())), 1)})
    return out

# ---------- tone advice ----------
m.TARGETS.update({
    "backing": [(100, -12), (300, -3), (1000, 0), (3000, -1), (10000, -9)],
    "snare":  [(100, -3), (200, 4), (600, -4), (5000, 1), (10000, -8)],
    "toms":   [(100, 6), (500, -5), (4000, -2), (10000, -14)],
    "overheads": [(100, -18), (500, -6), (2000, -1), (10000, 0)],
    "keys":   [(100, -1), (500, 0), (2000, 0), (10000, -8)],
    "acoustic": [(100, -8), (250, -2), (1000, 0), (5000, 0), (10000, -7)],
    "fx":     [(100, -12), (400, -2), (1000, 0), (4000, -3), (10000, -14)],
    "kick":   [(100, 8), (400, -6), (1000, -4), (3500, 0), (10000, -12)],
    "bass":   [(100, 8), (400, 0), (1000, -4), (3000, -8), (10000, -20)],
    "guitar": [(100, -8), (250, 0), (1000, 0), (3000, 1), (10000, -10)],
    "hihat":  [(100, -24), (500, -12), (3000, -2), (8000, 2), (12000, 0)],
    "percussion": [(100, -8), (400, 0), (1000, 0), (4000, 0), (10000, -8)],
    "strings": [(100, -6), (300, 0), (1000, 0), (3000, 0), (8000, -6), (12000, -12)],
    "brass":  [(100, -8), (300, 0), (1000, 1), (3000, 0), (8000, -8), (12000, -14)],
    "piano": [(100, 0), (300, 0), (1000, -1), (4000, -2), (10000, -9)],
    "organ": [(100, 0), (300, 1), (1000, 0), (3000, -2), (8000, -10)],
    "synth": [(100, 0), (500, 0), (2000, 0), (6000, -3), (12000, -10)],
    "sax": [(100, -10), (300, 1), (1000, 1), (3000, -1), (8000, -9), (12000, -15)],
    "woodwind": [(100, -14), (400, 0), (1500, 1), (4000, -1), (8000, -9), (12000, -16)],
    "trumpet": [(100, -12), (400, 0), (1500, 1), (4000, 0), (8000, -8), (12000, -15)],
    "violin": [(100, -14), (400, 0), (1500, 1), (4000, 0), (8000, -7), (12000, -14)],
    "cello": [(100, -2), (300, 1), (1000, 0), (3000, -3), (8000, -12)],
    "accordion": [(100, -6), (400, 1), (1500, 0), (4000, -2), (10000, -10)],
    "harmonica": [(100, -14), (500, 0), (2000, 2), (5000, -1), (10000, -10)],
    "banjo": [(100, -12), (300, 0), (1500, 1), (4000, 1), (10000, -8)],
    "choir": [(100, -12), (300, -2), (1000, 0), (3000, -1), (10000, -10)],
    "room": [(100, -6), (400, -2), (1500, 0), (5000, -2), (12000, -10)],
    "track": [(100, 2), (500, 0), (2000, 0), (6000, -2), (12000, -8)],
})
# Starting points for a high-pass filter. Kick, bass and full mix are left alone on purpose.
HPF = {"vocal": 100, "backing": 120, "speech": 100, "snare": 80, "toms": 60, "overheads": 200, "hihat": 300,
       "percussion": 100, "strings": 80, "brass": 80, "keys": 50, "acoustic": 80, "guitar": 80, "fx": 150,
       "piano": 40, "synth": 40, "sax": 100, "woodwind": 150, "trumpet": 120, "violin": 150, "cello": 50, "accordion": 80, "harmonica": 150, "banjo": 100, "choir": 120, "room": 80, "organ": 40}
TOO_MUCH = [(60, "sub-bass rumble"), (120, "boom"), (250, "boominess"), (500, "mud"), (1000, "boxiness"),
            (2000, "a nasal honk"), (4000, "harshness"), (8000, "edge and sibilance"), (1e9, "fizz")]
TOO_LITTLE = [(120, "thin, without weight"), (250, "cold, without warmth"), (500, "lacking body"), (1000, "hollow"),
              (2000, "unclear"), (4000, "lacking presence"), (8000, "dull, without air"), (1e9, "dull")]

def zone(table, f): return next(t for lim, t in table if f < lim)

def advise(target):
    """Compare the averaged spectrum with a target shape: up to 3 cuts, 2 boosts and a high-pass tip."""
    if m.DEMO and not m.MIC and m.spectrum_avg is None: m.analyse()
    if m.spectrum_avg is None or (not m.audio["on"] and (not m.DEMO or m.MIC)):
        raise ValueError("Start listening first, then play or speak for 10 seconds.")
    centres = 100 * 2 ** (np.arange(0, 41) / 6)                    # 100 Hz to 10 kHz
    power = 10 ** (m.spectrum_avg / 10)
    level = np.array([10 * np.log10(power[(m.freqs >= c/1.12) & (m.freqs < c*1.12)].mean()) for c in centres])
    if level.max() < -75: raise ValueError("The signal is too quiet to judge.")
    pts = m.TARGETS[target]
    want = np.interp(np.log(centres), np.log([p[0] for p in pts]), [p[1] for p in pts])
    excess = level + 3 * np.log2(centres / 1000) - want            # pink-noise corrected
    excess -= np.median(excess)
    out, ex = [], excess.copy()
    for _ in range(3):
        i = int(np.argmax(ex))
        if ex[i] < 3: break
        f = round(float(centres[i])); depth = -round(float(min(6, ex[i] * 0.6)), 1)
        out.append({"f": f, "g": depth, "q": 2, "kind": "cut",
                    "why": f"About {ex[i]:.0f} dB more energy than expected around {f} Hz. That usually sounds like {zone(TOO_MUCH, f)}."})
        ex[max(0, i - 5):i + 6] = 0
    lack = -excess
    lack[(centres < 120) | (centres > 8000)] = 0
    for _ in range(2):
        i = int(np.argmax(lack))
        if lack[i] < 4: break
        f = round(float(centres[i])); lift = round(float(min(4, lack[i] * 0.4)), 1)
        out.append({"f": f, "g": lift, "q": 1.5, "kind": "boost",
                    "why": f"About {lack[i]:.0f} dB less energy than expected around {f} Hz. The sound may feel {zone(TOO_LITTLE, f)}."})
        lack[max(0, i - 5):i + 6] = 0
    hp = HPF.get(target)
    if hp:
        low = power[(m.freqs >= 25) & (m.freqs < hp * 0.7)].sum(); mid = power[(m.freqs >= 250) & (m.freqs < 1000)].sum()
        ratio = 10 * np.log10(low / max(mid, 1e-12) + 1e-12)
        if ratio > -25:
            out.append({"f": hp, "g": 0, "q": 0.7, "kind": "hpf",
                        "why": f"There is a lot of energy below {hp} Hz ({ratio:.0f} dB compared with the mids). That is usually rumble or handling noise."})
    return out
m.auto_eq = advise

_start_audio = m.start_audio
def start_audio(device, channel):
    """In demo mode a missing sound card is fine: the demo makes its own signal."""
    try: _start_audio(device, channel)
    except Exception:
        if not m.DEMO: raise
m.start_audio = start_audio

# ---------- live graph data ----------
ringlog, rlock, session = {}, threading.Lock(), [time.time()]

def log_ring(ring):
    now = time.time(); dt = m.S["dt"]
    with rlock:
        for r in ring:
            e = ringlog.setdefault(round(6 * math.log2(r["f"] / 20)), {"f": r["f"], "n": 0.0, "db": -200, "first": now})
            e["n"] += dt; e["db"] = max(e["db"], r["db"]); e["f"] = r["f"]

def ring_list():
    with rlock: rows = sorted(ringlog.values(), key=lambda e: e["first"])[:12]
    return [{"f": e["f"], "db": e["db"], "secs": round(e["n"], 1), "t": round(e["first"] - session[0], 1)} for e in rows]

def cal_set(d):
    m.set_cal(d); return {}

def avg_time(d):
    m.AVG_TAU = max(0.0, float(d.get("tau", 3.0)))
    with m.alock: m.S["avg"] = m.S["avgL"] = None; m.cache[0] = 0
    return {}

def live_response(d):
    m.LIVE_TAU = max(0.05, float(d.get("tau", 0.125))); return {}

def ringmode(d):
    """Ring-out mode listens for sharper, earlier ringing and keeps a log in order of arrival."""
    m.RING_DB = 14 if d.get("on") else 22
    m.track = {}
    with rlock: ringlog.clear(); session[0] = time.time()
    return {}

# ---------- problems found while listening (mic, cable or room) ----------
issues, ilock = {}, threading.Lock()
istate = {"t0": None, "last": 0.0, "dt": 0.2, "hits": {}, "seen": set(), "rms": []}

def _flag(key, title, detail, worst=None, need=0):
    """Logs a problem once it has been seen on `need` checks in a row, then keeps timing it."""
    h = istate["hits"]; h[key] = h.get(key, 0) + istate["dt"]; istate["seen"].add(key)
    if h[key] < need: return
    now = time.time()
    with ilock:
        e = issues.setdefault(key, {"title": title, "detail": detail, "first": now, "secs": 0.0, "worst": worst, "last": now})
        e["secs"] += istate["dt"]; e["last"] = now; e["detail"] = detail
        if worst is not None: e["worst"] = worst if e["worst"] is None else max(e["worst"], worst)

def _band(arr, lo, hi):
    sel = (m.freqs >= lo) & (m.freqs < hi)
    return 10 * np.log10(np.mean(10 ** (arr[sel] / 10)) + 1e-12)

def eq_hint(strip):
    """Plain words for where to make a change on the mixer."""
    if strip not in m.STRIPS: return "the channel EQ"
    base = m.STRIPS[strip][0]; name = m.state.get(base + "/config/name", "") or strip
    bus = not strip.startswith("ch")
    for i in range(1, m.STRIPS[strip][1] + 1):
        if int(m.state.get(f"{base}/eq/{i}/type", 2)) == 2 and abs(m.state.get(f"{base}/eq/{i}/g", 0.5) * 30 - 15) < 0.5:
            return f"EQ band {i} of the {name} mix" if bus else f"EQ band {i} on {name}"
    return f"a free EQ band of the {name} mix" if bus else f"a free EQ band on {name}"

ZONES = [("boom", 80, 200, 7.0, "Boom"), ("mud", 200, 500, 6.0, "Mud"), ("sib", 5000, 9000, 8.0, "Sibilance")]
NO_SIB = {"overheads", "hihat", "percussion", "toms", "snare"}

def zone_problems(avg, target, strip):
    """Compares the average with the target curve for this source and flags boom, mud and sibilance."""
    a = m.to_grid(avg); t = target_curve(target, a); where = eq_hint(strip) if strip else "the channel EQ"
    for key, lo, hi, thr, label in ZONES:
        if key == "sib" and target in NO_SIB: continue
        sel = (XS >= lo) & (XS < hi)
        ex = 10 * np.log10(np.mean(10 ** (a[sel] / 10))) - 10 * np.log10(np.mean(10 ** (t[sel] / 10)))
        if ex < thr: continue
        f = float(XS[sel][int(np.argmax(a[sel]))]); fr = f"{f:.0f} Hz" if f < 1000 else f"{f/1000:.1f} kHz"
        if key == "boom":
            txt = f"{ex:.0f} dB too much low energy (80 to 200 Hz), strongest near {fr}. On the mixer: cut about 3 to 4 dB at {fr}, Q 1.5, using {where}. If this is not a bass instrument, also raise the low cut to 100 Hz."
        elif key == "mud":
            txt = f"{ex:.0f} dB too much around 200 to 500 Hz, strongest near {fr}. On the mixer: cut about 3 dB at {fr}, Q 1.2, using {where}. Check the microphone is not too close (proximity effect)."
        else:
            txt = f"{ex:.0f} dB too much at 5 to 9 kHz, strongest near {fr} (harsh S and T sounds). On the mixer: cut about 3 dB at {fr}, Q 2, using {where}. Moving the microphone slightly off axis helps more than EQ."
        _flag(key, label, txt, ex, 4)

def scan_issues(db, ring=(), strip=None, target="vocal"):
    """Looks at what the microphone or channel is giving us and records anything that sounds wrong."""
    if not m.audio["on"]: return
    now = time.time()
    if istate["t0"] is None: istate["t0"] = now
    istate["dt"] = min(max(now - istate["last"], 0.05), 1.0) if istate["last"] else 0.2
    istate["last"] = now; istate["seen"] = set()
    buf = m.audio["buf"][-m.N:]; peak = float(np.max(np.abs(buf))); rms = float(np.sqrt(np.mean(buf ** 2)))
    pdb, rdb = 20 * math.log10(peak + 1e-9), 20 * math.log10(rms + 1e-9)
    w = istate["rms"]; w.append((now, rdb)); istate["rms"] = w = [x for x in w if now - x[0] < 8]
    if peak >= 0.89:
        _flag("clip", "Clipping (distorted)", f"The signal hit {pdb:.1f} dBFS. Turn the gain down or move the microphone back.", pdb)
    d = np.abs(np.diff(buf))
    if d.size and d.max() > 0.4 and rms < 0.1 and peak < 0.89:
        _flag("crackle", "Crackle or pops", "Sudden clicks while the level is low. Often a loose or damaged cable, plug or microphone.", None, 0.3)
    if w[-1][0] - w[0][0] >= 6:
        top = max(x[1] for x in w)
        if top < -75: _flag("dead", "No signal", "Silent. Check the microphone is plugged in, switched on, not muted and that the right input is chosen.")
        elif top < -50: _flag("quiet", "Very quiet signal", f"The loudest it got was {top:.0f} dBFS. Move the microphone closer or raise the gain.", -top)
    ok = rdb > -70
    h = (m.freqs[1] - m.freqs[0]); 
    for f0 in (50, 60):
        n = 0
        for k in (1, 2, 3, 4):
            i = int(round(k * f0 / h)); a = db[i - 1:i + 2].max()
            if a > -70 and a - np.median(np.r_[db[i - 12:i - 4], db[i + 5:i + 13]]) >= 15: n += 1
        if n >= 3: istate["hum"] = True; _flag("hum", "Mains hum", f"Steady buzz at {f0} Hz and its harmonics. Usually a ground loop or a bad or unbalanced cable. Try another cable or socket, or a DI box.", None, 3)
    humming = istate.pop("hum", False)
    avg = m.spectrum_avg
    if avg is not None and ok:
        mid = _band(avg, 1000, 4000)
        if mid > -70 and _band(avg, 8000, 16000) - mid > -12:
            _flag("hiss", "Hiss / noisy microphone", "A lot of energy at high frequencies, like hiss. A noisy or cheap microphone, a high gain setting or a bad cable.", None, 5)
        low = _band(avg, 20, 60)
        if not humming and low > -65 and low > _band(avg, 200, 2000) + 3:
            _flag("rumble", "Low rumble", "More energy below 60 Hz than in the middle. Handling noise, wind or stage vibration. Switch on the low cut (80 to 100 Hz).", None, 3)
    if avg is not None and ok and rdb > -55:
        zone_problems(avg, target, strip)
    fbh = istate.setdefault("fbh", {}); live_keys = set(); where = eq_hint(strip) if strip else "the EQ"
    for r in ring:
        k = round(6 * math.log2(r["f"] / 20)); live_keys.add(k)
        h = fbh.setdefault(k, {"first": now, "pts": []}); h["pts"] = [p for p in h["pts"] if now - p[0] < 4] + [(now, r["db"])]
        growing = r["db"] - min(p[1] for p in h["pts"]) >= 2
        cut = f"cut {r['f']} Hz by 6 dB, Q 8, using {where}"
        if growing or m.RING_DB < 20:
            _flag("fb" + str(k), f"Feedback at {r['f']} Hz", f"Ringing at {r['f']} Hz and getting louder. On the mixer: {cut}. If it comes back, lower this level by 1 to 2 dB or move the microphone.", r["db"], 0)
        elif now - h["first"] >= 6:
            _flag("pf" + str(k), f"Possible feedback at {r['f']} Hz", f"A steady tone at {r['f']} Hz that has not died away. If it is a held note, ignore this. If it is feedback: {cut}.", r["db"], 0)
    for k in [k for k in fbh if k not in live_keys]: del fbh[k]
    lv = m.levels() if (m.cal["offset"] is not None and m.cal["limit"] is not None) else None
    if lv and lv["aeq15"] is not None and lv["aeq15"] + m.cal["offset"] > m.cal["limit"]:
        _flag("limit", "Over the level limit", f"LAeq (15 min) is {lv['aeq15'] + m.cal['offset']:.1f} dB, above your limit of {m.cal['limit']:.0f} dB. Turn the system down.", None, 0)
    for k in list(istate["hits"]):
        if k not in istate["seen"]: istate["hits"][k] = 0

def issue_list():
    t0 = istate["t0"] or time.time(); now = time.time()
    with ilock: rows = sorted(issues.values(), key=lambda e: e["first"])
    return [{"title": e["title"], "detail": e["detail"], "t": round(e["first"] - t0, 1), "secs": round(e["secs"], 1),
             "now": now - e["last"] < 3, "worst": None if e["worst"] is None else round(e["worst"], 1)} for e in rows]

def issues_clear(d):
    with ilock: issues.clear()
    istate["t0"] = time.time(); istate["hits"] = {}
    return {}

last_meter_req = [0.0]

def lr_levels():
    """Left and right level in dBFS: peak (last 100 ms) and RMS (last 300 ms). None when nothing is being heard."""
    if m.DEMO and not m.MIC:
        t = time.time(); a, b = -18 + 6 * math.sin(t * 1.7), -20 + 6 * math.sin(t * 1.3 + 1)
        return {"stereo": True, "corr": round(0.62 + 0.3 * math.sin(t * 0.4), 2), "l": {"rms": round(a, 1), "peak": round(a + 8 + 2 * math.sin(t * 5), 1)}, "r": {"rms": round(b, 1), "peak": round(b + 8 + 2 * math.sin(t * 4), 1)}}
    L, R = m.audio.get("L"), m.audio.get("R")
    if not m.audio["on"] or L is None or len(L) < 480: return None
    def lv(x): return {"rms": round(20 * math.log10(float(np.sqrt(np.mean(x[-14400:] ** 2))) + 1e-6), 1), "peak": round(20 * math.log10(float(np.max(np.abs(x[-4800:]))) + 1e-6), 1)}
    st = R is not None and len(R) >= 480
    return {"stereo": st, "corr": corr(L, R) if st else None, "l": lv(L), "r": lv(R) if st else None}

def corr(L, R):
    """Phase correlation of left and right over the last 100 ms: +1 identical (mono), 0 unrelated, -1 opposite."""
    n = min(len(L), len(R), 4800)
    if n < 480: return None
    a, b = L[-n:], R[-n:]
    d = math.sqrt(float(np.dot(a, a)) * float(np.dot(b, b)))
    return round(float(np.dot(a, b)) / d, 2) if d > 1e-9 else None

def loud_levels():
    """LUFS, true peak (see stagehand_mixer.Loudness). In the demo these are simulated."""
    if m.DEMO and not m.MIC and not m.audio["on"]:
        t = time.time(); mm = -17.5 + 3 * math.sin(t * 0.9)
        return {"stereo": True, "m": round(mm, 1), "s": round(-18.2 + 1.2 * math.sin(t * 0.25), 1), "i": -19.4, "tp": round(-1.9 + 0.2 * math.sin(t * 0.1), 1), "secs": round(t % 600, 1)}
    if not m.audio["on"]: return None
    return m.loud.values()

def meter_levels():
    """Input meter of every mic and line channel in dBFS, or None where nothing is read."""
    if m.MIC:                                   # only the microphone level means anything here
        rms = float(np.sqrt(np.mean(m.audio["buf"][-4800:] ** 2))) if m.audio["on"] else 0
        return [round(20 * math.log10(rms + 1e-6), 1) if i == 0 else None for i in range(m.CHANNELS)]
    if m.DEMO:
        t = time.time()
        return [round(min(0, (-3 + 4 * math.sin(t * 1.3)) if i == 2 else (-28 + 10 * math.sin(t * (1 + i * 0.3) + i)) if i < 8 else -90), 1)
                for i in range(m.CHANNELS)]
    now = time.time()
    if now - last_meter_req[0] > 4:
        last_meter_req[0] = now; m.request_meters()
    blob = m.state.get("/meters/1", b"")
    return [m.meter_db(blob, i) for i in range(1, m.CHANNELS + 1)]

def target_curve(target, a):
    pts = m.TARGETS[target]
    want = np.interp(np.log(XS), np.log([p[0] for p in pts]), [p[1] for p in pts])
    shape = want - 3 * np.log2(XS / 1000)
    mask = (XS >= 100) & (XS <= 10000)
    return shape + np.median(a[mask] - shape[mask])

room = {"state": "idle", "left": 0, "result": None, "error": None, "cancel": False}

def live(d):
    strip = d.get("strip") if d.get("strip") in m.STRIPS else "ch01"
    target = d.get("target") if d.get("target") in m.TARGETS else "vocal"
    db, ring = m.analyse()                        # keeps the averages moving
    log_ring(ring)
    try: scan_issues(db, ring, strip, target)
    except Exception: pass
    out = {"ok": bool(m.DEMO or time.time() - m.last_rx[0] < 8), "conn": dict(m.conn, secs=round(time.time() - m.conn["lost"]) if m.conn.get("lost") else 0), "family": m.FAMILY, "model": m.MODEL, "mic": bool(m.MIC), "micon": bool(m.audio["on"]), "room": dict(room), "pink": {"on": pink["on"], "out": pink["out"], "lvl": pink["lvl"]},
           "meters": meter_levels(), "lr": lr_levels(), "loud": loud_levels(), "actn": len(ACT), "ringlog": ring_list(), "issues": issue_list(), "eq": r1(eq_curve(strip)),
           "avg": [], "target": [], "bars": []}
    base, nb = m.STRIPS[strip]
    out["eqon"] = bool(m.state.get(f"{base}/eq/on", 1))
    out["bands"] = [{"n": i, "t": int(m.state.get(f"{base}/eq/{i}/type", 2)),
                     "f": round(m.x_to_f(m.state.get(f"{base}/eq/{i}/f", 0.5))),
                     "g": round(m.state.get(f"{base}/eq/{i}/g", 0.5) * 30 - 15, 1),
                     "q": round(10 * (0.3 / 10) ** m.state.get(f"{base}/eq/{i}/q", 0.5), 1)} for i in range(1, nb + 1)]
    if m.spectrum_avg is not None and (m.audio["on"] or (m.DEMO and not m.MIC)):
        a = m.to_grid(m.spectrum_avg + m.DISP)
        out.update(avg=r1(a), target=r1(target_curve(target, a)), bars=m.bands("avg"), barslive=m.bands("live"), levels=m.levels())
    out["cal"] = {"offset": m.cal["offset"], "limit": m.cal["limit"], "on": m.cal["offset"] is not None,
                  "mic": m.cal["mic"] is not None, "avgtau": m.AVG_TAU, "livetau": m.LIVE_TAU}
    return out

# ---------- changing the mixer (only ever with "Allow changes" ticked) ----------
wlock = threading.Lock()
ACT, UNDOING = [], [False]            # everything this app sent to the mixer in this session

def _describe(addr, val):
    """A plain-language line for one change sent to the mixer."""
    import re
    def nm(base):
        n = m.state.get(base + "/config/name", "")
        return (" " + n) if n else ""
    try:
        g = re.match(r"^/ch/(\d+)/eq/(\d+)/(f|g|q|type)$", addr)
        if g:
            base = f"/ch/{g[1]}"; what = g[3]
            v = (f"{m.x_to_f(val):.0f} Hz" if what == "f" else f"{val * 30 - 15:+.1f} dB" if what == "g"
                 else f"Q {10 * (0.3 / 10) ** val:.1f}" if what == "q" else f"type {int(val)}")
            return f"Ch {g[1]}{nm(base)}: EQ band {g[2]} {dict(f='frequency', g='gain', q='width', type='type')[what]} set to {v}"
        g = re.match(r"^/ch/(\d+)/eq/on$", addr)
        if g: return f"Ch {g[1]}{nm('/ch/' + g[1])}: EQ switched {'on' if val else 'off'}"
        g = re.match(r"^/headamp/(\d+)/gain$", addr)
        if g:
            c = m.headamp_channel(addr)          # on an X32 the head amp number is not the channel number
            if c: return f"Ch {c:02}{nm('/ch/' + format(c, '02'))}: preamp gain set to {val * 72 - 12:+.1f} dB"
            return f"Preamp {int(g[1])}: gain set to {val * 72 - 12:+.1f} dB"
        g = re.match(r"^/ch/(\d+)/mix/fader$", addr)
        if g: return f"Ch {g[1]}{nm('/ch/' + g[1])}: fader moved (position {val:.2f})"
        g = re.match(r"^/ch/(\d+)/mix/on$", addr)
        if g: return f"Ch {g[1]}{nm('/ch/' + g[1])}: {'unmuted' if val else 'muted'}"
    except Exception: pass
    return f"{addr} set to {val}"

_send0 = m.send
def _eq_text(e):
    P, ty = e["p"], ["low cut", "low shelf", "peak", "VEQ", "high shelf", "high cut"]
    bits = []
    if "f" in P: bits.append(f"{m.x_to_f(P['f']):.0f} Hz")
    if "g" in P: bits.append(f"{P['g'] * 30 - 15:+.1f} dB")
    if "q" in P: bits.append(f"Q {10 * (0.3 / 10) ** P['q']:.1f}")
    if "type" in P and int(P["type"]) != 2: bits.append(ty[min(5, max(0, int(P["type"])))])
    return f"Ch {e['ch']}{e['nm']}: EQ band {e['band']} set to " + ", ".join(bits or ["(no change)"])

def _send_logged(addr, *args):
    import re
    _send0(addr, *args)
    if args and not m.READONLY:
        now = time.time(); g = re.match(r"^/ch/(\d+)/eq/(\d+)/(f|g|q|type)$", addr)
        last = ACT[-1] if ACT else None
        if g and last and last.get("eq") and last["eq"]["ch"] == g[1] and last["eq"]["band"] == g[2] and last["undo"] == UNDOING[0] and now - last["t"] < 2:
            last["eq"]["p"][g[3]] = args[0]; last["text"] = _eq_text(last["eq"]); last["t"] = now
        elif g:
            n = m.state.get(f"/ch/{g[1]}/config/name", "")
            e = {"ch": g[1], "band": g[2], "nm": (" " + n) if n else "", "p": {g[3]: args[0]}}
            ACT.append({"t": now, "addr": addr, "val": args[0], "undo": UNDOING[0], "eq": e, "text": _eq_text(e)})
        else:
            ACT.append({"t": now, "addr": addr, "val": args[0], "undo": UNDOING[0], "text": _describe(addr, args[0])})
        del ACT[:-500]
m.send = _send_logged

def act_log(d):
    return {"items": [{"t": a["t"], "text": a["text"], "undo": a["undo"]} for a in reversed(ACT)], "history": len(m.history)}

class writing:
    """Lets one request change the mixer, then goes back to listen-only."""
    def __init__(self, d):
        if m.MIC: raise ValueError("No mixer is connected, so nothing can be changed.")
        if not d.get("allow"): raise ValueError("Tick Allow changes first. Until then this app only reads from the mixer.")
        need_licence("Changing the mixer")
    def __enter__(self): wlock.acquire(); m.READONLY = False
    def __exit__(self, *a): m.READONLY = True; wlock.release()

def apply_cuts(d):
    with writing(d):
        cuts = [c for c in d["cuts"] if c.get("kind", "cut") == "cut"]
        if not cuts: raise ValueError("Only cuts can be applied from here. Set boosts and the low cut yourself on the mixer.")
        return {"count": m.apply_cuts(d["strip"], cuts)}

def gain_set(d):
    ch = int(d["strip"][2:])
    m.refresh_routing(ch)                                # X32: be sure which preamp this channel uses right now
    addr = m.headamp(ch)
    if not addr or addr not in m.state: raise ValueError("Run the gain check first.")
    with writing(d):
        old = m.state[addr]
        new = max(-12, min(float(d["gain"]), old*72 - 12 + 6, 60))    # never more than 6 dB up at once
        m.history.append([(addr, old)]); m.send(addr, (new + 12) / 72)
    return {"gain": round(new, 1)}

def _undo_one():
    UNDOING[0] = True
    try:
        for addr, val in reversed(m.history.pop()):
            if val is not None: m.send(addr, val)
            elif m.DEMO: m.state.pop(addr, None)
    finally: UNDOING[0] = False

def undo(d):
    with writing(d):
        if not m.history: raise ValueError("Nothing to undo.")
        _undo_one()
    return {}

def undo_all(d):
    """Put back everything this app changed on the mixer in this session, newest first."""
    with writing(d):
        if not m.history: raise ValueError("Nothing to undo.")
        n = 0
        while m.history: _undo_one(); n += 1
    return {"count": n}

# ---------- reading dynamics, low cut and noise ----------
def dyn_keys(strip):
    if not strip.startswith("ch"): return []
    b = m.STRIPS[strip][0]
    return [b + k for k in ("/dyn/on", "/dyn/thr", "/dyn/ratio", "/gate/on", "/gate/thr", "/gate/range", "/preamp/hpon", "/preamp/hpf")]

if m.DEMO:
    m.state.update({"/ch/01/dyn/on": 1, "/ch/01/dyn/thr": (60 - 18) / 60, "/ch/01/dyn/ratio": 5,
                    "/ch/01/gate/on": 1, "/ch/01/gate/thr": (80 - 65) / 80, "/ch/01/gate/range": (45 - 3) / 57,
                    "/ch/01/preamp/hpon": 0, "/ch/01/preamp/hpf": 0.3})

def inspect(d):
    """Read a channel's compressor, gate, low cut and EQ boosts and say what stands out."""
    if m.MIC: raise ValueError("This check needs a mixer, so it is not available in microphone-only mode.")
    strip = d["strip"]; base = m.STRIPS[strip][0]; out = []
    if not m.DEMO:
        for a in m.params(strip) + dyn_keys(strip): m.send(a); time.sleep(m.FAST)
        time.sleep(0.6)
    g = lambda k, dflt=None: m.state.get(base + k, dflt)
    if not strip.startswith("ch"):
        out.append(("info", "Compressor, gate and low cut are checked on input channels only."))
    else:
        hpf = 20 * 20 ** g("/preamp/hpf", 0) if g("/preamp/hpf") is not None else None   # about 20-400 Hz
        hint = HPF.get(d.get("target"), 0)
        if not g("/preamp/hpon", 0):
            out.append(("warn" if hint else "info", f"Low cut is off.{f' Try about {hint} Hz for this source.' if hint else ''}"))
        elif hpf: out.append(("ok", f"Low cut is on at about {hpf:.0f} Hz."))
        if g("/dyn/on", 0):
            thr = g("/dyn/thr", 0) * 60 - 60; ratio = RATIOS[max(0, min(11, int(g("/dyn/ratio", 3))))]
            line = f"Compressor on: threshold {thr:.0f} dB, ratio {ratio:g}:1."
            if thr > -6 or ratio < 1.5: out.append(("warn", line + " This is barely doing anything."))
            elif ratio >= 10 and thr < -30: out.append(("warn", line + " This acts like a limiter and may squash the sound."))
            else: out.append(("ok", line))
        else: out.append(("info", "Compressor is off."))
        if g("/gate/on", 0):
            thr = g("/gate/thr", 0) * 80 - 80; rng = g("/gate/range", 0) * 57 + 3
            line = f"Gate on: threshold {thr:.0f} dB, range {rng:.0f} dB."
            if thr > -35: out.append(("warn", line + " The threshold is high and may cut quiet notes and word endings."))
            elif rng > 40: out.append(("warn", line + " A deep range can sound chopped. 10 to 20 dB is gentler."))
            else: out.append(("ok", line))
        else: out.append(("info", "Gate is off."))
    base_eq = [(i, m.state.get(f"{base}/eq/{i}/g", 0.5) * 30 - 15) for i in range(1, m.STRIPS[strip][1] + 1)
               if int(m.state.get(f"{base}/eq/{i}/type", 2)) not in (0, 5)]
    for i, gn in base_eq:
        if gn >= 6: out.append(("warn", f"EQ{i} boosts {gn:+.1f} dB. Big boosts raise the risk of feedback."))
    if not m.state.get(f"{base}/eq/on", 1) and any(abs(gn) >= 0.5 for _, gn in base_eq):
        out.append(("warn", "The EQ is switched off, so its settings do nothing."))
    return {"lines": [{"level": l, "text": t} for l, t in out]}

def noise_check(d):
    """Measure the quiet level of a channel with nothing playing, and look for mains hum."""
    strip = d["strip"]; ch = int(strip[2:]) if strip.startswith("ch") else 99
    if m.MIC: raise ValueError("This check needs a mixer, so it is not available in microphone-only mode.")
    res = {"lines": []}
    if m.DEMO:
        med, top = -78.0, -71.0
    else:
        if ch > m.CHANNELS: raise ValueError("The noise check works on input channels only.")
        m.state.pop("/meters/1", None); vals = []
        for i in range(100):
            if i % 60 == 0: m.request_meters()
            time.sleep(0.05)
            p = m.meter_db(m.state.get("/meters/1", b""), ch)
            if p is not None: vals.append(p)
        vals = [v for v in vals if v > -127]
        if not vals: raise ValueError("No meter reading from the mixer.")
        med, top = float(np.median(vals)), max(vals)
    verdict = ("very quiet" if med < -75 else "fine" if med < -60 else "a little noisy" if med < -50
               else "noisy. Is something still playing, or is the gain very high?")
    res["lines"].append({"level": "ok" if med < -60 else "warn",
                         "text": f"With nothing playing, this input sits at {med:.0f} dBFS (peaks {top:.0f}). That is {verdict}."})
    if m.DEMO or (m.audio["on"] and m.spectrum_avg is not None):
        avg = m.spectrum_avg
        if avg is None and m.DEMO:
            m.analyse(); avg = m.spectrum_avg
        found = []
        binw = m.RATE / m.N
        for base in (50, 60):
            for k in range(1, 5):
                i = int(round(base * k / binw))
                if i + 12 >= len(avg): continue
                around = np.r_[avg[i-10:i-3], avg[i+4:i+11]]
                if avg[i-1:i+2].max() - np.median(around) >= 12: found.append(base * k)
        if m.DEMO: found = [50, 100]
        if found:
            res["lines"].append({"level": "warn", "text": "Hum at " + ", ".join(f"{f} Hz" for f in found) +
                                 ". Check for a ground loop, an unbalanced cable or a dimmer on the same power."})
        else: res["lines"].append({"level": "ok", "text": "No mains hum seen in the listening input."})
    return res

# ---------- room check with pink noise ----------
def pink_loop(seconds=10, rate=None):
    rate = int(rate or m.RATE)
    n = seconds * rate
    spec = np.fft.rfft(np.random.randn(n))
    f = np.fft.rfftfreq(n, 1 / rate); f[0] = f[1]
    x = np.fft.irfft(spec / np.sqrt(f), n)         # an exact loop, so it repeats without a click
    return x / np.sqrt(np.mean(x ** 2))

def bands_of(avg):
    cs, lv = [], []
    for c in 1000 * 2 ** (np.arange(-14, 13) / 3):
        sel = (m.freqs >= c / 2 ** (1/6)) & (m.freqs < c * 2 ** (1/6))
        if not sel.any(): continue
        cs.append(float(c)); lv.append(10 * np.log10((10 ** (avg[sel] / 10)).sum() + 1e-12))
    return np.array(cs), np.array(lv)

def room_result(cs, lv):
    ref = np.median(lv[(cs >= 100) & (cs <= 8000)])
    dev = lv - ref
    rows = []
    for i, (c, dv) in enumerate(zip(cs, dev)):
        nb = np.r_[dev[max(0, i-2):i], dev[i+1:i+3]]
        sharp = dv - nb.mean()
        if dv >= 6 and sharp >= 4:
            rows.append({"f": round(c), "dev": round(float(dv), 1), "kind": "peak",
                         "text": f"{round(c)} Hz is {dv:.0f} dB above the average." + (" This low down it is probably a room mode. Cut it on the main left and right EQ, not on the channels." if c < 300 else " Try a gentle cut on the main EQ."),
                         "cut": {"f": round(c), "g": -round(float(min(6, dv * 0.5)), 1), "q": 4}})
        elif dv <= -8 and sharp <= -4:
            rows.append({"f": round(c), "dev": round(float(dv), 1), "kind": "dip",
                         "text": f"{round(c)} Hz is {-dv:.0f} dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more."})
    rows.sort(key=lambda r: -abs(r["dev"]))
    return {"rows": rows[:6], "bands": [{"f": round(c), "dev": round(float(v), 1)} for c, v in zip(cs, dev)]}

def open_out(dev, make_cb):
    """Opens the chosen output (or the default) and starts it. Tries stereo, then mono, then the output's own sample rate.
    make_cb(rate) gives the callback for that rate. Returns (stream, device name)."""
    tries = [(2, m.RATE), (1, m.RATE)]
    try:
        dd = m.sd.query_devices(dev, "output") if dev is not None else m.sd.query_devices(kind="output")
        dr = int(dd.get("default_samplerate") or 0)
        if dr and dr != m.RATE: tries += [(2, dr), (1, dr)]
        name = dd["name"]
    except Exception: name = "the default output"
    last = None
    for nch, rate in tries:
        try:
            stream = m.sd.OutputStream(device=dev, channels=nch, samplerate=rate, callback=make_cb(rate)); stream.start()
            return stream, name
        except Exception as e: last = e
    raise last

def beep_test(d):
    """One second and a half of a 1 kHz beep, so you can tell the output works before a room check."""
    level = max(-60.0, min(-15.0, float(d.get("level", -30)))); dev = d.get("device")
    if SIM: return {"out": "the demo (no sound is played in the demo)"}
    def fac(rate):
        pos = [0]
        def cb(out, frames, t, status):
            n = pos[0] + np.arange(frames); pos[0] += frames
            env = np.clip(np.minimum(n, 1.5 * rate - n) / (0.05 * rate), 0, 1)
            out[:] = (np.sin(2 * np.pi * 1000 * n / rate) * env * 10 ** (level / 20))[:, None]
        return cb
    try: stream, name = open_out(dev, fac)
    except Exception as e: raise ValueError("Could not play the beep: " + str(e))
    try: time.sleep(1.6)
    finally:
        try: stream.stop(); stream.close()
        except Exception: pass
    print("Beep test played through", name, "at", level, "dB")
    return {"out": name}

pink = {"on": False, "out": "", "lvl": None, "stop": False, "error": None}

def pink_run(dev, level):
    """Pink noise through the chosen output until stopped (or 10 minutes). Fades in over 3 seconds. Never louder than -15 dB."""
    stream = None
    try:
        def make_cb(rate):
            buf = pink_loop(rate=rate); pos = [0]; done = [0]; ramp = 3 * rate
            def cb(out, frames, t, status):
                idx = (pos[0] + np.arange(frames)) % len(buf); pos[0] += frames
                r = np.minimum(1, (done[0] + np.arange(frames)) / ramp); done[0] += frames
                out[:] = np.clip(buf[idx] * r * 10 ** (level / 20), -1, 1)[:, None]
            return cb
        stream, pink["out"] = open_out(dev, make_cb)
        pink.update(on=True, lvl=level); print("Pink noise: playing through", pink["out"], "at", level, "dB")
        t0 = time.time()
        while not pink["stop"] and time.time() - t0 < 600: time.sleep(0.2)
    except Exception as e:
        pink["error"] = str(e)
    finally:
        if stream:
            try: stream.stop(); stream.close()
            except Exception: pass
        pink["on"] = False; print("Pink noise: stopped")

def pink_on(d):
    if SIM: return {"out": ""}
    if room["state"] == "running": raise ValueError("The room check is running. Stop it first.")
    if pink["on"]: raise ValueError("Pink noise is already playing.")
    level = max(-60.0, min(-15.0, float(d.get("level", -35))))
    pink.update(stop=False, error=None, out="", lvl=None, on=False)
    threading.Thread(target=pink_run, args=(d.get("device"), level), daemon=True).start()
    for _ in range(60):
        time.sleep(0.05)
        if pink["on"] or pink["error"]: break
    if pink["error"]: raise ValueError("Could not play pink noise: " + pink["error"])
    return {"out": pink["out"], "lvl": pink["lvl"]}

def pink_off(d):
    pink["stop"] = True
    return {}

def room_run(dev, level):
    room.update(state="running", left=ROOM_SECS + 3, result=None, error=None, cancel=False, out="", lvl=None)
    print("Room check: started")
    stream = None
    try:
        m.reset_state()
        if not SIM:
            def make_cb(rate):
                buf = pink_loop(rate=rate); pos = [0]; done = [0]; ramp = 3 * rate
                def cb(out, frames, t, status):
                    idx = (pos[0] + np.arange(frames)) % len(buf); pos[0] += frames
                    r = np.minimum(1, (done[0] + np.arange(frames)) / ramp); done[0] += frames
                    out[:] = np.clip(buf[idx] * r * 10 ** (level / 20), -1, 1)[:, None]      # same sound on every output channel
                return cb
            stream, room["out"] = open_out(dev, make_cb)
            room["lvl"] = level; print("Room check: playing pink noise through", room["out"], "at", level, "dB")
        t0 = time.time()
        while time.time() - t0 < ROOM_SECS + 3 and not room["cancel"]:
            m.analyse(); room["left"] = max(0, round(ROOM_SECS + 3 - (time.time() - t0))); time.sleep(0.2)
    except Exception as e:
        room["error"] = str(e)
    finally:
        if stream:
            try: stream.stop(); stream.close()
            except Exception: pass
    if room["error"] or room["cancel"] or m.spectrum_avg is None:
        room.update(state="idle", left=0); return
    if SIM:
        cs = 1000 * 2 ** (np.arange(-14, 13) / 3)
        lv = -40 + np.random.randn(len(cs)) * 0.6; lv[np.argmin(abs(cs - 63))] += 9; lv[np.argmin(abs(cs - 250))] += 7; lv[np.argmin(abs(cs - 125))] -= 10
    else: cs, lv = bands_of(m.spectrum_avg)
    room.update(state="done", left=0, result=room_result(cs, lv))

def room_start(d):
    if room["state"] == "running": raise ValueError("The room check is already running.")
    if pink["on"]: raise ValueError("Pink noise is playing. Stop it first, then start the room check.")
    if not SIM:
        if not m.audio["on"]: raise ValueError("Start listening first, using a measurement microphone placed where the audience sits.")
    level = max(-60.0, min(-15.0, float(d.get("level", -35))))
    print("Room check: requested at", level, "dB")
    threading.Thread(target=room_run, args=(d.get("device"), level), daemon=True).start()
    return {}

def room_stop(d): room["cancel"] = True; return {}

def out_devices(d):
    found = m.sd.query_devices() if m.sd else []
    return {"devices": [(i, x["name"]) for i, x in enumerate(found) if x["max_output_channels"]]}

# ---------- saved sounds ----------
def keys():
    out = [a for s in m.STRIPS for a in m.params(s) + dyn_keys(s)]
    if m.X32: return out        # the X32 beta does not save or restore preamp gain (it depends on how the inputs are routed)
    return out + [f"/headamp/{i:02}/gain" for i in range(1, MICS + 1)]

def save_file(name):
    name = re.sub(r"[^\w -]", "", name or "").strip()
    if not name: raise ValueError("Type a name for this sound.")
    return SAVES / (name + ".json")

def load_file(name):
    p = save_file(name)
    if not p.exists(): raise ValueError("There is no saved sound called " + name)
    return json.loads(p.read_text())

def save(d):
    need_licence("Saved sounds")
    path = save_file(d["name"])
    for a in keys():
        m.send(a)
        if not m.DEMO: time.sleep(m.FAST)
    time.sleep(0.4 if not m.DEMO else 0)
    SAVES.mkdir(exist_ok=True)
    path.write_text(json.dumps({"model": m.MODEL, "notes": d.get("notes", ""), "types": d.get("types", {}),
                                "date": time.strftime("%Y-%m-%d %H:%M"),
                                "mixer": {a: m.state[a] for a in keys() if a in m.state}}, indent=1))
    return {"count": len(json.loads(path.read_text())["mixer"])}

def describe(v, strip):
    """Plain-language list of one strip's settings from a saved sound."""
    base, bands = m.STRIPS[strip]; out = []
    if strip.startswith("ch"):
        n = int(strip[2:]); gk = None if m.X32 else m.headamp(n)
        if gk and gk in v: out.append(f"Gain {v[gk]*72-12:.1f} dB")
        if v.get(base + "/preamp/hpon"): out.append(f"Low cut {20 * 20 ** v.get(base + '/preamp/hpf', 0):.0f} Hz")
    eq_on = v.get(base + "/eq/on", 1)
    for i in range(1, bands + 1):
        p = f"{base}/eq/{i}"; kind = int(v.get(p + "/type", 2)); f = m.x_to_f(v.get(p + "/f", 0.5))
        g = v.get(p + "/g", 0.5) * 30 - 15; q = 10 * (0.3/10) ** v.get(p + "/q", 0.5)
        if kind in (0, 5):
            if (kind == 0 and f > 25) or (kind == 5 and f < 18000): out.append(f"EQ{i}: {TYPE_NAMES[kind]} {f:.0f} Hz")
        elif abs(g) >= 0.5: out.append(f"EQ{i}: {TYPE_NAMES.get(kind, 'Band')} {f:.0f} Hz, {g:+.1f} dB, Q {q:.1f}")
    if out and not eq_on: out.append("(EQ switched off)")
    if strip.startswith("ch"):
        if v.get(base + "/dyn/on"):
            out.append(f"Compressor {v.get(base+'/dyn/thr',0)*60-60:.0f} dB, {RATIOS[max(0, min(11, int(v.get(base+'/dyn/ratio', 3))))]:g}:1")
        if v.get(base + "/gate/on"):
            out.append(f"Gate {v.get(base+'/gate/thr',0)*80-80:.0f} dB, range {v.get(base+'/gate/range',0)*57+3:.0f} dB")
    return out

def view(d):
    need_licence("Saved sounds")
    data = load_file(d["name"]); lines = describe(data["mixer"], d["strip"])
    return {"notes": data["notes"], "types": data["types"], "text": " | ".join(lines) or "Flat EQ, nothing else set"}

def saved(d):
    SAVES.mkdir(exist_ok=True)
    return {"names": sorted(p.stem for p in SAVES.glob("*.json"))}

def compare(d):
    need_licence("Saved sounds")
    a, b = load_file(d["a"]), load_file(d["b"])
    rows = []
    for s, (base, _) in m.STRIPS.items():
        ta, tb = describe(a["mixer"], s), describe(b["mixer"], s)
        if ta != tb:
            name = a["mixer"].get(base + "/config/name") or b["mixer"].get(base + "/config/name") or s
            rows.append({"strip": s, "name": name, "a": " | ".join(ta) or "Flat", "b": " | ".join(tb) or "Flat"})
    s = d.get("strip") if d.get("strip") in m.STRIPS else "ch01"
    ga = lambda v: (lambda k, dflt: v.get(k, dflt))
    return {"rows": rows, "curves": {"a": r1(eq_curve(s, ga(a["mixer"]))), "b": r1(eq_curve(s, ga(b["mixer"])))},
            "same": not rows}

def apply_saved(d):
    data = load_file(d["name"])
    if data["model"] != m.MODEL and not (m.X32 and data["model"] in m.X32_MODELS):      # an X32 sound loads on an M32 and the other way round
        raise ValueError("That sound was saved on a " + data["model"])
    allowed = set(keys()); only = m.STRIPS[d["only"]][0] + "/" if d.get("only") else None
    count, undo_list = 0, []
    with writing(d):
        for a, v in data["mixer"].items():
            if a not in allowed: continue
            if only and not a.startswith(only): continue
            if "/headamp/" in a and not d.get("gains"): continue
            if not d.get("faders") and "/mix/" in a: continue
            undo_list.append((a, m.state.get(a))); m.send(a, v); count += 1
            if not m.DEMO: time.sleep(m.FAST)
        if undo_list: m.history.append(undo_list)
    return {"count": count, "notes": data["notes"], "types": data["types"]}

def export(d):
    """A one-page summary of a saved sound that can be printed from the browser."""
    need_licence("Saved sounds")
    import html
    data = load_file(d["name"]); v = data["mixer"]; rows = []
    for s, (base, _) in m.STRIPS.items():
        lines = describe(v, s)
        name = v.get(base + "/config/name") or ""
        if lines or name:
            kind = data["types"].get(s, "")
            rows.append(f"<tr><td>{html.escape(s)}</td><td>{html.escape(str(name))}</td><td>{html.escape(kind)}</td><td>{html.escape(' | '.join(lines) or 'Flat')}</td></tr>")
    page = (f"<!doctype html><meta charset=utf-8><title>{html.escape(d['name'])}</title>"
            "<style>body{font:13px system-ui,sans-serif;margin:24px;color:#111}h1{margin:0 0 4px}td,th{border:1px solid #bbb;padding:4px 6px;text-align:left;vertical-align:top}"
            "table{border-collapse:collapse;width:100%;margin-top:12px}@page{size:A4;margin:12mm}</style>"
            f"<h1>{html.escape(d['name'])}</h1><div>{html.escape(data['model'])} - saved {html.escape(data.get('date', ''))}</div>"
            f"<p><b>Notes:</b> {html.escape(data['notes'] or '-')}</p>"
            "<table><tr><th>Strip</th><th>Name</th><th>Type</th><th>Settings</th></tr>" + "".join(rows) + "</table>")
    return {"html": page}

import base64

def mic_pcm(d):
    """Audio from the browser's microphone (16-bit, base64). Feeds the same analysis as a sound card."""
    x = np.frombuffer(base64.b64decode(d["pcm"]), dtype="<i2").astype(np.float64) / 32768
    rate = float(d.get("rate") or m.RATE)
    if abs(rate - m.RATE) > 1:                              # Safari may not give 48 kHz
        n = int(len(x) * m.RATE / rate)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    fresh = not m.audio["on"] or time.time() - istate.get("pcm_t", 0) > 2
    istate["pcm_t"] = time.time()
    if fresh:                                               # a fresh start: forget the last session's audio
        m.audio["buf"] = np.zeros(m.NL); istate["rms"] = []; istate["hits"] = {}; istate["last"] = 0.0; m.reset_state(); clip_clear()
    m.audio["buf"] = np.concatenate((m.audio["buf"], x))[-m.NL:]
    clip_feed(x)
    def dec(key):
        y = np.frombuffer(base64.b64decode(d[key]), dtype="<i2").astype(np.float64) / 32768
        return np.interp(np.linspace(0, len(y) - 1, int(len(y) * m.RATE / rate)), np.arange(len(y)), y) if abs(rate - m.RATE) > 1 else y
    m.audio["L"] = np.concatenate((np.zeros(0) if fresh else m.audio.get("L", np.zeros(0)), x))[-14400:]
    m.audio["R"] = np.concatenate((np.zeros(0) if (fresh or m.audio.get("R") is None) else m.audio["R"], dec("pcm2")))[-14400:] if d.get("pcm2") else None
    try: m.loud.feed(x, dec("pcm2") if d.get("pcm2") else None)
    except Exception: pass
    m.audio["on"] = True
    return {}

def mic_stop(d):
    st = m.audio.get("stream")
    if st:
        try: st.stop(); st.close()
        except Exception: pass
        m.audio["stream"] = None
    m.audio["on"] = False
    m.audio["L"] = np.zeros(0); m.audio["R"] = None
    return {}

def mic_mac(d):
    """Use this computer's own default microphone (for when the phone's browser blocks its microphone)."""
    dev = d.get("device")
    m.start_audio(None if dev is None else int(dev), int(d.get("channel") or 0))
    return {}

# ---------- licence ----------
# Free: listening, levels, problems, waterfall, loudness, SPL log, room check, snapshots, suggestions.
# Needs a licence: Allow changes (apply cuts, set gain, undo), saved sounds, monitor feedback assistant,
# line check, venue presets and the report. A key is bought on Gumroad and checked online once, then remembered.
import datetime, hashlib, os, ssl, urllib.error, urllib.parse, urllib.request
PRODUCT_ID = "PASTE-YOUR-GUMROAD-PRODUCT-ID-HERE"      # Gumroad: product page > Content > licence key section shows the product ID
BUY_URL = ""                                           # the Gumroad product link, once it exists (empty: the buy button opens an email)
BUY_EMAIL = "info@pprecords.co.uk"
PRICE = "4.99"                                         # shown as euros
VERIFY_URL = "https://api.gumroad.com/v2/licenses/verify"
MAX_USES = 5                                           # computers one key may be entered on (3 computers, plus slack for reinstalls)
BETA_CODE = "SOUNDCHECK-BETA-2027"                     # the tester code, works only until BETA_END
BETA_END = datetime.date(2027, 1, 20)
RECHECK_DAYS, GRACE_DAYS = 14, 45                      # check the key again after 14 days; keep working offline for 45 days
# Admin and gift codes. Only a one-way fingerprint (SHA-256) is kept here, never the code itself.
# Make a new code with make_admin_code.py and paste the line it prints. Remove a line to switch that code off in new builds.
ADMIN_CODES = {
    "770f5a808feb859f66440c1936ede40c4fe9d95216f893b7ccef004a3480fd1a": "Admin (Darren Morgan)",
}
def _admin_hash(key):
    return hashlib.sha256(("soundcheck-admin|" + re.sub(r"[^A-Z0-9]", "", str(key).upper())).encode()).hexdigest()
LIC_FILE = SAVES / "licence.json"
LIC = {}
_lic_busy = [False, 0.0]

def _lic_read():
    try: return json.loads(LIC_FILE.read_text())
    except Exception: return {}

def _lic_write(d):
    SAVES.mkdir(exist_ok=True)
    LIC_FILE.write_text(json.dumps(d))

def _post(url, data):
    """POST a form and return (http status, json). Network problems raise OSError."""
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, body, {"User-Agent": "SoundCheck/1.0", "Accept": "application/json"})
    ctx = None
    try:
        import certifi; ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception: pass
    try:
        with urllib.request.urlopen(req, timeout=12, context=ctx) as r: return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read().decode() or "{}")
        except Exception: return e.code, {}

def _check_key(key, count):
    """Ask Gumroad about a key. Returns 'ok', 'bad', 'refunded' or 'many'. Network problems raise OSError."""
    st, j = _post(VERIFY_URL, {"product_id": PRODUCT_ID, "license_key": key, "increment_uses_count": "true" if count else "false"})
    if st >= 500: raise OSError("The licence server had a problem.")
    if not j.get("success"): return "bad"
    p = j.get("purchase") or {}
    if p.get("refunded") or p.get("chargebacked") or (p.get("disputed") and not p.get("dispute_won")): return "refunded"
    if count and int(j.get("uses") or 0) > MAX_USES: return "many"
    return "ok"

def _beta_open(): return datetime.date.today() <= BETA_END

def lic_status():
    if m.DEMO and not m.MIC: return {"mode": "demo", "unlocked": True, "msg": "Demo: everything is open so you can try it.", "buy": BUY_URL, "price": PRICE, "email": BUY_EMAIL}
    d = LIC if LIC else _lic_read()
    out = {"mode": "free", "unlocked": False, "msg": "Free version. Listening, levels, problems and the waterfall are free. Changing the mixer, saved sounds, the monitor assistant, line check, venue presets and the report need a licence.",
           "buy": BUY_URL, "price": PRICE, "email": BUY_EMAIL, "beta_end": BETA_END.strftime("%d %B %Y").lstrip("0")}
    kind = d.get("kind")
    if kind == "beta":
        left = (BETA_END - datetime.date.today()).days
        if left >= 0: out.update(mode="beta", unlocked=True, days_left=left, msg="Beta tester licence. Everything is open until " + out["beta_end"] + " (" + str(left) + " days left).")
        else: out.update(mode="expired", msg="The beta ended on " + out["beta_end"] + ". Thank you for testing. The full app is on sale now.")
    elif kind == "admin" and d.get("h") in ADMIN_CODES:
        out.update(mode="admin", unlocked=True, msg="Admin licence: " + ADMIN_CODES[d["h"]] + ". Everything is open and it never expires.")
    elif kind == "paid":
        age = (time.time() - float(d.get("checked", 0))) / 86400
        if age < GRACE_DAYS:
            out.update(mode="paid", unlocked=True, msg="Licensed. Thank you for buying Sound Check.")
            if age > RECHECK_DAYS: _lic_recheck()
        else: out.update(mode="free", msg="Sound Check needs to check your licence online. Connect this computer to the internet for a moment, then press Unlock.")
    return out

def _lic_recheck():
    """Check a bought key again in the background. A refunded key stops working; no internet changes nothing."""
    if _lic_busy[0] or time.time() - _lic_busy[1] < 3600: return
    _lic_busy[0] = True; _lic_busy[1] = time.time()
    def go():
        try:
            d = LIC or _lic_read()
            try: r = _check_key(d.get("key", ""), False)
            except OSError: return
            if r == "ok": d["checked"] = time.time(); LIC.update(d); _lic_write(d)
            elif r in ("bad", "refunded"): LIC.clear(); _lic_write({})
        finally: _lic_busy[0] = False
    threading.Thread(target=go, daemon=True).start()

def need_licence(what):
    if not lic_status()["unlocked"]:
        raise ValueError(what + " needs a Sound Check licence. Press Licence at the top to unlock it.")

def licence_api(d): return lic_status()

def licence_set(d):
    key = re.sub(r"\s+", "", str(d.get("key") or ""))
    if not key: raise ValueError("Paste your licence key first.")
    if key.upper() == BETA_CODE:
        if not _beta_open(): raise ValueError("The beta ended on " + BETA_END.strftime("%d %B %Y").lstrip("0") + ".")
        LIC.clear(); LIC.update(kind="beta", key=BETA_CODE, checked=time.time()); _lic_write(dict(LIC)); return lic_status()
    h = _admin_hash(key)
    if h in ADMIN_CODES:
        LIC.clear(); LIC.update(kind="admin", h=h, checked=time.time()); _lic_write(dict(LIC)); return lic_status()
    if PRODUCT_ID.startswith("PASTE"):
        raise ValueError("Buying is not open yet in this version. If you are a tester, use the tester code from your START-HERE file.")
    try: r = _check_key(key, True)
    except (OSError, ValueError):
        raise ValueError("Could not reach the licence server. Check this computer is online and try again.")
    if r == "bad": raise ValueError("That key was not recognised. Copy it exactly from your purchase email.")
    if r == "refunded": raise ValueError("That purchase was refunded, so the key no longer works.")
    if r == "many": raise ValueError("This key has been used on too many computers. Email " + BUY_EMAIL + " and we will sort it out.")
    LIC.clear(); LIC.update(kind="paid", key=key, checked=time.time()); _lic_write(dict(LIC)); return lic_status()

def licence_clear(d):
    LIC.clear(); _lic_write({}); return lic_status()

LIC.update(_lic_read())
APP_REV = "R22"
def ping(d): return {"app": "soundcheck", "rev": APP_REV}
def quit_app(d):
    print("Quit pressed in the page. Goodbye.")
    threading.Timer(0.6, lambda: os._exit(0)).start()      # lets the page get its answer first
    return {}
m.LOOPBACK_ONLY.update({"/api/licenceset", "/api/licenceclear", "/api/quit"})     # only the computer itself may change the licence
m.LOOPBACK_ONLY.update({"/api/clipsave", "/api/clipopen", "/api/clipkeep", "/api/clipgrab", "/api/clipdrop"})   # only the computer itself may keep sound, write files or open folders

_old_end_headers = m.Handler.end_headers
def _end_headers_nocache(self):
    self.send_header("Cache-Control", "no-store")      # stops Safari showing an old copy of the page
    _old_end_headers(self)
m.Handler.end_headers = _end_headers_nocache

# ---------- R19: save what Sound Check heard, so it can be tested on real recordings ----------
# R20: this is the person's choice twice over. Nothing is kept at all until they tick the box (it is off every time Sound Check starts),
# and nothing is written to a file until they have pressed Save the last 30 seconds and then chosen Save it.
import sys, subprocess, wave
CLIP_SECS = 30
CLIP_HOLD_SECS = 600            # a clip waiting for Save it or Don't save is thrown away after 10 minutes
CLIPS = SAVES / "clips"
clip = {"buf": np.zeros(0, dtype=np.float32), "lock": threading.Lock(), "on": False, "held": None}
CLIP_KINDS = {"saving": "Just saving this sound", "right": "Sound Check was right",
              "false_alarm": "False alarm: Sound Check warned about something that was not a problem",
              "missed": "Sound Check missed a problem"}

def clip_feed(x):
    """While the box is ticked, keep the last 30 seconds that were heard (mono, in the computer's memory only). Otherwise keep nothing."""
    if not clip["on"]: return
    x = np.asarray(x, dtype=np.float32).ravel()
    with clip["lock"]:
        if clip["on"]: clip["buf"] = np.concatenate((clip["buf"], x))[-int(CLIP_SECS * m.RATE):]

def clip_clear():
    with clip["lock"]: clip["buf"] = np.zeros(0, dtype=np.float32)

class _SDTap:
    """Wraps sounddevice so every block of audio is also copied into the clip buffer. Nothing else changes."""
    def __init__(self, sd): self._sd = sd
    def __getattr__(self, k): return getattr(self._sd, k)
    def InputStream(self, *a, **kw):
        cb = kw.get("callback")
        if cb is not None:
            def tapped(data, frames, t, status):
                cb(data, frames, t, status)
                try: clip_feed(m.audio["buf"][-frames:])
                except Exception: pass
            kw["callback"] = tapped
        clip_clear()
        return self._sd.InputStream(*a, **kw)

if m.sd is not None and not isinstance(m.sd, _SDTap): m.sd = _SDTap(m.sd)

def _clip_expire():
    """Call with the lock held. A clip nobody chose to save is dropped after CLIP_HOLD_SECS."""
    h = clip["held"]
    if h is not None and time.time() - h["at"] > CLIP_HOLD_SECS: clip["held"] = None

def clip_status(d=None):
    """What the 30-second memory is doing right now. Any device may ask. The answer never holds sound, a folder or a file name."""
    with clip["lock"]:
        _clip_expire(); h = clip["held"]
        return {"on": clip["on"], "have": round(len(clip["buf"]) / m.RATE, 1), "held": round(len(h["x"]) / m.RATE, 1) if h else 0.0}

def clip_keep(d):
    """Switch the 30-second memory on or off. It is off every time Sound Check starts. Switching it off throws away everything that was kept."""
    want = bool(d.get("on"))
    if want and SIM and not m.audio["on"]:
        raise ValueError("The demo has no real sound to keep. Connect your mixer, or use Microphone only, to keep a clip.")
    with clip["lock"]:
        clip["on"] = want
        if not want: clip["buf"] = np.zeros(0, dtype=np.float32); clip["held"] = None
    return clip_status()

def clip_grab(d):
    """Step 1 of saving: copy what has been kept and hold the copy in memory, ready for Save it or Don't save. Nothing is written to a file here."""
    if not clip["on"]:
        raise ValueError('Sound Check is not keeping any sound. Tick "Keep the last 30 seconds" first, play for at least 3 seconds, then press Save the last 30 seconds.')
    with clip["lock"]: x = clip["buf"].copy()
    if len(x) < 3 * m.RATE:
        raise ValueError("There is not enough sound kept yet. Press Check this channel (or Listen), play for at least 3 seconds, then try again.")
    strip = d.get("strip") if d.get("strip") in m.STRIPS else ""
    target = d.get("target") if d.get("target") in m.TARGETS else ""
    flagged = issue_list()
    with clip["lock"]: clip["held"] = {"x": x, "at": time.time(), "strip": strip, "target": target, "flagged": flagged}
    peak = float(np.max(np.abs(x)))
    return {"secs": round(len(x) / m.RATE, 1), "peak": round(20 * float(np.log10(max(peak, 1e-6))), 1), "flagged": [e["title"] for e in flagged]}

def clip_save(d):
    """Step 2, only after the person chose Save it: write the held copy as a 16-bit mono WAV file, with a small text file saying what Sound Check thought."""
    with clip["lock"]:
        _clip_expire(); h = clip["held"]
    if h is None:
        raise ValueError("There is no clip waiting to be saved. Press Save the last 30 seconds first, then choose Save it.")
    x, strip, target, flagged = h["x"], h["strip"], h["target"], h["flagged"]
    kind = d.get("kind") if d.get("kind") in CLIP_KINDS else "saving"
    note = re.sub(r"\s+", " ", str(d.get("note") or "")).strip()[:600]
    CLIPS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M%S"); name = "clip-" + stamp; n = 1
    while (CLIPS / (name + ".wav")).exists(): n += 1; name = f"clip-{stamp}-{n}"
    wav, txt = CLIPS / (name + ".wav"), CLIPS / (name + ".txt")
    pcm = np.round(np.clip(x, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(int(m.RATE)); w.writeframes(pcm.tobytes())
    secs = round(len(x) / m.RATE, 1)
    meta = {"app": "Sound Check", "revision": APP_REV, "saved": time.strftime("%Y-%m-%d %H:%M:%S"), "file": wav.name,
            "seconds": secs, "rate": int(m.RATE), "bits": 16, "channels": 1, "kind": kind, "note": note,
            "strip": strip, "source": target, "mode": "microphone" if m.MIC else "mixer", "model": m.MODEL, "flagged": flagged}
    human = ["Sound Check test clip", "File: " + wav.name, "Saved: " + meta["saved"] + " (this computer's clock)",
             f"Length: {secs} seconds, mono, {int(m.RATE)} Hz, 16-bit", "Sound Check revision: " + APP_REV,
             "What happened: " + CLIP_KINDS[kind], "Your note: " + (note or "(none)"),
             "Channel and source: " + ((strip + ", " + target) if strip else "(not given)"),
             "", "What Sound Check had flagged since the problems list was last cleared:"]
    human += [f"  +{e['t']} s  {e['title']} (lasted {e['secs']} s, {'still happening' if e['now'] else 'stopped'})" for e in flagged] or ["  Nothing."]
    txt.write_text("\n".join(human) + "\n\n--- for the test tool: please leave this part as it is ---\n" + json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    with clip["lock"]:
        if clip["held"] is h: clip["held"] = None
    return {"name": wav.name, "folder": str(CLIPS), "secs": secs}

def clip_drop(d):
    """The person chose Don't save. The held copy is thrown away. Nothing was ever written to a file."""
    with clip["lock"]: clip["held"] = None
    return clip_status()

def clip_open(d):
    """Open the folder of saved clips in Finder, Explorer or the file manager. The folder is fixed; nothing else can be opened."""
    CLIPS.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "darwin": subprocess.Popen(["open", str(CLIPS)])
        elif hasattr(os, "startfile"): os.startfile(str(CLIPS))
        else: subprocess.Popen(["xdg-open", str(CLIPS)])
    except Exception:
        raise ValueError("Could not open the folder. It is here: " + str(CLIPS))
    return {"folder": str(CLIPS)}

def dev_channels(d):
    """How many inputs each audio device has, so the guided soundcheck knows whether it can listen to each channel on its own input."""
    try:
        found = m.sd.query_devices() if m.sd else []
        return {"channels": {str(i): int(x["max_input_channels"]) for i, x in enumerate(found) if x["max_input_channels"]}}
    except Exception:
        return {"channels": {}}

m.EXTRA.update({
    "/api/ping": ping, "/api/quit": quit_app, "/api/beeptest": beep_test, "/api/pinkon": pink_on, "/api/pinkoff": pink_off, "/api/licence": licence_api, "/api/licenceset": licence_set, "/api/licenceclear": licence_clear,
    "/api/pcm": mic_pcm, "/api/cal": cal_set, "/api/avgtime": avg_time, "/api/liveresp": live_response, "/api/issuesclear": issues_clear, "/api/micstop": mic_stop, "/api/micmac": mic_mac,
    "/api/live": live, "/api/preview": preview, "/api/ringmode": ringmode, "/api/gain": gain_check,
    "/api/gainset": gain_set, "/api/applycuts": apply_cuts, "/api/undo2": undo, "/api/undoall": undo_all, "/api/actlog": act_log,
    "/api/inspect": inspect, "/api/noise": noise_check, "/api/roomstart": room_start, "/api/roomstop": room_stop,
    "/api/outdevs": out_devices, "/api/save": save, "/api/view": view, "/api/saved": saved,
    "/api/compare": compare, "/api/applysaved": apply_saved, "/api/export": export,
    "/api/clipsave": clip_save, "/api/clipopen": clip_open, "/api/devchans": dev_channels,
    "/api/clipstate": clip_status, "/api/clipkeep": clip_keep, "/api/clipgrab": clip_grab, "/api/clipdrop": clip_drop})

m.PAGE = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name=apple-mobile-web-app-capable content=yes><meta name=mobile-web-app-capable content=yes><meta name=apple-mobile-web-app-title content="Sound Check"><meta name=apple-mobile-web-app-status-bar-style content=black-translucent><meta name=theme-color content="#161b20">
<title>Sound Check</title><link rel="icon" type="image/png" sizes="64x64" href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAURklEQVR4Xs1bbcwdxXV+Znfve1+/r23AGHCNDSYmlIKhpFEIsSKiBBGaFPGjKSiQlChpVbVVv5L8iqhamqhVqlZFon+SqG3SpmpEmgSVNoEEQpo2oq3ahvARSsAYgz/AYPDr9/Pu3Z2Z6jlnZu/c3bWBFgXGvtp3P+7MnnOe85wzZ+YavIJ26zceHxb5/C7n3Ml5Vvj0qzN5PnVuslkX7zsPD9Rymns/9ZzLeQ+oa73ffCfX/uNlV9bGucl3q/bztjZ2mC1W5eKjN1934fjlimVO9ODNn39ydtPpg5uWVssry3J8AYD5qrYZMoM8y2CMQWb0aEwGGAPe88hUKuk+gwOvGVB2Hl1QAY8UiR/5G4CjtryB5bPOwzkHfss53nNyn3qQ6/JMOHodZbbIXF5gYf1w8MBpJ89+65kDo1v+/LfeWB5PzuMq4I9v3/fJpaWVXzvw/MpmvlCW58hzFTzPqYNwpCIyFdRTETxmqgARmueex3AuwhoQHiIAz52eOytQaYQUJXgV2kYFWKcKCEfeVyXokYphp85aFDlw7ta5Z7ZsWn/LJ9+/40/6lNBRwJ99ef+6FYzufOLphXeMrUOe5chyFTanEkyGjIrIcxS5QZblioBMLQ2TwTs9UlCiIlp9Yn1FQfxEBIhgohAK7lHzKChQi1siIVWAoMFKR95ZfRZUhIW3QTFwWDfIsGvHxnuwYe6aW67bvpYqYkoBN//joTn74uL9jx04dl5GeDeCT6xdCBIy0PKiFEFABvDjiIII/wB9ngsC9GMF/lRAEDa6gFg4XlPBiYBGYCrAATZYW46ijCCodKAKEdREBYT7xjhcdM7JD86eOn9ZqoQi1YY9uvyNH+0/dp74bp6LFeUD/VApci5C8z4tnyvsae14TThAuQFynf6vf7OPyAHSn6dQXodg94QDtZQJFGQsKsMbB8iHfakS6XJKNXxPK88ozzT0A1j921qPB/YuXPwm+H8CcEWUm8NK+72/2XPTnv1H38ExRTA5UAj9kAOQDWCyApkpVHAzgEcOnxWTe1m4J/dzmLyAMQV4Xe/peZ4NAPYj9wZyjB8+52WM+EzoS57h3wXAo7w+n+E7hnvSf94YTQ2oMjkL/PDJY+/67b94/KNTCrj5yz+ceXFx9TdGlQ9WVShH4ZHrgDKoQDyH93xJap4g4j2e5/LiVJQqi4Lxb36f10M/WQ7Hl5e+9BP7l++L8OE7cj6Q6+yfz8kzfAc5ZjAotB8h34DYBLkNko3B6tjj8NHVj//mrY8PqQRRTzme+djBI6tbIplpp6p11TThFoT3OqgOoJbyAv1ohWDVIIhGgcAD4udQSNNfyfrB3+M1uS4hQyNLRIwoMipHlKZI0HcM7+P1HVWZifv64F9BOU8fWjvTzNpfbRSwsFBdZR1JK9UgrRR8PkLKU+tEByEW/pZOgyKCVZzPAmFFBtcj/VAZPUSAcI0coKFu8nzzN78jOQIFUpeLaNJ3UWUoCqloZlYBpXJPjSdhOhBN5QyeX6jeTQUICZZlfbH4PbXm1erKSBSOcNfrhJi6Ba3O42QwIkZSvxjL0wQnJjo8SvxXJEwSoWj15FpUUitcCprkvay+ohAzCVASjaRRdIqhKKMcimTNLZbX7Fvk9q989r8Gawv56NiqyzS05cgLxnjGf5JVhqxg6Cvknj5D4iLB8VyjgbQ0w2P+1s70EmFSBenfqoRd2zK8783kDuAfvl/jvj22kzNI1OBwki9YOMZ9HmsNgWQ772pJhjSRqjVJ4nl4dvOGwp213c4WG3DqzoX6aMYw1fiTxPBMmEDIkEAJ0BISEqhTo7lYMkourxVS2kZ4ZnYx4zsOKqJiTpozuP7SAf70zlJc6HeuGmLfEYenX2B4myAnTic0HBKtoRnP/5I66/XwpRjseFOuOZSVy8ajU3YUtqrnnI3ZmoGRpCWwswhdiE8Tas7nyIQHcrlG/+xr8rIB6hP4hzQ3UULIWpt5wPZNGR7cb3HFhQU2zhr8254a555usO/5hDcCWkTXYfg49wgZgBzlnxgrnvN5zitUPmaZ2draXGZzQUeSOShxkDkbUpS0VonEidVNQmgJcVkluvSjpBcEIKEln0maq9efPGxx0fYcdz80xm3/XuJt5+Z49CDTWu2jiRyCcj2PHyUB5aTI9g37SxSInK8RgX2UyF0xrnJnA+RD+gMThOcXMzK6J9hVeA7EwaPbt1tjlV5XmPj6FDEGVDy/5PFX/1Li16+cZfKI2/5jjKeO0I+n5w3ad+CBBgXRiFQCZwBEAI80KFNmkqfORqkkulhtvS+YMmuaypcj22vcVh8i1KmQ4PecpgbYN1lo0EB0hnS2nwrJ1mb99D67rQ1w/zMW/3N3KQo4eoypr4dnqSCJEAnfTvggWiIgITjhhAsYf0QuCspplUGde194U9AbJOZLJKH1aXlObOI0l9c4ZXVq+Sh0HwpSy0c/7fBBmAqnEyFrgHomw+W7h7jhYo0Ctz9S4/Z715AxQxXGD/WDqPSEgiIi4kRAeUF9XlxCjMuBOTmgkT1cNXAFYVDX/LoSn6SoGWFPsoyFjgyu7he+jYC20PE8FjwmodFjftYIFJdGHi43sBsyXH3BAKNA1ledX+CuH+QYrVTKAXz3JNxPFNDnDiRpnUhpmKTQnDlSETqDFBdgh1bqUqGywygg1ic75nCBSV/K8mlL/TLNBWJI5B9Xv2WI9++WdBx/+70SX/vBGIN1mbhB3RTTgPmTMiwfMEKEnAz2Wb9B/xQfsMVQSO6SSosWS4TX9FvFYlVSuaIhyapyaoozz1DMEDdUIKVKOGExLSFAlgl+ekeBqgYe3FfLHH84MPj5tw6bl7j2bUPc8VAlKFlLhBfjmFAgofv1KqDP+gEpIlcsx2k6zYRJXdphFfOuGC9pSUpIJjNhkAxW6nsZTGD81N/bBNhYoMc3P3bNPC7ZoWWH7zw8xmfuWsW6uVAHCJCmcudngEV4rLZSCyqFSqMRaIzoUu3WJEetd2hKctEFqJCgmHKxRFHZka8tp6xAQaKQpIickSnsguXZXo4bpDDctCHDrrOKBtK7z5/B5765St8T30+b5A4eWG1dr8LsUUJvvNeCelv4VEmanQb/l7mI/s2xqrpUDlDNGrE6RWaRk9dE84ngHcu3K4qtFxu0/Fm8MmOiRN6ZiK/uqdXetgLkpfm2MitKvpNGgHDStX5sE6srAhja9V5R2RnPtFCCoE6fUDudcUeL98K/LXwbeozrkuF1LU2PowJStAsCXFcBMi0OCUODgDQNbpQ+6a1DhpELAvxjCi4KGJcyeYqya3NawxdnEL0wHE4mfansqSLaAzN0pozOZnkNAEP7tAtw1oYOB4i/Ss18goAu2ycJUTsSNOMQ1Yps6c+zDAAU5bjkKo4KrYBXhXBm1cCfaIgFSH3t4wBgMl4odtYtQen/eabxX1q4fzwXkMpwKApIFJhKfkIX0QVaY00hJU7OxLg61ynLkRZEmtIUtc1ImMA/SirqicIfD/+tF6przrralgZs5lG3XIPnvS4gCAiZYPKdib93od92x0bPTX1C4zTFKapae1DuZ9BNUt5AC132D99OGuP9JW+Ywaj0eOTpSixFDugKSgRMk6AYIUCzTYJxkSSNAn3htrXk2LG+okGtr7mNLmUUIAew3iHlDaabraSnx/fbAOD5p37xFFx6nmZ2t313BZ+7cylMi6cRQEGIgHYYlCmv9xi1EBOjQOSBFOWNv/dgv58nov9rHoIxSZC1IC3DihYzkh/9P6wNCDr6CDAhgW2bC1yyc4hxEPa9b53DZ76+KP7edoGqdrIg0skDQtWo4zKBA6IbtOF9IuETipkoJCkyusz5IstnvOOoUhWxWgmOyU8SAdRNtLURMCzyKaiT5AyTjdp2Ba2tTnzalibzeoeqhZi4AswJjRoqrQT1MOLU/WlX0Hs6Dj+UXXNUV6tDhILilOYaZQTFJIiOirDWdl68thS+K6gWLLvkqDM2ztCmXUZXkLkAGhZBe5g+DQ190E/1RMPoOiKDcU4OGMlcwIQNDKyaxNY31VUETAdBW+eSsqbN1RVcNT2zE117Vmu1IpO2uJrbVoDWz2vOTnDlz8xj3TDDXf+5jNWyOzE4nt+3BpKKsSh0VGsY5AXJBUnuXJSM0Jmy9kTothWsLVC1CqRx1hUrSLGJpcMiSDqOp2JkSbylSFnptfiDD2zGey7bKDevefsGfOTTT0313Z8fTPel0A4KkDITEYBSEwPmp2EXR4OAVOievmKzrusCrq7B1aaOQLaGy7MuYnR9vONKjBqZqXH5mzZgXOmIbzxzFts259j3jG78SImwL0ROI4AuQOHpawEBssmABRFvpzK8VKtRF1ddejJ++edOw7EVi0//3SHsOTCSxQbO99PmuZ2B11sWlWoMs8SOr/dzAGdAjEqsTZbJGMOBcsMrEl7hrosnooAMxWhxEX64LpSVedA31grhpFGzp24c4BM3bkORGfzEacAnPngmPvyHPxISHLcUQEuz0tQW1NkK1uYdDhBk9JCgboCoG+s3qLNW+oqtLz/obaE/A4tycSlwAHdcBfLTtfXWMlsIgdtOWwdrWRnWrredsU4ISizdsqiyNitAbQQS6t1MUMnOdlxG4ra1U9Zno8KUyYGztsxi43yOh/euhJWqEzSJKOQ8RXvh3bJxWC/roEKEjSK6COC2lLXE0rpxieGuqwBe4zaVNquLpYmMNtkFcuwoMpBgF2G6F+iD79mKj19/tkSme7//Ij56y6Mdkp6GclgfZGRxy6bghjpjrUYAWissorRJj/og7EYT1IV8oobvyQNkcbJHUF3M7AmP7KfPBWRPUBcBomBX4/p3b8Wa7Ar0uOzCU3DOliGeOLhyXAgIAYZIQAotOCn2A04GtOamG9akAtDhAGZx5XiiGl3moq8TutMqU0uzHNa67irJ++MKb+PDYfNTBzHyXlRAt3+x4qDASmKU9XOc7LQIKWEKzTjptjUwLmMeUIkCDDd78oWlNNZtFHQtGUwrK/0cIHG9x6dF+zJTnO6fCZIgoB01uKzta5TJuGwRAWul7ueKjRkox+4nQEYOIoBj6TOaCPFL3IAREyHZDtOvgCkXkNmVIiBOhCYWVZLq+DrnAj3TYZkNoicP4CTNuU7/ug3OYmXcVoBe71eA+r8qQJ8pxrbi8ocWCDJdVuaeurC/YqrRBUaJcmX+JJsS+6MAM7huaksLdBEgzFx1n2eKDFt1ooCmszVWKyBLiZkhqtcFwlxYxqe8FQxng4KA4AKyBO6YeHCXVhcCta2nEMD6nsb1qpMI2bqCdYNOWGIffGFdkp80W1Wwo3GXA0YlXNVVAI1BJayMPIpi8q62Cv7dbg38+b2gAO6EAQdgiYbrIBIFNBxwc0S7PXv4GPfWyBYatv0HFgRSR44sYmVUY0gyBXD4+UXUVYUXX1jG0lqFdcOBXD96dAVrqyOUawYLSyNsmJ+V60vLIxx9cRmD2RyG8a7QfoxzKA+8gGp1hKcPLWLL6ToXKMc1Dh85JmM//tQCztq2Sa7XlcXBw3q9qwDdRkPNKw9YmFENc/ruz+70xu/RTVLck6fbzKb2/iTt/J/cisvf/lNYXS1x17cewJEXluTuzp1n4J2XX4hyVOOb334Azz13TK6fffZpeNc7d8HWDnd/+0EcOnRUrm/fdiquuOIi+fueex7C/mdfQD4/i5ldZyO/mJtVDewjT6C8fy/s8ghnbN6An73yEgyHBe79zsPYs/ewfHfz5g24+qpLMDs3xD9/9xE8+tihHuHDknioBagCuNEnO9ecvvvWndb7Pbr1ldDX/XVxj2DaenjxhK0vkrRbk8uzc27AmhnAzyoC/KiGI/0LZE881olfJFg/FEI0F3BM6c8tmAzkZEXmrMbBkKKpANnWqjlBbP+fd2j6aM+lk6ZZagWshTHFcmGl9f/cNI+QzqMCwmSoxACFH60YnzPsafyPuyzlRWWBYMIFL1UOP651T9BOoI9XpzWCqwLUDWhKB1+NTZGbcuxt2Pcr20+ZDuYwGTcfRlfQ/PjVQcCrI9fLao3AYUUlTLllKuwdclOPi6NvuODgSY89YmU7uGw31/2Csk9IFECFxL223YLoa2rdl2KgKQUE68fVEWftwnkXHBRn23DRTc+YPN8St5fphuPwG6ApFLxSGnytmiY9kwpwPJfMTeHv6kNLD/7RmSERGn0PGP6CckDYUNTstuZuUTtRyuteCYmwcRU0kp9kvOoO3pf/SvOoAqrqDgyyoADuBOVOkYiAuBd4gojXrxJCuiu7Uid+L+dxZTWSoS3vaBSwsnXTl9YfOvL7yIc7w4xIoSIzIuWA+IuwBiWvOyT0CR8gL6wf77PKXD65Ojj8FSqgcer5Hb/0IczMfSH+7kdrAqnV9W/dSBF/jPB64YSJcLJfMIS5Bu66ST/strZAtXrjypN/+cUpBbCtO+dDt5nBxuvCrojwo6eoBEnVghLCteb4GrZG2AT2Dfw1uZOcRsIvd50ufmlt71/fEN946ldja/lzN85W/ixTrLtM9tiF3/3JmkFDkCRFzpfiz1TiyumPGw3R0oH0wpR+AvVQ45Pf7Ya5gF29b5Qd+XBqru5bX3jtzOzy4PPI527QHy5FoEx+fTVBAj0l5gg/LkUkgjfCxxXRdAtJhH1Y+bIrXy0HCx/AnjunfkZ7XLPNbn3fR3wx+F1TzJ+jZBhgLxbniNEdgoLkmfBp/n41W1vwsKQ/JTxfIeUAD1ev7s1s+anRwa99oe9tXgK3bx7MnrH1Rj8zfC9MvhvIN/N3NNxOO0FG/G2RjB4iR6qIDtW8ghby5sjiU0rgJodgZblOj5X5Sw3YI/D2PjNe+/ro8LNfBP67VVGctFfouNfmw+3LO7z3810pklVVkTlZZp5yutZz7SY/PO5psoCZtu5zxpiVcv/6fcDfH6co2G3/C0+UKzG15HzEAAAAAElFTkSuQmCC"><meta name=author content="Darren Morgan"><meta name=copyright content="Copyright 2026 Darren Morgan, PP Records UK. All rights reserved."><meta name=application-name content="Sound Check 1.0 (build 1)"><style>
:root{--bg:#161b20;--panel:#1f262c;--panel2:#2a333a;--line:#38434b;--ink:#edf1f2;--mut:#93a1ab;--teal:#5fc6b8;--hot:#ff6b5e;--amber:#ffb454;--vio:#b79cff;--tape:#e9dfa8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.4 system-ui,-apple-system,sans-serif;-webkit-text-size-adjust:100%}
button,select,input{font:inherit;font-size:14px;min-height:34px;padding:5px 10px;border-radius:6px;border:1px solid var(--line);background:var(--panel2);color:var(--ink);cursor:pointer;touch-action:manipulation}
button:hover,select:hover{border-color:#5a6a75}input[type=text],input[type=number]{cursor:text}
input[type=checkbox]{min-height:0;width:18px;height:18px;padding:0;vertical-align:middle;accent-color:var(--teal)}
button.pri{background:var(--teal);color:#0d1517;border-color:var(--teal);font-weight:600}
.hot{background:var(--hot);color:#111;border-color:var(--hot)}.on{background:#285650;border-color:var(--teal)}
.mute{color:var(--mut);font-size:13px}.ok{color:var(--teal)}.warn{color:var(--amber)}
#top{position:sticky;top:0;z-index:5;display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding:10px 14px;padding-top:max(10px,env(safe-area-inset-top));padding-left:max(14px,env(safe-area-inset-left));padding-right:max(14px,env(safe-area-inset-right));background:rgba(22,27,32,.94);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
#top b{font-size:17px;letter-spacing:.2px}#dot{font-size:12px;color:var(--mut)}#dot:before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:currentColor;margin-right:6px}
.sp{flex:1}.sw{display:flex;align-items:center;gap:6px;font-size:14px;cursor:pointer;padding:4px 8px;border:1px solid var(--line);border-radius:6px;background:var(--panel2)}
main{padding:14px;padding-left:max(14px,env(safe-area-inset-left));padding-right:max(14px,env(safe-area-inset-right));padding-bottom:max(30px,env(safe-area-inset-bottom))}
#msg{color:var(--tape);min-height:1.4em;margin:0 0 8px}#bad{display:none;background:#7a2a24;padding:8px 12px;border-radius:8px;margin-bottom:10px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:14px}
.panel h3,details.panel summary{margin:0 0 8px;font-size:13px;font-weight:700;letter-spacing:.8px;text-transform:uppercase;color:var(--mut)}
details.panel summary{cursor:pointer;margin:0;list-style:none}details.panel summary:before{content:"\25B8  "}details[open].panel summary:before{content:"\25BE  "}details[open].panel summary{margin-bottom:8px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}
.hbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}.seg button{border:0;border-radius:0;border-right:1px solid var(--line)}.seg button:last-child{border-right:0}
.ctl{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--mut)}
#pk{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--tape);font-weight:600}
.stage{position:relative}
canvas{display:block;width:100%;background:#10151a;border-radius:8px}
#cv{height:clamp(320px,58vh,720px);cursor:crosshair;touch-action:pan-y}#cv2{height:170px;margin-top:10px}
#place{min-height:1.3em;margin-top:6px;font-variant-numeric:tabular-nums;color:var(--ink);font-size:13px}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--mut);margin-top:4px}.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:5px;vertical-align:middle}
#bandrow{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:4px 10px 4px 5px;border:1px solid #6b6a4d;border-radius:99px;background:#2b2c22;font-size:13px;font-variant-numeric:tabular-nums}
.chip i{display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;background:var(--tape);color:#222;font:700 12px system-ui}
.chip.off{border-color:var(--line);background:transparent;color:var(--mut)}.chip.off i{background:transparent;border:1px solid #55626b;color:var(--mut)}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:14px;align-items:start}
#lvg{display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));gap:8px}
#lvg div{background:var(--panel2);border-radius:8px;padding:8px 10px}#lvg b{display:block;font-size:24px;font-variant-numeric:tabular-nums}#lvg span{font-size:11px;color:var(--mut)}
#lvg div.big{border:1px solid var(--line)}#lvg div.over{outline:2px solid #ff6b5e}#lvg div.over b{color:#ff6b5e}
#limbar{height:8px;border-radius:4px;background:var(--panel2);margin-top:8px;overflow:hidden}#limbar i{display:block;height:100%;width:0;background:#5fc6b8}
.cgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px 14px;margin-top:6px}.cgrid label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--mut)}
#alertBar{position:sticky;top:0;z-index:6;background:#3a1c19;border:1px solid #ff6b5e;color:#ffd9d4;padding:10px 14px;border-radius:10px;margin-bottom:12px;display:flex;gap:10px;align-items:flex-start;flex-wrap:wrap}
#alertBar[hidden]{display:none}#alertBar span{flex:1;min-width:220px}
.ntab td,.ntab th{font-size:12px}.tag2{display:inline-block;padding:1px 6px;border-radius:6px;background:var(--panel2);font-size:11px;margin-left:4px}
.row2{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:6px 0}
#meters{display:flex;flex-wrap:wrap;gap:3px;flex:1;min-width:200px;align-content:flex-start}.lvrow{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}#lrWrapX{width:200px;text-align:center}#lrCv{width:200px;height:230px;display:block;background:#07090a;border:1px solid #1d2428;border-radius:6px}
.mt{background:#07090a;border:1px solid #1d2428;border-radius:5px;padding:5px 2px;font-size:11px;overflow:hidden;white-space:nowrap;width:35px;display:flex;flex-direction:column;align-items:center}
.mt span:nth-child(2){order:1;height:15px;font-variant-numeric:tabular-nums;color:#c9d3d9}.mt i{order:2}.mt span:nth-child(1){order:3;font-size:10px;color:#8a98a2}.mt span:nth-child(3){display:none}
.mt i{--led:linear-gradient(to top,#25d85a 0,#25d85a 70%,#ffb21e 70%,#ffb21e 87%,#ff3b30 87%,#ff3b30 100%);--seg:repeating-linear-gradient(to top,#000 0,#000 calc(var(--sp) - 1px),transparent calc(var(--sp) - 1px),transparent var(--sp));position:relative;display:block;width:16px;height:calc(var(--nseg)*var(--sp));background:#000;margin:3px 0;overflow:hidden}
.mt i:before{content:"";position:absolute;inset:0;background:var(--led);opacity:.17;-webkit-mask-image:var(--seg);mask-image:var(--seg)}
.mt u{position:absolute;left:0;width:100%;height:calc(var(--sp) - 1px);background:#e8fff0;display:none}.mt.lr>span:first-child{color:#e6edf1;font-weight:700}.mt b{position:absolute;left:0;bottom:0;display:block;width:100%;height:0;overflow:hidden}
.mt b:before{content:"";position:absolute;left:0;bottom:0;width:100%;height:calc(var(--nseg)*var(--sp));background:var(--led);-webkit-mask-image:var(--seg);mask-image:var(--seg)}
.mt.clip{outline:2px solid var(--hot)}.mt .cl{color:var(--hot);font-weight:700}
.card{background:var(--panel2);border-radius:8px;padding:9px 12px;margin:6px 0}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}
.tag{display:inline-block;padding:1px 7px;border-radius:4px;font-size:11px;font-weight:700;margin-right:8px;color:#111}
.tag.cut{background:var(--vio)}.tag.boost{background:var(--teal)}.tag.hpf{background:var(--tape)}
body.miconly #chs,body.miconly #srcNote,body.miconly .sw:not(#alertLbl):not(#splBeepLbl):not(#keepLbl):not(#clipOnLbl),body.miconly #bUndo,body.miconly #cv2,body.miconly #eqHead,body.miconly #chkPanel,body.miconly #eqNote,body.miconly .row:has([onclick=gain\(\)]),body.miconly #meters .mt:nth-child(n+4),body.miconly #bandrow,body.miconly [onclick^="ch.selectedIndex"]{display:none!important}
#bMic.on{background:#c0392b;border-color:#c0392b;color:#fff}
#chs{flex-basis:100%;display:flex;gap:6px;overflow-x:auto;padding:2px 0 4px;scrollbar-width:thin;-webkit-overflow-scrolling:touch}
#chs button{flex:0 0 auto;display:flex;align-items:center;gap:7px;white-space:nowrap;padding:5px 12px 5px 6px}
#chs button .num{display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;padding:0 4px;border-radius:11px;background:#3a4650;font:700 12px system-ui;color:#dfe7ec}
#chs button.sel{background:var(--teal);color:#0d1517;border-color:var(--teal);font-weight:600}#chs button.sel .num{background:#0d1517;color:var(--teal)}
#chs button.clip{outline:2px solid var(--hot)}#chs .gap{flex:0 0 10px}#srcNote{flex-basis:100%;margin-top:-4px}#srcNote:empty{display:none}
@media (pointer:coarse){button,select,input{font-size:16px;min-height:44px}input[type=checkbox]{min-height:0}}
@media (max-width:700px){main{padding:10px}.panel{padding:10px}#cv{height:clamp(280px,46vh,520px)}.card button{width:100%;margin-top:6px}td,th{padding:4px 3px}#top{position:static;gap:6px}#top select,#top input,#top button{min-height:40px;font-size:15px}.hbar{gap:6px}#pk{margin-left:0;width:100%}}

/* ===== redesign ===== */
:root{--sp:5px;--nseg:30;--good:#25d85a;--topbg:rgba(22,27,32,.94)}
html[data-theme=light]{--bg:#eef1f3;--panel:#fff;--panel2:#e8ecef;--line:#cdd5db;--ink:#15202a;--mut:#56646f;--teal:#17917f;--tape:#7a6a10;--hot:#d93a2e;--amber:#b86e00;--topbg:rgba(255,255,255,.94);--good:#168a3a}
html[data-theme=light] canvas{filter:invert(1) hue-rotate(180deg)}
html[data-theme=night]{filter:grayscale(1) sepia(1) saturate(6) hue-rotate(-50deg) brightness(.8)}
[hidden]{display:none!important}
body{font-variant-numeric:tabular-nums}
.panel{border-radius:10px;padding:14px 16px;margin-bottom:12px}
button,select,input{border-radius:8px}
#top{background:var(--topbg);gap:8px 10px;padding-top:max(8px,env(safe-area-inset-top));padding-bottom:8px}
#top .brand{display:inline-flex;align-items:center;gap:7px}#top .brand b{font-size:16px}#top>button,#top .sw{white-space:nowrap}#bTheme{order:99}
#dot{display:inline-flex;align-items:center}
#demoPill{font-size:11px;font-weight:700;letter-spacing:.6px;padding:3px 9px;border-radius:99px;background:var(--tape);color:#222}
.mini{min-height:28px;padding:2px 9px;font-size:12px}h3 .mini{margin-left:8px;text-transform:none;letter-spacing:0;font-weight:400}
#allowLbl{gap:7px;padding:5px 10px}#allowLbl #allowIc{font-size:15px}
#writeBadge{font-size:10px;letter-spacing:.8px;background:var(--amber);color:#201400;padding:2px 7px;border-radius:99px}
body.writeon #top{box-shadow:inset 0 -3px 0 var(--amber)}body.writeon #allowLbl{border-color:var(--amber);background:rgba(255,180,84,.14)}
#dot{color:var(--mut)}
details.pop{position:relative}details.pop>summary{list-style:none;cursor:pointer;min-height:34px;padding:5px 12px;border:1px solid var(--line);border-radius:8px;background:var(--panel2);display:inline-flex;align-items:center;white-space:nowrap}
details.pop>summary::-webkit-details-marker{display:none}details.pop[open]>summary{border-color:var(--teal)}
details.pop .popbox{position:absolute;z-index:9;top:calc(100% + 6px);left:0;min-width:250px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:10px;box-shadow:0 12px 32px rgba(0,0,0,.45)}
details.pop .popbox .ctl{justify-content:space-between}#shareMenu .popbox{max-height:calc(100vh - 90px);overflow:auto}
#app{display:block;padding:12px;padding-left:max(12px,env(safe-area-inset-left));padding-right:max(12px,env(safe-area-inset-right))}
#app>main{padding:0;min-width:0}#colR{min-width:0}
#colL{margin-bottom:10px}#colL .lh{display:none;font-size:12px;font-weight:700;letter-spacing:.8px;text-transform:uppercase;color:var(--mut);margin-bottom:6px}
#colL>button{margin-bottom:6px}#lblShape{margin-top:8px}#lblShape select{max-width:150px}
#chs{flex-basis:auto}
.steps{margin:8px 0 10px;padding:0;list-style:none;display:grid;gap:6px}.steps li{display:flex;gap:10px;align-items:center;font-size:14px}.steps i{flex:0 0 22px;height:22px;border-radius:50%;background:var(--teal);color:#0d1517;font:700 12px system-ui;display:inline-flex;align-items:center;justify-content:center}
#lvPanel{padding:10px 14px}#lvg div{display:flex;flex-direction:column;justify-content:space-between}#lvPanel h3{display:none}#lvg b{font-size:20px}#lvg div{padding:4px 10px}#lvg span{font-size:11px}#lvPanel #calNote{font-size:12px;margin-bottom:4px}#lvPanel .row{margin:6px 0 0}#micSel{max-width:140px}
#specPanel .hbar{gap:8px;margin-bottom:12px}
.ic{display:flex;gap:12px;align-items:flex-start;background:var(--panel2);border-radius:10px;border-left:5px solid var(--amber);padding:10px 12px;margin:8px 0}
.ic.bad{border-left-color:var(--hot)}.ic.soft{border-left-color:#8795a0}.ic.off{opacity:.6;border-left-color:#55626b}
.ib{font-size:19px;font-weight:700;min-width:84px;line-height:1.15}.ic.bad .ib{color:var(--hot)}
.ibody{flex:1;min-width:0;font-size:13px}.ic.warn .ibody div:not(.mute),.ic.bad .ibody div:not(.mute),.ic.soft .ibody div:not(.mute){color:var(--ink)}.ibody b{font-size:14px}.ibody button{margin-top:8px}
.ig h4{margin:12px 0 0;font-size:12px;letter-spacing:.8px;text-transform:uppercase;color:var(--mut)}
.dock{margin:0;border-radius:10px 10px 0 0;padding:8px 14px 10px}.dock>.mute{display:none}.dock h3{margin:0 0 6px}.dock #meters{flex-wrap:nowrap;overflow-x:auto;padding-bottom:4px}.dock.shut #meters,.dock.shut>.mute{display:none}.dock.shut{padding-bottom:6px}.dock.shut h3{margin:0}
#tabs{display:none}
body.gfull #colL,body.gfull #colR,body.gfull #lvPanel,body.gfull #guide,body.gfull #lrPanel,body.gfull #tabs,body.gfull #limBanner{display:none!important}body.gfull #specPanel #cv{height:calc(100vh - 130px)!important}
#bFull.on{background:var(--teal);color:#0d1517}#bFull{font-size:15px;padding:2px 11px}.stage #pk{position:absolute;top:6px;left:62px;z-index:2;font-size:11px;font-weight:600;color:#ffe08a;background:rgba(0,0,0,.5);padding:2px 8px;border-radius:5px;pointer-events:none}
.shrcode{font:700 30px ui-monospace,Menlo,monospace;letter-spacing:5px;color:#8ff0d6;margin:2px 0 4px;user-select:all}.shr code{font-size:15px;color:var(--ink);user-select:all}

#rtabs{display:none}
#lblMic:has(#micSel[hidden]){display:none}
.badge{display:inline-flex;align-items:center;justify-content:center;min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:var(--hot);color:#fff;font:700 11px system-ui;margin-left:5px}
@media (min-width:1000px){
:root{--sp:4px;--nseg:18}
html,body{height:100%}
body{display:flex;flex-direction:column;height:100vh;height:100dvh;overflow:hidden}
#top{position:static;flex:none}
#app{flex:1;min-height:0;display:grid;grid-template-columns:158px minmax(0,1fr) 340px;gap:12px;padding:12px;align-items:stretch}
#colL,#colR,#app>main{min-height:0;margin:0}
#colL{overflow-y:auto;position:static;max-height:none;padding-right:4px}
#colL .lh{display:block}#chs{flex-direction:column;overflow:visible;padding:0}#chs button{width:100%}
#app>main{display:flex;flex-direction:column;overflow-y:auto;overflow-x:hidden}
#specPanel{flex:1 1 auto;min-height:260px;display:flex;flex-direction:column;margin-bottom:0}
#specPanel .stage{flex:1;min-height:180px}
#specPanel #cv{position:absolute;left:0;top:0;width:100%;height:100%}
body.gfull #app{grid-template-columns:minmax(0,1fr)}
#colR{display:flex;flex-direction:column;overflow:hidden}
#rtabs{display:flex;gap:4px;flex:none;margin-bottom:10px;background:var(--panel2);padding:4px;border-radius:10px;border:1px solid var(--line)}
#rtabs button{flex:1;padding:0 4px;font-size:13px;border:0;background:transparent;min-height:34px;border-radius:7px;font-weight:600;color:var(--mut)}
#rtabs button.sel{background:var(--teal);color:#0d1517}
#rbody{flex:1;min-height:0;overflow-y:auto;padding-right:2px}
#colR [data-g]{display:none}
body[data-rtab=prob] #colR [data-g=prob],
body[data-rtab=tune] #colR [data-g=tune],
body[data-rtab=fb] #colR [data-g=fb],
body[data-rtab=levels] #colR [data-g=levels],
body[data-rtab=show] #colR [data-g=show],
body[data-rtab=more] #colR [data-g=more] {display:block}
.dock{position:static;margin:0 12px 12px;border-radius:10px;flex:none;box-shadow:none}

#guide{padding:12px 14px}
#lvPanel{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 10px;align-items:center;padding:8px 12px;margin-bottom:10px}
#lvPanel #calNote{grid-column:1/-1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:0;font-size:10.5px}
@media (max-height:800px){#lvPanel #calNote{display:none}#specPanel .legend{display:none}#lvg div{padding:2px 8px}#lvPanel{padding:6px 10px;margin-bottom:8px}#app{padding:8px;gap:8px}#colL .lh{display:none}}
#lvg{grid-template-columns:repeat(5,minmax(0,1fr))!important}#lvPanel>.row button{padding:4px 10px;font-size:12px;white-space:normal;line-height:1.15;max-width:96px}#specPanel .hbar{gap:6px}#specPanel .hbar button,#specPanel .hbar summary{padding:4px 9px;font-size:13px;min-height:32px}#lvg span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block}#lvg div{min-height:0}#lvg b,#lvg .big b{font-size:18px;display:inline;margin-top:0}#lvg div{height:auto!important}
#lvPanel #calNote{grid-row:1}#lvPanel #lvg{grid-column:1;grid-row:2}#lvPanel>.row{grid-column:2;grid-row:2;margin:0;display:flex;flex-direction:column;align-items:stretch;gap:2px}#lvPanel>.row .mute{display:none}
#lvPanel #limbar,#lvPanel #limTxt{grid-column:1/-1}
#lvg div{padding:3px 9px}#lvg span{font-size:9px}#lvg b,#lvg .big b{font-size:19px}
:root{--sp:4px;--nseg:24}
.dock{display:flex;gap:14px;align-items:center;padding:8px 14px}.dock h3{flex:none;flex-direction:column;align-items:flex-start;gap:6px;margin:0}.dock h3 .mini{margin:0}.dock #meters{flex:1;min-width:0}
.dock.shut #meters{display:none}
}
@media (max-width:999px){
:root{--sp:5px;--nseg:30}
body{padding-bottom:calc(68px + env(safe-area-inset-bottom))}
#tabs{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:20;background:var(--topbg);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);border-top:1px solid var(--line);padding:6px 6px calc(6px + env(safe-area-inset-bottom));gap:4px}
#tabs button{flex:1;min-width:0;min-height:46px;padding:2px 1px;border-radius:10px;font-weight:600;font-size:11.5px;letter-spacing:-.1px}#tabs button.sel{background:var(--teal);color:#0d1517;border-color:var(--teal)}
body[data-tab=live] [data-g]:not([data-g=live]),
body[data-tab=prob] [data-g]:not([data-g=prob]),
body[data-tab=tune] [data-g]:not([data-g=tune]),
body[data-tab=fb] [data-g]:not([data-g=fb]),
body[data-tab=levels] [data-g]:not([data-g=levels]),
body[data-tab=show] [data-g]:not([data-g=show]),
body[data-tab=more] [data-g]:not([data-g=more]){display:none!important}
#specPanel .stage #cv{height:clamp(320px,56vh,760px)}.stage #pk{left:50px}
#app>main{display:flex;flex-direction:column}#specPanel{order:1}#lvPanel{order:2}#guide{order:0}
#colL>button{display:none}#colL .lh{display:none}#srcNote{font-size:11px}#lblShape{margin-top:0}
#lblMic:has(#micSel[hidden]){display:none}
.dock{margin:0;border-radius:10px}.dock>.mute{display:block}.dock #meters{flex-wrap:wrap;overflow:visible}#bDock{display:none}
#top{position:static}
}
@media (max-width:700px){#app{padding:10px}#top{gap:6px}#top .sp{display:none}#top>button.pri{flex:1 1 50%}#top .sw,#top details.pop>summary,#top .mini{min-height:36px}#top .sw{padding:3px 9px}#allowLbl{margin-left:0}#srcNote{display:none}#guide{order:3}}
/* ===== look: depth, accents, LCD readouts ===== */
body{background:radial-gradient(1100px 520px at 18% -12%,rgba(95,198,184,.09),transparent 60%),radial-gradient(900px 500px at 100% 0,rgba(120,140,255,.05),transparent 55%),var(--bg);background-attachment:fixed}
.panel{background:linear-gradient(180deg,rgba(255,255,255,.035),rgba(255,255,255,0) 46px),var(--panel);border:1px solid var(--line);box-shadow:0 1px 0 rgba(255,255,255,.045) inset,0 8px 22px rgba(0,0,0,.22)}
h3{display:flex;align-items:center;font-size:12px;letter-spacing:1.2px}
h3:before{content:"";width:3px;height:12px;border-radius:2px;background:var(--teal);margin-right:9px;box-shadow:0 0 8px rgba(95,198,184,.6)}
#top{background:linear-gradient(180deg,rgba(255,255,255,.05),rgba(255,255,255,0)),var(--topbg);border-bottom:1px solid var(--line)}
#lvg div{background:linear-gradient(180deg,#080d10,#0e171b);border:1px solid #1b2a31;border-radius:8px;box-shadow:inset 0 1px 14px rgba(0,0,0,.6),0 1px 0 rgba(255,255,255,.04)}
#lvg b{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;color:#8ff0d6;text-shadow:0 0 10px rgba(95,198,184,.45);letter-spacing:.4px}
#lvg span{text-transform:uppercase;letter-spacing:.7px;font-size:10px;color:#7f93a0}
#lvg .big b{font-size:24px}
#lv1:after,#lv2:after,#lv3:after,#lv4:after,#lv5:after{content:" dB";font-size:11px;color:#6d8c88;text-shadow:none}
#lv1:empty:after,#lv5:empty:after{content:""}
#chs button{border-radius:8px;background:linear-gradient(180deg,rgba(255,255,255,.05),rgba(255,255,255,0)),var(--panel2);border:1px solid var(--line);border-left:3px solid #3a4650}
#chs button.sel{background:linear-gradient(180deg,rgba(255,255,255,.18),rgba(255,255,255,0)),var(--teal);border-left-color:#fff;box-shadow:0 0 14px rgba(95,198,184,.35)}
#specPanel .stage{border-radius:8px;overflow:hidden;border:1px solid #1b262c;background:#080c0f}
.seg{border-radius:8px;overflow:hidden}
button.pri{background:linear-gradient(180deg,#74d6c8,#4db3a5);border-color:#3b9a8d}
button{transition:background .12s,box-shadow .12s}
button:active{transform:translateY(1px)}


/* ===== professional tools: waterfall, loudness, SPL log, line check, venues, stage ===== */
.mixonly{}body.miconly .mixonly{display:none!important}.micshow{}body:not(.miconly) .micshow{display:none!important}
.lg{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.lg div{background:linear-gradient(180deg,#080d10,#0e171b);border:1px solid #1b2a31;border-radius:8px;padding:6px 10px;box-shadow:inset 0 1px 14px rgba(0,0,0,.6)}
.lg span{display:block;font-size:10px;letter-spacing:.7px;text-transform:uppercase;color:#7f93a0}
.lg b{display:block;font:700 22px ui-monospace,"SF Mono",Menlo,Consolas,monospace;color:#8ff0d6;text-shadow:0 0 10px rgba(95,198,184,.45)}
.lg b.u:after{content:attr(data-u);font-size:11px;color:#6d8c88;margin-left:4px;text-shadow:none}.lg b.nv:after{content:""}.lg b.hot{color:var(--hot);text-shadow:0 0 10px rgba(255,107,94,.5)}
.corr{display:flex;align-items:center;gap:10px;margin-top:10px;font-size:12px;color:var(--mut)}
#corrBar{position:relative;flex:1;height:12px;border-radius:6px;background:linear-gradient(90deg,#ff3b30 0,#ff3b30 20%,#ffb21e 20%,#ffb21e 50%,#25d85a 50%,#25d85a 100%);opacity:.8}
#corrBar:after{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:#fff;opacity:.7}
#corrDot{position:absolute;top:-3px;width:6px;height:18px;margin-left:-3px;border-radius:3px;background:#fff;box-shadow:0 0 6px rgba(0,0,0,.8);left:50%}
#corrV{min-width:3.4em;text-align:right;color:var(--ink);font:600 13px ui-monospace,Menlo,monospace}
#splCv{height:150px;margin-top:8px}
.sg{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin-top:8px}.sg div{background:var(--panel2);border-radius:8px;padding:5px 9px;font-size:11px;color:var(--mut)}.sg b{display:block;font-size:15px;color:var(--ink)}
.sg div.over b{color:var(--hot)}
#limBanner{background:#4a1612;border:2px solid var(--hot);color:#ffd9d4;padding:10px 14px;border-radius:10px;margin-bottom:12px;font-weight:700;letter-spacing:.3px;animation:pulse 1.2s infinite}
@keyframes pulse{50%{box-shadow:0 0 18px rgba(255,107,94,.6)}}
.lcard{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:12px;margin:8px 0}
#lcTitle{font:700 20px system-ui;line-height:1.15}#lcTitle small{display:block;font-size:11px;letter-spacing:1px;color:var(--mut);text-transform:uppercase;font-weight:600}
#lcBar{position:relative;height:14px;border-radius:7px;background:#07090a;border:1px solid #1d2428;margin:10px 0 6px;overflow:hidden}
#lcBar i{position:absolute;left:0;top:0;bottom:0;width:0;background:linear-gradient(90deg,#25d85a 0,#25d85a 70%,#ffb21e 70%,#ffb21e 87%,#ff3b30 87%);transition:width .06s}
#lcBar u{position:absolute;top:0;bottom:0;width:2px;background:#fff;left:0}
#lcMsg{min-height:1.3em;font-size:13px}#lcMsg.ok{color:var(--good)}
#lcNote{width:100%;margin:6px 0}
.lcb{display:grid;grid-template-columns:1fr 1fr 2fr 2fr;gap:6px}.lcb button{min-height:42px}
button.okb{background:linear-gradient(180deg,#34e06a,#1fb84d);border-color:#17923c;color:#04210e;font-weight:700}
button.flb{background:linear-gradient(180deg,#ff7b6e,#e0463a);border-color:#b8342a;color:#fff;font-weight:700}
#lcList{margin-top:8px;max-height:260px;overflow:auto}
.lcr{display:flex;gap:8px;align-items:center;padding:4px 6px;border-bottom:1px solid var(--line);font-size:13px;cursor:pointer}.lcr:hover{background:var(--panel2)}.lcr.cur{outline:2px solid var(--teal);outline-offset:-2px}
.lcr .n{flex:0 0 26px;font-weight:700;color:var(--mut)}.lcr .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.lcr .p{flex:0 0 auto;color:var(--mut);font-size:11px}
.st{flex:0 0 auto;font-size:10px;font-weight:700;letter-spacing:.5px;padding:2px 7px;border-radius:99px;background:#3a4650;color:#dfe7ec}.st.ok{background:#1f8f45;color:#fff}.st.fault{background:var(--hot);color:#fff}.st.skip{background:#55626b}
#actList{max-height:230px;overflow:auto;font-size:12px}#actList div{padding:3px 0;border-bottom:1px solid var(--line);color:var(--ink)}#actList span{color:var(--mut);margin-right:8px;font-variant-numeric:tabular-nums}#actList em{color:var(--amber);font-style:normal;font-size:10px;margin-left:6px}
#keysBox{position:fixed;inset:0;z-index:60;background:rgba(0,0,0,.66);display:flex;align-items:center;justify-content:center;padding:20px}
#keysBox .kb{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 22px;max-width:560px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.6)}
#keysBox h3{margin-top:0}#keysBox .kg{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:14px;align-items:center}
kbd{font:600 12px ui-monospace,Menlo,monospace;background:var(--panel2);border:1px solid var(--line);border-bottom-width:2px;border-radius:6px;padding:2px 7px;color:var(--ink)}
#bStage.on{background:var(--amber);color:#201400;border-color:var(--amber)}
body.big button,body.big select,body.big input:not([type=checkbox]),body.big #top .sw,body.big details.pop>summary{min-height:46px!important;font-size:16px}body.big #specPanel .hbar button,body.big #specPanel .hbar summary{padding:6px 12px}
body.big #chs button{min-height:50px}body.big #rtabs button,body.big #tabs button{min-height:46px;font-size:14px}
@media (min-width:1000px){
body.stage #rtabs,body.stage #guide,body.stage #splPanel,body.stage #specPanel .legend,body.stage #calNote,body.stage #inMenu,body.stage #shareMenu,body.stage #bBandMode,body.stage #place{display:none!important}
body.stage #colR [data-g]:not([data-g=prob]):not([data-g=levels]){display:none!important}body.stage #colR [data-g=prob],body.stage #colR [data-g=levels]{display:block}
body.stage #issPanel>.row,body.stage #issPanel>.row2{display:none}
body.stage #lvg b,body.stage #lvg .big b{font-size:36px}body.stage #lvg span{font-size:12px}
body.stage{font-size:17px}body.stage .ic .ib{font-size:24px}body.stage #chs button{min-height:50px;font-size:16px}
body.stage #app{grid-template-columns:190px minmax(0,1fr) 340px}
}
body.stage #alertBar{font-size:17px}
body.gfull #loudPanel,body.gfull #splPanel{display:none!important}
@media (pointer:coarse){#bKeys{display:none}}
@media (max-width:430px){#tabs button{font-size:10.5px}}
.lkbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:var(--panel2);border:1px solid var(--amber);border-radius:8px;padding:8px 10px;margin:0 0 10px;color:var(--amber);font-size:14px}
.panel.lk>*:not(.lkbar){opacity:.38;pointer-events:none;user-select:none}
#licMenu .popbox{min-width:320px;max-width:430px}#licKey{flex:1;min-width:12em;font-family:ui-monospace,Menlo,Consolas,monospace}
#licBuy{color:#0d1517;background:var(--teal);border-radius:6px;padding:7px 12px;text-decoration:none;font-weight:600;display:inline-block}
body.licfree #licSum{border-color:var(--amber);color:var(--amber)}
/* R19: guided soundcheck, Simple view, test clips */
#bWiz{background:#285650;border-color:var(--teal);font-weight:600}
#wiz{max-width:880px;width:100%;margin:0 auto 14px;background:var(--panel);border:1px solid var(--teal);border-radius:12px;padding:12px 16px;flex:none}
#wiz[hidden]{display:none!important}
body.miconly #bWiz,body.miconly #bWiz2,body.miconly #wiz{display:none!important}
.wzhead{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}.wzhead h3{margin:0}
.wzp{margin:6px 0 10px;line-height:1.5}
.wzq{font-weight:600;margin:12px 0 6px}
.wzchips{display:flex;flex-wrap:wrap;gap:6px}
.wzchip{display:inline-flex;align-items:center;gap:7px;min-height:38px;padding:4px 12px}
.wzchip .num{display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;padding:0 4px;border-radius:11px;background:#3a4650;font:700 12px system-ui;color:#dfe7ec}
.wzchip.on{background:var(--teal);color:#0d1517;border-color:var(--teal);font-weight:600}.wzchip.on .num{background:#0d1517;color:var(--teal)}
.wzck{display:flex;gap:8px;align-items:flex-start;margin:10px 0;cursor:pointer;line-height:1.4}.wzck input{flex:none;margin-top:2px}
.wzbar{height:8px;border-radius:99px;background:var(--panel2);overflow:hidden;margin:6px 0}.wzbar i{display:block;height:100%;width:0;background:var(--teal);border-radius:99px}
.wzch{margin:2px 0 10px;font-size:26px;font-weight:700}
.wzbig{font-size:34px;font-weight:700;margin:14px 0 6px;color:var(--teal)}
.wzfix{background:var(--panel2);border-left:3px solid var(--teal);border-radius:6px;padding:8px 12px;margin:8px 0}
.wzdet{margin:8px 0}.wzdet summary{cursor:pointer;color:var(--mut);margin-bottom:4px}
.wzres{margin:4px 0 8px}
.wzsum{width:100%;border-collapse:collapse;margin:8px 0}.wzsum td{padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}.wzsum td:first-child{white-space:nowrap;font-weight:600}.wzsum td:last-child{color:var(--mut);font-size:13px}
.st.chg{background:var(--amber);color:#111}
#wiz .card.ok{border-left:3px solid var(--teal)}#wiz .card.warn{border-left:3px solid var(--amber)}
body.wizon #colL,body.wizon #colR,body.wizon #tabs,body.wizon #guide,body.wizon #lvPanel,body.wizon #lrPanel,body.wizon #loudPanel,body.wizon #splPanel,body.wizon #limBanner,body.wizon #place,body.wizon #specPanel .legend,body.wizon #specPanel .hbar{display:none!important}
body.wizon #app{grid-template-columns:minmax(0,1fr)}
body.wizon #specPanel{flex:none;min-height:0}body.wizon #specPanel .stage{flex:none;height:190px;min-height:190px}
body.wizon #app>main{padding-bottom:14px}
body.wizon #bWiz{background:var(--teal);color:#0d1517}
.bigbtn{min-height:46px;padding:8px 18px;font-size:16px}
#clipMsg{margin-top:6px}
#clipPanel .ctl{flex-wrap:wrap}#clipKind{max-width:100%;min-width:0}#clipAsk{margin:8px 0}
/* Simple view: the soundcheck, the graph, the levels and the problems. Nothing else. */
body.simple #rtabs,body.simple #bStage,body.simple #bKeys,body.simple #shareMenu,body.simple #place,body.simple #specPanel .legend,body.simple #specPanel .hbar,body.simple #lvPanel #calNote{display:none!important}
body.simple #colR [data-g]:not([data-g=prob]){display:none!important}
@media (min-width:1000px){body.simple #colR [data-g=prob]{display:block!important}}
body.simple #issPanel>.row,body.simple #issPanel>.row2{display:none}
body.simple #tabs button:not([data-k=live]):not([data-k=prob]){display:none}
body.simple #bSimple{background:#285650;border-color:var(--teal)}
</style>
<div id=rcBox hidden style="position:fixed;left:50%;top:64px;transform:translateX(-50%);z-index:95;background:#1f252a;border:2px solid #5fc6b8;border-radius:12px;padding:12px 16px;width:min(580px,94vw);box-shadow:0 8px 30px #000b;font:15px/1.4 system-ui;color:#e6ecef"><div style="display:flex;justify-content:space-between;gap:12px;align-items:center"><b>Room check <span style="font-weight:400;color:#8d9aa3">(page R20)</span></b><span><button id=rcStop class=mini onclick="api('roomstop',{}).catch(()=>{})">Stop</button> <button class=mini onclick="rcShut=true;rcBox.hidden=true">Close</button></span></div><div id=rcStat style="font-size:18px;margin:8px 0">Starting...</div><div id=rcLog style="font-size:12px;color:#9fb0b8"></div></div>
<div id=top><span class=brand><svg class=logo width=22 height=22 viewBox="0 0 24 24" aria-hidden=true><path d="M12 2l-5 7h3l-4 6h4l-3 5h10l-3-5h4l-4-6h3z" fill="#5fc6b8"/><rect x=11 y=19 width=2 height=3 fill="#8a6d4b"/></svg><b>Sound Check</b></span><span id=dot>connecting</span><span id=demoPill hidden></span>
<select id=ch hidden></select><span class=sp></span>
<button class=pri onclick=check()>Check this channel (10 s)</button><button id=bWiz onclick=wizOpen() title="Walks you through the soundcheck, one channel at a time">Guided soundcheck</button><button id=bMic onclick=micToggle() title="Use this device's microphone instead of the mixer, for a quick sound check">&#127908; Listen</button><span id=micLvl class=mute></span>
<details id=licMenu class=pop><summary id=licSum>Licence &#9662;</summary><div class=popbox><div id=licBody class=mute></div><div class=row id=licRow><input type=text id=licKey placeholder="Paste your licence key" autocomplete=off autocapitalize=off autocorrect=off spellcheck=false><button class=pri onclick=licGo()>Unlock</button></div><div id=licMsg class=mute></div><div class=row><a id=licBuy target=_blank rel=noopener>Buy Sound Check</a><button id=licOff onclick=licRemove() class=mini>Remove from this computer</button></div></div></details>
<button id=bQuit class=mini hidden onclick=quitApp() title="Closes Sound Check completely">Quit</button><details id=shareMenu class=pop hidden><summary>Share &#9662;</summary><div class=popbox style="min-width:340px;max-width:420px"><label class=sw><input type=checkbox id=shareOn> Show on an iPad, iPhone or Android device</label><div id=shareBody class=mute></div></div></details>
<details id=inMenu class=pop><summary>Input &#9662;</summary><div class=popbox><label class=ctl id=lblDev>Audio device <select id=dev title="Audio input"></select></label><span id=lblInp><label class=ctl>Input <input id=inp type=number min=1 value=1 style=width:4em></label></span><label class=ctl id=lblMic>Microphone <select id=micSel title="Microphone in this browser: the built-in one, or a USB mic you plug in" hidden></select></label><span class=mute id=inNote>Used by Check this channel and by Listen on this computer.</span></div></details>
<button id=bUndo onclick=undo() style="display:none">Undo</button><label class=sw id=allowLbl title="Off: this app only reads from the mixer. On: it can change the mixer."><span id=allowIc>&#128274;</span><input type=checkbox id=allow onchange="licGate();sync()"> <span>Allow changes</span><b id=writeBadge hidden>CHANGES ON</b></label><button id=bSimple class=mini onclick=simpleToggle() title="Simple view: only what you need for a soundcheck. Press again for everything.">Simple view</button><button id=bStage class=mini title="Stage mode (G): big readouts, only the essentials" aria-label="Stage mode">Stage</button><button id=bKeys class=mini title="Keyboard shortcuts (H)" aria-label="Keyboard shortcuts">?</button><button id=bTheme class=mini title="Theme: dark, light or night (red)" aria-label=Theme><svg width=16 height=16 viewBox="0 0 16 16"><circle cx=8 cy=8 r=6.5 fill=none stroke=currentColor stroke-width=1.5 /><path d="M8 1.5a6.5 6.5 0 0 0 0 13z" fill=currentColor /></svg></button></div>
<div id=app><aside id=colL><div class=lh>Channels</div><button onclick="ch.selectedIndex=(ch.selectedIndex+1)%ch.length;pick()">Next channel &rsaquo;</button><div id=chs></div><div id=srcNote class=mute></div><label class=ctl id=lblShape>This channel is <select id=shape title="What this channel is. Chosen from the channel name; change it if it is wrong."><option value=vocal>Lead vocal<option value=backing>Backing vocal<option value=speech>Speech<option value=kick>Kick drum<option value=snare>Snare<option value=toms>Toms<option value=hihat>Hi-hat<option value=overheads>Overheads<option value=percussion>Percussion<option value=bass>Bass<option value=guitar>Electric guitar<option value=acoustic>Acoustic guitar<option value=keys>Keys<option value=piano>Piano<option value=organ>Organ<option value=synth>Synth<option value=accordion>Accordion<option value=strings>Strings<option value=violin>Violin<option value=cello>Cello<option value=banjo>Banjo / mandolin<option value=brass>Brass<option value=trumpet>Trumpet<option value=sax>Saxophone<option value=woodwind>Flute / clarinet<option value=harmonica>Harmonica<option value=choir>Choir<option value=room>Room / ambient mic<option value=track>Backing track / playback<option value=fx>FX return<option value=full>Full mix</select></label></aside>
<main>
<div id=limBanner hidden></div><div id=alertBar hidden></div><div id=bad></div><div id=msg></div>
<section class=panel id=wiz hidden></section>
<section class=panel id=guide data-g=live><b>Getting started</b><ol class=steps><li><i>1</i>Connect, or press Listen to use this device's microphone<li><i>2</i>Pick a channel<li><i>3</i>Press Check this channel and play for 10 seconds</ol><div class=mute style="margin:2px 0 8px">Or let Sound Check take you through every channel, one at a time.</div><button id=bWiz2 class=pri onclick=wizOpen()>Guided soundcheck</button> <button onclick=guideHide()>Got it</button></section>
<section class=panel id=lvPanel data-g=live><h3>Sound level</h3>
<div id=calNote class=mute style="margin-bottom:6px"></div>
<div id=lvg><div class=big><span id=lvT1>Level now</span><b id=lv1>--</b></div><div><span id=lvT2>Average since reset</span><b id=lv2>--</b></div><div><span id=lvT3>Last 15 minutes (A)</span><b id=lv3>--</b></div><div><span id=lvT4>Loudest (A, fast)</span><b id=lv4>--</b></div><div><span id=lvT5>Peak</span><b id=lv5>--</b></div></div>
<div id=limbar hidden><i></i></div><div id=limTxt class=mute style="margin-top:4px"></div>
<div class=row style="margin-top:8px"><button onclick=levelReset()>Restart the average</button><span class=mute id=lvSecs></span></div></section>
<section class=panel id=specPanel data-g=live>
<div class=hbar><div class=seg><button id=bLine class=on onclick="mode='line';sync()">Line</button><button id=bBars onclick="mode='bars';sync()">1/3 oct bars</button><button id=bCurve onclick="mode='curve';sync()">1/3 oct curve</button><button id=bWf onclick="mode='wf';sync()" title="Waterfall: frequency across, time downwards (4)">Waterfall</button></div><button id=bPeak onclick="peakOn=!peakOn;peak=[];sync()">Peak hold</button><button id=bFreeze onclick="frozen=!frozen;sync()">Freeze</button><button id=bBandMode onclick="bandMode=!bandMode;sync()" title="Shows where each instrument lives on the graph">Band mode</button><details id=dispMenu class=pop><summary>Display &#9662;</summary><div class=popbox><label class=ctl>Smoothing <select id=sm onchange="smoothOct=+this.value;draw()"><option value=0>Off<option value=0.0833 selected>1/12 oct<option value=0.1667>1/6 oct<option value=0.3333>1/3 oct</select></label><label class=ctl>Show <select id=srs onchange="series=this.value;draw()"><option value=live>Live<option value=avg>Average<option value=both>Both</select></label><label class=ctl title="How loud each frequency counts. A is closest to human hearing. C is flatter. Z is no weighting.">Weighting <select id=wts onchange="wt=this.value;saveCal();draw();levelShow(lastLive)"><option value=Z>Z (flat)<option value=A>A<option value=C>C</select></label><label class=ctl>Range <select id=scl onchange="scaleSel=this.value;draw()"><option value=100>0 to -100 dB<option value=80>0 to -80 dB<option value=60>0 to -60 dB<option value=auto>Auto fit</select></label><label class=ctl>Waterfall time <select id=wfs onchange="wfSpan=+this.value;wfDirty=true;uiSave();draw()"><option value=30 selected>30 seconds<option value=60>1 minute<option value=120>2 minutes</select></label><label class=ctl title="How the level meters move. PPM is quick to rise and slow to fall. VU is slow and smooth.">Meters <select id=mtMode onchange="meterMode(this.value)"><option value=raw>As sent<option value=ppm>PPM<option value=vu>VU</select></label><label class=ctl>Controls <select id=bigSel onchange="bigSet(this.value=='1')"><option value=0>Normal<option value=1>Large</select></label><label class=sw id=keepLbl title="Stops this device from dimming or locking its screen while Sound Check is open"><input type=checkbox id=keepOn onchange="keepAwake(this.checked)"> Keep screen on</label></div></details><button id=bFull class=mini title="Make the graph full size (Esc to go back)">&#10530;</button></div>
<div class=stage><canvas id=cv></canvas></div>
<div id=place class=mute>Move over the graph, or touch it, to read a frequency and level.</div>
<div class=legend><span><i style="background:repeating-linear-gradient(90deg,#d7dee4 0 3px,transparent 3px 8px)"></i>Snapshot</span><span><i style="background:#5fc6b8"></i>Live</span><span><i style="background:#ffb454"></i>Average</span><span><i style="background:repeating-linear-gradient(90deg,#fff 0 6px,transparent 6px 11px)"></i>Target</span><span><i style="background:#b79cff"></i>After the suggested changes</span><span><i style="background:#ff6b5e"></i>Ringing</span></div>
</section>
</main>
<aside id=colR><nav id=rtabs><button data-k=prob class='sel' onclick="rtab('prob')">Problems <b class=badge id=pcountR hidden>0</b></button><button data-k=tune class='' onclick="rtab('tune')">Tune</button><button data-k=fb class='' onclick="rtab('fb')">Feedback</button><button data-k=levels class='' onclick="rtab('levels')">Levels</button><button data-k=show class='' onclick="rtab('show')">Show</button><button data-k=more class='' onclick="rtab('more')">More</button></nav><div id=rbody>
<section class=panel id=issPanel data-g=prob><h3>Problems</h3>
<div class=row2><label class=sw id=alertLbl><input type=checkbox id=alertSnd> Alert sound</label><button id=bFixAll class=pri hidden onclick=issFixAll()>Fix all feedback</button><span class=mute>Automatic alerts for rumble, boom, mud, feedback, sibilance, hum, hiss, clipping and more. Each card says what to do on the mixer.</span></div>
<div id=iss><div id=issEmpty class=mute>Nothing found yet.</div>
<div class=ig hidden><h4>Now</h4><div id=ig_now></div></div><div class=ig hidden><h4>Recent</h4><div id=ig_recent></div></div><div class=ig hidden><h4>Cleared</h4><div id=ig_cleared></div></div></div>
<div class=row><button onclick=issClear()>Clear list</button><button onclick=issSave()>Save list (.txt)</button></div></section>
<section data-g=tune class=panel><h3>Suggestions</h3>
<div class=row><button onclick=gain()>Auto gain (8 s)</button><span id=gn></span></div><div id=sug><span class=mute>Press Check this channel, then play or sing for 10 seconds.</span></div></section>
<section data-g=tune class=panel id=chkPanel><h3>Channel checks</h3>
<div class=row><button onclick=inspectCh()>Compressor, gate and low cut</button><button onclick=noise()>Noise floor (5 s, nothing playing)</button></div><div id=chk></div></section>
<section class=panel id=eqPanel data-g=tune><div id=eqHead><h3 style="margin-top:14px">EQ bands on this channel</h3></div>
<div id=bandrow></div>
<canvas id=cv2></canvas>
<div id=eqNote class=mute style="margin-top:4px">Yellow: the mixer's EQ now. Purple: with the suggested changes added. The numbered circles mark each EQ band, and are the same on the graph above.</div>
</section>
<section data-g=fb class=panel><h3>Feedback</h3>
<div class=row><button id=bRing onclick=ringmode()>Ring-out mode (more sensitive)</button><span class=mute>Start it, then raise the monitor slowly. The log keeps what rang first.</span></div>
<div id=fb class=row></div><div id=rlog></div></section>
<section data-g=fb class=panel id=mixPanel><h3>Monitor feedback assistant</h3>
<div class=mute>Pick the monitor mix, press Start, then raise that mix slowly until it rings. The frequencies that ring first are listed in order, with a notch to apply for each.</div>
<div class=row2><label class=ctl>Mix <select id=fbMix onchange=mixChange()></select></label><button id=bMixGo class=pri onclick=mixGo()>Start ring-out for this mix</button><button onclick=mixClear()>Clear this mix</button></div>
<div id=mixTab class=mute>Nothing rang yet.</div>
<div class=row2><button onclick=mixApplyAll()>Apply the first 4 notches to the mixer</button><button onclick=mixCopy()>Copy the list</button><span class=mute id=mixMsg></span></div></section>
<section data-g=fb class=panel id=hearPanel><h3>Listen to just one band</h3>
<div class=mute>Hear only one slice of the sound from the microphone, to find what is causing a problem. Use headphones. Through speakers this will cause feedback.</div>
<div class=row2><label class=ctl>Band <select id=hearBand></select></label><label class=ctl>Width <select id=hearWid><option value=4.32>1/3 octave<option value=1.41 selected>1 octave<option value=0.7>2 octaves</select></label><label class=ctl>Volume <input id=hearVol type=range min=0 max=1 step=0.05 value=0.5 oninput=hearVolume()></label><button id=bHear onclick=hearToggle()>Listen to this band</button></div>
<div class=mute id=hearMsg>In 1/3 octave bars mode you can also tap a bar on the graph to choose the band.</div></section>
<details data-g=more class=panel id=calPanel data-t=live><summary>Calibrate and level settings</summary>
<div class=mute style="margin:6px 0">To read real dB SPL: put a sound level calibrator on the microphone, switch it on, type its level, then press Calibrate. Do this for each microphone and each device.</div>
<div class=cgrid>
<label>Calibrator level (dB SPL)<input id=calLvl type=number value=94 step=0.1 style="width:100%"></label>
<label>Level limit (dB, optional)<input id=calLim type=number placeholder="for example 100" step=1 style="width:100%" onchange=calChange()></label>
<label>Averaging time<select id=avgSel onchange=calChange()><option value=1>1 second<option value=3 selected>3 seconds<option value=10>10 seconds<option value=30>30 seconds<option value=0>Since restart</select></label>
<label>Live response<select id=respSel onchange=calChange()><option value=0.05>Very fast (50 ms)<option value=0.125 selected>Fast (125 ms)<option value=1>Slow (1 s)</select></label>
<label>Microphone calibration file (optional)<input id=micFile type=file accept=".txt,.cal,.csv" onchange=micFileLoad(this.files[0])></label></div>
<div class=row style="margin-top:8px"><button class=pri onclick=calibrate()>Calibrate</button><button onclick=calClear()>Clear calibration</button><span id=calMsg class=mute></span></div></details>
<section data-g=more class=panel id=snapPanel><h3>Snapshots: before and after</h3>
<div class=mute>Take a snapshot (the sound and the EQ now), change something, then compare with now.</div>
<div class=row2><input id=snapName placeholder="Name, for example Before" style="width:12em"><button class=pri onclick=snapTake()>Take snapshot</button><select id=snapSel onchange=snapChange()></select><button onclick=snapCompare()>Compare with now</button><button onclick=snapStop()>Hide comparison</button><button onclick=snapDelete()>Delete</button></div>
<div id=snapOut class=mute>No snapshots yet.</div><canvas id=snapDiff style="width:100%;height:140px;display:none"></canvas></section>
<section class="panel micshow" id=lcNote data-g=show><h3>Line check</h3><div class=mute>Line check steps through every channel using the mixer's own level meters, so it needs a mixer connected. It is not available in microphone-only mode or in the phone app. Connect to your mixer (or open the demo) to use it.</div></section>
<section class="panel mixonly" id=lcPanel data-g=show><h3>Line check</h3>
<div class=mute>Go through every channel. Ask someone to speak or play into each microphone and watch the bar. Mark each channel OK or Fault. Nothing is changed on the mixer.</div>
<div class=lcard id=lcCard hidden><div id=lcTitle></div><div id=lcBar><i id=lcFill></i><u id=lcPk></u></div><div id=lcMsg class=mute></div>
<input type=text id=lcNote placeholder="Note (optional), for example crackles or no phantom power"><div class=lcb><button onclick=lcBack()>Back</button><button onclick="lcMark('skip')">Skip</button><button class=flb onclick="lcMark('fault')">Fault</button><button class=okb onclick="lcMark('ok')">OK &#10003;</button></div></div>
<div class=row2><button id=lcGo class=pri onclick=lcStart()>Start line check</button><label class=sw title="When a signal is heard, mark OK and move to the next channel"><input type=checkbox id=lcAuto> Move on by itself</label><button onclick=lcStop()>Stop</button></div>
<div class=mute id=lcSum></div><div id=lcList></div>
<div class=row><button onclick=lcSave()>Save results (.csv)</button><button onclick=lcClear()>Clear results</button></div>
<div class=mute style="font-size:11px">Keys while it is running: <kbd>Enter</kbd> OK, <kbd>X</kbd> fault, <kbd>S</kbd> skip, <kbd>Backspace</kbd> back.</div></section>
<section class=panel id=venPanel data-g=show><h3>Venue presets</h3>
<div class=mute>Save the calibration, level limit, display settings and source types for a room, then bring them back in one tap next time.</div>
<div class=row2><input type=text id=venName placeholder="Venue name, for example Main Hall" style="flex:1;min-width:10em"><button class=pri onclick=venSave()>Save</button></div>
<div class=row2><select id=venSel style="flex:1;min-width:8em"></select><button onclick=venLoad()>Load</button><button onclick=venDel()>Delete</button></div>
<div class=row><button onclick=venExport()>Export (.json)</button><button onclick="venFile.click()">Import</button><input type=file id=venFile accept=".json" hidden><span class=mute id=venMsg></span></div></section>
<section class="panel mixonly" id=actPanel data-g=show><h3>Changes sent to the mixer</h3>
<div class=mute>Every change this app made to the mixer in this session, newest first. It only writes when Allow changes is ticked.</div>
<div id=actList><div style="color:var(--mut)">Nothing has been changed.</div></div>
<div class=row><button id=bUndoAll onclick=undoAll()>Undo all changes</button><button onclick=actSave()>Save log (.txt)</button></div></section>
<section data-g=show class=panel id=repPanel><h3>Report</h3>
<div class=row2><input id=repTitle placeholder="Report title, for example Saturday show" style="flex:1;min-width:12em"></div>
<div class=row2><input id=repVenue placeholder="Venue" style="flex:1;min-width:8em"><input id=repEng placeholder="Engineer" style="flex:1;min-width:8em"></div>
<textarea id=repNotes placeholder="Notes (band, what you changed)" style="width:100%;height:56px"></textarea>
<div class=row2><button onclick="repLogo.click()">Add my logo</button><input type=file id=repLogo accept="image/*" hidden><button onclick=logoClear()>Remove logo</button><span class=mute id=logoMsg></span></div>
<div class=row2><button class=pri onclick=repPrint()>Print or save as PDF</button><button onclick=repSave()>Save report (.html)</button><button onclick=repCsv()>Save numbers (.csv)</button></div>
<div class=mute style="font-size:11px">The report includes the graph, levels, loudness, the sound level log, line check, problems and changes made. Choose Save as PDF in the print window.</div></section>

<details data-g=more class=panel id=clipPanel><summary>Test clips: save what Sound Check heard</summary>
<div class=mute style="margin:4px 0 8px">Optional. Sound Check keeps no sound, and saves no file, unless you ask it to. If it gives a false alarm, or misses a problem, tick the box below, play the sound again, and choose whether to save a clip to send to us. That lets us test and improve the listening on real recordings. A clip holds whatever the microphone or channel heard, so do not save anything private.</div>
<div class=row><label class=sw id=clipOnLbl><input type=checkbox id=clipOn onchange=clipKeepChange()> Keep the last 30 seconds so I can save a clip</label></div>
<div id=clipState class=mute style="margin:2px 0 8px">Off. Sound Check is not keeping any sound.</div>
<div class=row><label class=ctl>What happened <select id=clipKind><option value=saving>Just saving this sound<option value=right>Sound Check was right<option value=false_alarm>False alarm: it warned about something that was not a problem<option value=missed>It missed a problem</select></label></div>
<div class=row><input type=text id=clipNote maxlength=600 placeholder="What was happening? For example: feedback at about 2.5 kHz from the left monitor" style="flex:1;min-width:14em"></div>
<div class=row><button class=pri id=bClipGrab onclick=clipGrab()>Save the last 30 seconds</button><button id=bClipOpen onclick=clipOpen()>Show the clips folder</button></div>
<div id=clipAsk class=wzfix hidden></div>
<div id=clipMsg class=mute></div></details>
<section data-g=more class=panel id=aboutPanel><h3>About</h3><div><b>Sound Check</b> version 1.0 (build 1)</div><div class=mute id=codeRev>Code revision: R22 (23 Dec 2026): opens faster (the page appears at once, the start page hands over quickly, the Mac app no longer unpacks itself every time, the phone website opens straight from the phone). The iPad and iPhone page now has a QR code to connect, Listen with the computer's sound input, an optional secure address for the iPad's own microphone, Keep screen on, and an alert sound that plays on the device you are looking at. Includes R21: X32 and M32 mixers (beta: built from the published X32 protocol, not yet tried on a real X32), and an Android version of the phone app (microphone check; the Share menu also works with Chrome on Android). Includes R20: Save PDF report at the end of the guided soundcheck, test clips are your choice (nothing is kept until you tick the box, nothing is saved until you press Save it), no more red error bar after Quit, SOUNDCHECK PRO icons. Includes R19: guided soundcheck (walks through each channel and can fix the gain and feedback for you), Simple view, Save a test clip. Includes the R18 fixes: Safari room check button, room check status box, Safari microphone, start page in the browser, Quit button</div><div class=mute>Built by Darren Morgan.<br>&copy; 2026 Darren Morgan, PP Records UK. All rights reserved.<br>Not affiliated with, or endorsed by, Behringer, Midas or Music Tribe. Behringer, Midas, X Air, X32 and M32 are trademarks of their owners.</div></section>
<details data-g=more class=panel><summary>Room check with pink noise</summary>
<div class=mute>Plays pink noise through the PA, so warn people first. Put a measurement microphone where the audience sits, start listening with Check this channel, and keep the fader down until you hear it at a safe level.</div>
<div class=row><select id=odev></select><label class=ctl>Level <input id=olev type=number min=-60 max=-15 value=-35 style=width:4.5em> dB</label>
<button onclick=beep() title="One beep through the chosen output, to check it works">Test speakers (1 beep)</button><button id=bPink onclick=pinkToggle() title="Plays pink noise through the chosen output until you press again (stops by itself after 10 minutes)">Play pink noise</button><button id=bRoom onclick=roomGo()>Run room check (30 s)</button></div><div id=rm></div><div id=rmt class=mute style="font-size:12px;margin-top:6px"></div></details>
<details data-g=more class=panel><summary>Saved sounds</summary>
<div class=row><input type=text id=nm placeholder="Friday band"><input type=text id=nt placeholder="Notes: venue, mics"><button onclick=save()>Save</button></div>
<div class=row><select id=list></select><button onclick=show()>Show settings for this channel</button><button onclick=exportIt()>Export one page</button></div>
<div class=row><select id=lb></select><button onclick=compare()>Compare with the one above</button></div><div id=cmp></div>
<div class=row id=wr style=display:none>
<button onclick=applySaved(false)>Load this channel from the saved sound</button><button onclick=applySaved(true)>Load every channel</button>
<label class=ctl><input type=checkbox id=gf> include faders</label><label class=ctl><input type=checkbox id=gg> include preamp gains</label>
<button onclick=undo()>Undo last change</button></div>
<div class=mute>Loading a sound and undo need Allow changes (top right).</div></details>
</div></aside></div>
<section class=panel id=lrPanel data-g=levels><h3>Levels</h3><div id=meters></div><div class=mute style="margin-top:6px">Bars: level of each input in dB FS (0 at the top). Red outline: this input touched -1 dB FS in the last 30 seconds, lower its gain. L and R (first two meters): lit bar is RMS, the bright segment is the peak held for 2 seconds, the red outline means clip (tap either to reset). L is the Input number chosen at the top and R is the next input. A phone or laptop microphone has one side only.</div><div class=mute id=mtType style="font-size:11px;margin-top:2px"></div></section>
<section class=panel id=loudPanel data-g=levels><h3>Loudness</h3>
<div class=lg><div><span>Momentary</span><b id=ldM class="u nv" data-u=LUFS>--</b></div><div><span>Short-term (3 s)</span><b id=ldS class="u nv" data-u=LUFS>--</b></div><div><span>Integrated</span><b id=ldI class="u nv" data-u=LUFS>--</b></div><div><span>True peak</span><b id=ldT class="u nv" data-u=dBTP>--</b></div></div>
<div class=corr><span>Phase</span><div id=corrBar><i id=corrDot></i></div><b id=corrV>--</b></div><div class=mute id=corrTxt style="margin-top:2px;font-size:11px"></div>
<div class=mute style="margin-top:8px;font-size:11px"><span id=ldMode></span> LUFS follows ITU-R BS.1770 and EBU R128, measured on the sound being listened to, and is relative to digital full scale (not dB SPL). Integrated and true peak start again with Restart.</div>
<div class=row><button onclick=levelReset()>Restart loudness</button></div></section>
<section class=panel id=splPanel data-g=levels><h3>Sound level log</h3>
<div class=row2><label class=ctl>Show <select id=splSpan onchange=splDraw()><option value=900>Last 15 minutes<option value=3600 selected>Last hour<option value=14400>Last 4 hours<option value=0>Everything</select></label><label class=sw id=splBeepLbl title="Beep every 10 seconds while the 15-minute average is over the limit"><input type=checkbox id=splBeep> Beep when over</label></div>
<canvas id=splCv></canvas>
<div class=sg id=splGrid></div>
<div class=mute id=splNote style="margin-top:6px;font-size:11px">Records the A-weighted level every 5 seconds while you listen. Set a limit under More, Calibrate.</div>
<div class=row><button onclick=splSave()>Save log (.csv)</button><button onclick=splClear()>Clear log</button></div></section>
<nav id=tabs><button data-k=live class='sel' onclick="tab('live')">Live</button><button data-k=prob class='' onclick="tab('prob')">Problems <b class=badge id=pcount hidden>0</b></button><button data-k=tune class='' onclick="tab('tune')">Tune</button><button data-k=fb class='' onclick="tab('fb')">Feedback</button><button data-k=levels class='' onclick="tab('levels')">Levels</button><button data-k=show class='' onclick="tab('show')">Show</button><button data-k=more class='' onclick="tab('more')">More</button></nav>
<div id=keysBox hidden><div class=kb><h3>Keyboard shortcuts</h3><div class=kg>
<span><kbd>Space</kbd></span><span>Freeze or release the graph</span><span><kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> <kbd>4</kbd></span><span>Line, 1/3 octave bars, 1/3 octave curve, waterfall</span>
<span><kbd>P</kbd></span><span>Peak hold</span><span><kbd>B</kbd></span><span>Band mode</span><span><kbd>F</kbd></span><span>Full graph (Esc to return)</span>
<span><kbd>G</kbd></span><span>Stage mode: big readouts, only the essentials</span><span><kbd>T</kbd></span><span>Theme: dark, light, night</span>
<span><kbd>&larr;</kbd> <kbd>&rarr;</kbd></span><span>Previous and next channel</span><span><kbd>,</kbd> <kbd>.</kbd></span><span>Previous and next panel on the right</span>
<span><kbd>C</kbd></span><span>Check this channel</span><span><kbd>R</kbd></span><span>Restart the average and loudness</span>
<span><kbd>Enter</kbd> <kbd>X</kbd> <kbd>S</kbd></span><span>During a line check: OK, fault, skip</span><span><kbd>H</kbd> or <kbd>?</kbd></span><span>This list</span></div>
<div class=mute style="margin-top:10px;font-size:11px">Sound Check version 1.0 (build 1). Built by Darren Morgan. &copy; 2026 Darren Morgan, PP Records UK. All rights reserved.</div><div class=row><button class=pri onclick="keysBox.hidden=true">Close</button></div></div></div>

<script>
let wfRows=[],wfT=0,wfDirty=true,wfKey='',wfCv=document.createElement('canvas'),wfSpan=30,wfGeom=null,cursorY=null,MB={mode:'raw',s:{}},splLog=[],lc={on:false,i:0,res:{},pk:{},hit:0,wait:0,fromAuto:false},loudLast=null;
let types={},cuts=[],preview=[],mode='line',peakOn=false,peak=[],frozen=false,last=null,lastLive=null,busy=false,busy2=false,timer,seen='',ringOn=false,meterHold={},rmBtn=0,cmpData=null;
const $=id=>document.getElementById(id),say=t=>msg.textContent=t;
const SC_T0=Date.now();
async function api(p,b){const r=await fetch('/api/'+p,b&&{method:'POST',headers:{'X-Stagehand':'1'},body:JSON.stringify(b)});
const j=await r.json();if(j.error){say(j.error);throw j.error}return j}
const A=o=>Object.assign({allow:allow.checked},o);
function el(tag,text,cls){const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e}
function sync(){bLine.className=mode=='line'?'on':'';bBars.className=mode=='bars'?'on':'';bCurve.className=mode=='curve'?'on':'';bWf.className=mode=='wf'?'on':'';bPeak.className=peakOn?'on':'';bFreeze.className=frozen?'on':'';bBandMode.className=bandMode?'on':'';
wr.style.display=allow.checked?'flex':'none';bUndo.style.display=allow.checked?'':'none';document.body.classList.toggle('writeon',allow.checked);allowIc.textContent=allow.checked?'\uD83D\uDD13':'\uD83D\uDD12';writeBadge.hidden=!allow.checked;draw();render()}
function lines(box,list){box.textContent='';for(const l of list){const d=el('div',l.text,'card '+l.level);box.append(d)}}
// ----- tone advice -----
const GUESS=[[/kick|bass ?drum|\bbd\b/i,'kick'],[/snare|\bsn\b/i,'snare'],[/\btoms?\b|floor/i,'toms'],[/hi-?hat|\bhh\b|\bhats?\b/i,'hihat'],[/overhead|\boh\b/i,'overheads'],
[/perc|conga|bongo|cajon|shaker|tamb/i,'percussion'],[/acoustic|\bac\b|\bag\b/i,'acoustic'],[/bass|\bbs\b/i,'bass'],[/guitar|\bgtr\b|\beg\b/i,'guitar'],
[/piano|\bpno\b|rhodes|wurli/i,'piano'],[/organ|hammond|\bb3\b/i,'organ'],[/synth|\bpad\b|\bmoog\b/i,'synth'],[/accordion/i,'accordion'],[/keys|\bkb\b|keyboard/i,'keys'],[/violin|fiddle|viola/i,'violin'],[/cello/i,'cello'],[/string/i,'strings'],[/banjo|mandolin|ukulele|\buke\b/i,'banjo'],[/trumpet|\btpt\b|trombone|\btbn\b/i,'trumpet'],[/\bsax|saxophone/i,'sax'],[/flute|clarinet|oboe|bassoon|recorder|whistle/i,'woodwind'],[/brass|horn/i,'brass'],[/harmonica|mouth ?harp/i,'harmonica'],[/choir|chorus|gospel/i,'choir'],[/\broom\b|ambient|crowd|audience/i,'room'],[/track|playback|\bpb\b|\bclick\b|laptop|\bdj\b|\bcd\b/i,'track'],[/backing|\bbv|bgv|harmony|choir/i,'backing'],
[/speech|talk|pastor|\bmc\b|podium|lectern|presenter|announce/i,'speech'],[/vox|vocal|singer|lead|\bmic\b/i,'vocal'],[/\bfx\b|reverb|delay|echo/i,'fx'],[/main|\blr\b|master|\bmix\b/i,'full']];
function guessSource(name){for(const [r,v] of GUESS)if(r.test(name))return v;return null}
let chSig='';
function buildStrip(scroll){const opts=[...ch.options],sig=opts.map(o=>o.value+':'+o.text).join('|');
if(sig!==chSig){chSig=sig;chs.textContent='';let prev='';
for(const o of opts){const m=/^ch(\d+)$/.exec(o.value),grp=m?'ch':'other';if(prev&&grp!==prev)chs.append(el('span','','gap'));prev=grp;
const b=el('button',null);b.dataset.id=o.value;let label=o.text;
if(label==o.value)label=m?'':o.value=='lr'?'LR':o.value=='mono'?'Mono':o.value.replace(/^bus(\d)/,'Bus $1').replace(/^fx(\d)/,'FX $1').replace(/^aux(\d)/,'Aux $1').replace(/^mtx(\d)/,'Mtx $1');b.title=o.value;
if(m){b.append(el('span',String(+m[1]),'num'));if(label)b.append(document.createTextNode(label))}else b.append(document.createTextNode(label));
b.onclick=()=>{ch.value=o.value;pick(true)};chs.append(b)}}
for(const b of chs.querySelectorAll('button'))b.classList.toggle('sel',b.dataset.id==ch.value);
const s=chs.querySelector('.sel');if(s&&scroll)chs.scrollLeft=s.offsetLeft-chs.clientWidth/2+s.clientWidth/2}
function pick(scroll){clearTimeout(timer);gn.textContent='';
const nm0=ch.selectedIndex>=0?ch.options[ch.selectedIndex].text:'';
if(types[ch.value]){shape.value=types[ch.value];srcNote.textContent=''}
else{const g=guessSource(nm0);if(g){shape.value=g;srcNote.textContent='Source set to '+shape.options[shape.selectedIndex].text+' from the channel name. Change it below if that is wrong.'}else srcNote.textContent=''}
cuts=[];preview=[];sug.textContent='';chk.textContent='';buildStrip(scroll!==false);api('select',{strip:ch.value})}
document.addEventListener('keydown',e=>{if(/INPUT|SELECT|TEXTAREA/.test((e.target.tagName||'')))return;
if(e.key=='ArrowRight'||e.key=='ArrowLeft'){ch.selectedIndex=(ch.selectedIndex+(e.key=='ArrowRight'?1:ch.length-1))%ch.length;pick(true)}})
ch.onchange=()=>pick(true);shape.onchange=()=>types[ch.value]=shape.value;
let mic=null,micMacOn=false;
function micMac(){return micMacOn||document.body.classList.contains('miconly')&&micLvl.textContent=='Mac mic'}
function f2i(x){const o=new Int16Array(x.length);for(let i=0;i<x.length;i++){const v=Math.max(-1,Math.min(1,x[i]));o[i]=v<0?v*32768:v*32767}return o}
function b64(i16){const u=new Uint8Array(i16.buffer);let s='';for(let i=0;i<u.length;i+=0x8000)s+=String.fromCharCode.apply(null,u.subarray(i,i+0x8000));return btoa(s)}
function micUi(on){bMic.classList.toggle('on',on);bMic.textContent=on?'Stop listening':'\u{1F3A4} Listen';if(!on)micLvl.textContent=''}
async function listMics(){
if(window.SC_DEMO){micSel.innerHTML='<option value=d1>Built-in microphone<option value=d2>USB microphone (demo)';micSel.hidden=false;return}
if(!navigator.mediaDevices||!navigator.mediaDevices.enumerateDevices){micSel.hidden=true;return}
let list=[];try{list=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind=='audioinput'&&d.deviceId!='communications')}catch(e){}
const keep=micSel.value;micSel.innerHTML='';let n=0;
for(const d of list){n++;micSel.add(new Option(d.label||(d.deviceId=='default'?'Default microphone':'Microphone '+n),d.deviceId))}
if([...micSel.options].some(o=>o.value==keep))micSel.value=keep;micSel.hidden=list.length<2&&!list.some(d=>d.label)}
if(navigator.mediaDevices&&navigator.mediaDevices.addEventListener)navigator.mediaDevices.addEventListener('devicechange',listMics);
listMics();
micSel.onchange=async()=>{if(mic){await stopMic();micToggle()}};
async function stopMic(){if(micMacOn){micMacOn=false;await api('micstop',{});micUi(false);say('Listening stopped.');return}if(!mic)return;hearStop();const k=mic;mic=null;try{k.proc.disconnect();k.src.disconnect();k.st.getTracks().forEach(t=>t.stop());k.ac.close()}catch(e){}micUi(false);await api('micstop',{});say('Microphone off.')}
async function micToggle(){
if(mic||micMacOn||window.SC_MIC_FAKE){if(micMacOn)return stopMic();if(window.SC_MIC_FAKE){window.SC_MIC_FAKE=false;micUi(false);say('Microphone off.');return}return stopMic()}
if(window.SC_DEMO){window.SC_MIC_FAKE=true;micUi(true);micLvl.textContent='demo';say('Demo: on a real device this uses the microphone. Now press Check this channel.');return}
if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){
 const remote=!['127.0.0.1','localhost'].includes(location.hostname);
 say(remote?'Safari does not allow this device\'s own microphone on this plain address. Using the computer\'s sound input instead (pick it under Input).':'This browser blocks the microphone. Using this computer\'s sound input instead (pick it under Input).');
 try{await api('micmac',{device:dev.value===''?null:+dev.value,channel:inp.value-1});await api('reset',{});micUi(true);micLvl.textContent='Mac mic';micMacOn=true;say('Listening with the computer\'s sound input. Make some sound, then press Check this channel.')}catch(e){say('Could not start the microphone: '+e.message)}
 return}
let ac=null;try{ac=new (window.AudioContext||window.webkitAudioContext)({sampleRate:48000})}catch(e){try{ac=new (window.AudioContext||window.webkitAudioContext)()}catch(e2){ac=null}}
if(!ac){say('This browser cannot listen to the microphone. Try Chrome, or use the Sound Check phone app.');return}
if(ac.state=='suspended'){try{ac.resume()}catch(e){}}      // has to start right here, while the button press still counts (Safari is strict about this)
let st;try{const gp=navigator.mediaDevices.getUserMedia(Object.assign({audio:Object.assign({echoCancellation:false,noiseSuppression:false,autoGainControl:false,channelCount:{ideal:2}},micSel.value&&!micSel.hidden?{deviceId:{exact:micSel.value}}:{})}));
 st=await Promise.race([gp,new Promise((_,rej)=>setTimeout(()=>rej(new Error('timeout')),25000))]);}
catch(e){try{ac.close()}catch(x){}if(e&&e.message=='timeout'){say('The browser did not answer the microphone question. In Safari open Safari > Settings > Websites > Microphone and set 127.0.0.1 to Allow, then try again.')}else say('The microphone was not allowed. Allow it in the browser (or in System Settings > Privacy & Security > Microphone), then try again.');return}
listMics();   // names are only available once the microphone is allowed
if(ac.state!='running'){try{await Promise.race([ac.resume(),new Promise(r=>setTimeout(r,2500))])}catch(e){}}
const src=ac.createMediaStreamSource(st),proc=ac.createScriptProcessor(4096,2,1);const two=(st.getAudioTracks()[0].getSettings().channelCount||1)>=2;let inflight=0;
proc.onaudioprocess=e=>{const x=e.inputBuffer.getChannelData(0);let s2=0;for(let i=0;i<x.length;i+=8)s2+=x[i]*x[i];
 const db=10*Math.log10(s2/(x.length/8)+1e-12);micLvl.textContent='mic '+Math.round(db+3)+' dB';
 if(inflight>3)return;inflight++;api('pcm',Object.assign({rate:ac.sampleRate,pcm:b64(f2i(x))},two?{pcm2:b64(f2i(e.inputBuffer.getChannelData(1)))}:{})).finally(()=>inflight--)};
src.connect(proc);proc.connect(ac.destination);mic={ac,st,src,proc};micUi(true);await api('reset',{});
say('Listening with this device\'s microphone. Make some sound, then press Check this channel.')}
async function check(){guideHide();pick();if(!mic&&!window.SC_MIC_FAKE&&!micMac())await api('listen',{device:+dev.value,channel:inp.value-1});await api('reset',{});say('Play or sing now...');
timer=setTimeout(async()=>{cuts=(await api('suggest',{target:shape.value})).cuts;say(cuts.length?'Suggestions are below and marked on the graph.':'Sounds balanced. No changes suggested.');
preview=(await api('preview',{cuts})).curve;render()},10000)}
function render(){sug.textContent='';for(const c of cuts){const d=el('div',null,'card');d.append(el('span',c.kind=='hpf'?'Low cut':c.kind=='boost'?'Boost':'Cut','tag '+c.kind));
d.append(el('b',c.kind=='hpf'?'High-pass at '+c.f+' Hz':(c.kind=='boost'?'Boost ':'Cut ')+c.f+' Hz by '+Math.abs(c.g)+' dB (Q '+c.q+')'));
d.append(el('div',c.why,'mute'));
if(allow.checked&&c.kind=='cut'){const b=el('button','Apply this cut');b.onclick=()=>api('applycuts',A({strip:ch.value,cuts:[c]})).then(j=>say('Applied '+j.count+' cut to '+ch.value));d.append(b)}
sug.append(d)}
if(allow.checked&&cuts.some(c=>c.kind=='cut')){const b=el('button','Apply all cuts','hot');b.onclick=()=>api('applycuts',A({strip:ch.value,cuts})).then(j=>say('Applied '+j.count+' cut(s) to '+ch.value));sug.append(b)}}
async function gain(){gn.textContent='';say('Play or sing as loud as you will in the show...');const j=await api('gain',{strip:ch.value});
say('Peak '+j.peak+' dB. Gain is '+j.now+' dB. Try '+j.new+' dB.'+(j.note?' '+j.note:''));gn.textContent='';
if(allow.checked){const b=el('button','Set gain to '+j.new+' dB');b.onclick=()=>api('gainset',A({strip:ch.value,gain:j.new})).then(r=>say('Gain set to '+r.gain+' dB'));gn.append(b)}}
async function inspectCh(){chk.textContent='';lines(chk,(await api('inspect',{strip:ch.value,target:shape.value})).lines)}
async function noise(){say('Keep everything quiet for 5 seconds...');const j=await api('noise',{strip:ch.value});say('');lines(chk,j.lines)}
// ----- feedback -----
async function ringmode(){ringOn=!ringOn;bRing.className=ringOn?'on':'';await api('ringmode',{on:ringOn});say(ringOn?'Ring-out mode on. Raise the monitor slowly.':'Ring-out mode off.')}
function ringLog(list){rlog.textContent='';if(!list.length)return;const t=el('table');t.innerHTML='<tr><th>Frequency</th><th>Peak level</th><th>Rang for</th><th>First seen</th><th></th></tr>';
for(const r of list){const tr=el('tr');for(const v of[r.f+' Hz',r.db+' dB',r.secs+' s','+'+r.t+' s'])tr.append(el('td',v));
const td=el('td');if(allow.checked){const b=el('button','Cut');b.onclick=()=>api('applycuts',A({strip:ch.value,cuts:[{f:r.f,g:-6,q:8}]})).then(j=>say('Cut '+r.f+' Hz on '+ch.value));td.append(b)}tr.append(td);t.append(tr)}rlog.append(t)}
// ----- problems found -----
let issList=[];
const issCards=new Map(),issStop={},ISS_RANGE={Boom:'80-200 Hz',Mud:'200-500 Hz',Sibilance:'5-9 kHz','Low rumble':'below 60 Hz','Mains hum':'50 / 60 Hz','Hiss / noisy microphone':'high end'};
function issInfo(r){const m=/(\d+(?:\.\d+)?) Hz/.exec(r.title),fb=/eedback at/.test(r.title);
 return{fb:fb&&!!m,f:m?+m[1]:0,sev:/^Possible/.test(r.title)?'soft':/Clipping|Feedback at|No signal/.test(r.title)?'bad':'warn',big:m?m[1]+' Hz':(ISS_RANGE[r.title]||(/Clipping/.test(r.title)?'0 dBFS':'Check')),key:r.title+'|'+r.t}}
function issCard(r,I){const c=el('div',null,'ic'),body=el('div',null,'ibody'),d=el('div',''),m=el('div','','mute');body.append(el('b',r.title),d,m);c.append(el('div',I.big,'ib'),body);
 if(I.fb){const b=el('button','Apply cut','pri');b.onclick=()=>api('applycuts',A({strip:ch.value,cuts:[{f:I.f,g:-6,q:8}]})).then(()=>say('Cut '+I.f+' Hz on '+ch.value));body.append(b);c._b=b}
 c._d=d;c._m=m;return c}
function issShow(list){issList=list;alertNew(list);const now=Date.now(),seen=new Set(),G={now:ig_now,recent:ig_recent,cleared:ig_cleared};let fix=0;
 for(const r of list){const I=issInfo(r),k=I.key;seen.add(k);let c=issCards.get(k);if(!c){c=issCard(r,I);issCards.set(k,c)}
  if(r.now)delete issStop[k];else if(!issStop[k])issStop[k]=now;
  const g=r.now?'now':(now-issStop[k]<120000?'recent':'cleared');if(c.dataset.grp!=g){c.dataset.grp=g;G[g].append(c)}
  c.className='ic '+I.sev+(r.now?'':' off');c._d.textContent=r.detail;c._m.textContent='started +'+r.t+' s, lasted '+r.secs+' s, '+(r.now?'happening now':'stopped');
  if(c._b){c._b.disabled=!allow.checked;c._b.title=allow.checked?'Cut this frequency on the mixer (-6 dB, narrow)':'Tick Allow changes (top right) to apply this cut'}
  if(r.now&&I.fb)fix++}
 for(const [k,c] of issCards)if(!seen.has(k)){c.remove();issCards.delete(k);delete issStop[k]}
 for(const g in G)G[g].parentNode.hidden=!G[g].children.length;
 {const n=list.filter(r=>r.now).length;for(const e of[pcount,pcountR]){if(e.hidden!==!n)e.hidden=!n;setTxt(e,n)}}
 issEmpty.hidden=list.length>0;issEmpty.textContent=(mic||window.SC_MIC_FAKE)?'Nothing wrong so far. Listening...':'Nothing found yet.';
 bFixAll.hidden=!(allow.checked&&fix>0)}
function issFixAll(){const cuts=[];for(const r of issList){const I=issInfo(r);if(r.now&&I.fb&&cuts.length<4)cuts.push({f:I.f,g:-6,q:8})}
 if(cuts.length)api('applycuts',A({strip:ch.value,cuts})).then(()=>say('Applied '+cuts.length+' cut'+(cuts.length>1?'s':'')+' on '+ch.value))}
// Small QR code maker for Sound Check (byte mode, error correction M, then L if needed, versions 1 to 10).
// Returns an array of rows of true/false (true = dark square), or null if the text is too long.
function scQR(text){
 const bytes=[...new TextEncoder().encode(String(text))];
 // [error-correction bytes per block, [[number of blocks, data bytes per block], ...]] for each version 1..10
 const TAB={
  M:[null,[10,[[1,16]]],[16,[[1,28]]],[26,[[1,44]]],[18,[[2,32]]],[24,[[2,43]]],[16,[[4,27]]],[18,[[4,31]]],[22,[[2,38],[2,39]]],[22,[[3,36],[2,37]]],[26,[[4,43],[1,44]]]],
  L:[null,[7,[[1,19]]],[10,[[1,34]]],[15,[[1,55]]],[20,[[1,80]]],[26,[[1,108]]],[18,[[2,68]]],[20,[[2,78]]],[24,[[2,97]]],[30,[[2,116]]],[18,[[2,68],[2,69]]]]};
 const FMT={L:1,M:0};
 const ALIGN=[null,[],[6,18],[6,22],[6,26],[6,30],[6,34],[6,22,38],[6,24,42],[6,26,46],[6,28,50]];
 let lvl=null,ver=0;
 for(const l of['M','L']){for(let v=1;v<=10&&!ver;v++){const t=TAB[l][v];const cap=t[1].reduce((a,b)=>a+b[0]*b[1],0);if(4+(v<=9?8:16)+8*bytes.length<=cap*8){ver=v;lvl=l}}if(ver)break}
 if(!ver)return null;
 const [eccLen,groups]=TAB[lvl][ver];
 const dataCap=groups.reduce((a,b)=>a+b[0]*b[1],0);
 // 1. the bits: mode (0100), length, the bytes, terminator, padding
 const bits=[];const put=(v,n)=>{for(let i=n-1;i>=0;i--)bits.push((v>>>i)&1)};
 put(4,4);put(bytes.length,ver<=9?8:16);for(const b of bytes)put(b,8);
 put(0,Math.min(4,dataCap*8-bits.length));while(bits.length%8)bits.push(0);
 const data=[];for(let i=0;i<bits.length;i+=8){let v=0;for(let j=0;j<8;j++)v=v*2+bits[i+j];data.push(v)}
 for(let p=0xEC;data.length<dataCap;p^=0xEC^0x11)data.push(p);
 // 2. error correction (Reed-Solomon over GF(256))
 const EXP=new Array(512),LOG=new Array(256);{let x=1;for(let i=0;i<255;i++){EXP[i]=x;LOG[x]=i;x<<=1;if(x&256)x^=0x11D}for(let i=255;i<512;i++)EXP[i]=EXP[i-255]}
 const mul=(a,b)=>a&&b?EXP[LOG[a]+LOG[b]]:0;
 const gen=new Array(eccLen).fill(0);gen[eccLen-1]=1;{let root=1;for(let i=0;i<eccLen;i++){for(let j=0;j<eccLen;j++){gen[j]=mul(gen[j],root);if(j+1<eccLen)gen[j]^=gen[j+1]}root=mul(root,2)}}
 const rsRem=d=>{const r=new Array(eccLen).fill(0);for(const b of d){const f=b^r.shift();r.push(0);for(let i=0;i<eccLen;i++)r[i]^=mul(gen[i],f)}return r};
 const blocks=[];let pos=0;for(const [n,len] of groups)for(let i=0;i<n;i++){const d=data.slice(pos,pos+len);pos+=len;blocks.push({d,e:rsRem(d)})}
 const maxD=Math.max(...blocks.map(b=>b.d.length)),all=[];
 for(let i=0;i<maxD;i++)for(const b of blocks)if(i<b.d.length)all.push(b.d[i]);
 for(let i=0;i<eccLen;i++)for(const b of blocks)all.push(b.e[i]);
 // 3. the picture
 const N=ver*4+17;const M=Array.from({length:N},()=>new Array(N).fill(false)),F=Array.from({length:N},()=>new Array(N).fill(false));
 const setF=(x,y,v)=>{if(x>=0&&y>=0&&x<N&&y<N){M[y][x]=v;F[y][x]=true}};
 for(let i=0;i<N;i++){setF(6,i,i%2==0);setF(i,6,i%2==0)}
 for(const [cx,cy] of[[3,3],[N-4,3],[3,N-4]])for(let dy=-4;dy<=4;dy++)for(let dx=-4;dx<=4;dx++){const d=Math.max(Math.abs(dx),Math.abs(dy));setF(cx+dx,cy+dy,d!=2&&d!=4)}
 const al=ALIGN[ver];for(let a=0;a<al.length;a++)for(let b=0;b<al.length;b++){if((a==0&&b==0)||(a==0&&b==al.length-1)||(a==al.length-1&&b==0))continue;
  for(let dy=-2;dy<=2;dy++)for(let dx=-2;dx<=2;dx++)setF(al[a]+dx,al[b]+dy,Math.max(Math.abs(dx),Math.abs(dy))!=1)}
 const drawFormat=mask=>{const d=FMT[lvl]<<3|mask;let r=d;for(let i=0;i<10;i++)r=(r<<1)^((r>>>9)*0x537);const f=(d<<10|r)^0x5412,g=i=>((f>>>i)&1)==1;
  for(let i=0;i<=5;i++)setF(8,i,g(i));setF(8,7,g(6));setF(8,8,g(7));setF(7,8,g(8));for(let i=9;i<15;i++)setF(14-i,8,g(i));
  for(let i=0;i<8;i++)setF(N-1-i,8,g(i));for(let i=8;i<15;i++)setF(8,N-15+i,g(i));setF(8,N-8,true)};
 drawFormat(0);
 if(ver>=7){let r=ver;for(let i=0;i<12;i++)r=(r<<1)^((r>>>11)*0x1F25);const v=ver<<12|r;for(let i=0;i<18;i++){const c=((v>>>i)&1)==1,a=N-11+i%3,b=Math.floor(i/3);setF(a,b,c);setF(b,a,c)}}
 // data bits in the zig-zag order
 let k=0;for(let right=N-1;right>=1;right-=2){if(right==6)right=5;for(let vert=0;vert<N;vert++)for(let j=0;j<2;j++){const x=right-j,up=((right+1)&2)==0,y=up?N-1-vert:vert;
  if(!F[y][x]&&k<all.length*8){M[y][x]=((all[k>>>3]>>>(7-(k&7)))&1)==1;k++}}}
 const MASK=[(x,y)=>(x+y)%2==0,(x,y)=>y%2==0,(x,y)=>x%3==0,(x,y)=>(x+y)%3==0,(x,y)=>(Math.floor(x/3)+Math.floor(y/2))%2==0,(x,y)=>x*y%2+x*y%3==0,(x,y)=>(x*y%2+x*y%3)%2==0,(x,y)=>((x+y)%2+x*y%3)%2==0];
 const penalty=()=>{let s=0;
  for(let t=0;t<2;t++){for(let a=0;a<N;a++){let run=1;const cell=i=>t?M[i][a]:M[a][i];let hist=[];
   for(let i=1;i<=N;i++){if(i<N&&cell(i)==cell(i-1))run++;else{if(run>=5)s+=3+run-5;hist.push(run);run=1}}
   // finder-like pattern 1:1:3:1:1 with light space around: simple scan on the raw cells
   for(let i=0;i+10<N+0&&i+10<=N-1+0;i++){const w=[];for(let q=0;q<11;q++)w.push(cell(i+q)?1:0);
    const p1=[1,0,1,1,1,0,1,0,0,0,0],p2=[0,0,0,0,1,0,1,1,1,0,1];let m1=true,m2=true;for(let q=0;q<11;q++){if(w[q]!=p1[q])m1=false;if(w[q]!=p2[q])m2=false}if(m1||m2)s+=40}}}
  for(let y=0;y<N-1;y++)for(let x=0;x<N-1;x++){const c=M[y][x];if(c==M[y][x+1]&&c==M[y+1][x]&&c==M[y+1][x+1])s+=3}
  let dark=0;for(const r of M)for(const c of r)if(c)dark++;const tot=N*N;s+=(Math.ceil(Math.abs(dark*20-tot*10)/tot)-1)*10;return s};
 let best=-1,bestP=1e9;
 for(let mk=0;mk<8;mk++){for(let y=0;y<N;y++)for(let x=0;x<N;x++)if(!F[y][x]&&MASK[mk](x,y))M[y][x]=!M[y][x];drawFormat(mk);const p=penalty();if(p<bestP){bestP=p;best=mk}
  for(let y=0;y<N;y++)for(let x=0;x<N;x++)if(!F[y][x]&&MASK[mk](x,y))M[y][x]=!M[y][x]}
 for(let y=0;y<N;y++)for(let x=0;x<N;x++)if(!F[y][x]&&MASK[best](x,y))M[y][x]=!M[y][x];drawFormat(best);
 return M}
// Draws the code into a new <canvas> (black squares on white, with the quiet border a scanner needs).
function scQRCanvas(rows,px){const n=rows.length,q=4,s=px||6,c=document.createElement('canvas');c.width=c.height=(n+2*q)*s;const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.fillStyle='#000';
 for(let y=0;y<n;y++)for(let x=0;x<n;x++)if(rows[y][x])g.fillRect((x+q)*s,(y+q)*s,s,s);c.style.cssText='background:#fff;border-radius:8px;max-width:100%;height:auto;image-rendering:pixelated';return c}
// ----- sharing with an iPad, iPhone or Android device -----
function shareShow(r){shareOn.checked=!!r.on;shareBody.textContent='';
 if(!r.on){shareBody.append(el('div','Off. Only this computer can open Sound Check.'));return}
 const add=(t,c)=>{const d=el('div',t,c);d.style.marginTop='8px';shareBody.append(d);return d};
 const qr=(r.urls&&r.urls[0])?scQR(r.urls[0]):null;
 if(qr){add('Easiest: point the iPad or iPhone camera at this picture, then tap the link that appears. No typing needed.');const qd=document.createElement('div');qd.style.cssText='margin:8px 0;max-width:230px';qd.append(scQRCanvas(qr,5));shareBody.append(qd);add('Or type it yourself. On the iPad or iPhone open Safari, on an Android phone or tablet open Chrome, and go to one of these addresses. If one does not open, try the next:')}
 else add('On the iPad or iPhone open Safari, on an Android phone or tablet open Chrome, and go to one of these addresses. If one does not open, try the next:');
 for(const ip of r.ips){const row=el('div',null,'shr');row.append(el('code','http://'+ip+':'+r.port));shareBody.append(row)}
 if(r.host&&/\.local$/.test(r.host)){const row=el('div',null,'shr');row.append(el('code','http://'+r.host+':'+r.port));shareBody.append(row)}
 add('Then type this code:');const c=el('div',r.code,'shrcode');shareBody.append(c);
 const b=el('button','Copy full link (includes the code)');b.onclick=async()=>{const t=r.urls[0]||'';try{await navigator.clipboard.writeText(t);b.textContent='Copied'}catch(e){window.prompt('Copy this link',t)}};b.style.marginTop='8px';shareBody.append(b);
 add('Not opening? The iPad, iPhone or Android device must be on the same router or Wi-Fi as this computer (not a Guest network). Add /hello to the address to test the connection. If macOS asks to allow incoming connections, click Allow. Safari does not allow a phone or tablet to use its own microphone on these plain addresses, so Listen uses this computer\'s sound input instead.','mute');
 if(r.secure&&r.secure.length){
  const dt=document.createElement('details');dt.style.marginTop='10px';
  const sm=document.createElement('summary');sm.textContent='Optional: use the iPad or iPhone\'s own microphone';sm.style.cssText='cursor:pointer;color:var(--teal)';dt.append(sm);
  const inner=(t,c)=>{const d=el('div',t,c);d.style.marginTop='8px';dt.append(d);return d};
  inner('Safari will say the connection is not private, because Sound Check made its own certificate on this computer. Tap Show Details, then tap visit this website. Nothing leaves your network. Point the camera at this picture, or type one of the addresses under it and then the same code as above.');
  const sq=scQR(r.secure[0]);if(sq){const qd=document.createElement('div');qd.style.cssText='margin:8px 0;max-width:230px';qd.append(scQRCanvas(sq,5));dt.append(qd)}
  for(const u of r.secure.slice(0,2)){const row=el('div',null,'shr');row.append(el('code',u.replace(/\/\?k=.*$/,'')));dt.append(row)}
  shareBody.append(dt)}
 else if(r.secure_error)add('The secure address is not available: '+r.secure_error,'mute');
 if(r.demo)add('(Demo: these addresses are examples.)','mute')}
async function shareLoad(){try{const r=await api('share',{});if(!r||!r.urls){shareMenu.hidden=true;return}shareMenu.hidden=false;shareShow(r)}catch(e){shareMenu.hidden=true}}
shareOn.onchange=()=>api('share',{on:shareOn.checked}).then(shareShow);
shareLoad();
document.querySelector('#specPanel .stage').append(Object.assign(document.createElement('span'),{id:'pk'}));
bFull.onclick=()=>{const on=document.body.classList.toggle('gfull');bFull.classList.toggle('on',on);bFull.innerHTML=on?'&#10006; Back':'&#10530;';draw()};
document.addEventListener('keydown',e=>{if(e.key=='Escape'&&document.body.classList.contains('gfull'))bFull.onclick()});
const mqD=window.matchMedia('(min-width:1000px)');
function place(){const rb=document.getElementById('rbody');
 const grp=[lrPanel,loudPanel,splPanel];if(mqD.matches){rb.prepend(guide);guide.dataset.g='prob';grp.forEach(p=>rb.append(p))}
 else{document.querySelector('main').insertBefore(guide,lvPanel);guide.dataset.g='live';grp.forEach(p=>document.body.insertBefore(p,tabs))}
 draw()}
place();try{mqD.addEventListener('change',place)}catch(e){mqD.addListener(place)}
// ----- layout helpers: tabs, theme, guide, popovers -----
function tab(n){document.body.dataset.tab=n;if(n=='show'){try{actRefresh();lcRender()}catch(e){}}if(n=='levels'){try{setTimeout(splDraw,50)}catch(e){}}for(const b of tabs.children)b.classList.toggle('sel',b.dataset.k==n);try{window.scrollTo(0,0)}catch(e){}draw()}
function rtab(n){document.body.dataset.rtab=n;for(const b of rtabs.children)b.classList.toggle('sel',b.dataset.k==n);try{rbody.scrollTop=0}catch(e){}draw();if(n=='tune')render&&render();if(n=='show'){actRefresh();lcRender()}if(n=='levels')splDraw()}
function setTheme(t){document.documentElement.dataset.theme=t;try{localStorage.setItem('soundcheck-theme',t)}catch(e){}bTheme.title='Theme: '+t+' (tap to change)'}
bTheme.onclick=()=>{const o=['dark','light','night'];setTheme(o[(o.indexOf(document.documentElement.dataset.theme||'dark')+1)%3])};
function guideHide(){guide.hidden=true;try{localStorage.setItem('soundcheck-guide-v1','1')}catch(e){}}
try{setTheme(localStorage.getItem('soundcheck-theme')||'dark');if(localStorage.getItem('soundcheck-guide-v1'))guide.hidden=true}catch(e){}
document.body.dataset.tab='live';document.body.dataset.rtab='prob';
document.addEventListener('pointerdown',e=>{for(const d of document.querySelectorAll('details.pop[open]'))if(!d.contains(e.target))d.open=false},true);
async function issClear(){await api('issuesclear',{});issSeen.clear();alertBar.hidden=true;issShow([])}
function issSave(){if(!issList.length){say('Nothing to save yet.');return}
const lines=['Sound Check: problems found','Saved '+new Date().toLocaleString(),'',...issList.map(r=>'+'+r.t+' s  '+r.title+' (lasted '+r.secs+' s, '+(r.now?'still happening':'stopped')+')\n    '+r.detail)];
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/plain'}));a.download='SoundCheck-problems.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
// ----- automatic alerts -----
const issSeen=new Set();
// R22: iPhone and iPad only let a page make sound after a touch, so one shared audio context is started by the first touch or click
// (with a silent blip), and every alert beep uses it. Before this the alert beep stayed silent on an iPad or iPhone.
// The alert beep is alertBeep(). Its old name, beep(), is also the name of the Test speakers button's function further down, which won, so
// alerts used to play through the computer's speakers by accident (and wrote 'Playing a short beep' into the room panel).
let scAc=null;
function scAudio(){try{if(!scAc)scAc=new (window.AudioContext||window.webkitAudioContext)();return scAc}catch(e){return null}}
const scUnlockEv=['pointerdown','touchend','click','keydown'];
function scUnlock(){const a=scAudio();if(!a)return;try{if(a.state!='running')a.resume().then(()=>{if(a.state=='running')scUnlockOff()},()=>{});
 const bf=a.createBuffer(1,1,22050),sr=a.createBufferSource();sr.buffer=bf;sr.connect(a.destination);sr.start(0)}catch(e){}}
function scUnlockOff(){for(const ev of scUnlockEv)document.removeEventListener(ev,scUnlock,true)}
for(const ev of scUnlockEv)document.addEventListener(ev,scUnlock,true);
function alertBeep(){try{const ac=scAudio();if(!ac)return;if(ac.state!='running')ac.resume().catch(()=>{});const o=ac.createOscillator(),g=ac.createGain();o.frequency.value=880;g.gain.value=.15;o.connect(g);g.connect(ac.destination);o.start();o.stop(ac.currentTime+.18)}catch(e){}}
// R22: Keep screen on (for an iPad or phone on a stand). The proper way where the browser has it, otherwise a tiny silent video that keeps playing.
let wkLock=null,wkVid=null;
async function keepAwake(on){
 try{
  if(!on){if(wkLock){const l=wkLock;wkLock=null;try{await l.release()}catch(e){}}if(wkVid)wkVid.pause();return}
  let done=false;
  if(navigator.wakeLock){try{wkLock=await navigator.wakeLock.request('screen');wkLock.addEventListener('release',()=>{wkLock=null});done=true}catch(e){wkLock=null}}
  if(!done){
   if(!wkVid){const v=document.createElement('video');v.setAttribute('playsinline','');v.setAttribute('webkit-playsinline','');v.setAttribute('aria-hidden','true');v.muted=true;v.loop=true;
    v.style.cssText='position:fixed;left:0;bottom:0;width:2px;height:2px;opacity:.02;pointer-events:none';
    v.src='data:video/mp4;base64,AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDEAAANMbW9vdgAAAGxtdmhkAAAAAAAAAAAAAAAAAAAD6AAAB9AAAQAAAQAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAAnZ0cmFrAAAAXHRraGQAAAADAAAAAAAAAAAAAAABAAAAAAAAB9AAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAABAAAAAQAAAAAAAkZWR0cwAAABxlbHN0AAAAAAAAAAEAAAfQAAAAAAABAAAAAAHubWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAAAoAAAAUABVxAAAAAAALWhkbHIAAAAAAAAAAHZpZGUAAAAAAAAAAAAAAABWaWRlb0hhbmRsZXIAAAABmW1pbmYAAAAUdm1oZAAAAAEAAAAAAAAAAAAAACRkaW5mAAAAHGRyZWYAAAAAAAAAAQAAAAx1cmwgAAAAAQAAAVlzdGJsAAAAuXN0c2QAAAAAAAAAAQAAAKlhdmMxAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAABAAEABIAAAASAAAAAAAAAABFUxhdmM2MC4zMS4xMDIgbGlieDI2NAAAAAAAAAAAAAAAGP//AAAAL2F2Y0MBQsAe/+EAF2dCwB6mEXsBEAAAAwAQAAADAKDxYuEYAQAFaMhCMsgAAAAQcGFzcAAAAAEAAAABAAAAFGJ0cnQAAAAAAAALjAAAC4wAAAAYc3R0cwAAAAAAAAABAAAACgAACAAAAAAUc3RzcwAAAAAAAAABAAAAAQAAABxzdHNjAAAAAAAAAAEAAAABAAAACgAAAAEAAAA8c3RzegAAAAAAAAAAAAAACgAAApEAAAAJAAAACQAAAAkAAAAJAAAACQAAAAkAAAAJAAAACgAAAAkAAAAUc3RjbwAAAAAAAAABAAADfAAAAGJ1ZHRhAAAAWm1ldGEAAAAAAAAAIWhkbHIAAAAAAAAAAG1kaXJhcHBsAAAAAAAAAAAAAAAALWlsc3QAAAAlqXRvbwAAAB1kYXRhAAAAAQAAAABMYXZmNjAuMTYuMTAwAAAACGZyZWUAAALrbWRhdAAAAn8GBf//e9xF6b3m2Ui3lizYINkj7u94MjY0IC0gY29yZSAxNjQgcjMxMDggMzFlMTlmOSAtIEguMjY0L01QRUctNCBBVkMgY29kZWMgLSBDb3B5bGVmdCAyMDAzLTIwMjMgLSBodHRwOi8vd3d3LnZpZGVvbGFuLm9yZy94MjY0Lmh0bWwgLSBvcHRpb25zOiBjYWJhYz0wIHJlZj0xNiBkZWJsb2NrPTE6MDowIGFuYWx5c2U9MHgxOjB4MTMxIG1lPXVtaCBzdWJtZT0xMCBwc3k9MSBwc3lfcmQ9MS4wMDowLjAwIG1peGVkX3JlZj0xIG1lX3JhbmdlPTI0IGNocm9tYV9tZT0xIHRyZWxsaXM9MiA4eDhkY3Q9MCBjcW09MCBkZWFkem9uZT0yMSwxMSBmYXN0X3Bza2lwPTEgY2hyb21hX3FwX29mZnNldD0tMiB0aHJlYWRzPTEgbG9va2FoZWFkX3RocmVhZHM9MSBzbGljZWRfdGhyZWFkcz0wIG5yPTAgZGVjaW1hdGU9MSBpbnRlcmxhY2VkPTAgYmx1cmF5X2NvbXBhdD0wIHN0aXRjaGFibGU9MSBjb25zdHJhaW5lZF9pbnRyYT0wIGJmcmFtZXM9MCB3ZWlnaHRwPTAga2V5aW50PTI1MCBrZXlpbnRfbWluPTUgc2NlbmVjdXQ9NDAgaW50cmFfcmVmcmVzaD0wIHJjX2xvb2thaGVhZD02MCByYz1jcmYgbWJ0cmVlPTEgY3JmPTQwLjAgcWNvbXA9MC42MCBxcG1pbj0wIHFwbWF4PTY5IHFwc3RlcD00IGlwX3JhdGlvPTEuNDAgYXE9MToxLjAwAIAAAAAKZYiCH5MUAARbcAAAAAVBmhw/UAAAAAVBmioP1AAAAAVBmjsP1AAAAAVBmkkD9QAAAAVBmllD9QAAAAVBmmmD9QAAAAVBmnnD9QAAAAZBmoiAvUAAAAAFQZqYkfU=';document.body.append(v);wkVid=v}
   await wkVid.play()}
  say('The screen will stay on while Sound Check is open on this device.')
 }catch(e){keepOn.checked=false;say('This device would not keep its screen on. On an iPad or iPhone, set Settings > Display & Brightness > Auto-Lock to Never instead.')}
}
document.addEventListener('visibilitychange',()=>{try{if(keepOn.checked&&document.visibilityState=='visible'){if(navigator.wakeLock&&!wkLock&&!(wkVid&&!wkVid.paused))keepAwake(true);else if(wkVid&&wkVid.paused&&!wkLock)wkVid.play().catch(()=>{})}}catch(e){}});
function alertNew(list){for(const r of list){if(!r.now||issSeen.has(r.title))continue;issSeen.add(r.title);
 alertBar.hidden=false;alertBar.textContent='';alertBar.append(el('b','Problem: '+r.title+'.'),el('span',r.detail));const x=el('button','Dismiss');x.onclick=()=>{alertBar.hidden=true};alertBar.append(x);
 if(alertSnd.checked&&r.title.indexOf('Possible')!=0)alertBeep();try{if(navigator.vibrate&&navigator.userActivation&&navigator.userActivation.hasBeenActive)navigator.vibrate(200)}catch(e){}}}
// ----- room -----
// R18: Safari (WebKit) drops a mouse click if the page replaces the text inside a button between the press and the release.
// So the page never rewrites a control unless its text really changed, and it edits the existing text node in place.
function setTxt(e,t){t=String(t);const f=e.firstChild;if(f&&f.nodeType==3&&e.childNodes.length==1){if(f.data!==t)f.data=t}else if(e.textContent!==t)e.textContent=t}
function setCls(e,c){if(e.className!==c)e.className=c}
function rbSet(t,c){setTxt(bRoom,t);setCls(bRoom,c)}
var rcShut=false;
function rcSet(t,force){try{setTxt(rcStat,t);if(force)rcShut=false;if(!rcShut&&rcBox.hidden)rcBox.hidden=false}catch(e){}}
async function roomGo(){
if(Date.now()-(window.__rgT||0)<700)return;window.__rgT=Date.now();rcSet('Room check button pressed. Starting...',true);try{rcLog.textContent=''}catch(e){}
const box=document.getElementById('rmt')||document.getElementById('rm')||document.body;
const T=t=>{const line=new Date().toLocaleTimeString()+'  '+t;try{box.append(el('div',line))}catch(e){}try{rcLog.append(el('div',line))}catch(e){}};
try{rbSet('Starting...','hot');box.textContent='';T('1. Button pressed.');
const lr=lastLive&&lastLive.room;const s=lr&&lr.state;T('2. The app says the room check is: '+(s||'not known yet')+'.');
if(s=='running'){T('3. Stopping the room check...');await api('roomstop',{});T('4. Stop sent.');rcSet('Stopped.');return}
rm.dataset.err='';rm.textContent='';rmBtn=1;
const on=()=>!!(mic||micMacOn||window.SC_MIC_FAKE);T('3. Microphone is '+(on()?'on':'off')+'.');
if(!on()){rcSet('Starting the microphone. If the browser asks, press Allow.');rm.append(el('div','Starting the microphone first. If your computer asks, press Allow.','card warn'));T('4. Starting the microphone (the browser may ask you to allow it)...');try{await micToggle()}catch(e){T('Microphone problem: '+e)}await new Promise(r=>setTimeout(r,1500));rm.textContent='';T('5. Microphone is now '+(on()?'on':'still off')+(mic&&mic.ac?' (audio '+mic.ac.state+')':'')+'.');
 if(!on()){const why=(document.getElementById('msg')||{}).innerText||'';rmBtn=0;rbSet('Run room check (30 s)','');rcSet('The microphone did not start, so the room check cannot run. '+why);rm.append(el('div','The microphone did not start, so the room check cannot run. '+why,'card warn'));T('The room check was not started because the microphone is off.');return}}
rm.append(el('div','Starting the room check. Pink noise fades in over 3 seconds. Keep the room quiet and press Stop if it is too loud.','card warn'));
rcSet('Starting the room check. Pink noise fades in over 3 seconds. Keep the room quiet.');
T('6. Asking the app to start the room check on: '+(odev.options[odev.selectedIndex]?odev.options[odev.selectedIndex].text:'default output')+', level '+olev.value+' dB...');
await api('roomstart',{device:odev.value?+odev.value:null,level:+olev.value});T('7. The app said OK.');say('Room check running...');setTimeout(()=>{rmBtn=0},1500);
setTimeout(()=>{const r=lastLive&&lastLive.room;T('8. Four seconds later the app reports: '+(r?r.state+(r.out?', playing through '+r.out:'')+(r.error?', problem: '+r.error:''):'nothing')+'.')},4000)
}catch(e){rmBtn=0;rbSet('Run room check (30 s)','');rm.textContent='';T('Problem: '+(e&&e.message||e));rcSet('Problem: '+(e&&e.message||e));try{rm.append(el('div',String(e&&e.message||e),'card warn'))}catch(x){}}}
function roomShow(r){if(r.state=='running'){rcSet((r.out?'Playing pink noise through '+r.out+'. ':'Starting. ')+r.left+(r.left==1?' second':' seconds')+' left. Keep the room quiet.');rbSet('Stop ('+r.left+' s left)','hot');rm.dataset.run='1';rm.dataset.err='';
 {const msg=r.out?('Playing pink noise through: '+r.out+' at '+r.lvl+' dB. If you hear nothing, raise the computer volume or choose another output.'):'Starting the room check...';if(rm.dataset.rs!==msg){rm.dataset.rs=msg;rm.textContent='';rm.append(el('div',msg,'card warn'))}}return}
if(rm.dataset.run=='1'){rm.dataset.run='';rm.dataset.rs='';rcSet(r.state=='done'?'Room check finished. The result is under the button in More, Room check.':(r.error?'Problem: '+r.error:'Stopped.'));if(r.state!='done')rm.textContent=''}
if(rmBtn==0)rbSet('Run room check (30 s)','')
if(r.error&&rm.dataset.err!==r.error){rm.dataset.err=r.error;rm.textContent='';say(r.error);rm.append(el('div','The room check could not play the sound: '+r.error,'card warn'))}
if(r.state=='done'&&r.result&&rm.dataset.done!=JSON.stringify(r.result)){rm.dataset.done=JSON.stringify(r.result);rm.textContent='';say('Room check finished.');
if(!r.result.rows.length)rm.append(el('div','No strong problem frequencies found.','card ok'));
for(const x of r.result.rows){const d=el('div',null,'card '+(x.kind=='peak'?'warn':''));d.append(el('b',x.f+' Hz '+x.kind+' ('+(x.dev>0?'+':'')+x.dev+' dB)'));d.append(el('div',x.text,'mute'));rm.append(d)}
const c=el('canvas');c.width=900;c.height=120;rm.append(c);const g=c.getContext('2d');g.fillStyle='#161a1e';g.fillRect(0,0,900,120);
r.result.bands.forEach((b,i,a)=>{const x=40+i*(860/a.length),h=Math.max(-15,Math.min(15,b.dev))*3;g.fillStyle=Math.abs(b.dev)>=6?'#ff6b5e':'#5fc6b8';g.fillRect(x+2,60-Math.max(h,0),860/a.length-4,Math.abs(h)||1);g.fillStyle='#8d9aa3';g.font=Math.round(11*Math.min(2.2,Math.max(1,700/c.clientWidth)))+'px system-ui';if(i%3==0)g.fillText(b.f<1000?b.f:(b.f/1000).toFixed(1).replace('.0','')+'k',x,116)})}}
// ----- saved sounds -----
const refresh=()=>api('saved',{}).then(j=>{for(const s of[list,lb]){s.textContent='';for(const n of j.names)s.add(new Option(n))}});
async function save(){say('Saving...');const j=await api('save',{name:nm.value,notes:nt.value,types});say('Saved '+j.count+' settings.');refresh()}
async function show(){if(!list.value)return;const j=await api('view',{name:list.value,strip:ch.value});types=Object.assign(types,j.types);nt.value=j.notes;say(ch.value+': '+j.text)}
async function exportIt(){if(!list.value)return;const j=await api('export',{name:list.value});
const a=el('a');a.href=URL.createObjectURL(new Blob([j.html],{type:'text/html'}));a.download=list.value+'.html';a.click();say('Saved '+list.value+'.html to your downloads. Open it and print.')}
async function compare(){if(!list.value||!lb.value)return;const j=await api('compare',{a:list.value,b:lb.value,strip:ch.value});cmpData=j;cmp.textContent='';
if(j.same)cmp.append(el('div','Both sounds have the same settings.','card ok'));
if(j.rows.length){const t=el('table');t.innerHTML='<tr><th>Strip</th><th></th><th></th></tr>';t.rows[0].cells[1].textContent=list.value;t.rows[0].cells[2].textContent=lb.value;
for(const r of j.rows){const tr=el('tr');tr.append(el('td',r.name));tr.append(el('td',r.a));tr.append(el('td',r.b));t.append(tr)}cmp.append(t)}draw()}
async function applySaved(all){if(!list.value)return;const j=await api('applysaved',A({name:list.value,only:all?null:ch.value,faders:gf.checked,gains:gg.checked}));say('Loaded '+j.count+' settings.')}
async function undo(){await api('undo2',A({}));say('Last change undone')}
// ----- level meter L/R -----
let lrData=null,lrHold={l:{v:-120,t:0},r:{v:-120,t:0}},lrClip={l:0,r:0};
function lrShow(d){lrData=d;corrShow(d);const now=Date.now();if(d)for(const k of['l','r']){const x=d[k];if(!x)continue;x.dv=MB.mode=='ppm'?ball('lp'+k,x.peak):MB.mode=='vu'?ball('lv'+k,x.rms):x.rms;if(x.peak>=lrHold[k].v||now-lrHold[k].t>2000){lrHold[k]={v:x.peak,t:now}}if(x.peak>=-0.5)lrClip[k]=now}lrDraw()}
const NSEG=()=>+getComputedStyle(document.documentElement).getPropertyValue('--nseg')||30;
function lrDraw(){const m=$('meters');if(!m)return;const now=Date.now();
 ['l','r'].forEach((k,n)=>{const d=m.children[n];if(!d)return;const x=lrData&&lrData[k],bar=d.children[3],hp=lrHold[k];
  const N=NSEG(),q=db=>Math.round(Math.max(0,Math.min(1,(db+60)/60))*N)/N*100;
  if(!x){bar.firstChild.style.height='0';bar.lastChild.style.display='none';d.children[1].textContent='';d.classList.remove('clip');return}
  bar.firstChild.style.height=q(x.dv!=null?x.dv:x.rms)+'%';const pk=bar.lastChild;pk.style.display=hp.v>-60?'block':'none';pk.style.bottom=Math.min(q(hp.v),100-100/N)+'%';
  d.children[1].textContent=String(Math.round(x.dv!=null?x.dv:x.rms));const clip=now-lrClip[k]<3000;d.classList.toggle('clip',clip);d.children[1].className=clip?'cl':''})}
function lrReset(){lrClip={l:0,r:0};lrHold={l:{v:-120,t:0},r:{v:-120,t:0}};lrDraw()}
// ----- band mode: where each instrument lives -----
let bandMode=false;
const REG=[[20,60,'Sub','kick thump, bass fundamentals, rumble','#7a5cff'],[60,120,'Bass','bass guitar, kick body, low toms','#4c7dff'],[120,250,'Warmth','vocal body, snare body, guitar low end','#2fa8c8'],[250,500,'Mud','boxy and muddy: cut here to clean up','#5fc6b8'],
[500,2000,'Midrange','vocals, guitars, keys, snare','#7fd37f'],[2000,5000,'Presence','vocal clarity, snare crack, kick click','#e8d35c'],[5000,10000,'Brilliance','sibilance, cymbals, hi-hat','#ffb454'],[10000,20000,'Air','cymbal shimmer, sparkle','#ff7a6b']];
const LANES={vocal:[[100,300,'chest'],[1000,4000,'clarity'],[2000,5000,'presence'],[5000,9000,'sibilance']],kick:[[40,100,'thump'],[200,500,'box'],[2000,5000,'beater click']],snare:[[150,250,'body'],[3000,6000,'crack'],[8000,12000,'sizzle']],
toms:[[80,250,'body'],[3000,5000,'attack']],hihat:[[300,1000,'bleed'],[6000,16000,'sizzle']],overheads:[[200,500,'drum wood'],[8000,16000,'cymbals']],bass:[[40,250,'fundamental'],[700,2500,'pick and growl']],
guitar:[[80,200,'low end'],[200,500,'body'],[2000,5000,'bite']],acoustic:[[80,200,'low end'],[200,500,'body'],[5000,12000,'sparkle']],keys:[[80,250,'low end'],[250,1000,'body'],[2000,6000,'bite']],piano:[[80,250,'low end'],[1000,4000,'attack'],[5000,12000,'air']],
brass:[[200,600,'body'],[1000,4000,'bite']],sax:[[200,600,'body'],[2000,5000,'reedy bite']],strings:[[200,500,'warmth'],[2000,6000,'bow noise']],percussion:[[100,300,'body'],[3000,8000,'attack']]};
['backing','speech','choir'].forEach(k=>LANES[k]=LANES.vocal);['organ','synth','accordion','banjo','harmonica','woodwind','trumpet','violin','cello','room','track','fx','full'].forEach(k=>{if(!LANES[k])LANES[k]=LANES.keys});LANES.trumpet=LANES.brass;LANES.violin=LANES.strings;LANES.cello=[[60,200,'fundamental'],[200,500,'warmth'],[2000,5000,'bow']];
function regionAt(f){const r=REG.find(r=>f>=r[0]&&f<r[1]);return r?r[2]+': '+r[3]:''}
function drawRegions(g,w,T,H){g.font='bold 11px system-ui';
 REG.forEach((r,i)=>{const x1=xOf(r[0],w),x2=xOf(Math.min(r[1],20000),w);g.fillStyle=r[4]+(i%2?'18':'28');g.fillRect(x1,T,x2-x1,H);g.fillStyle=r[4];g.fillRect(x1,T+H-3,x2-x1,3);
  g.textAlign='center';const label=x2-x1>90?r[2]+' '+fmtHz(r[0])+'-'+fmtHz(r[1]):r[2];g.fillStyle='#dfe8ee';g.fillText(label,(x1+x2)/2,T+H-8);
  if(x2-x1>150){g.font='10px system-ui';g.fillStyle='#9fb0bb';g.fillText(r[3],(x1+x2)/2,T+H-21);g.font='bold 11px system-ui'}});
 const lanes=LANES[shape.value]||[];g.textAlign='left';lanes.forEach((l,i)=>{const x1=xOf(l[0],w),x2=xOf(l[1],w),y=T+H-40-i*14;g.fillStyle='rgba(255,255,255,.22)';g.fillRect(x1,y,x2-x1,11);g.fillStyle='#fff';g.font='10px system-ui';
  const t=l[2]+' '+fmtHz(l[0])+'-'+fmtHz(l[1]);g.fillText(g.measureText(t).width<x2-x1-4?t:l[2],x1+3,y+9)});g.textAlign='left'}
// ----- listen to one band -----
let hearOn=false,hear=null,hearArm=0;
for(const f of [20,25,31.5,40,50,63,80,100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300,8000,10000,12500,16000,20000])hearBand.add(new Option((f>=1000?f/1000+'k':f)+' Hz',f));hearBand.value=1000;
function hearStop(){if(hear){try{hear.nodes.forEach(n=>n.disconnect())}catch(e){}hear=null}hearOn=false;hearArm=0;bHear.textContent='Listen to this band';bHear.className='';draw()}
function hearBuild(){if(!mic)return;const q=+hearWid.value,f=+hearBand.value,ac=mic.ac,a=ac.createBiquadFilter(),b=ac.createBiquadFilter(),gn=ac.createGain();
 for(const x of[a,b]){x.type='bandpass';x.frequency.value=f;x.Q.value=q}gn.gain.value=+hearVol.value*4;mic.src.connect(a);a.connect(b);b.connect(gn);gn.connect(ac.destination);hear={nodes:[a,b,gn],a,b,gn}}
function hearToggle(){if(hearOn){hearStop();hearMsg.textContent='Stopped.';return}
 if(window.SC_DEMO){hearMsg.textContent='Demo: on a real device this plays only the chosen band of the microphone, through headphones.';return}
 if(!mic){hearMsg.textContent='Press Listen first. This works with the microphone in this browser, not with the mixer input.';return}
 if(!hearArm){hearArm=1;bHear.textContent='Tap again: headphones on?';bHear.className='hot';setTimeout(()=>{if(hearArm==1&&!hearOn){hearArm=0;bHear.textContent='Listen to this band';bHear.className=''}},6000);return}
 hearArm=0;hearBuild();hearOn=true;bHear.textContent='Stop listening to the band';bHear.className='on';hearMsg.textContent='Listening to '+fmtHz(+hearBand.value)+' Hz only. Change the band any time.';draw()}
function hearVolume(){if(hear)hear.gn.gain.value=+hearVol.value*4}
hearBand.onchange=hearWid.onchange=()=>{if(hearOn){hearStop();hearArm=1;hearToggle()}else draw()};
function hearPick(f){const c=NOM.reduce((a,b)=>Math.abs(Math.log(b/f))<Math.abs(Math.log(a/f))?b:a);hearBand.value=c;if(hearOn){hearStop();hearArm=1;hearToggle()}else draw()}
// ----- monitor feedback assistant -----
let FBD={},fbArmed=null;const FBKEY='soundcheck-mix-v1';
try{FBD=JSON.parse(localStorage.getItem(FBKEY)||'{}')}catch(e){}
const fbSave=()=>{try{localStorage.setItem(FBKEY,JSON.stringify(FBD))}catch(e){}};
function mixOptions(){const st=last&&last.strips?last.strips.filter(s=>s.id.startsWith('bus')):[];const keep=fbMix.value;const items=st.length?st.map(s=>[s.id,s.name||('Mix '+s.id.slice(3))]):[1,2,3,4,5,6].map(i=>['mon'+i,'Monitor '+i]);
 const sig=JSON.stringify(items);if(mixOptions.sig==sig)return;mixOptions.sig=sig;fbMix.textContent='';for(const [v,t] of items)fbMix.add(new Option(t,v));if([...fbMix.options].some(o=>o.value==keep))fbMix.value=keep;mixChange()}
const fbList=()=>FBD[fbMix.value]||(FBD[fbMix.value]=[]);
function mixSuggest(e){return{f:e.f,g:e.secs>=3||e.db>-20?-6:-3,q:8}}
function mixChange(){mixShow()}
async function mixGo(){if(licBlock())return;if(fbArmed){fbArmed=null;await api('ringmode',{on:false});bMixGo.textContent='Start ring-out for this mix';bMixGo.className='pri';mixMsg.textContent='Stopped.';return}
 fbArmed=fbMix.value;await api('ringmode',{on:true});bMixGo.textContent='Stop ring-out';bMixGo.className='hot';mixMsg.textContent='Listening for feedback on '+fbMix.selectedOptions[0].text+'. Raise it slowly.'}
function mixClear(){if(licBlock())return;FBD[fbMix.value]=[];fbSave();mixShow()}
function mixMerge(list){if(!fbArmed)return;const arr=FBD[fbArmed]||(FBD[fbArmed]=[]);let ch=false;
 for(const r of list||[]){const k=Math.round(6*Math.log2(r.f/20)),e=arr.find(x=>x.k==k);if(e){if(r.db>e.db){e.db=r.db;ch=true}if(r.secs>e.secs){e.secs=r.secs;ch=true}}else{arr.push({k,f:r.f,db:r.db,secs:r.secs});ch=true}}
 if(ch){fbSave();mixShow()}}
function mixShow(){const arr=fbList();mixTab.textContent='';if(!arr.length){mixTab.className='mute';mixTab.textContent='Nothing rang yet on this mix.';return}mixTab.className='';
 const t=el('table');t.className='ntab';t.innerHTML='<tr><th>#</th><th>Rang at</th><th>Level</th><th>Rang for</th><th>Suggested notch</th><th></th></tr>';
 arr.forEach((e,i)=>{const n=mixSuggest(e),tr=el('tr');tr.append(el('td',String(i+1)),el('td',fmtF(e.f)),el('td',e.db+' dB'),el('td',e.secs+' s'),el('td',n.g+' dB, Q '+n.q+(i>=4?'  (extra)':'')));
  const b=el('button','Apply');b.onclick=()=>mixApply([n],e.f);const td=el('td');td.append(b);tr.append(td);t.append(tr)});mixTab.append(t);
 if(arr.length>4)mixTab.append(el('div','More than 4 notches on one mix means it is too loud for the room. Lower this mix by 2 to 3 dB or move the microphone, instead of adding more notches.','mute'))}
async function mixApply(cuts,f){const id=fbMix.value;if(!id.startsWith('bus')){mixMsg.textContent='No mixer is connected here. Make this cut on the mixer yourself.';return}
 if(!allow.checked){mixMsg.textContent='Tick Allow changes (top right) to let this app make the cut.';return}
 try{await api('applycuts',A({strip:id,cuts:cuts.map(c=>({f:c.f,g:c.g,q:c.q,kind:'cut'}))}));mixMsg.textContent='Applied. Use Undo last change if you do not like it.'}catch(e){}}
function mixApplyAll(){if(licBlock())return;const arr=fbList().slice(0,4);if(!arr.length){mixMsg.textContent='Nothing to apply yet.';return}mixApply(arr.map(e=>Object.assign({},mixSuggest(e),{f:e.f})))}
function mixText(id){const arr=FBD[id]||[],o=[...fbMix.options].find(o=>o.value==id);return (o?o.text:id)+'\n'+(arr.length?arr.map((e,i)=>(i+1)+'. '+fmtF(e.f)+', rang at '+e.db+' dB for '+e.secs+' s: notch '+mixSuggest(e).g+' dB, Q '+mixSuggest(e).q).join('\n'):'nothing rang')}
function mixCopy(){if(licBlock())return;const t=mixText(fbMix.value),done=()=>{mixMsg.textContent='Copied.'},fall=()=>{try{const ta=document.createElement('textarea');ta.value=t;document.body.append(ta);ta.select();document.execCommand('copy');ta.remove();done()}catch(e){mixMsg.textContent=t}};try{navigator.clipboard.writeText(t).then(done,fall)}catch(e){fall()}}
// ----- snapshots -----
let SNAPS=[],snapCmp=null;const SNKEY='soundcheck-snaps-v1';
try{SNAPS=JSON.parse(localStorage.getItem(SNKEY)||'[]')}catch(e){}
const snapSave=()=>{try{localStorage.setItem(SNKEY,JSON.stringify(SNAPS.slice(-8)))}catch(e){}};
function snapFill(){snapSel.textContent='';SNAPS.forEach((s,i)=>snapSel.add(new Option(s.name+' ('+s.time+')',i)));if(snapCmp!=null&&snapCmp<SNAPS.length)snapSel.value=snapCmp}
snapFill();
function snapTake(){const k=lastLive;if(!k||!k.avg||!k.avg.length){snapOut.textContent='Start listening first (or use the demo), play some sound for a few seconds, then take the snapshot.';return}
 const snap={name:snapName.value||('Snapshot '+(SNAPS.length+1)),time:new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}),strip:ch.value,source:shape.value,avg:k.avg.map(v=>Math.round(v*10)/10),bars:(k.bars||[]).map(b=>({f:b.f,db:b.db})),
  levels:k.levels||null,bands:(k.bands||[]).map(b=>({n:b.n,t:b.t,f:b.f,g:b.g,q:b.q})),eqon:k.eqon,issues:(k.issues||[]).map(i=>i.title),off:calOn()?calOff:null};
 SNAPS.push(snap);if(SNAPS.length>8)SNAPS.shift();snapSave();snapName.value='';snapFill();snapSel.value=SNAPS.length-1;snapOut.textContent='Saved "'+snap.name+'". Change something, then press Compare with now.'}
function snapChange(){}
function snapDelete(){if(snapSel.value==='')return;SNAPS.splice(+snapSel.value,1);snapSave();snapCmp=null;snapFill();snapStop();snapOut.textContent=SNAPS.length?'Deleted.':'No snapshots yet.'}
function snapStop(){snapCmp=null;snapDiff.style.display='none';draw()}
function snapDiffData(){const s=SNAPS[snapCmp],k=lastLive;if(!s||!k||!k.bars||!k.bars.length)return null;
 const rows=s.bars.map((b,i)=>({f:b.f,d:Math.round(((k.bars[i]?k.bars[i].db:b.db)-b.db)*10)/10}));
 const eqNow=k.bands||[],chg=[];for(const b of eqNow){const o=s.bands.find(x=>x.n==b.n);if(!o)continue;if(o.f!=b.f||o.g!=b.g||o.q!=b.q||o.t!=b.t){const d=x=>(x.t==0||x.t==5?TYPES[x.t]+' '+fmtF(x.f):fmtF(x.f)+' '+(x.g>0?'+':'')+x.g+' dB Q '+x.q);chg.push('EQ'+b.n+': '+d(o)+'  to  '+d(b))}}
 const now=(k.issues||[]).map(i=>i.title),gone=s.issues.filter(t=>now.indexOf(t)<0),added=now.filter(t=>s.issues.indexOf(t)<0);
 let lvl=null;if(s.levels&&k.levels)lvl=Math.round((k.levels.zf-s.levels.zf)*10)/10;
 return{s,rows,chg,gone,added,lvl}}
function snapCompare(){if(snapSel.value===''){snapOut.textContent='Take a snapshot first.';return}snapCmp=+snapSel.value;snapRefresh();draw()}
function snapRefresh(){if(snapCmp==null)return;const d=snapDiffData();if(!d)return;const o=snapOut;o.className='';o.textContent='';
 const worst=d.rows.slice().sort((a,b)=>Math.abs(b.d)-Math.abs(a.d)).slice(0,3).filter(r=>Math.abs(r.d)>=1);
 o.append(el('div','Compared with "'+d.s.name+'" ('+d.s.time+'). Dashed grey line on the graph is the snapshot.'));
 if(d.lvl!=null)o.append(el('div','Overall level now: '+(d.lvl>0?'+':'')+d.lvl+' dB compared with then.'));
 o.append(el('div',worst.length?'Biggest changes: '+worst.map(r=>fmtHz(r.f)+' Hz '+(r.d>0?'+':'')+r.d+' dB').join(', ')+'.':'No band changed by more than 1 dB.'));
 if(d.chg.length)for(const c of d.chg)o.append(el('div',c,'tag2'));else o.append(el('div','The EQ on this channel is the same as in the snapshot.'));
 if(d.gone.length)o.append(el('div','Problems gone: '+d.gone.join(', ')+'.'));if(d.added.length)o.append(el('div','New problems: '+d.added.join(', ')+'.'));
 snapDiff.style.display='block';const {g,w,h}=geo(snapDiff);g.fillStyle='#161a1e';g.fillRect(0,0,w,h);const n=d.rows.length,bw=(w-40)/n;g.font='10px system-ui';
 g.fillStyle='rgba(150,165,175,.3)';g.fillRect(30,h/2-10,w-40,1);d.rows.forEach((r,i)=>{const x=34+i*bw,v=Math.max(-12,Math.min(12,r.d)),hh=v/12*(h/2-26);g.fillStyle=Math.abs(r.d)>=3?(r.d>0?'#ff9f5e':'#6cb8ff'):'#5fc6b8';g.fillRect(x+1,h/2-10-Math.max(hh,0),bw-2,Math.max(Math.abs(hh),1));
  if(i%3==0){g.fillStyle='#8d9aa3';g.textAlign='center';g.fillText(fmtHz(r.f),x+bw/2,h-4)}});g.textAlign='left';g.fillStyle='#8d9aa3';g.fillText('+12',2,18);g.fillText('-12',2,h-24);g.fillText('0',10,h/2-6)}
// ----- report -----
const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function repBars(kind){const k=lastLive;const b=kind=='avg'?(k&&k.bars):(k&&k.barslive&&k.barslive.length?k.barslive:k&&k.bars);return b&&b.length?wsBars(b):[]}
async function repBuild(print){if(licBlock())return;draw();let act=null;try{act=await api('actlog',{})}catch(e){}const k=lastLive||{},lv=k.levels,d=new Date(),title=repTitle.value||'Sound check report';let logo='';try{logo=localStorage.getItem(LOGOKEY)||''}catch(e){}
 const row=(a,b)=>'<tr><td>'+esc(a)+'</td><td>'+esc(b)+'</td></tr>';
 let h='<!doctype html><meta charset=utf-8><title>'+esc(title)+'</title><style>body{font:14px system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#111}h1{margin:0}h2{margin-top:26px;border-bottom:1px solid #ccc;padding-bottom:4px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:4px 8px;text-align:left;vertical-align:top;font-size:13px}img{max-width:100%;border:1px solid #ccc}.m{color:#555}.hd{display:flex;align-items:center;gap:16px;border-bottom:3px solid #17917f;padding-bottom:10px;margin-bottom:6px}.hd img.lg{max-height:56px;width:auto;border:0}.sum{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0}.sum div{border:1px solid #ccc;border-radius:6px;padding:6px 10px;font-size:11px;color:#555}.sum b{display:block;font-size:18px;color:#111}.ok{color:#168a3a}.bad{color:#c4291c}@media print{body{margin:0;max-width:none}h2{break-after:avoid}table,img{break-inside:avoid}}</style>';
 const SP=splStats(),lcn=lcCounts(lcIds()),ld=loudLast,lim=calOn()&&calLimit!=null?calLimit:null,tile=(a,b)=>'<div>'+esc(a)+'<b>'+esc(b)+'</b></div>';
 h+='<div class=hd>'+(logo?'<img class=lg src="'+logo+'">':'')+'<div><h1>'+esc(title)+'</h1><div class=m>'+esc([repVenue.value,repEng.value?'Engineer: '+repEng.value:'',d.toLocaleString()].filter(Boolean).join('  |  '))+'</div></div></div>';
 h+='<div class=sum>'+tile('Level, last 15 min (LAeq)',lv&&lv.aeq15!=null?fmtLv(lv.aeq15)+' '+unit():'--')+tile('Limit',lim!=null?lim+' dB':'none set')+tile('Loudness, integrated',ld&&ld.i!=null?ld.i.toFixed(1)+' LUFS':'--')+tile('True peak',ld&&ld.tp!=null?ld.tp.toFixed(1)+' dBTP':'--')+'</div>';if(repNotes.value)h+='<p>'+esc(repNotes.value).replace(/\n/g,'<br>')+'</p>';
 h+='<h2>Setup</h2><table>'+row('Channel',ch.value&&ch.selectedOptions[0]?ch.selectedOptions[0].text:'')+row('Source type',shape.selectedOptions[0].text)+row('Weighting',wt+(wt=='Z'?' (flat)':''))+row('Level units',calOn()?'dB SPL (calibrated, offset '+calOff+' dB)':'dB FS (not calibrated)')+row('Averaging',avgTau?avgTau+' s':'since restart')+'</table>';
 if(lv)h+='<h2>Sound level</h2><table>'+row('Level now (L'+wt+'F)',fmtLv(wt=='A'?lv.af:wt=='C'?lv.cf:lv.zf)+' '+unit())+row('Average since restart (L'+wt+'eq)',fmtLv(wt=='A'?lv.aeq:wt=='C'?lv.ceq:lv.zeq)+' '+unit())+row('Last 15 minutes (LAeq)',fmtLv(lv.aeq15)+' '+unit())+row('Loudest (LAFmax)',fmtLv(lv.amax)+' '+unit())+row('Peak',fmtLv(lv.peak)+' '+unit())+(calLimit!=null&&calOn()?row('Limit',calLimit+' dB'):'')+'</table>';
 try{h+='<h2>Spectrum</h2><img src="'+cv.toDataURL('image/png')+'">'}catch(e){}
 const ba=repBars('avg');if(ba.length){h+='<h2>1/3-octave levels (average)</h2><table><tr>'+ba.map(b=>'<th>'+fmtHz(b.f)+'</th>').join('')+'</tr><tr>'+ba.map(b=>'<td>'+b.db.toFixed(0)+'</td>').join('')+'</tr></table>'}
 if(ld)h+='<h2>Loudness</h2><table>'+row('Momentary',ld.m==null?'--':ld.m.toFixed(1)+' LUFS')+row('Short-term (3 s)',ld.s==null?'--':ld.s.toFixed(1)+' LUFS')+row('Integrated',ld.i==null?'--':ld.i.toFixed(1)+' LUFS')+row('True peak',ld.tp==null?'--':ld.tp.toFixed(1)+' dBTP')+row('Measured on',ld.stereo?'Stereo (left and right)':'One channel')+'</table>';
 if(SP.n){splDraw();h+='<h2>Sound level log</h2><table>'+row('Logged',fmtDur(SP.secs))+row('LAeq over the whole log',SP.leq.toFixed(1)+' '+unit())+row('Loudest 5 seconds',SP.max.toFixed(1)+' '+unit())+(SP.lim!=null?row('Limit',SP.lim+' dB')+row('Time over the limit',SP.over?fmtDur(SP.over)+' ('+SP.pct+'% of the log)':'never'):'')+'</table>';try{h+='<img src="'+splCv.toDataURL('image/png')+'" style="margin-top:8px">'}catch(e){}}
 {const ids=lcIds(),n=ids.filter(id=>lc.res[id]).length;if(n){h+='<h2>Line check</h2><table><tr><th>Ch</th><th>Name</th><th>Result</th><th>Peak</th><th>Note</th></tr>'+ids.map(id=>{const r=lc.res[id];return'<tr><td>'+lcNum(id)+'</td><td>'+esc(lcName(id))+'</td><td class='+(r?(r.st=='ok'?'ok':r.st=='fault'?'bad':''):'')+'>'+(r?(r.st=='ok'?'OK':r.st=='fault'?'FAULT':'Skipped'):'Not checked')+'</td><td>'+(r&&r.peak!=null?r.peak+' dB FS':'')+'</td><td>'+esc(r&&r.note||'')+'</td></tr>'}).join('')+'</table><p>'+lcn.ok+' OK, '+lcn.fault+' fault'+(lcn.fault==1?'':'s')+', '+lcn.skip+' skipped, '+lcn.todo+' not checked.</p>'}}
 h+='<h2>Problems</h2>';if(issList.length)h+='<table><tr><th>Problem</th><th>What to do</th><th>Started</th><th>Lasted</th></tr>'+issList.map(r=>'<tr><td>'+esc(r.title)+'</td><td>'+esc(r.detail)+'</td><td>+'+r.t+' s</td><td>'+r.secs+' s'+(r.now?' (still happening)':'')+'</td></tr>').join('')+'</table>';else h+='<p>Nothing found.</p>';
 const mixes=Object.keys(FBD).filter(id=>FBD[id].length);if(mixes.length){h+='<h2>Monitor feedback: notches</h2>';for(const id of mixes){h+='<h3>'+esc(mixText(id).split('\n')[0])+'</h3><table><tr><th>#</th><th>Rang at</th><th>Level</th><th>For</th><th>Notch</th></tr>'+FBD[id].map((e,i)=>'<tr><td>'+(i+1)+'</td><td>'+fmtF(e.f)+'</td><td>'+e.db+' dB</td><td>'+e.secs+' s</td><td>'+mixSuggest(e).g+' dB, Q '+mixSuggest(e).q+'</td></tr>').join('')+'</table>'}}
 if(k.bands&&k.bands.length)h+='<h2>EQ on this channel</h2><table><tr><th>Band</th><th>Type</th><th>Frequency</th><th>Gain</th><th>Q</th></tr>'+k.bands.map(b=>'<tr><td>'+b.n+'</td><td>'+TYPES[b.t]+'</td><td>'+fmtF(b.f)+'</td><td>'+(b.t==0||b.t==5?'':b.g+' dB')+'</td><td>'+(b.t==0||b.t==5?'':b.q)+'</td></tr>').join('')+'</table>'+(k.eqon===false?'<p>EQ is switched off.</p>':'');
 if(snapCmp!=null){const sd=snapDiffData();if(sd){h+='<h2>Compared with snapshot "'+esc(sd.s.name)+'" ('+esc(sd.s.time)+')</h2>'+(sd.lvl!=null?'<p>Overall level change: '+(sd.lvl>0?'+':'')+sd.lvl+' dB</p>':'')+'<table><tr>'+sd.rows.map(r=>'<th>'+fmtHz(r.f)+'</th>').join('')+'</tr><tr>'+sd.rows.map(r=>'<td>'+(r.d>0?'+':'')+r.d+'</td>').join('')+'</tr></table>'+(sd.chg.length?'<p>'+sd.chg.map(esc).join('<br>')+'</p>':'<p>EQ unchanged.</p>')}}
 if(act&&act.items&&act.items.length)h+='<h2>Changes sent to the mixer</h2><table><tr><th>Time</th><th>Change</th></tr>'+act.items.slice().reverse().map(a=>'<tr><td>'+new Date(a.t*1000).toLocaleTimeString()+'</td><td>'+esc(a.text)+(a.undo?' (undo)':'')+'</td></tr>').join('')+'</table>';
 h+='<p class=m style="margin-top:30px">Made with Sound Check version 1.0 (build 1). Built by Darren Morgan. &copy; 2026 Darren Morgan, PP Records UK. All rights reserved.</p>';
 if(print){h+='<script>addEventListener("load",function(){setTimeout(function(){print()},500)})<\/script>';const u=URL.createObjectURL(new Blob([h],{type:'text/html'})),wnd=window.open(u,'_blank');setTimeout(()=>URL.revokeObjectURL(u),60000);
  if(wnd){const ios=/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);say(ios?'In the print window, pinch outwards on the page to open it as a PDF, then tap the share button and choose Save to Files.':'Choose Save as PDF in the print window.');return}say('The browser blocked the print window. Saving the report instead: open it and print it from there.')}
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([h],{type:'text/html'}));a.download='SoundCheck-report-'+d.toISOString().slice(0,10)+'.html';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);say('Report saved to your downloads.')}
function repCsv(){if(licBlock())return;const live=repBars('live'),avg=repBars('avg');if(!live.length&&!avg.length){say('Nothing to save yet. Start listening first.');return}
 const rows=['frequency_hz,live_'+unit().replace(' ','_')+(wt=='Z'?'':'_'+wt)+',average_'+unit().replace(' ','_')+(wt=='Z'?'':'_'+wt)];(live.length?live:avg).forEach((b,i)=>rows.push(b.f+','+b.db.toFixed(1)+','+(avg[i]?avg[i].db.toFixed(1):'')));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.join('\n')],{type:'text/csv'}));a.download='SoundCheck-levels.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
// ----- drawing -----
let wt='Z',calOff=null,calLimit=null,micCal=null,micName='',avgTau=3,liveTau=0.125;
const CALKEY='soundcheck-cal-v1',wcache={};
function saveCal(){try{localStorage.setItem(CALKEY,JSON.stringify({off:calOff,lim:calLimit,mic:micCal,micName,wt,avg:avgTau,resp:liveTau,lvl:calLvl.value}))}catch(e){}}
function loadCal(){try{const o=JSON.parse(localStorage.getItem(CALKEY)||'null');if(!o)return;calOff=o.off??null;calLimit=o.lim??null;micCal=o.mic||null;micName=o.micName||'';wt=o.wt||'Z';avgTau=o.avg??3;liveTau=o.resp??0.125;
 wts.value=wt;avgSel.value=String(avgTau);respSel.value=String(liveTau);if(o.lvl)calLvl.value=o.lvl;if(calLimit!=null)calLim.value=calLimit}catch(e){}}
function pushCal(){api('cal',{offset:calOff,limit:calLimit,mic:micCal}).catch(()=>{});api('avgtime',{tau:avgTau}).catch(()=>{});api('liveresp',{tau:liveTau}).catch(()=>{})}
function calChange(){calLimit=calLim.value===''?null:+calLim.value;avgTau=+avgSel.value;liveTau=+respSel.value;saveCal();pushCal();levelShow(lastLive)}
const calOn=()=>calOff!=null;
/* IEC 61672 weighting, in dB */
function wdb(f,k){if(k=='Z')return 0;const f2=f*f,ra=12194*12194*f2*f2/((f2+20.6*20.6)*Math.sqrt((f2+107.7*107.7)*(f2+737.9*737.9))*(f2+12194*12194)),rc=12194*12194*f2/((f2+20.6*20.6)*(f2+12194*12194));
 return k=='A'?20*Math.log10(ra)+2.0:20*Math.log10(rc)+0.06}
const off=()=>calOn()?calOff:0;
function wgrid(n){const key=wt+n;if(!wcache[key])wcache[key]=Array.from({length:n},(_,i)=>wdb(20*Math.pow(1000,i/(n-1)),wt));return wcache[key]}
function ws(a){if(!a||!a.length)return a;const w=wgrid(a.length),o=off();return a.map((v,i)=>v+w[i]+o)}
const wsBars=b=>b.map(x=>({f:x.f,db:x.db+wdb(x.f,wt)+off()}));
const unit=()=>calOn()?'dB SPL':'dB FS';
function fmtLv(v){return v==null?'--':(v+off()).toFixed(1)}
function levelShow(m){const lv=m&&m.levels;calNote.textContent=calOn()?('Calibrated: readings are dB SPL.'+(micCal?' Microphone correction file in use'+(micName?' ('+micName+')':'')+'.':'')):'Not calibrated yet, so the numbers are dB FS (digital level), not dB SPL. Open Calibrate under the More tab to calibrate.';
 const W=wt,pick=(z,a,c)=>W=='A'?a:W=='C'?c:z;
 lvT1.textContent='Level now (L'+W+'F)';lvT2.textContent='Average since restart (L'+W+'eq)';lvT3.textContent='Last 15 minutes (LAeq)';lvT4.textContent='Loudest (LAFmax)';lvT5.textContent='Peak (unweighted)';
 if(!lv){for(const i of [1,2,3,4,5])$('lv'+i).textContent='--';limbar.hidden=true;limTxt.textContent='';lvSecs.textContent='';return}
 lv1.textContent=fmtLv(pick(lv.zf,lv.af,lv.cf));lv2.textContent=fmtLv(pick(lv.zeq,lv.aeq,lv.ceq));lv3.textContent=fmtLv(lv.aeq15);lv4.textContent=fmtLv(lv.amax);lv5.textContent=fmtLv(lv.peak);
 lvSecs.textContent='Averaged over '+Math.round(lv.secs)+' seconds. Unit: '+unit()+'.';
 const lim=calOn()&&calLimit!=null?calLimit:null;limbar.hidden=lim==null;lv3.parentNode.classList.remove('over');
 if(lim!=null&&lv.aeq15!=null){const cur=lv.aeq15+calOff,pct=Math.max(0,Math.min(100,(cur-(lim-30))/30*100));limbar.firstChild.style.width=pct+'%';limbar.firstChild.style.background=cur>lim?'#ff6b5e':cur>lim-3?'#ffb454':'#5fc6b8';
  limTxt.textContent='Limit '+lim+' dB. LAeq over 15 minutes: '+cur.toFixed(1)+' dB'+(cur>lim?'. OVER THE LIMIT, turn it down.':'.');lv3.parentNode.classList.toggle('over',cur>lim)}
 else limTxt.textContent=calLimit!=null&&!calOn()?'A limit needs a calibrated level. Calibrate first.':''}
async function levelReset(){try{await api('reset',{})}catch(e){}}
async function calibrate(){const lv=lastLive&&lastLive.levels;if(!lv||lv.b1k==null||lv.b1k<-80){calMsg.textContent='No calibrator tone heard. Start listening first, put the calibrator on the microphone and switch it on.';return}
 const known=+calLvl.value;if(!isFinite(known)){calMsg.textContent='Type the calibrator level, for example 94.';return}
 calOff=Math.round((known-lv.b1k)*100)/100;saveCal();pushCal();calMsg.textContent='Done. '+lv.b1k.toFixed(1)+' dB FS now reads '+known.toFixed(1)+' dB SPL (offset '+calOff.toFixed(1)+' dB). Switch the calibrator off.';levelShow(lastLive)}
function calClear(){calOff=null;calLimit=null;calLim.value='';micCal=null;micName='';micFile.value='';saveCal();pushCal();calMsg.textContent='Calibration cleared.';levelShow(lastLive)}
function micFileLoad(f){if(!f)return;const r=new FileReader();r.onload=()=>{const pts=[];let sens=null;for(const line of String(r.result).split(/\r?\n/)){const sm=line.match(/Sens\s*Factor\s*=\s*(-?[\d.]+)/i);if(sm)sens=+sm[1];
 const p=line.trim().split(/[\s,;\t]+/).map(Number);if(p.length>=2&&isFinite(p[0])&&isFinite(p[1])&&p[0]>0&&Math.abs(p[1])<60)pts.push([p[0],p[1]])}
 if(pts.length<5){calMsg.textContent='That file has no frequency and dB pairs I can read.';micCal=null;micName='';saveCal();pushCal();return}
 micCal=pts;micName=f.name;saveCal();pushCal();calMsg.textContent='Microphone file loaded: '+pts.length+' points'+(sens!=null?'. Its sensitivity ('+sens+' dB) is not used. Calibrate with a calibrator.':'.');levelShow(lastLive)};r.readAsText(f)}
let smoothOct=0.0833,series='live',scaleSel='100',cursor=null,chipKey='';
const L=48,R=14,TYPES=['Low cut','Low shelf','Peak','VEQ','High shelf','High cut'];
const NOM=[20,25,31.5,40,50,63,80,100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300,8000,10000,12500,16000,20000];
const MAJ=new Set([20,50,100,200,500,1000,2000,5000,10000,20000]);
const fmtHz=f=>f>=1000?(+(f/1000).toFixed(f>=10000?1:2))+'k':String(+f.toFixed(1));
const fmtF=f=>f>=1000?(+(f/1000).toFixed(2))+' kHz':Math.round(f)+' Hz';
const xOf=(f,w)=>L+Math.log(f/20)/Math.log(1000)*(w-L-R),fOf=(x,w)=>20*Math.pow(1000,(x-L)/(w-L-R));
function smooth(a,oct){if(!oct||!a||a.length<3)return a;const k=Math.max(1,Math.round(oct/2/(Math.log2(1000)/(a.length-1)))),o=new Array(a.length);
for(let i=0;i<a.length;i++){let s=0,n=0;for(let j=Math.max(0,i-k);j<=Math.min(a.length-1,i+k);j++){s+=Math.pow(10,a[j]/10);n++}o[i]=10*Math.log10(s/n)}return o}
function geo(c){const dpr=window.devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;
if(c.width!=Math.round(w*dpr)||c.height!=Math.round(h*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr)}
const g=c.getContext('2d');g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,w,h);return{g,w,h}}
function axisX(g,w,h,T,B){const placed=[[],[]];g.font='10px system-ui';g.textAlign='center';
for(const f of NOM){g.fillStyle=MAJ.has(f)?'rgba(150,165,175,.30)':'rgba(150,165,175,.12)';g.fillRect(Math.round(xOf(f,w)),T,1,h-B-T)}
const order=NOM.map((f,i)=>[f,i]).sort((p,q)=>(MAJ.has(q[0])-MAJ.has(p[0]))||p[1]-q[1]);
for(const [f,i] of order){const row=i%2,x=xOf(f,w),t=fmtHz(f),tw=g.measureText(t).width;if(placed[row].some(p=>Math.abs(p.x-x)<(p.w+tw)/2+3))continue;placed[row].push({x,w:tw});
g.fillStyle=MAJ.has(f)?'#c3ced6':'#8795a0';g.fillText(t,x,h-B+13+row*12)}
g.textAlign='left'}
const bandOn=b=>b.t==0?b.f>25:b.t==5?b.f<18000:Math.abs(b.g)>=0.5;
function bandMarkers(g,w,h,bands,eqon){if(!bands)return;const r=9,y=h-14,items=bands.map(b=>({b,x:xOf(Math.max(20,Math.min(20000,b.f)),w)})).sort((p,q)=>p.x-q.x);
let prev=-1e9;for(const it of items){it.dx=Math.max(it.x,prev+2*r+3);prev=it.dx}
let lim=w-R-r;for(let i=items.length-1;i>=0;i--){items[i].dx=Math.min(items[i].dx,lim);lim=items[i].dx-2*r-3}
g.font='bold 11px system-ui';g.textAlign='center';
for(const it of items){const on=bandOn(it.b)&&eqon!==false;
g.strokeStyle=on?'#e9dfa8':'#55626b';g.lineWidth=1;g.beginPath();g.moveTo(it.x,y-r-6);g.lineTo(it.dx,y-r);g.stroke();
g.beginPath();g.arc(it.dx,y,r,0,7);g.fillStyle=on?'#e9dfa8':'#1b2227';g.fill();g.stroke();
g.fillStyle=on?'#222':'#8795a0';g.fillText(it.b.n,it.dx,y+4)}
g.textAlign='left'}
function trace(g,arr,Y,PW){g.beginPath();arr.forEach((v,i)=>{const x=L+i/(arr.length-1)*PW,y=Y(v);i?g.lineTo(x,y):g.moveTo(x,y)})}
function bandsFrom(spec){const out=[];for(let q=-14;q<=12;q++){const c=1000*Math.pow(2,q/3),lo=c/Math.pow(2,1/6),hi=c*Math.pow(2,1/6);let s=0,n=0,b=0,bd=1e9;
for(let i=0;i<spec.length;i++){const f=XS_F(i,spec.length);if(f>=lo&&f<hi){s+=Math.pow(10,spec[i]/10);n++}const d=Math.abs(f-c);if(d<bd){bd=d;b=i}}
if(!n){s=Math.pow(10,spec[b]/10);n=1}out.push({f:Math.round(c),db:10*Math.log10(s/n)})}return out}
function draw(){const j=last,k=lastLive;if(!j)return;
const jsp=ws(j.spectrum);
const barData=(series=='avg'&&k&&k.bars&&k.bars.length)?wsBars(k.bars):(k&&k.barslive&&k.barslive.length)?wsBars(k.barslive):(jsp&&jsp.length>50?bandsFrom(jsp):(k&&k.bars&&wsBars(k.bars))||[]);
const {g,w,h}=geo(cv),T=16,B=64,H=h-T-B,PW=w-L-R;
const live=smooth(jsp,smoothOct),avgS=k&&k.avg.length?smooth(ws(k.avg),smoothOct):null,main=series=='avg'&&avgS?avgS:live;
let yTop=calOn()?120:0,span=+scaleSel||100;
if(scaleSel=='auto'){const mx=Math.max(...main.slice(8));yTop=Math.min(10,Math.ceil((mx+8)/10)*10);span=70}
const Y=db=>T+Math.max(0,Math.min(1,(yTop-db)/span))*H;
{const bg=g.createLinearGradient(0,T,0,T+H);bg.addColorStop(0,'rgba(95,198,184,.06)');bg.addColorStop(1,'rgba(0,0,0,.28)');g.fillStyle=bg;g.fillRect(L,T,PW,H)}
const step=span>80?20:10;g.font='11px system-ui';g.textAlign='right';
for(let d=yTop;d>=yTop-span&&mode!='wf';d-=step){const y=Y(d);g.fillStyle='rgba(150,165,175,.2)';g.fillRect(L,Math.round(y),PW,1);if(d-step>=yTop-span){g.fillStyle='rgba(150,165,175,.06)';g.fillRect(L,Math.round(Y(d-step/2)),PW,1)}g.fillStyle='#93a1ab';g.fillText(d,L-6,y+4)}
g.textAlign='right';g.fillStyle='#93a1ab';g.fillText(unit()+(wt=='Z'?'':' ('+wt+')'),w-R,T-4);g.textAlign='left';axisX(g,w,h,T,B);
if(mode=='wf')wfDraw(g,w,T,H,PW,yTop,span);
if(bandMode)drawRegions(g,w,T,H);
{const ZR={Boom:[80,200],Mud:[200,500],Sibilance:[5000,9000],'Low rumble':[20,60]};
 for(const r of issList)if(r.now&&ZR[r.title]){const [a,b]=ZR[r.title],x1=xOf(a,w),x2=xOf(b,w);g.fillStyle='rgba(255,180,84,.11)';g.fillRect(x1,T,x2-x1,H);g.fillStyle='#ffb454';g.font='10px system-ui';g.textAlign='left';g.fillText(r.title.toUpperCase(),x1+4,T+H-6)}}
if(hearOn){const f=+hearBand.value,x1=xOf(f/1.122,w),x2=xOf(f*1.122,w);g.fillStyle='rgba(255,220,120,.18)';g.fillRect(x1,T,x2-x1,H);g.strokeStyle='#ffdc78';g.strokeRect(x1,T,x2-x1,H)}
if(snapCmp!=null&&SNAPS[snapCmp]&&mode!='wf'){trace(g,smooth(ws(SNAPS[snapCmp].avg),smoothOct),Y,PW);g.strokeStyle='rgba(215,222,228,.85)';g.lineWidth=1.6;g.setLineDash([2,4]);g.stroke();g.setLineDash([])}
if(k&&k.target.length&&mode!='wf'){trace(g,ws(k.target),Y,PW);g.strokeStyle='rgba(255,255,255,.85)';g.lineWidth=1.5;g.setLineDash([6,5]);g.stroke();g.setLineDash([])}
const teal='#5fc6b8';
const drawBars=()=>{const wide=PW/27>34;for(const b of barData){const x=xOf(b.f/1.122,w),x2=xOf(b.f*1.122,w),y=Y(b.db);g.fillStyle='rgba(95,198,184,.55)';g.fillRect(x+1,y,x2-x-2,T+H-y);
if(wide&&y<T+H-16){g.fillStyle='#c3ced6';g.font='10px system-ui';g.textAlign='center';g.fillText(b.db.toFixed(0),(x+x2)/2,y-3);g.textAlign='left'}}};
const drawCurve=()=>{const p=barData.map(b=>[xOf(b.f,w),Y(b.db)]);g.strokeStyle=teal;g.lineWidth=3;g.beginPath();g.moveTo(p[0][0],p[0][1]);
for(let i=0;i<p.length-1;i++){const a=p[Math.max(0,i-1)],c=p[i],d=p[i+1],e=p[Math.min(p.length-1,i+2)];
g.bezierCurveTo(c[0]+(d[0]-a[0])/6,c[1]+(d[1]-a[1])/6,d[0]-(e[0]-c[0])/6,d[1]-(e[1]-c[1])/6,d[0],d[1])}g.stroke();
g.fillStyle=teal;for(const q of p){g.beginPath();g.arc(q[0],q[1],3,0,7);g.fill()}};
if(mode=='wf'){}
else if(mode=='bars'&&barData.length)drawBars();
else if(mode=='curve'&&barData.length)drawCurve();
else{
 if(series!='avg'||!avgS){const gr=g.createLinearGradient(0,T,0,T+H);gr.addColorStop(0,'rgba(95,198,184,.32)');gr.addColorStop(1,'rgba(95,198,184,0)');
  trace(g,live,Y,PW);g.lineTo(L+PW,T+H);g.lineTo(L,T+H);g.closePath();g.fillStyle=gr;g.fill();
  trace(g,live,Y,PW);g.strokeStyle=teal;g.lineWidth=1.8;g.shadowColor='rgba(95,198,184,.55)';g.shadowBlur=9;g.stroke();g.shadowBlur=0}
 if(avgS&&series!='live'){trace(g,avgS,Y,PW);g.strokeStyle='#ffb454';g.lineWidth=series=='avg'?2:1.6;g.stroke()}}
if(peakOn&&peak.length&&mode!='wf'){trace(g,ws(smooth(peak,smoothOct)),Y,PW);g.strokeStyle='#8d9aa3';g.lineWidth=1;g.stroke()}
if(avgS&&preview.length&&mode!='wf'){trace(g,avgS.map((v,i)=>v+preview[i]),Y,PW);g.strokeStyle='#b79cff';g.lineWidth=2;g.stroke()}
const mark=(f,t,col,y)=>{const x=xOf(f,w);g.fillStyle=col;g.fillRect(Math.round(x)-1,y,2,T+H-y);g.font='11px system-ui';g.fillText(t,x+4,y+11)};
const bands=k&&k.bands;
if(bands&&w>=600)bands.forEach((b,i)=>{if(bandOn(b)&&k.eqon!==false)mark(b.f,'EQ'+b.n+' '+(b.t==0||b.t==5?TYPES[b.t]:(b.g>0?'+':'')+b.g),'rgba(233,223,168,.85)',T+34+i*14)});
for(const c of cuts)mark(c.f,(c.kind=='hpf'?'low cut ':c.g>0?'+':'')+(c.kind=='hpf'?'':c.g),'#b79cff',T+16);
for(const r of j.ring)mark(r.f,'ringing '+fmtF(r.f),'#ff6b5e',T);
bandMarkers(g,w,h,bands,k&&k.eqon);
// peak and cursor readouts
let pi=0;for(let i=1;i<main.length;i++){if(XS_F(i,main.length)>=30&&main[i]>main[pi]||XS_F(pi,main.length)<30)pi=i}
const pf=XS_F(pi,main.length);pk.textContent='Peak '+fmtF(pf)+'  '+main[pi].toFixed(1)+' dB';{const px=xOf(pf,w),py=Y(main[pi]);g.fillStyle='#ffd166';g.beginPath();g.moveTo(px,py-2);g.lineTo(px-5,py-11);g.lineTo(px+5,py-11);g.closePath();g.fill()}
if(cursor!=null&&cursor>=L&&cursor<=w-R){const f=fOf(cursor,w),idx=Math.max(0,Math.min(main.length-1,Math.round((cursor-L)/PW*(main.length-1))));
g.strokeStyle='rgba(255,255,255,.55)';g.lineWidth=1;g.setLineDash([3,3]);g.beginPath();g.moveTo(cursor,T);g.lineTo(cursor,T+H);g.stroke();g.setLineDash([]);
const near=NOM.reduce((a,b)=>Math.abs(Math.log(b/f))<Math.abs(Math.log(a/f))?b:a);
const wv=mode=='wf'?wfAt(idx):null,cv_=wv?wv.v:main[idx];const t=fmtF(f)+'   '+cv_.toFixed(1)+' dB'+(wv?'   '+wv.age.toFixed(0)+' s ago':'');g.font='12px system-ui';const tw=g.measureText(t).width+14,tx=Math.min(w-tw-4,cursor+10);
g.fillStyle='rgba(16,21,26,.92)';g.fillRect(tx,T+2,tw,20);g.strokeStyle='#4a5963';g.strokeRect(tx+.5,T+2.5,tw-1,19);g.fillStyle='#fff';g.fillText(t,tx+7,T+16);
place.textContent=fmtF(f)+'  |  '+cv_.toFixed(1)+' dB'+(wv?' ('+wv.age.toFixed(0)+' s ago)':'')+'  |  nearest 1/3-octave band: '+fmtHz(near)+' Hz'+(bandMode&&regionAt(f)?'  |  '+regionAt(f):'')}
drawEQ(k)}
const XS_F=(i,n)=>20*Math.pow(1000,i/(n-1));
function drawEQ(k){const {g,w,h}=geo(cv2),T=10,B=48,H=h-T-B,PW=w-L-R,Y2=v=>T+H/2-Math.max(-15,Math.min(15,v))/15*(H/2);
g.font='11px system-ui';g.textAlign='right';
for(const d of[-12,-6,0,6,12]){g.fillStyle=d==0?'rgba(150,165,175,.4)':'rgba(150,165,175,.16)';g.fillRect(L,Math.round(Y2(d)),PW,1);g.fillStyle='#93a1ab';g.fillText((d>0?'+':'')+d,L-6,Y2(d)+4)}
g.textAlign='left';g.fillText('dB',8,T+4);axisX(g,w,h,T,B);
const ln=(arr,col,wd,dash)=>{trace(g,arr,Y2,PW);g.strokeStyle=col;g.lineWidth=wd;g.setLineDash(dash||[]);g.stroke();g.setLineDash([])};
if(k&&k.eq.length){if(preview.length)ln(k.eq.map((v,i)=>v+preview[i]),'#b79cff',2);ln(k.eq,'#e9dfa8',2)}
if(cmpData){ln(cmpData.curves.a,'#ffffff',1.5,[5,4]);ln(cmpData.curves.b,'#ff9fd0',1.5,[2,3]);g.fillStyle='#fff';g.fillText('dashed: '+list.value+' and '+lb.value,L+8,T+12)}
bandMarkers(g,w,h,k&&k.bands,k&&k.eqon)}
function bandChips(k){if(!k||!k.bands)return;const key=JSON.stringify(k.bands)+k.eqon;if(key==chipKey)return;chipKey=key;bandrow.textContent='';
for(const b of k.bands){const on=bandOn(b)&&k.eqon!==false,c=el('span',null,'chip'+(on?'':' off'));c.append(el('i',b.n));
const txt=b.t==0||b.t==5?TYPES[b.t]+' '+fmtF(b.f):on?TYPES[b.t]+' '+fmtF(b.f)+'  '+(b.g>0?'+':'')+b.g.toFixed(1)+' dB  Q '+b.q.toFixed(1):'flat';
c.append(document.createTextNode(' '+txt));bandrow.append(c)}
if(k.eqon===false)bandrow.append(el('span','EQ is switched off on this channel','mute'))}
cv.onpointermove=e=>{const r_=cv.getBoundingClientRect();cursor=e.clientX-r_.left;cursorY=e.clientY-r_.top;draw()};
cv.onpointerdown=e=>{const r_=cv.getBoundingClientRect();cursor=e.clientX-r_.left;cursorY=e.clientY-r_.top;if(mode=='bars'&&cursor>=L)hearPick(fOf(cursor,cv.clientWidth));draw()};
cv.onpointerleave=e=>{if(e.pointerType=='mouse'){cursor=null;place.textContent='Move over the graph, or touch it, to read a frequency and level.';draw()}};
window.addEventListener('resize',()=>draw());
function showMeters(list){if(!showMeters.built){for(const k of['L','R']){const d=el('div',null,'mt lr');d.append(el('span',k),el('span',''),el('span',''),el('i'));d.lastChild.append(el('b'),el('u'));d.onclick=lrReset;d.title='Main '+k+' (tap to reset peak and clip)';$('meters').append(d)}for(let i=0;i<list.length;i++){const d=el('div',null,'mt');d.append(el('span','ch'+String(i+1).padStart(2,'0')),el('span',''),el('span',''),el('i'));d.lastChild.append(el('b'));$('meters').append(d)}showMeters.built=1}
const now=Date.now();lcFeed(list);list.forEach((v0,i)=>{const v=ball('c'+i,v0);const d=$('meters').children[i+2],[n,,val,bar]=[d.children[0],0,d.children[2],d.children[3]];
if(v==null||v<-127){bar.firstChild.style.height='0';val.textContent='';d.classList.remove('clip');return}
const pct=Math.max(0,Math.min(100,(v+60)/60*100));bar.firstChild.style.height=(Math.round(pct*NSEG()/100)/NSEG()*100)+'%';
if(v>=-1)meterHold[i]=now;const clip=meterHold[i]&&now-meterHold[i]<30000;d.classList.toggle('clip',!!clip);{const bt=chs.querySelector('[data-id=ch'+String(i+1).padStart(2,'0')+']');if(bt)bt.classList.toggle('clip',!!clip)}
d.children[1].textContent=String(Math.round(v));d.children[1].className=clip?'cl':''})}
async function tick(){if(busy)return;busy=true;try{const j=await api('state');
if(!ch.length){for(const s of j.strips)ch.add(new Option(s.name||s.id,s.id));pick()}
for(const s of j.strips){const o=[...ch.options].find(o=>o.value==s.id),t=s.name||s.id;if(o&&o.text!==t)o.text=t}buildStrip(false);
if(!frozen){last=j;wfRecord(j);if(peakOn)peak=peak.length?j.spectrum.map((v,i)=>Math.max(v,peak[i]-0.3)):j.spectrum.slice()}
const m=await api('live',{strip:ch.value,target:shape.value});if(!frozen){lastLive=m}
document.body.classList.toggle('miconly',!!m.mic);
{const x=m.family=='x32',g=gg.parentElement;if(g.hidden!==x)g.hidden=x}
if(m.mic){dot.textContent='microphone only (no mixer)';dot.style.color='#ffb454'}else{const c=m.conn||{},nm=(c.name||c.model||'mixer')+(c.ip?' ('+c.ip+')':'');const young=c.state=='connecting'&&Date.now()-SC_T0<9000;dot.textContent=m.ok?'connected: '+nm+(m.family=='x32'?' (X32 beta)':''):(c.state=='searching'?'lost the mixer, reconnecting... '+c.secs+' s':(young?'connecting to the mixer...':'no reply from the mixer'));dot.style.color=m.ok?'var(--good)':(young?'#ffb454':'#ff6b5e');window.__young=young}
bad.style.display=(m.ok||window.__young)?'none':'block';bad.textContent=(m.conn&&m.conn.state=='searching')?'Lost the mixer. Sound Check keeps asking, searches the network for it, and reads everything again by itself when it is back. Nothing is lost.':'The mixer is not answering. Check that this computer is on the same Wi-Fi as the mixer, that the IP address is right, and that Terminal is allowed under Local Network in System Settings.';
mixOptions();mixMerge(m.ringlog);if(snapCmp!=null)snapRefresh();lrShow(m.lr);loudLast=m.loud||null;loudShow(m.loud);if(m.levels){splFeed(m.levels)}limCheck(m.levels);if(m.actn!=null&&m.actn!==actN){actN=m.actn;actRefresh()}levelShow(m);showMeters(m.meters);bandChips(m);ringLog(m.ringlog);issShow(m.issues||[]);roomShow(m.room);pinkSync(m.pink);
const kk=j.ring.map(r=>r.f).join();if(kk!==seen){seen=kk;fb.textContent=kk?'Ringing now:':'No feedback detected.';
for(const r of j.ring){const b=el('button','Cut '+r.f+' Hz','hot');b.onclick=()=>{if(allow.checked)api('applycuts',A({strip:ch.value,cuts:[r]})).then(()=>say('Cut '+r.f+' Hz on '+ch.value));else say('Set a cut at '+r.f+' Hz on the mixer. Tick Allow changes to let this app do it.')};fb.append(b)}}
draw()}catch(e){}finally{busy=false}}
api('devices').then(j=>j.devices.forEach(d=>dev.add(new Option(d[1],d[0]))));
api('outdevs',{}).then(j=>{odev.add(new Option('Default output',''));j.devices.forEach(d=>odev.add(new Option(d[1],d[0])))});
// ===== professional tools =====
const UIKEY='soundcheck-ui-v1';
function uiSave(){try{localStorage.setItem(UIKEY,JSON.stringify({meter:MB.mode,wfSpan,big:document.body.classList.contains('big'),stage:document.body.classList.contains('stage')}))}catch(e){}}
// ----- waterfall -----
const WF_DT=250,WF_LUT=(function(){const st=[[0,[5,8,11]],[.22,[14,52,84]],[.45,[31,157,143]],[.68,[232,211,92]],[.86,[255,122,61]],[1,[255,59,48]]],o=[];
 for(let i=0;i<256;i++){const t=i/255;let k=1;while(k<st.length-1&&t>st[k][0])k++;const a=st[k-1],b=st[k],u=(t-a[0])/(b[0]-a[0]);o.push([0,1,2].map(j=>Math.round(a[1][j]+(b[1][j]-a[1][j])*u)))}return o})();
function wfRecord(j){if(!j||!j.spectrum||j.spectrum.length<20)return;const now=Date.now();if(now-wfT<WF_DT)return;wfT=now;
 const r=Float32Array.from(j.spectrum);r.t=now;wfRows.unshift(r);if(wfRows.length>480)wfRows.length=480;wfDirty=true}
function wfImage(yTop,span){const nr=Math.min(wfRows.length,Math.round(wfSpan*1000/WF_DT));if(!nr)return null;const n=wfRows[0].length,key=[yTop,span,wt,calOff,n,nr].join('|');
 if(wfDirty||key!==wfKey||wfCv.width!==n||wfCv.height!==nr){wfKey=key;wfDirty=false;wfCv.width=n;wfCv.height=nr;const x=wfCv.getContext('2d'),id=x.createImageData(n,nr),d=id.data,lo=yTop-span,w=wgrid(n),o=off();
  for(let r=0;r<nr;r++){const row=wfRows[r];for(let i=0;i<n;i++){let t=(row[i]+w[i]+o-lo)/span;t=t<0?0:t>1?1:t;const c=WF_LUT[(t*255)|0],p=(r*n+i)*4;d[p]=c[0];d[p+1]=c[1];d[p+2]=c[2];d[p+3]=255}}
  x.putImageData(id,0,0)}
 return wfCv}
function wfDraw(g,w,T,H,PW,yTop,span){g.fillStyle='#080c0f';g.fillRect(L,T,PW,H);const nr=Math.min(wfRows.length,Math.round(wfSpan*1000/WF_DT));
 if(!nr){wfGeom=null;g.fillStyle='#93a1ab';g.font='13px system-ui';g.textAlign='center';g.fillText('Waiting for sound...',L+PW/2,T+H/2);g.textAlign='left';return}
 const img=wfImage(yTop,span),avgDt=nr>1?Math.max(60,(wfRows[0].t-wfRows[nr-1].t)/(nr-1)):WF_DT,perRow=H/(wfSpan*1000/avgDt),hh=Math.min(H,nr*perRow);
 g.imageSmoothingEnabled=true;g.drawImage(img,0,0,img.width,img.height,L,T,PW,hh);wfGeom={T,H,nr,avgDt,hh};
 const stp=wfSpan>60?30:10;g.font='11px system-ui';g.textAlign='right';
 for(let s=0;s<=wfSpan;s+=stp){const y=T+s/wfSpan*H;g.fillStyle='rgba(255,255,255,.14)';g.fillRect(L,Math.round(y),PW,1);g.fillStyle='#93a1ab';g.fillText(s?('-'+s+' s'):'now',L-6,y+(s?4:10))}
 const kx=w-R-14,ky=T+8,kh=Math.max(30,Math.min(110,H-16));for(let i=0;i<kh;i++){const c=WF_LUT[255-Math.round(i/(kh-1)*255)];g.fillStyle='rgb('+c+')';g.fillRect(kx,ky+i,8,1)}
 g.strokeStyle='rgba(255,255,255,.4)';g.strokeRect(kx-.5,ky-.5,9,kh+1);g.fillStyle='#d5dee4';g.fillText(Math.round(yTop),kx-4,ky+8);g.fillText(Math.round(yTop-span),kx-4,ky+kh);g.textAlign='left'}
function wfAt(idx){if(!wfGeom||cursorY==null)return null;const age=(cursorY-wfGeom.T)/wfGeom.H*wfSpan;if(age<0||cursorY>wfGeom.T+wfGeom.hh)return null;
 const r=Math.min(wfGeom.nr-1,Math.round(age*1000/wfGeom.avgDt)),row=wfRows[r];if(!row)return null;const w=wgrid(row.length);return{v:row[Math.min(row.length-1,idx)]+w[Math.min(w.length-1,idx)]+off(),age}}
// ----- meter ballistics (applied on the page; the mixer sends its own) -----
function ball(key,v){if(MB.mode=='raw'||v==null)return v;const now=performance.now(),s=MB.s[key]||(MB.s[key]={v,t:now});const dt=Math.min(.5,(now-s.t)/1000);s.t=now;
 if(MB.mode=='vu'){s.v+=(v-s.v)*(1-Math.exp(-dt/.065))}else{if(v>s.v)s.v+=(v-s.v)*(1-Math.exp(-dt/.0062));else s.v=Math.max(v,s.v-8.6*dt)}return s.v}
function meterMode(m){MB.mode=m;MB.s={};mtMode.value=m;mtType.textContent=m=='ppm'?'Meter: PPM (IEC type II)':m=='vu'?'Meter: VU (300 ms)':'Meter: as sent by the mixer';uiSave()}
// ----- loudness and phase -----
let corrS=null;
function loudShow(ld){const set=(el,v)=>{el.textContent=v==null?'--':v.toFixed(1);el.classList.toggle('nv',v==null)};
 set(ldM,ld?ld.m:null);set(ldS,ld?ld.s:null);set(ldI,ld?ld.i:null);set(ldT,ld?ld.tp:null);ldT.classList.toggle('hot',!!ld&&ld.tp!=null&&ld.tp>-1);
 ldMode.textContent=ld?(ld.stereo?'Stereo: left and right together.':'One channel (mono).'):'Start listening to see loudness.'}
function corrShow(d){const c=d&&d.corr;if(c==null){corrS=null;corrV.textContent='--';corrDot.style.left='50%';corrTxt.textContent=d&&d.stereo===false?'Needs a stereo input (the next input is used as the right channel).':'';return}
 corrS=corrS==null?c:corrS*.8+c*.2;corrDot.style.left=((corrS+1)/2*100)+'%';corrV.textContent=(corrS>0?'+':'')+corrS.toFixed(2);
 corrTxt.textContent=corrS<0?'Out of phase: one side is reversed, or a mic is flipped. It will cancel in mono.':corrS<.3?'Very wide or unrelated left and right.':corrS<.8?'Good stereo, safe in mono.':'Nearly mono.'}
// ----- sound level log (compliance) -----
const SPLKEY='soundcheck-spl-v1';let splAcc=0,splN=0,splMx=-200,splT0=0,splSaveT=0,splDrawT=0;
try{const o=JSON.parse(localStorage.getItem(SPLKEY)||'[]');if(Array.isArray(o)&&o.length&&Date.now()-o[o.length-1][0]<12*3600e3)splLog=o}catch(e){}
function splFeed(lv){if(!lv||lv.af==null)return;const now=Date.now();if(!splT0)splT0=now;splAcc+=Math.pow(10,lv.af/10);splN++;if(lv.af>splMx)splMx=lv.af;
 if(now-splT0>=5000&&splN){splLog.push([now,Math.round(10*Math.log10(splAcc/splN)*10)/10,Math.round(splMx*10)/10]);if(splLog.length>5760)splLog.splice(0,splLog.length-5760);splAcc=0;splN=0;splMx=-200;splT0=now;
  if(now-splSaveT>30000){splSaveT=now;try{localStorage.setItem(SPLKEY,JSON.stringify(splLog))}catch(e){}}}
 if(now-splDrawT>1000){splDrawT=now;splDraw()}}
function splClear(){splLog=[];splAcc=0;splN=0;splMx=-200;splT0=0;try{localStorage.removeItem(SPLKEY)}catch(e){}splDraw()}
function splStats(){const lim=calOn()&&calLimit!=null?calLimit:null,o=off();let sum=0,mx=-1e9,over=0;for(const e of splLog){sum+=Math.pow(10,e[1]/10);if(e[2]+o>mx)mx=e[2]+o;if(lim!=null&&e[1]+o>lim)over++}
 const n=splLog.length;return{n,leq:n?10*Math.log10(sum/n)+o:null,max:n?mx:null,over:over*5,pct:n?Math.round(over/n*100):0,lim,last:n?splLog[n-1][1]+o:null,secs:n*5}}
const fmtDur=s=>{s=Math.round(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60);return(h?h+' h ':'')+m+' min '+(s%60)+' s'};
function splDraw(){if(!$('splCv'))return;const {g,w,h}=geo(splCv);if(!w)return;const T=8,B=20,Lm=34,Rm=8,H=h-T-B,PW=w-Lm-Rm,o=off(),lim=calOn()&&calLimit!=null?calLimit:null,span=+splSpan.value,now=Date.now();
 const data=span?splLog.filter(e=>e[0]>=now-span*1000):splLog;g.fillStyle='#0b1013';g.fillRect(0,0,w,h);const S=splStats();
 const st=$('splGrid');st.textContent='';const add=(a,b,c)=>{const d=el('div',a);d.append(el('b',b));if(c)d.classList.add('over');st.append(d)};
 add('Now (5 s)',S.last==null?'--':S.last.toFixed(1)+' '+unit());add('Whole log LAeq',S.leq==null?'--':S.leq.toFixed(1)+' '+unit());add('Loudest 5 s',S.max==null?'--':S.max.toFixed(1)+' '+unit());
 add(lim!=null?'Over the limit':'Logged',lim!=null?(S.over?fmtDur(S.over)+' ('+S.pct+'%)':'never'):fmtDur(S.secs),lim!=null&&S.over>0);
 if(data.length<2){g.fillStyle='#93a1ab';g.font='12px system-ui';g.textAlign='center';g.fillText(S.n?'Collecting...':'Nothing logged yet. Start listening.',w/2,h/2);g.textAlign='left';return}
 let lo=Math.min(...data.map(e=>e[1]+o)),hi=Math.max(...data.map(e=>e[2]+o),lim!=null?lim+2:-1e9);lo=Math.floor((lo-3)/10)*10;hi=Math.ceil((hi+2)/10)*10;if(hi-lo<30)lo=hi-30;
 const t0=span?now-span*1000:data[0][0],t1=span?now:data[data.length-1][0],X=t=>Lm+(t-t0)/Math.max(1,t1-t0)*PW,Y=v=>T+(hi-v)/(hi-lo)*H;
 g.font='10px system-ui';g.textAlign='right';for(let d=lo;d<=hi;d+=10){g.fillStyle='rgba(150,165,175,.22)';g.fillRect(Lm,Math.round(Y(d)),PW,1);g.fillStyle='#93a1ab';g.fillText(d,Lm-4,Y(d)+3)}
 const nt=Math.max(2,Math.floor(PW/70));for(let i=0;i<=nt;i++){const t=t0+(t1-t0)*i/nt,d=new Date(t);g.textAlign=i==0?'left':i==nt?'right':'center';g.fillStyle='#93a1ab';g.fillText(String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0'),i==0?Lm:Lm+PW*i/nt,h-5)}
 if(lim!=null){g.fillStyle='rgba(255,107,94,.10)';g.fillRect(Lm,T,PW,Math.max(0,Y(lim)-T));g.strokeStyle='#ff6b5e';g.setLineDash([5,4]);g.beginPath();g.moveTo(Lm,Y(lim));g.lineTo(Lm+PW,Y(lim));g.stroke();g.setLineDash([])}
 g.strokeStyle='rgba(255,180,84,.55)';g.lineWidth=1;g.beginPath();data.forEach((e,i)=>{const x=X(e[0]),y=Y(e[2]+o);i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke();
 g.strokeStyle='#5fc6b8';g.lineWidth=2;g.beginPath();data.forEach((e,i)=>{const x=X(e[0]),y=Y(e[1]+o);i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke();g.textAlign='left'}
function splSave(){if(!splLog.length){say('Nothing logged yet.');return}const o=off(),rows=['time,laeq_5s_'+unit().replace(' ','_')+',loudest_5s_'+unit().replace(' ','_')];for(const e of splLog)rows.push(new Date(e[0]).toISOString()+','+(e[1]+o).toFixed(1)+','+(e[2]+o).toFixed(1));
 dl('SoundCheck-level-log.csv',rows.join('\n'),'text/csv')}
function dl(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:type||'text/plain'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
let limBeepT=0;
function limCheck(lv){const lim=calOn()&&calLimit!=null?calLimit:null;let over=false,cur=null;if(lim!=null&&lv&&lv.aeq15!=null){cur=lv.aeq15+calOff;over=cur>lim}
 limBanner.hidden=!over;if(over){limBanner.textContent='OVER THE LIMIT: '+cur.toFixed(1)+' dB LAeq over 15 minutes. The limit is '+lim+' dB. Turn it down.';
  if(splBeep.checked&&Date.now()-limBeepT>10000){limBeepT=Date.now();alertBeep()}}}
// ----- line check -----
const LCKEY='soundcheck-linecheck-v1';try{lc.res=JSON.parse(localStorage.getItem(LCKEY)||'{}')||{}}catch(e){}
const lcIds=()=>[...ch.options].map(o=>o.value).filter(v=>/^ch\d+$/.test(v));
const lcName=id=>{const o=[...ch.options].find(o=>o.value==id);const t=o?o.text:id;return t==id?'':t};
const lcNum=id=>String(+id.slice(2));
function lcSaveRes(){try{localStorage.setItem(LCKEY,JSON.stringify(lc.res))}catch(e){}}
function lcStart(){if(licBlock())return;const ids=lcIds();if(!ids.length){lcSum.textContent='No channels yet.';return}lc.on=true;lc.stop=false;const first=ids.findIndex(id=>!lc.res[id]);lcGoto(first<0?0:first)}
function lcStop(){lc.on=false;lcCard.hidden=true;lcRender()}
function lcGoto(i){const ids=lcIds();if(i<0)i=0;if(i>=ids.length){lc.on=false;lcCard.hidden=true;const s=lcCounts(ids);lcSum.textContent='Line check finished: '+s.ok+' OK, '+s.fault+' fault'+(s.fault==1?'':'s')+(s.skip?', '+s.skip+' skipped':'')+'.';lcRender();return}
 try{document.activeElement.blur()}catch(e){}lc.i=i;const id=ids[i];lc.pk[id]=-120;lc.hit=0;lc.wait=Date.now()+(lc.fromAuto?900:0);lc.fromAuto=false;ch.value=id;pick(true);lcCard.hidden=false;lcNote.value=(lc.res[id]&&lc.res[id].note)||'';lcRender()}
function lcMark(st){if(!lc.on)return;const ids=lcIds(),id=ids[lc.i];if(!id)return;lc.res[id]={st,peak:lc.pk[id]==null||lc.pk[id]<-119?null:Math.round(lc.pk[id]),note:lcNote.value.trim(),name:lcName(id),t:Date.now()};lcSaveRes();lcGoto(lc.i+1)}
function lcBack(){if(lc.on)lcGoto(lc.i-1)}
function lcClear(){lc.res={};lcSaveRes();lcSum.textContent='';lcRender()}
function lcCounts(ids){const s={ok:0,fault:0,skip:0,todo:0};for(const id of ids){const r=lc.res[id];if(r)s[r.st]++;else s.todo++}return s}
function lcFeed(list){if(!lc.on||!list)return;const ids=lcIds(),id=ids[lc.i];if(!id)return;const k=+id.slice(2)-1,v=list[k]==null||list[k]<-127?-120:list[k];
 if(v>(lc.pk[id]==null?-120:lc.pk[id]))lc.pk[id]=v;lcFill.style.width=Math.max(0,Math.min(100,(v+60)/60*100))+'%';lcPk.style.left=Math.max(0,Math.min(99.5,(lc.pk[id]+60)/60*100))+'%';
 const heard=lc.pk[id]>-40;lcMsg.className=heard?'ok':'mute';lcMsg.textContent=heard?'Signal heard, peak '+Math.round(lc.pk[id])+' dB FS.':'No signal yet. Ask for a few words or a note on this channel.';
 if(v>-40&&Date.now()>lc.wait)lc.hit++;else if(v<=-40)lc.hit=0;
 if(lcAuto.checked&&lc.hit>=5){lc.fromAuto=true;lcMark('ok')}}
function lcRender(){const ids=lcIds(),cur=lc.on?ids[lc.i]:null;lcList.textContent='';
 for(const id of ids){const r=lc.res[id],d=el('div',null,'lcr'+(id==cur?' cur':''));d.append(el('span',lcNum(id),'n'),el('span',lcName(id)||('Channel '+lcNum(id)),'t'));if(r&&r.peak!=null)d.append(el('span',r.peak+' dB','p'));
  if(r&&r.note)d.title=r.note;d.append(el('span',r?(r.st=='ok'?'OK':r.st=='fault'?'FAULT':'SKIPPED'):'TO DO','st '+(r?r.st:'')));d.onclick=()=>{lc.on=true;lcGoto(ids.indexOf(id))};lcList.append(d)}
 if(lc.on){const id=ids[lc.i];lcTitle.innerHTML='<small>Channel '+(lc.i+1)+' of '+ids.length+'</small>'+esc((lcNum(id)).padStart(2,'0')+'  '+(lcName(id)||''))}
 const s=lcCounts(ids);if(!lc.on&&!lcSum.textContent.startsWith('Line check finished'))lcSum.textContent=(s.ok+s.fault+s.skip)?s.ok+' OK, '+s.fault+' fault'+(s.fault==1?'':'s')+', '+s.skip+' skipped, '+s.todo+' not checked.':'';
 lcGo.textContent=lc.on?"Running":(s.ok+s.fault+s.skip?'Continue line check':'Start line check')}
function lcSave(){if(licBlock())return;const ids=lcIds(),rows=['channel,name,result,peak_dBFS,note'];for(const id of ids){const r=lc.res[id];rows.push([lcNum(id),'"'+lcName(id).replace(/"/g,'""')+'"',r?r.st:'not checked',r&&r.peak!=null?r.peak:'','"'+((r&&r.note)||'').replace(/"/g,'""')+'"'].join(','))}dl('SoundCheck-line-check.csv',rows.join('\n'),'text/csv')}
// ----- venue presets -----
const VKEY='soundcheck-venues-v1';
function venAll(){try{return JSON.parse(localStorage.getItem(VKEY)||'{}')||{}}catch(e){return{}}}
function venList(keep){const names=Object.keys(venAll()).sort();venSel.textContent='';for(const n of names)venSel.add(new Option(n,n));if(!names.length)venSel.add(new Option('No venues saved yet',''));if(keep&&names.includes(keep))venSel.value=keep}
function venSave(){if(licBlock())return;const n=(venName.value||'').trim();if(!n){venMsg.textContent='Type a venue name first.';return}saveCal();let cal=null;try{cal=JSON.parse(localStorage.getItem(CALKEY)||'null')}catch(e){}
 const o=venAll();o[n]={saved:new Date().toISOString(),cal,ui:{scale:scaleSel,smooth:smoothOct,series,wfSpan,meter:MB.mode},types:Object.assign({},types),venue:repVenue.value||n,eng:repEng.value,notes:repNotes.value};
 try{localStorage.setItem(VKEY,JSON.stringify(o))}catch(e){venMsg.textContent='This browser will not let me save. Use Export instead.';return}venList(n);venMsg.textContent='Saved "'+n+'".'}
function venApply(v,n){if(!v)return;if(v.cal){try{localStorage.setItem(CALKEY,JSON.stringify(v.cal))}catch(e){}loadCal();pushCal()}
 const u=v.ui||{};if(u.scale!=null){scaleSel=String(u.scale);scl.value=scaleSel}if(u.smooth!=null){smoothOct=+u.smooth;sm.value=String(u.smooth)}if(u.series){series=u.series;srs.value=series}if(u.wfSpan){wfSpan=+u.wfSpan;wfs.value=String(wfSpan);wfDirty=true}if(u.meter)meterMode(u.meter);
 Object.assign(types,v.types||{});if(types[ch.value])shape.value=types[ch.value];repVenue.value=v.venue||n||'';repEng.value=v.eng||repEng.value;if(v.notes)repNotes.value=v.notes;venName.value=n||'';
 levelShow(lastLive);draw();venMsg.textContent='Loaded "'+n+'". If the microphone or input gain is different from last time, calibrate again.'}
function venLoad(){if(licBlock())return;const n=venSel.value;if(!n){venMsg.textContent='Nothing to load yet.';return}venApply(venAll()[n],n)}
function venDel(){if(licBlock())return;const n=venSel.value;if(!n)return;const o=venAll();delete o[n];try{localStorage.setItem(VKEY,JSON.stringify(o))}catch(e){}venList();venMsg.textContent='Deleted "'+n+'".'}
function venExport(){if(licBlock())return;const n=venSel.value;if(!n){venMsg.textContent='Save a venue first, then pick it here.';return}dl('SoundCheck-venue-'+n.replace(/[^\w -]/g,'')+'.json',JSON.stringify({soundcheck:'venue',name:n,data:venAll()[n]},null,1),'application/json')}
venFile.onchange=()=>{const f=venFile.files[0];if(!f)return;const r=new FileReader();r.onload=()=>{try{const j=JSON.parse(r.result);if(j.soundcheck!='venue'||!j.data)throw 0;const o=venAll();o[j.name||'Imported']=j.data;localStorage.setItem(VKEY,JSON.stringify(o));venList(j.name);venMsg.textContent='Imported "'+(j.name||'Imported')+'". Press Load to use it.'}catch(e){venMsg.textContent='That is not a Sound Check venue file.'}venFile.value=''};r.readAsText(f)};
// ----- changes sent to the mixer -----
let actN=-1,actItems=[],undoArm=0;
async function actRefresh(){let j;try{j=await api('actlog',{})}catch(e){return}if(!j||!j.items)return;actItems=j.items;actList.textContent='';
 if(!j.items.length)actList.append(Object.assign(el('div','Nothing has been changed.'),{style:'color:var(--mut)'}));
 for(const a of j.items.slice(0,60)){const d=el('div');d.append(el('span',new Date(a.t*1000).toLocaleTimeString()),document.createTextNode(a.text));if(a.undo)d.append(el('em','undo'));actList.append(d)}
 bUndoAll.disabled=!j.history;bUndoAll.textContent=j.history?'Undo all changes ('+j.history+')':'Undo all changes'}
function undoAll(){if(!allow.checked){say('Tick Allow changes first.');return}
 if(Date.now()>undoArm){undoArm=Date.now()+4000;bUndoAll.textContent='Tap again to undo everything';setTimeout(()=>{if(Date.now()>=undoArm)actRefresh()},4100);return}
 undoArm=0;api('undoall',A({})).then(j=>{say('Undid '+j.count+' change'+(j.count==1?'':'s')+'.');actRefresh()}).catch(()=>actRefresh())}
function actSave(){if(!actItems.length){say('Nothing has been changed.');return}dl('SoundCheck-changes.txt',actItems.slice().reverse().map(a=>new Date(a.t*1000).toLocaleString()+'  '+a.text+(a.undo?'  (undo)':'')).join('\n'))}
// ----- logo for reports -----
const LOGOKEY='soundcheck-logo-v1';
repLogo.onchange=()=>{const f=repLogo.files[0];if(!f)return;const im=new Image(),u=URL.createObjectURL(f);im.onload=()=>{const s=Math.min(1,320/im.width),c=document.createElement('canvas');c.width=Math.round(im.width*s);c.height=Math.round(im.height*s);c.getContext('2d').drawImage(im,0,0,c.width,c.height);
 try{localStorage.setItem(LOGOKEY,c.toDataURL('image/png'));logoMsg.textContent='Logo saved.'}catch(e){logoMsg.textContent='Could not keep the logo.'}URL.revokeObjectURL(u);repLogo.value=''};im.src=u};
function logoClear(){try{localStorage.removeItem(LOGOKEY)}catch(e){}logoMsg.textContent='Logo removed.'}
function repPrint(){if(licBlock())return;repBuild(true)}
function repSave(){if(licBlock())return;repBuild(false)}
// ----- stage mode, large controls, shortcuts -----
function stageSet(on){document.body.classList.toggle('stage',on);bStage.classList.toggle('on',on);uiSave();draw()}
bStage.onclick=()=>stageSet(!document.body.classList.contains('stage'));
function bigSet(on){document.body.classList.toggle('big',on);bigSel.value=on?'1':'0';uiSave()}
function keysToggle(){keysBox.hidden=!keysBox.hidden}
bKeys.onclick=keysToggle;keysBox.onclick=e=>{if(e.target===keysBox)keysBox.hidden=true};
const RT=['prob','tune','fb','levels','show','more'];
function tabStep(d){const cur=mqD.matches?document.body.dataset.rtab:document.body.dataset.tab;let i=RT.indexOf(cur);if(i<0)i=0;i=(i+d+RT.length)%RT.length;mqD.matches?rtab(RT[i]):tab(RT[i])}
document.addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey)return;const tg=e.target.tagName||'';if(/INPUT|SELECT|TEXTAREA/.test(tg))return;const k=e.key;
 if(k=='Escape'){if(!keysBox.hidden){keysBox.hidden=true;return}if(document.body.classList.contains('stage'))stageSet(false);return}
 if(lc.on){if(k=='Enter'){e.preventDefault();lcMark('ok');return}if(k=='x'||k=='X'){lcMark('fault');return}if(k=='s'||k=='S'){lcMark('skip');return}if(k=='Backspace'){e.preventDefault();lcBack();return}}
 if(/BUTTON|A|SUMMARY/.test(tg)&&(k==' '||k=='Enter'))return;
 const M={'1':'line','2':'bars','3':'curve','4':'wf'};
 if(M[k]){mode=M[k];sync();return}
 if(k==' '){e.preventDefault();frozen=!frozen;sync()}else if(k=='p'||k=='P'){peakOn=!peakOn;peak=[];sync()}else if(k=='b'||k=='B'){bandMode=!bandMode;sync()}
 else if(k=='f'||k=='F')bFull.onclick();else if(k=='g'||k=='G')bStage.onclick();else if(k=='t'||k=='T')bTheme.onclick();else if(k=='h'||k=='H'||k=='?'||k=='/')keysToggle();
 else if(k==','||k=='<')tabStep(-1);else if(k=='.'||k=='>')tabStep(1);else if(k=='c'||k=='C')check();else if(k=='r'||k=='R')levelReset()});
// restore saved page settings
try{const u=JSON.parse(localStorage.getItem(UIKEY)||'null')||{};if(u.meter)meterMode(u.meter);else meterMode('raw');if(u.wfSpan){wfSpan=+u.wfSpan;wfs.value=String(wfSpan)}if(u.big)bigSet(true);if(u.stage&&mqD.matches)stageSet(true)}catch(e){meterMode('raw')}
venList();lcRender();splDraw();loudShow(null);corrShow(null);

loadCal();pushCal();refresh();(async function loop(){await tick();setTimeout(loop,60)})();
// ----- licence -----
let LIC={mode:'?',unlocked:true};
const LOCKED=[['mixPanel','The monitor feedback assistant'],['lcPanel','Line check'],['venPanel','Venue presets'],['repPanel','The report']];
const LOCK_WEB=false; // phone web app: false = fully open (during the beta), true = padlocks on report, venue presets and monitor assistant
function licBlock(){if(LIC.unlocked)return false;licShow();return true}
function licShow(t){licMenu.open=true;if(t)licMsg.textContent=t;try{window.scrollTo({top:0,behavior:'smooth'})}catch(e){}}
function licGate(){if(allow.checked&&!LIC.unlocked){allow.checked=false;licShow('Allow changes needs a licence.');say('Allow changes needs a licence.')}}
function licBuyHref(){return LIC.buy||('mailto:'+(LIC.email||'info@pprecords.co.uk')+'?subject='+encodeURIComponent('I would like to buy Sound Check'))}
function licDraw(){const web=LIC.mode=='web',demo=LIC.mode=='demo';
 document.body.classList.toggle('licfree',!LIC.unlocked);
 licSum.textContent=(LIC.unlocked?(demo?'Demo':LIC.mode=='beta'?'Beta':LIC.mode=='admin'?'Admin':'Licensed'):web?'Full app':'Licence')+' \u25BE';
 licBody.textContent=web?'This phone and tablet version is free and shows the basics. The report, venue presets, monitor assistant, saved sounds and changing the mixer are in the Mac, Windows and Linux app (\u20AC'+LIC.price+').':(LIC.msg||'');
 licRow.style.display=(web||demo||LIC.mode=='paid'||LIC.mode=='admin')?'none':'flex';
 licBuy.style.display=LIC.unlocked?'none':'inline-block';licBuy.textContent=web?'Get the full app (\u20AC'+LIC.price+')':'Buy Sound Check (\u20AC'+LIC.price+')';licBuy.href=licBuyHref();
 licOff.style.display=(LIC.mode=='paid'||LIC.mode=='beta'||LIC.mode=='admin')?'':'none';
 for(const [id,name] of LOCKED){const p=$(id);if(!p)continue;let b=p.querySelector(':scope>.lkbar');
  if(LIC.unlocked){p.classList.remove('lk');if(b)b.remove();continue}
  p.classList.add('lk');if(!b){b=el('div',null,'lkbar');b.append(el('span',null));const k=el('button','Unlock','pri');k.onclick=()=>licShow();b.append(k);p.prepend(b)}
  b.firstChild.textContent='\uD83D\uDD12 '+name+(web?' is in the full app.':' needs a licence.');b.lastChild.textContent=web?'How to get it':'Unlock'}
 if(!LIC.unlocked&&allow.checked){allow.checked=false;sync()}}
async function licLoad(){let j={};try{j=await api('licence',{})}catch(e){}
 LIC=(j&&j.mode)?j:(document.body.classList.contains('miconly')&&LOCK_WEB?{mode:'web',unlocked:false,buy:'',price:'4.99',email:'info@pprecords.co.uk'}:{mode:'demo',unlocked:true,price:'4.99'});licDraw()}
async function licGo(){licMsg.textContent='Checking...';try{LIC=await api('licenceset',{key:licKey.value});licKey.value='';licMsg.textContent='Unlocked. Thank you.';licDraw()}catch(e){licMsg.textContent=String(e)}}
async function licRemove(){try{LIC=await api('licenceclear',{});licMsg.textContent='Licence removed from this computer.';licDraw()}catch(e){licMsg.textContent=String(e)}}
window.addEventListener('load',licLoad);setInterval(licLoad,600000);
async function beep(){rm.textContent='';rm.append(el('div','Playing a short beep...','card warn'));try{const j=await api('beeptest',{device:odev.value?+odev.value:null,level:+olev.value});rm.textContent='';rm.append(el('div',(j.out?'Played a 1 kHz beep through: '+j.out+'.':'Demo: no sound is played here. On the real app this plays a beep.')+' If you heard nothing, raise the computer volume, check it is not muted, or choose another output.','card ok'))}catch(e){rm.textContent='';rm.append(el('div',String(e),'card warn'))}}
// Page-wide error reporter. R20: nothing is reported once Quit was pressed, and a lost connection to the app is a calm notice, not a 'Tell Darren' error.
const scNet=m=>/load failed|failed to fetch|networkerror|network connection was lost|could not connect|internet connection appears|cancelled|aborted/i.test(String(m||''));
let scLostT=0;
function scBar(msg){let b=document.getElementById('jsErr');if(!b){b=document.createElement('div');b.id='jsErr';b.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:99;background:#7a2a24;color:#fff;padding:6px 10px;font:12px system-ui';document.body.append(b)}b.textContent=msg}
function scLost(){if(window.__scGone)return;let b=document.getElementById('jsLost');
 if(!b){b=document.createElement('div');b.id='jsLost';b.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:98;background:#2b3a42;color:#fff;padding:6px 10px;font:12px system-ui';b.textContent='Sound Check is not answering. If you closed it, that is fine. If not, check that it is still open, then reload this page.';document.body.append(b)}
 if(!scLostT)scLostT=setInterval(async()=>{try{const r=await fetch('/api/ping',{method:'POST',headers:{'X-Stagehand':'1'},body:'{}'});if(r.ok){clearInterval(scLostT);scLostT=0;const x=document.getElementById('jsLost');if(x)x.remove()}}catch(e){}},3000)}
window.addEventListener('unhandledrejection',e=>{if(window.__scGone){e.preventDefault();return}const r=(e.reason&&e.reason.message)||e.reason;if(scNet(r)){e.preventDefault();scLost();return}scBar('Page problem: '+r+' (a button did not finish). Tell Darren.')});
window.addEventListener('error',e=>{if(window.__scGone){e.preventDefault();return}if(scNet(e.message)){scLost();return}scBar('Page problem: '+e.message+' (line '+e.lineno+'). Tell Darren.')});
let pinkOn=false;
function pinkDraw(on,out,lvl){pinkOn=on;bPink.textContent=on?'Stop pink noise':'Play pink noise';bPink.className=on?'hot':'';if(on){rm.textContent='';rm.append(el('div','Playing pink noise through: '+out+' at '+lvl+' dB. Press Stop pink noise to end it. It fades in over 3 seconds. If you hear nothing, raise the computer volume or choose another output.','card warn'))}}
async function pinkToggle(){if(pinkOn){try{await api('pinkoff',{})}catch(e){}pinkDraw(false);rm.textContent='';return}
 rm.textContent='';rm.append(el('div','Starting pink noise...','card warn'));
 try{const j=await api('pinkon',{device:odev.value?+odev.value:null,level:+olev.value});
  if(!j.out){rm.textContent='';rm.append(el('div','Demo: no sound is played here. On the real app this plays pink noise until you press Stop.','card ok'));return}
  pinkDraw(true,j.out,j.lvl)}catch(e){rm.textContent='';rm.append(el('div',String(e),'card warn'))}}
function pinkSync(p){if(!p)return;if(pinkOn&&!p.on){pinkDraw(false);rm.textContent=''}else if(!pinkOn&&p.on)pinkDraw(true,p.out,p.lvl)}
document.addEventListener('pointerdown',()=>{try{if(mic&&mic.ac&&mic.ac.state=='suspended')mic.ac.resume()}catch(e){}},true);
// R18 safety net (mouse only): if Safari still loses a click on a button (press and release both on the same button, but no click arrives), press it for the person.
(function(){let cur=null;
 const btnOf=e=>{try{return e.target&&e.target.closest?e.target.closest('button'):null}catch(x){return null}};
 document.addEventListener('pointerdown',e=>{cur=null;if(e.pointerType!=='mouse'||e.button!==0||e.ctrlKey)return;const b=btnOf(e);if(b&&!b.disabled)cur={b:b,clicked:false}},true);
 document.addEventListener('click',e=>{if(cur&&cur.b.contains(e.target))cur.clicked=true},true);
 document.addEventListener('pointerup',e=>{const d=cur;if(!d||e.pointerType!=='mouse'||e.button!==0||btnOf(e)!==d.b)return;
  setTimeout(()=>{if(!d.clicked&&d.b.isConnected&&!d.b.disabled){try{window.__netFix=(window.__netFix||0)+1}catch(x){}d.b.click()}},120)},true)})();
// ===== R19: guided soundcheck, Simple view, test clips =====
// Safari rule (R18): never rewrite a control's text unless it changed, and edit the text in place.
// A step is built once. While it runs, only numbers and bars change.
const WZ={on:false,step:'setup',sel:[],i:0,phase:'ready',res:{},run:0,busy:0,follow:null,saved:'',room:null,allowSnap:'',goBtn:null,micWas:null,venue:'',by:''};
try{WZ.by=(JSON.parse(localStorage.getItem('soundcheck-report-v1')||'{}').by||'').slice(0,60)}catch(e){}
const wzSecs=()=>Math.max(1,+(window.__wzSecs||10));
const wzNum=id=>+String(id).replace(/\D/g,'');
const wzOpt=id=>[...ch.options].find(o=>o.value==id);
const wzNice=id=>{const o=wzOpt(id),n=o&&o.text!==id?o.text:'';return 'Channel '+wzNum(id)+(n?': '+n:'')};
const wzType=v=>{const o=[...shape.options].find(o=>o.value==v);return o?o.text:v};
const wzChannels=()=>[...ch.options].map(o=>o.value).filter(v=>/^ch\d+$/.test(v));
const wzNamed=()=>wzChannels().filter(id=>{const o=wzOpt(id);return o&&o.text!==id});
const wzStart=()=>{const n=wzNamed();return n.length?n:wzChannels().slice(0,8)};
const wzB=(t,c,f,tip)=>{const b=el('button',t,c||'');if(f)b.onclick=f;if(tip)b.title=tip;return b};
const wzCard=(cls,t)=>el('div',t,'card '+cls);
function wzApi(p,b){return fetch('/api/'+p,{method:'POST',headers:{'X-Stagehand':'1'},body:JSON.stringify(b||{})}).then(r=>r.json()).then(j=>{if(j&&j.error)throw new Error(j.error);return j})}
function wzGoTab(k){try{if(mqD.matches)rtab(k);else tab(k)}catch(e){}}
const devIn={};
function wzDevIn(){return devIn[dev.value]||0}
function wzFollowDefault(){const n=(dev.options[dev.selectedIndex]||{}).text||'';return wzDevIn()>=8||/x\s?air|xr\s?1[268]|x\s?18|mr\s?1[28]|behringer|midas/i.test(n)}
function wzCanFix(){return !!(allow.checked&&LIC.unlocked)}
function wzProg(k,n){const w=el('div',null,'wzbar'),i=el('i');i.style.width=Math.round(100*k/n)+'%';w.append(i);return w}

function wizOpen(){
 if(document.body.classList.contains('miconly')){say('The guided soundcheck needs a mixer. Connect to your mixer, or open the demo, to use it.');return}
 if(!WZ.sel.length)WZ.sel=wzStart();
 if(WZ.follow===null)WZ.follow=!window.SC_DEMO&&wzFollowDefault();
 WZ.on=true;document.body.classList.add('wizon');wiz.hidden=false;wzRender();
 try{window.scrollTo(0,0);document.querySelector('main').scrollTop=0}catch(e){}try{draw()}catch(e){}}
function wizClose(){wzLeaveRoom();WZ.on=false;WZ.run++;WZ.busy=0;if(WZ.phase=='listen')WZ.phase='ready';document.body.classList.remove('wizon');wiz.hidden=true;try{draw()}catch(e){}}
function wzReset(){WZ.run++;WZ.busy=0;WZ.step='setup';WZ.i=0;WZ.phase='ready';WZ.res={};WZ.saved='';WZ.room=null;WZ.sel=wzStart();wzRender()}
function wzAllow(){allow.checked=true;licGate();sync();wzRender()}

function wzRender(){
 wiz.textContent='';
 const head=el('div',null,'wzhead');head.append(el('h3','Guided soundcheck'));
 const hb=el('span');if(WZ.step=='sum')hb.append(wzB('Start again','mini',wzReset),' ');hb.append(wzB('Leave','mini',wizClose,'Your place is kept. Press Guided soundcheck to come back.'));head.append(hb);wiz.append(head);
 const b=el('div',null,'wzbody');wiz.append(b);
 const f={setup:wzSetup,ch:wzChannel,room:wzRoom,mon:wzMon,sum:wzSummary}[WZ.step]||wzSetup;f(b);
 WZ.allowSnap=allow.checked+'|'+LIC.unlocked}

// ----- setup: which channels -----
function wzGoLabel(){const n=WZ.sel.length;if(!WZ.goBtn)return;setTxt(WZ.goBtn,n?'Start soundcheck ('+n+' channel'+(n>1?'s':'')+')':'Pick at least one channel');WZ.goBtn.disabled=!n}
function wzSetup(b){
 b.append(el('p','Sound Check takes you through the show one channel at a time. For each channel: ask the player to play or sing at show level, press Start, and keep going for '+wzSecs()+' seconds. It checks the level and listens for problems, then tells you what to change on the mixer. With Allow changes on, it can make the changes for you, and every change can be undone.','wzp'));
 b.append(el('div','Which channels are in use?','wzq'));
 const box=el('div',null,'wzchips');
 for(const id of wzChannels()){const o=wzOpt(id),n=o.text!==id?o.text:'';
  const c=el('button',null,'wzchip'+(WZ.sel.includes(id)?' on':''));c.append(el('span',String(wzNum(id)),'num'));if(n)c.append(document.createTextNode(n));
  c.onclick=()=>{const k=WZ.sel.indexOf(id);if(k>=0)WZ.sel.splice(k,1);else{WZ.sel.push(id);WZ.sel.sort((x,y)=>wzNum(x)-wzNum(y))}c.classList.toggle('on',k<0);wzGoLabel()};
  box.append(c)}
 b.append(box);
 const q=el('div',null,'row');
 q.append(wzB('All channels','mini',()=>{WZ.sel=wzChannels();wzRender()}),wzB('Named channels only','mini',()=>{WZ.sel=wzNamed();wzRender()}),wzB('None','mini',()=>{WZ.sel=[];wzRender()}));b.append(q);
 const inT=(mic||window.SC_MIC_FAKE||micMac())?'the microphone you started with Listen':((dev.options[dev.selectedIndex]||{}).text||'the audio input')+', input '+inp.value;
 b.append(el('div','Sound Check listens to: '+inT+'. You can change this under Input at the top.','mute'));
 if((mic||micMacOn)&&!window.SC_MIC_FAKE){const mw=el('div',null,'wzfix');mw.append(el('b','The microphone is on. '),document.createTextNode('Sound Check will hear the room, not each channel. '),wzB('Turn the microphone off','mini',async()=>{try{await micToggle()}catch(e){}wzRender()}));b.append(mw)}
 const fl=el('label',null,'wzck');const cb=el('input');cb.type='checkbox';cb.checked=!!WZ.follow;cb.onchange=()=>{WZ.follow=cb.checked};
 fl.append(cb,document.createTextNode(' Listen to each channel on its own input (input 1 for channel 1, input 2 for channel 2, and so on). Tick this when the mixer is connected with its USB cable.'+(wzDevIn()?' This audio device has '+wzDevIn()+' inputs.':'')));b.append(fl);
 const al=el('div',null,'wzfix');
 if(wzCanFix())al.append(el('b','Allow changes is on. '),document.createTextNode('Sound Check can set the gain and cut feedback when you press Fix it for me. Everything can be undone.'));
 else{al.append(el('b','Allow changes is off. '),document.createTextNode('Sound Check will only tell you what to change, and you make the changes on the mixer. '));
  al.append(wzB(LIC.unlocked?'Turn on Allow changes':'Turn on Allow changes (needs the full version)','mini',wzAllow))}
 b.append(al);
 const go=el('div',null,'row');WZ.goBtn=wzB('','pri',wzGo);go.append(WZ.goBtn);b.append(go);wzGoLabel()}
function wzGo(){if(!WZ.sel.length)return;WZ.step='ch';WZ.i=0;WZ.phase='ready';WZ.res={};WZ.room=null;wzEnter();wzRender()}
function wzEnter(){const id=WZ.sel[WZ.i];if(!id)return;ch.value=id;pick(false)}

// ----- one channel -----
function wzChannel(b){
 const id=WZ.sel[WZ.i],n=WZ.sel.length,R=WZ.res[id];
 b.append(wzProg(WZ.i,n+3));
 b.append(el('div','Channel '+(WZ.i+1)+' of '+n,'mute'));
 b.append(el('h2',wzNice(id),'wzch'));
 if(WZ.phase!='listen'){
  const row=el('div',null,'row');row.append(el('span','This is a','mute'));
  const s=el('select');for(const o of shape.options)s.add(new Option(o.text,o.value));s.value=shape.value;
  s.onchange=()=>{shape.value=s.value;types[ch.value]=s.value};row.append(s);b.append(row)}
 if(WZ.phase=='ready')wzReady(b,id);
 else if(WZ.phase=='listen')wzListen(b);
 else wzResult(b,id,R)}
function wzReady(b,id){
 b.append(el('p','Ask them to play or sing at show level. Press Start and keep going for '+wzSecs()+' seconds.','wzp'));
 const r=el('div',null,'row');
 r.append(wzB('Start ('+wzSecs()+' s)','pri',()=>wzRunCheck()),wzB('Skip this channel','',wzSkip));
 if(WZ.i>0)r.append(wzB('Back','',()=>wzMove(-1)));
 r.append(wzB('Skip the rest','',()=>wzTo('room')));b.append(r)}
function wzListen(b){
 const big=el('div','Listening... '+wzSecs()+' s','wzbig');big.id='wzCnt';b.append(big);
 const bar=el('div',null,'wzbar'),i=el('i');i.id='wzLb';bar.append(i);b.append(bar);
 b.append(el('p','Keep playing. Sound Check is checking the level and listening for problems.','wzp'));
 b.append(wzB('Cancel','',()=>{WZ.run++;WZ.busy=0;WZ.phase='ready';wzRender()}))}
function wzStatus(R){
 const g=R.gain&&!R.gain.err&&Math.abs(R.gain.new-R.gain.now)>=1.5;
 const ge=R.gain&&R.gain.err&&!/preamp channels only/.test(R.gain.err);
 const bad=R.issues.some(x=>x.sev!='soft'&&(x.now||x.secs>=1))||R.fbCuts.length>0;
 return(g||ge||bad||R.errs.length)?'attn':'ok'}
async function wzRunCheck(){
 if(WZ.busy)return;
 const id=WZ.sel[WZ.i],run=++WZ.run,secs=wzSecs(),num=wzNum(id),prev=WZ.res[id];
 WZ.busy=1;WZ.phase='listen';wzRender();
 const cnt=document.getElementById('wzCnt'),bar=document.getElementById('wzLb');
 const R={id,name:wzNice(id),type:shape.value,gain:null,issues:[],fbCuts:[],tone:[],lines:[],errs:[],applied:prev&&prev.applied?prev.applied.slice():[],checks:(prev&&prev.checks||0)+1,status:'ok',fixed:false,skipped:false,justFixed:false,fixErr:[]};
 try{
  if(!mic&&!window.SC_MIC_FAKE&&!micMac()){
   try{await wzApi('listen',{device:+dev.value,channel:WZ.follow?num-1:inp.value-1})}
   catch(e){R.errs.push('Sound Check could not listen: '+e.message+' Check the Input menu at the top.')}}
  await wzApi('reset',{});await wzApi('issuesclear',{});
  const t0=Date.now(),gp=wzApi('gain',{strip:id}).then(j=>({peak:j.peak,now:j.now,new:j.new}),e=>({err:e.message}));
  await new Promise(done=>{const iv=setInterval(()=>{
   if(WZ.run!=run){clearInterval(iv);done();return}
   const left=Math.max(0,secs-(Date.now()-t0)/1000);
   if(cnt)setTxt(cnt,left>0?'Listening... '+Math.ceil(left)+' s':'Working it out...');
   if(bar)bar.style.width=Math.min(100,100*(1-left/secs))+'%';
   if(left<=0){clearInterval(iv);done()}},200)});
  if(WZ.run!=run)return;
  let sg={cuts:[]};try{sg=await wzApi('suggest',{target:shape.value})}catch(e){R.errs.push(e.message)}
  cuts=sg.cuts||[];try{preview=(await wzApi('preview',{cuts})).curve}catch(e){}
  R.tone=cuts.slice();
  R.gain=await gp;
  try{R.lines=(await wzApi('inspect',{strip:id,target:shape.value})).lines||[]}catch(e){}
  await new Promise(r=>setTimeout(r,300));
  if(WZ.run!=run)return;
  R.issues=(issList||[]).map(x=>{const I=issInfo(x);return{title:x.title,detail:x.detail,now:!!x.now,secs:x.secs,sev:I.sev,fb:I.fb,f:I.f}});
  const add=(f,why)=>{if(f>0&&R.fbCuts.length<4&&!R.fbCuts.some(c=>Math.abs(Math.log2(c.f/f))<.17))R.fbCuts.push({f:Math.round(f),g:-6,q:8,why})};
  for(const x of R.issues)if(x.fb&&(x.now||x.secs>=1))add(x.f,'issue');
  for(const x of((last&&last.ring)||[]))add(x.f,'ring');
  R.status=wzStatus(R);R.fixed=R.status=='ok'&&R.applied.length>0;
  WZ.res[id]=R;WZ.phase='result'}
 catch(e){R.errs.push(String(e&&e.message||e));R.status='attn';WZ.res[id]=R;WZ.phase='result'}
 finally{if(WZ.run==run){WZ.busy=0;wzRender()}}}
function wzActs(R){const a=[];
 if(R.gain&&!R.gain.err&&Math.abs(R.gain.new-R.gain.now)>=1.5)a.push('set the gain to '+R.gain.new+' dB');
 if(R.fbCuts.length)a.push('cut '+R.fbCuts.map(c=>c.f+' Hz').join(', ')+' by 6 dB (narrow)');return a}
// The facts about one checked channel, in the order they are shown. The screen and the PDF report both use this, so they always say the same thing.
function wzFacts(R){const f=[],add=(c,t)=>f.push({c,t});
 for(const e of R.errs)add('warn',e);
 if(R.gain&&!R.gain.err){const d=R.gain.new-R.gain.now,fine=Math.abs(d)<1.5;
  add(fine?'ok':'warn','Level: the loudest peaks reached '+R.gain.peak+' dB. The gain is '+R.gain.now+' dB.'+(fine?' That is about right.':' Set it to about '+R.gain.new+' dB ('+(d>0?'+':'')+d.toFixed(1)+' dB) on the mixer.'+(d>=5.9?' Sound Check raises the gain by 6 dB at most at a time, so check again afterwards.':'')))}
 else if(R.gain&&R.gain.err)add(/preamp channels only/.test(R.gain.err)?'':'warn',/preamp channels only/.test(R.gain.err)?'Level: this channel has no mic preamp, so there is no gain to check or set here.':'Level: '+R.gain.err);
 const shown=new Set();
 for(const x of R.issues){if(x.sev=='soft'&&!x.now&&x.secs<1)continue;shown.add(x.f);
  add(x.sev=='soft'?'':'warn',x.title+'. '+x.detail)}
 for(const c of R.fbCuts)if(![...shown].some(f=>f&&Math.abs(Math.log2(f/c.f))<.17))add('warn','Ringing at '+c.f+' Hz (feedback). A narrow cut of 6 dB (Q 8) at '+c.f+' Hz on this channel stops it.');
 if(!R.issues.length&&!R.fbCuts.length&&!R.errs.length)add('ok','No problems found while it listened.');
 for(const l of R.lines)add(l.level,l.text);
 return f}
function wzTip(c){return(c.kind=='hpf'?'Low cut at '+c.f+' Hz. ':c.kind=='boost'?'Boost '+c.f+' Hz by '+c.g+' dB. ':'Cut '+c.f+' Hz by '+Math.abs(c.g)+' dB. ')+c.why}
function wzResult(b,id,R){
 if(!R){b.append(el('p','Not checked yet.','wzp'));wzReady(b,id);return}
 if(R.skipped){b.append(wzCard('','This channel was skipped.'));const r=el('div',null,'row');r.append(wzB('Check it now','pri',()=>{WZ.phase='ready';wzRender()}),wzB(WZ.i<WZ.sel.length-1?'Next channel':'Next: room check','',()=>wzMove(1)));b.append(r);return}
 const ok=R.status=='ok',top=el('div',null,'wzres');
 top.append(el('span',ok?(R.fixed?'FIXED':'ALL GOOD'):(R.applied.length?'CHANGED: CHECK AGAIN':'NEEDS A CHANGE'),'st '+(ok?'ok':R.applied.length?'chg':'fault')));
 b.append(top);
 for(const x of wzFacts(R))b.append(wzCard(x.c,x.t));
 if(R.tone.length){const d=el('details',null,'wzdet');d.append(el('summary','Tone tips ('+R.tone.length+')'));
  for(const c of R.tone)d.append(wzCard('',wzTip(c)));b.append(d)}
 for(const t of R.fixErr)b.append(wzCard('warn',t));
 if(R.stale)b.append(wzCard('','You undid the last change. Press Check again to see where things stand now.'));
 if(R.justFixed)b.append(wzCard('ok','Done: '+R.applied[R.applied.length-1]+'. Play again for '+wzSecs()+' seconds to check it worked.'));
 const acts=wzActs(R),row=el('div',null,'row');
 if(acts.length&&!R.justFixed&&!R.stale){
  const fx=el('div',null,'wzfix');fx.append(el('b','Fix it for me will: '),document.createTextNode(acts.join(' and ')+'.'));b.append(fx);
  row.append(wzCanFix()?wzB('Fix it for me','pri',wzFix):wzB(LIC.unlocked?'Turn on Allow changes to fix this':'Fix it for me (needs the full version)','pri',wzAllow))}
 row.append(wzB('Check again ('+wzSecs()+' s)',R.justFixed||R.stale?'pri':'',()=>wzRunCheck()));
 if(R.applied.length)row.append(wzB('Undo last change','',wzUndo));
 row.append(wzB(WZ.i<WZ.sel.length-1?'Next channel':'Next: room check',(ok||R.fixed)&&!R.justFixed?'pri':'',()=>wzMove(1)));
 if(WZ.i>0)row.append(wzB('Back','',()=>wzMove(-1)));
 b.append(row);
 if(acts.length&&!R.stale&&!wzCanFix())b.append(el('div','Allow changes is off, so make these changes on the mixer yourself.','mute'))}
async function wzFix(){
 const id=WZ.sel[WZ.i],R=WZ.res[id];if(!R||WZ.busy)return;
 if(!wzCanFix()){wzAllow();return}
 WZ.busy=1;R.fixErr=[];const done=[];
 if(R.gain&&!R.gain.err&&Math.abs(R.gain.new-R.gain.now)>=1.5){
  try{const j=await wzApi('gainset',A({strip:id,gain:R.gain.new}));done.push('gain set to '+j.gain+' dB');R.gain.now=j.gain}catch(e){R.fixErr.push('Gain: '+e.message)}}
 if(R.fbCuts.length){
  try{const j=await wzApi('applycuts',A({strip:id,cuts:R.fbCuts.map(c=>({f:c.f,g:c.g,q:c.q}))}));done.push(j.count+' feedback cut'+(j.count>1?'s':'')+' at '+R.fbCuts.slice(0,j.count).map(c=>c.f+' Hz').join(', '))}catch(e){R.fixErr.push('Cuts: '+e.message)}}
 WZ.busy=0;if(done.length){R.applied.push(done.join(' and '));R.justFixed=true;R.fixed=false}
 wzRender()}
async function wzUndo(){
 const id=WZ.sel[WZ.i],R=WZ.res[id];if(!R||WZ.busy)return;
 try{await wzApi('undo2',A({}));R.applied.push('last change undone');R.justFixed=false;R.stale=true}catch(e){R.fixErr=['Undo: '+e.message]}
 wzRender()}
function wzMove(d){
 if(WZ.busy)return;WZ.i+=d;if(WZ.i<0)WZ.i=0;
 if(WZ.i>=WZ.sel.length){WZ.step='room';wzRender();return}
 WZ.step='ch';const R=WZ.res[WZ.sel[WZ.i]];WZ.phase=R?'result':'ready';wzEnter();wzRender()}
function wzSkip(){const id=WZ.sel[WZ.i];if(!WZ.res[id])WZ.res[id]={id,name:wzNice(id),skipped:true,status:'skip',applied:[],issues:[],fbCuts:[],tone:[],lines:[],errs:[],fixErr:[],checks:0};wzMove(1)}
function wzTo(step){if(WZ.busy)return;wzLeaveRoom();WZ.step=step;wzRender()}

// ----- room check and monitors -----
function wzRoom(b){
 b.append(wzProg(WZ.sel.length,WZ.sel.length+3));
 b.append(el('h2','Room check (optional)','wzch'));
 b.append(el('p','Put the microphone where the audience sits and keep the room quiet. Sound Check plays pink noise through the PA for a short while and shows which frequencies the room boosts or cuts. The noise fades in over 3 seconds and is never louder than -15 dB. Press Stop if it is too loud.','wzp'));
 const orow=el('div',null,'row');orow.append(el('span','Play the noise through','mute'));
 const os=el('select');for(const o of odev.options)os.add(new Option(o.text,o.value));os.value=odev.value;os.onchange=()=>{odev.value=os.value};orow.append(os);b.append(orow);
 b.append(el('div','Level: '+olev.value+' dB. It is never louder than -15 dB. The computer\'s microphone is used to listen; if your computer asks to use the microphone, press Allow.','mute'));
 const t=el('div','Ready.','wzbig');t.id='wzRoomT';t.style.fontSize='22px';b.append(t);
 const rs=el('div');rs.id='wzRoomR';b.append(rs);
 const row=el('div',null,'row'),rb=wzB('Run room check (30 s)','pri',()=>{if(WZ.micWas===null)WZ.micWas=!!(mic||micMacOn||window.SC_MIC_FAKE);WZ.roomUsed=true;const p=roomGo();rcShut=true;try{rcBox.hidden=true}catch(e){}return p});rb.id='wzRoomB';
 row.append(rb,wzB('Next: monitors','',()=>wzTo('mon')),wzB('Skip','',()=>wzTo('mon')));b.append(row);
 if(WZ.sel.length)row.append(wzB('Back to channels','',()=>{wzLeaveRoom();WZ.i=WZ.sel.length-1;WZ.step='ch';const R=WZ.res[WZ.sel[WZ.i]];WZ.phase=R?'result':'ready';wzEnter();wzRender()}))}
function wzLeaveRoom(){
 try{const r=lastLive&&lastLive.room;if(WZ.step=='room'&&r&&r.state=='running')api('roomstop',{}).catch(()=>{})}catch(e){}
 const off=WZ.micWas===false&&(mic||micMacOn||window.SC_MIC_FAKE);WZ.micWas=null;
 if(off)Promise.resolve().then(()=>micToggle()).catch(()=>{})}
function wzMon(b){
 b.append(wzProg(WZ.sel.length+1,WZ.sel.length+3));
 b.append(el('h2','Monitors (optional)','wzch'));
 b.append(el('p','Ring out each monitor mix: raise it slowly until it just starts to ring. The monitor feedback assistant finds the ringing frequencies, remembers them, and can cut them for you.','wzp'));
 const row=el('div',null,'row');
 row.append(wzB('Open the monitor feedback assistant','pri',()=>{wizClose();wzGoTab('fb')}),wzB('Next: summary','',()=>wzTo('sum')),wzB('Skip','',()=>wzTo('sum')));b.append(row);
 b.append(el('div','Your soundcheck stays where it is. Press Guided soundcheck again to come back to this step.','mute'))}

// ----- summary and sheet -----
function wzPill(R){return !R?['NOT CHECKED','st skip']:R.skipped?['SKIPPED','st skip']:R.status=='ok'?[R.fixed?'FIXED':'OK','st ok']:R.applied.length?['CHANGED, NOT CHECKED','st chg']:['NEEDS A CHANGE','st fault']}
function wzNotes(R){const bits=[];if(R&&!R.skipped){if(R.gain&&!R.gain.err)bits.push('gain '+R.gain.now+' dB, peaks '+R.gain.peak+' dB');
 for(const x of R.issues)if(x.sev!='soft'||x.now)bits.push(x.title);
 for(const c of R.fbCuts)if(!R.issues.some(x=>x.f&&Math.abs(Math.log2(x.f/c.f))<.17))bits.push('ringing at '+c.f+' Hz');
 if(R.applied.length)bits.push('done: '+R.applied.join('; '))}return bits}
function wzSummary(b){
 b.append(wzProg(WZ.sel.length+2,WZ.sel.length+3));
 b.append(el('h2','Soundcheck summary','wzch'));
 const t=el('table',null,'wzsum');
 for(const id of WZ.sel){const R=WZ.res[id],st=wzPill(R),tr=el('tr');tr.append(el('td',wzNice(id)));
  const c=el('td');c.append(el('span',st[0],st[1]));tr.append(c);tr.append(el('td',wzNotes(R).join('; ')));t.append(tr)}
 b.append(t);
 if(WZ.room)b.append(wzCard('','Room check: '+(WZ.room.length?WZ.room.length+' frequency problem'+(WZ.room.length>1?'s':'')+' found. '+WZ.room[0]:'no strong problems found.')));
 const sv=el('div',null,'row'),nmI=el('input');nmI.type='text';nmI.placeholder='Name for this sound';nmI.value='Soundcheck '+new Date().toISOString().slice(0,10);nmI.style.flex='1';nmI.style.minWidth='12em';
 const sm=el('div',WZ.saved,'mute');
 sv.append(nmI,wzB('Save this sound','',async()=>{if(licBlock())return;try{const j=await wzApi('save',{name:nmI.value,notes:'Guided soundcheck '+new Date().toLocaleString(),types});WZ.saved='Saved '+j.count+' settings as "'+nmI.value+'". Find it under More, Saved sounds.';setTxt(sm,WZ.saved);try{refresh()}catch(e){}}catch(e){setTxt(sm,e.message)}},'Saves every setting on the mixer, so you can load this sound back another day'));
 b.append(sv,sm);
 const rd=el('div','Optional: this appears at the top of the PDF report.','mute');b.append(rd);
 const meta=el('div',null,'row'),vI=el('input'),bI=el('input');
 vI.type='text';vI.placeholder='Event or venue';vI.maxLength=80;vI.value=WZ.venue;vI.style.flex='1';vI.style.minWidth='12em';vI.oninput=()=>{WZ.venue=vI.value};
 bI.type='text';bI.placeholder='Prepared by (your name)';bI.maxLength=60;bI.value=WZ.by;bI.style.flex='1';bI.style.minWidth='10em';bI.oninput=()=>{WZ.by=bI.value;try{localStorage.setItem('soundcheck-report-v1',JSON.stringify({by:WZ.by}))}catch(e){}};
 meta.append(vI,bI);b.append(meta);
 const r=el('div',null,'row');r.append(wzB('Save PDF report','pri',wzPdf),wzB('Save the soundcheck sheet (.txt)','',wzReport),wzB('Done','',wizClose));b.append(r)}
async function wzReport(){
 if(licBlock())return;
 let act=[];try{act=(await wzApi('actlog',{})).items||[]}catch(e){}
 const c=(lastLive&&lastLive.conn)||{},rev=(/Code revision: (R\d+)/.exec((document.getElementById('codeRev')||{}).textContent||'')||[])[1]||'';
 const L=['Sound Check: soundcheck sheet','Made '+new Date().toLocaleString(),'Mixer: '+(c.name||c.model||'')+(c.ip&&c.ip!='demo'?' ('+c.ip+')':'')+(window.SC_DEMO?' (demo)':''),'Sound Check revision '+rev];
 if(WZ.venue)L.push('Event or venue: '+WZ.venue);if(WZ.by)L.push('Prepared by: '+WZ.by);
 L.push('','CHANNELS');
 for(const id of WZ.sel){const R=WZ.res[id],st=wzPill(R);L.push(wzNice(id)+(R&&R.type?' ('+wzType(R.type)+')':'')+': '+st[0]);for(const n of wzNotes(R))L.push('    '+n)}
 L.push('','ROOM CHECK');if(WZ.room)L.push(...(WZ.room.length?WZ.room:['No strong problems found.']));else L.push('Not run.');
 L.push('','CHANGES SENT TO THE MIXER IN THIS SESSION');if(act.length)for(const a of act.slice().reverse())L.push(new Date(a.t*1000).toLocaleTimeString()+'  '+a.text);else L.push('None.');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([L.join('\n')],{type:'text/plain'}));a.download='SoundCheck-soundcheck-sheet.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);say('Saved SoundCheck-soundcheck-sheet.txt to your downloads.')}

// ===== R20: PDF report for the guided soundcheck. A small PDF writer: no libraries, and nothing leaves the computer. =====
// Character widths of Helvetica and Helvetica Bold (1/1000 of the text size) for the printable ASCII characters 32 to 126.
const PDF_WR=[278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,556,556,333,500,278,556,500,722,500,500,500,334,260,334,584],PDF_WB=[278,333,474,556,556,889,722,238,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,333,333,584,584,584,611,975,722,722,722,722,667,611,778,722,278,556,722,611,833,722,778,667,778,722,667,611,722,667,944,667,667,611,333,278,333,584,556,333,556,611,556,611,556,333,611,611,278,278,556,278,889,611,611,611,611,389,556,333,611,556,778,556,556,500,389,280,389,584];
function pdfReport(D){
 const PW=595.28,PH=841.89,M=46,CW=PW-2*M,BOT=64;
 const NAVY='#0b2a6f',CYAN='#1fb4ff',INK='#111827',GREY='#4b5563',MUTE='#6b7280',RULE='#d1d5db',PANEL='#f3f4f6';
 const TONE={ok:['#15803d','#dcfce7'],chg:['#b45309','#fef3c7'],fault:['#b91c1c','#fee2e2'],skip:['#4b5563','#e5e7eb']};
 const MAP={'\u2013':'-','\u2014':'-','\u2212':'-','\u2018':"'",'\u2019':"'",'\u201c':'"','\u201d':'"','\u2026':'...','\u2192':'->','\u2022':'*','\u00b7':'*','\u00a0':' ','\u2009':' ','\u202f':' '};
 // Only characters the PDF's standard fonts can show are kept. Accented letters are kept; anything else becomes its plain letter or a question mark.
 const san=s=>{let o='';for(const ch of String(s==null?'':s)){const k=ch.codePointAt(0);
  if(MAP[ch]!==undefined)o+=MAP[ch];else if(k>=32&&k<=126)o+=ch;else if(k>=161&&k<=255)o+=ch;else if(k===9||k===10||k===13)o+=' ';
  else{const b=ch.normalize('NFD').charAt(0),q=b.charCodeAt(0);o+=(q>=32&&q<=126)?b:'?'}}return o};
 const wid=(ch,b)=>{const k=ch.charCodeAt(0);if(k>=32&&k<=126)return(b?PDF_WB:PDF_WR)[k-32];const q=ch.normalize('NFD').charCodeAt(0);return(q>=32&&q<=126)?(b?PDF_WB:PDF_WR)[q-32]:(b?611:556)};
 const tw=(s,z,b)=>{let n=0;for(const ch of s)n+=wid(ch,b);return n*z/1000};
 const rgb=h=>{const n=parseInt(h.slice(1),16);return[(n>>16&255)/255,(n>>8&255)/255,(n&255)/255].map(v=>v.toFixed(3)).join(' ')};
 const f2=n=>String(Math.round(n*100)/100);
 const esc=s=>{let o='';for(const ch of s){const k=ch.charCodeAt(0);o+=(ch=='('||ch==')'||ch=='\\')?'\\'+ch:(k>126?'\\'+k.toString(8).padStart(3,'0'):ch)}return o};
 const pages=[];let ops,y;
 const Y=v=>f2(PH-v);
 const newPage=()=>{ops=[];pages.push(ops);y=pages.length==1?0:52};
 const text=(x,yb,s,z,o)=>{o=o||{};ops.push('BT /'+(o.b?'F2':'F1')+' '+f2(z)+' Tf '+rgb(o.c||INK)+' rg '+f2(x)+' '+Y(yb)+' Td ('+esc(san(s))+') Tj ET')};
 const textR=(xr,yb,s,z,o)=>text(xr-tw(san(s),z,o&&o.b),yb,s,z,o);
 const rect=(x,yt,w,h,c)=>ops.push(rgb(c)+' rg '+f2(x)+' '+Y(yt+h)+' '+f2(w)+' '+f2(h)+' re f');
 const rr=(x,yt,w,h,r,c)=>{r=Math.min(r,w/2,h/2);const k=.5523*r,xr=x+w,yb=PH-yt-h,yt2=PH-yt;
  ops.push(rgb(c)+' rg '+[f2(x+r),f2(yb),'m',f2(xr-r),f2(yb),'l',f2(xr-r+k),f2(yb),f2(xr),f2(yb+r-k),f2(xr),f2(yb+r),'c',f2(xr),f2(yt2-r),'l',f2(xr),f2(yt2-r+k),f2(xr-r+k),f2(yt2),f2(xr-r),f2(yt2),'c',f2(x+r),f2(yt2),'l',f2(x+r-k),f2(yt2),f2(x),f2(yt2-r+k),f2(x),f2(yt2-r),'c',f2(x),f2(yb+r),'l',f2(x),f2(yb+r-k),f2(x+r-k),f2(yb),f2(x+r),f2(yb),'c','h f'].join(' '))};
 const rule=(x1,x2,yt,c,wd)=>ops.push(rgb(c)+' RG '+f2(wd||.6)+' w '+f2(x1)+' '+Y(yt)+' m '+f2(x2)+' '+Y(yt)+' l S');
 const wrap=(s,z,b,mw)=>{const out=[];for(const para of String(s==null?'':s).split('\n')){let line='';
  for(const w of san(para).split(' ').filter(Boolean)){const cand=line?line+' '+w:w;
   if(tw(cand,z,b)<=mw){line=cand;continue}
   if(line){out.push(line);line=''}
   if(tw(w,z,b)<=mw){line=w;continue}
   let p='';for(const ch of w){if(p&&tw(p+ch,z,b)>mw){out.push(p);p=ch}else p+=ch}line=p}
  out.push(line)}return out};
 const need=h=>{if(y+h>PH-BOT)newPage()};
 const chip=(x,yt,label,tone)=>{const t=TONE[tone]||TONE.skip,w=tw(san(label),7.5,true)+14;rr(x,yt,w,14,7,t[1]);text(x+7,yt+10.2,label,7.5,{b:1,c:t[0]});return w};
 const chipW=label=>tw(san(label),7.5,true)+14;
 const H2=(t,extra)=>{need(46+(extra||0));y+=8;text(M,y+12,t,12.5,{b:1,c:NAVY});rect(M,y+18,CW,1.2,'#c7d2e6');y+=30};
 const para=(s,z,c,b)=>{for(const l of wrap(s,z||9.5,!!b,CW)){need(14);text(M,y+10,l,z||9.5,{c:c||INK,b:!!b});y+=(z||9.5)*1.34}y+=4};
 const bullet=(s,c,z)=>{z=z||9.5;for(const[i,l]of wrap(s,z,false,CW-14).entries()){need(14);if(!i)rect(M+2,y+4.4,3,3,c||GREY);text(M+12,y+10,l,z,{c:INK});y+=z*1.34}y+=2};
 const d=D.when instanceof Date?D.when:new Date();
 const dateStr=d.toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long',year:'numeric'})+', '+d.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'});
 const chans=D.channels||[];

 newPage();
 // header band with the logo (spectrum bars, one ringing peak in cyan)
 rect(0,0,PW,92,NAVY);rect(0,92,PW,3,CYAN);
 [14,22,31,40,27,19,12].forEach((h,i)=>rr(M+i*8,68-h,5,h,2.5,i==3?CYAN:'#ffffff'));
 text(M+66,40,'SOUND CHECK',10,{b:1,c:'#9cc3ff'});text(M+66,68,'Soundcheck report',24,{b:1,c:'#ffffff'});
 textR(PW-M,40,dateStr,10,{c:'#ffffff'});textR(PW-M,56,'Software revision '+(D.rev||''),8.5,{c:'#9cc3ff'});
 y=116;

 // who, where, what with
 const info=[['EVENT OR VENUE',D.venue||'Not given'],['MIXER',(D.mixer||'Not given')+(D.demo?' (demo)':'')],['PREPARED BY',D.by||'Not given'],
  ['MODE',D.allow?'Allow changes was on, so Sound Check could set gain and cut feedback. Every change is listed below.':'Allow changes was off. Sound Check only listened and made no changes to the mixer.']];
 const colW=(CW-24)/2;
 for(let i=0;i<info.length;i+=2){const a=info[i],b=info[i+1],la=wrap(a[1],10,false,colW),lb=wrap(b[1],10,false,colW),n=Math.max(la.length,lb.length);
  need(26+n*13);text(M,y+8,a[0],7.5,{b:1,c:MUTE});text(M+colW+24,y+8,b[0],7.5,{b:1,c:MUTE});
  la.forEach((l,k)=>text(M,y+22+k*13,l,10));lb.forEach((l,k)=>text(M+colW+24,y+22+k*13,l,10));y+=22+n*13+8}

 // the numbers
 const cnt={ok:0,bad:0,skip:0,fixed:0};chans.forEach(c=>{if(c.tone=='ok'){cnt.ok++;if(c.label=='FIXED')cnt.fixed++}else if(c.tone=='skip')cnt.skip++;else cnt.bad++});
 const checked=cnt.ok+cnt.bad;
 y+=4;need(96);
 const bw=(CW-30)/4;
 [['Channels checked',checked,INK],['All good',cnt.ok,TONE.ok[0]],['Need a change',cnt.bad,cnt.bad?TONE.fault[0]:GREY],['Skipped or not checked',cnt.skip,GREY]].forEach((b,i)=>{
  const x=M+i*(bw+10);rr(x,y,bw,52,6,PANEL);text(x+12,y+31,String(b[1]),22,{b:1,c:b[2]});text(x+12,y+45,b[0],8,{c:GREY})});
 y+=52+16;
 const verdict=!checked?'No channels were checked.':cnt.bad?cnt.bad+' of '+checked+' checked channel'+(checked>1?'s':'')+(cnt.bad>1?' still need':' still needs')+' a change on the mixer.':(checked>1?'All '+checked+' channels checked are good.':'The channel checked is good.')+(cnt.fixed?' ('+cnt.fixed+' fixed during the soundcheck.)':'');
 text(M,y+10,verdict,11,{b:1,c:cnt.bad?TONE.fault[0]:TONE.ok[0]});y+=24;

 // table
 H2('Channels at a glance');
 const cw=[148,118,CW-266];
 const th=()=>{rect(M,y,CW,16,PANEL);text(M+6,y+11,'CHANNEL',7.5,{b:1,c:MUTE});text(M+cw[0]+6,y+11,'RESULT',7.5,{b:1,c:MUTE});text(M+cw[0]+cw[1]+6,y+11,'WHAT WAS FOUND OR DONE',7.5,{b:1,c:MUTE});y+=16};
 need(60);th();
 for(const c of chans){
  const nl=wrap(c.name+(c.type?' ('+c.type+')':''),9.5,true,cw[0]-12),tl=wrap(c.notes&&c.notes.length?c.notes.join('; '):(c.tone=='skip'?'':'Nothing to report.'),9,false,cw[2]-10);
  const h=Math.max(nl.length*12,tl.length*11.5,16)+10;
  if(y+h>PH-BOT){newPage();th()}
  nl.forEach((l,k)=>text(M+6,y+14+k*12,l,9.5,{b:1}));
  chip(M+cw[0]+6,y+5,c.label,c.tone);
  tl.forEach((l,k)=>text(M+cw[0]+cw[1]+6,y+14+k*11.5,l,9,{c:GREY}));
  y+=h;rule(M,M+CW,y,RULE,.5)}
 y+=6;

 // details of each channel that was checked
 const blocks=chans.filter(c=>c.tone!='skip').map(c=>{const rows=[];
  for(const f of(c.facts||[]))rows.push({lines:wrap(f.t,9.5,false,CW-26),z:9.5,bullet:f.c=='warn'?TONE.chg[0]:f.c=='ok'?TONE.ok[0]:GREY});
  if(c.applied&&c.applied.length)rows.push({lines:wrap('Changes made: '+c.applied.join('; ')+'.',9.5,true,CW-26),z:9.5,b:1,bullet:NAVY});
  if(c.tips&&c.tips.length){rows.push({lines:['Tone tips (suggestions only, not applied automatically)'],z:8.5,b:1,c:MUTE,gap:1});for(const t of c.tips)rows.push({lines:wrap(t,8.5,false,CW-26),z:8.5,c:GREY,bullet:'#9ca3af'})}
  if(c.checks>1)rows.push({lines:['Checked '+c.checks+' times.'],z:8.5,c:MUTE});
  return{c,rows,total:22+rows.reduce((a,r)=>a+r.lines.length*r.z*1.34+(r.gap?r.gap:3),0)}});
 if(blocks.length){H2('Channel details',Math.min(blocks[0].total,PH-BOT-120));
  for(const B of blocks){const c=B.c,rows=B.rows,col=(TONE[c.tone]||TONE.skip)[0];
   need(B.total<PH-BOT-70?B.total:30+(rows.length?rows[0].lines.length*12.7+3:0));      // keep a channel together on one page when it fits; split it only if it is longer than a page
   const w=chipW(c.label);
   text(M+12,y+13,c.name,11.5,{b:1});if(c.type)text(M+12+tw(san(c.name),11.5,true)+8,y+13,c.type,8.5,{c:MUTE});chip(M+CW-w,y+1,c.label,c.tone);
   rect(M,y,3,20,col);y+=22;
   for(const r of rows){const lh=r.z*1.34,h=r.lines.length*lh+(r.gap?r.gap:3);
    if(y+h>PH-BOT){newPage()}
    rect(M,y,3,h,col);
    r.lines.forEach((l,k)=>{if(r.bullet&&!k)rect(M+12,y+4.6,3,3,r.bullet);text(M+(r.bullet?22:12),y+9.4+k*lh,l,r.z,{b:r.b,c:r.c||INK})});
    y+=h}
   y+=12}}

 // room, changes, notes
 H2('Room check');
 if(D.room===null||D.room===undefined)para('Not run in this soundcheck.',9.5,GREY);
 else if(!D.room.length)para('No strong problem frequencies were found.');
 else for(const r of D.room)bullet(r,TONE.chg[0]);
 H2('Changes sent to the mixer in this session');
 if(D.act&&D.act.length){for(const a of D.act){const l=wrap(a.text,9.5,false,CW-62);need(l.length*13+4);text(M,y+10,a.time,8.5,{b:1,c:MUTE});l.forEach((t,k)=>text(M+62,y+10+k*12.7,t,9.5));y+=l.length*12.7+3}}
 else para('None. No change was sent to the mixer.',9.5,GREY);
 need(150);H2('Notes');
 for(let k=1;k<=6;k++){rule(M,M+CW,y+k*22,RULE,.5)}y+=6*22+6;

 // page furniture, now that the number of pages is known
 const N=pages.length;
 pages.forEach((p,i)=>{ops=p;
  if(i>0){text(M,34,'Soundcheck report'+(D.venue?' - '+D.venue:''),8.5,{b:1,c:NAVY});textR(PW-M,34,dateStr,8.5,{c:MUTE});rule(M,PW-M,42,RULE,.6)}
  rule(M,PW-M,PH-52,RULE,.6);
  text(M,PH-40,'Sound Check '+(D.rev||'')+'. Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.',7,{c:MUTE});
  textR(PW-M,PH-40,'Page '+(i+1)+' of '+N,7.5,{b:1,c:GREY});
  text(M,PH-30,'Not affiliated with, or endorsed by, Behringer, Midas or Music Tribe. Behringer, Midas, X Air, X32 and M32 are trademarks of their owners.',6.5,{c:'#9ca3af'})});

 // assemble the file: catalog, page tree, two fonts, info, then a page and its content for each page
 const objs=[];
 objs.push('<< /Type /Catalog /Pages 2 0 R /Lang (en-GB) >>');
 objs.push('<< /Type /Pages /Kids ['+pages.map((_,i)=>(6+2*i)+' 0 R').join(' ')+'] /Count '+N+' >>');
 objs.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>');
 objs.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>');
 const p2=n=>String(n).padStart(2,'0');
 objs.push('<< /Title ('+esc(san('Sound Check - soundcheck report'+(D.venue?' - '+D.venue:'')))+') /Creator (Sound Check '+esc(san(D.rev||''))+') /Producer (Sound Check) /CreationDate (D:'+d.getFullYear()+p2(d.getMonth()+1)+p2(d.getDate())+p2(d.getHours())+p2(d.getMinutes())+p2(d.getSeconds())+') >>');
 pages.forEach((p,i)=>{const body=p.join('\n');
  objs.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+PW+' '+PH+'] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents '+(7+2*i)+' 0 R >>');
  objs.push('<< /Length '+body.length+' >>\nstream\n'+body+'\nendstream')});
 let out='%PDF-1.4\n%\xE2\xE3\xCF\xD3\n';const offs=[];
 objs.forEach((o,i)=>{offs.push(out.length);out+=(i+1)+' 0 obj\n'+o+'\nendobj\n'});
 const xr=out.length;
 out+='xref\n0 '+(objs.length+1)+'\n0000000000 65535 f \n'+offs.map(o=>String(o).padStart(10,'0')+' 00000 n \n').join('')+'trailer\n<< /Size '+(objs.length+1)+' /Root 1 0 R /Info 5 0 R >>\nstartxref\n'+xr+'\n%%EOF\n';
 const u=new Uint8Array(out.length);for(let i=0;i<out.length;i++)u[i]=out.charCodeAt(i)&255;
 return u}
// ===== end of the PDF report =====
function wzReportData(act){
 const c=(lastLive&&lastLive.conn)||{},rev=(/Code revision: (R\d+)/.exec((document.getElementById('codeRev')||{}).textContent||'')||[])[1]||'';
 const channels=WZ.sel.map(id=>{const R=WZ.res[id],st=wzPill(R),skipped=!R||R.skipped;
  return{name:wzNice(id),type:R&&R.type?wzType(R.type):'',label:st[0],tone:st[1].split(' ')[1]||'skip',notes:wzNotes(R),facts:skipped?[]:wzFacts(R),applied:skipped?[]:R.applied.slice(),tips:skipped?[]:R.tone.map(wzTip),checks:R?R.checks:0}});
 return{when:new Date(),venue:WZ.venue,by:WZ.by,mixer:(c.name||c.model||'')+(c.ip&&c.ip!='demo'?' ('+c.ip+')':''),demo:!!window.SC_DEMO,rev,allow:wzCanFix(),channels,room:WZ.room,
  act:act.slice().reverse().map(a=>({time:new Date(a.t*1000).toLocaleTimeString('en-GB'),text:a.text}))}}
async function wzPdf(){
 if(licBlock())return;
 let act=[];try{act=(await wzApi('actlog',{})).items||[]}catch(e){}
 let bytes;try{bytes=pdfReport(wzReportData(act))}catch(e){say('Could not make the PDF report: '+(e&&e.message||e));return}
 const d=new Date(),nm='SoundCheck-soundcheck-report-'+d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')+'.pdf';
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));a.download=nm;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 say('Saved '+nm+' to your downloads.')}

// ----- keeps the room step and the Fix button up to date; only edits text in place -----
function wzTick(){
 if(!WZ.on)return;
 if(WZ.step=='room'){
  const T=document.getElementById('wzRoomT'),B=document.getElementById('wzRoomB'),Rr=document.getElementById('wzRoomR'),r=lastLive&&lastLive.room;
  if(T&&B&&Rr){
   if(r&&r.state=='running'){setTxt(B,'Stop ('+r.left+' s left)');setCls(B,'hot')}else{setTxt(B,'Run room check (30 s)');setCls(B,'pri')}
   if(r&&r.state=='done'&&r.result)setTxt(T,'Room check finished.');else if(WZ.roomUsed)setTxt(T,(rcStat.textContent||'Starting...'));
   if(r&&r.state=='done'&&r.result&&Rr.dataset.done!=JSON.stringify(r.result)){Rr.dataset.done=JSON.stringify(r.result);Rr.textContent='';
    WZ.room=r.result.rows.map(x=>x.f+' Hz '+x.kind+' ('+(x.dev>0?'+':'')+x.dev+' dB): '+x.text);
    if(!r.result.rows.length)Rr.append(wzCard('ok','No strong problem frequencies found.'));
    for(const x of r.result.rows)Rr.append(wzCard(x.kind=='peak'?'warn':'',x.f+' Hz '+x.kind+' ('+(x.dev>0?'+':'')+x.dev+' dB). '+x.text))}}}
 const snap=allow.checked+'|'+LIC.unlocked;
 if(WZ.step=='ch'&&WZ.phase=='result'&&!WZ.busy&&WZ.allowSnap&&WZ.allowSnap!==snap)wzRender()}
setInterval(()=>{try{wzTick()}catch(e){}},500);

// ----- Simple view: only the soundcheck, the graph, the levels and the problems -----
function simpleSet(on){document.body.classList.toggle('simple',on);setTxt(bSimple,on?'Full view':'Simple view');try{localStorage.setItem('soundcheck-simple-v1',on?'1':'0')}catch(e){}try{draw()}catch(e){}}
function simpleToggle(){simpleSet(!document.body.classList.contains('simple'))}
try{if(localStorage.getItem('soundcheck-simple-v1')=='1')simpleSet(true)}catch(e){}

// ----- test clips (R20): the 30-second memory is off until the box is ticked, and a clip is only written to a file after Save it -----
const clipLocal=()=>!!window.SC_DEMO||(['127.0.0.1','localhost'].includes(location.hostname)&&location.protocol=='http:');
let clipOnNow=false;
function clipShow(j){j=j||{};clipOnNow=!!j.on;clipOn.checked=clipOnNow;
 const local=clipLocal();clipOn.disabled=!local;bClipGrab.disabled=!local;bClipOpen.disabled=!local;
 setTxt(clipState,!local?'Clips can only be kept and saved on the computer that runs Sound Check. This device is only watching.':
  !clipOnNow?'Off. Sound Check is not keeping any sound.':
  (j.have>=1?'On. Keeping the last '+Math.min(30,Math.floor(j.have))+' seconds in this computer\'s memory only. ':'On. Nothing is kept yet, because nothing has been heard. Press Listen (or Check this channel) and play. ')+'Nothing is in a file unless you press Save the last 30 seconds and then Save it. Untick the box to throw it all away.');
 if(!j.held)clipAsk.hidden=true}
async function clipRefresh(){try{clipShow(await api('clipstate',{}))}catch(e){}}
async function clipKeepChange(){const want=clipOn.checked;clipMsg.textContent='';
 try{clipShow(await api('clipkeep',{on:want}))}catch(e){clipOn.checked=!want;clipMsg.textContent=String(e&&e.message||e);clipRefresh()}}
async function clipGrab(){clipMsg.textContent='';
 try{clipAskShow(await api('clipgrab',{strip:ch.value,target:shape.value}))}
 catch(e){clipAsk.hidden=true;clipMsg.textContent=String(e&&e.message||e)}}
function clipAskShow(j){clipAsk.textContent='';
 const l=el('div');l.append(el('b','Ready to save: '+j.secs+' seconds. '),document.createTextNode(j.flagged&&j.flagged.length?'Sound Check had flagged: '+j.flagged.join(', ')+'.':'Sound Check had not flagged anything.'));clipAsk.append(l);
 clipAsk.append(el('div','Save it puts a sound file (.wav) and a small note (.txt) in a folder on this computer. Nothing is sent anywhere. Don\'t save throws this copy away.','mute'));
 const r=el('div',null,'row'),y=el('button','Save it','pri'),n=el('button','Don\'t save');y.onclick=clipConfirm;n.onclick=clipDiscard;r.append(y,n);clipAsk.append(r);clipAsk.hidden=false}
async function clipConfirm(){clipMsg.textContent='Saving...';
 try{const j=await api('clipsave',{kind:clipKind.value,note:clipNote.value});clipAsk.hidden=true;
  clipMsg.textContent='Saved '+j.secs+' seconds as '+j.name+' (and a matching .txt note) in the folder '+j.folder+'. Email both files to info@pprecords.co.uk.';clipRefresh()}
 catch(e){clipMsg.textContent=String(e&&e.message||e);clipRefresh()}}
async function clipDiscard(){try{await api('clipdrop',{});clipAsk.hidden=true;clipMsg.textContent='Not saved. The copy was thrown away.';clipRefresh()}catch(e){clipMsg.textContent=String(e&&e.message||e)}}
clipPanel.addEventListener('toggle',()=>{if(clipPanel.open)clipRefresh()});
setInterval(()=>{if(clipPanel.open&&clipOnNow&&clipLocal())clipRefresh()},3000);
async function clipOpen(){try{const j=await api('clipopen',{});clipMsg.textContent='Opened the folder '+j.folder}catch(e){clipMsg.textContent=String(e&&e.message||e)}}

wzApi('devchans',{}).then(j=>Object.assign(devIn,j.channels||{})).catch(()=>{});
let quitArm=0,quitGone=false;
async function quitApp(){const qb=document.getElementById('bQuit');if(!qb||quitGone)return;
 if(!quitArm){quitArm=1;qb.textContent='Quit? Tap again';qb.className='mini hot';setTimeout(()=>{quitArm=0;const b=document.getElementById('bQuit');if(b&&!quitGone){b.textContent='Quit';b.className='mini'}},4000);return}
 quitGone=true;window.__scGone=true;try{await api('quit',{})}catch(e){}
 scStopPage();
 const ov=document.createElement('div');ov.id='quitMsg';ov.style.cssText='position:fixed;left:0;top:0;right:0;bottom:0;z-index:2147483647;background:#0c1114;overflow:auto';
 ov.innerHTML='<div style="max-width:560px;margin:60px auto;padding:0 18px;font:20px/1.5 system-ui;color:#e6ecef"><h2>Sound Check has quit.</h2><p>You can close this tab. To use it again, open Sound Check again.</p></div>';
 for(const c of [...document.body.children])c.style.display='none';document.body.append(ov)}
// Stops everything the page does on its own (microphone, timers, requests) so nothing is left running, or complaining, after the app has closed.
function scStopPage(){window.__scGone=true;
 try{if(typeof hearOn!='undefined'&&hearOn)hearStop()}catch(e){}
 try{if(mic){const k=mic;mic=null;try{k.proc.onaudioprocess=null}catch(e){}try{k.proc.disconnect()}catch(e){}try{k.src.disconnect()}catch(e){}try{k.st.getTracks().forEach(t=>t.stop())}catch(e){}try{k.ac.close()}catch(e){}}}catch(e){}
 try{const hi=setTimeout(()=>{},0);for(let i=0;i<=hi;i++){clearTimeout(i);clearInterval(i)}}catch(e){}
 try{window.fetch=()=>new Promise(()=>{})}catch(e){}
 for(const id of['jsErr','jsLost']){const x=document.getElementById(id);if(x)x.remove()}}
try{if(['127.0.0.1','localhost'].includes(location.hostname)&&!window.SC_DEMO&&location.protocol=='http:')bQuit.hidden=false}catch(e){}
</script>"""

m.run()
