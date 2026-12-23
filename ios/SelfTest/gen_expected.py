#!/usr/bin/env python3
"""Makes SelfTest/Expected.swift: the answers the Mac app's own Python code gives for fixed test inputs.
The Swift self-test (SelfTest/main.swift) feeds the same inputs to the Swift code and checks it gives the same answers.

Run it from anywhere:  python3 ios/SelfTest/gen_expected.py
It expects soundcheck.py and stagehand_mixer.py two folders up (the root of the repo), needs numpy, and only needs to be
run again if the Mac app's checking code or these test inputs change."""
import os, sys, math, json, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
os.environ["HOME"] = tempfile.mkdtemp(prefix="soundcheck-gen-"); os.environ["SOUNDCHECK_NO_BROWSER"] = "1"
sys.path.insert(0, ROOT); sys.argv = ["soundcheck", "demo", "XR18"]
import numpy as np, stagehand_mixer as m
m.run = lambda: None
g = {"__name__": "sc"}
exec(compile(open(os.path.join(ROOT, "soundcheck.py")).read(), "soundcheck.py", "exec"), g)
assert m.DEMO and not m.MIC and not m.X32 and m.MODEL == "XR18", (m.DEMO, m.MIC, m.X32, m.MODEL)

OUT = os.path.join(HERE, "Expected.swift")

def S(text):
    assert all(32 <= ord(c) < 127 for c in text), text
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'

def D(x):                     # a Double literal that always has a point
    r = repr(float(x))
    return r

lines = ["// Made by gen_expected.py from the Mac app's own Python code. Do not edit by hand.",
         "import Foundation", ""]

# ---------------------------------------------------------------- inspect (compressor, gate, low cut, EQ boosts)
lines += ["struct InspectCase {", "    let name: String", "    let input: InspectInput", "    let hint: Double?",
          "    let expected: [(String, String)]", "}", "",
          "func makeInspectCases() -> [InspectCase] {", "    var out: [InspectCase] = []"]

def eqband(t, gx): return (t, gx)
CASES = [
    # name, strip, target, dict
    ("everything off, vocal", "ch01", "vocal", dict(hpon=0, hpf=0.3, dyn_on=0, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("everything off, kick (no tip)", "ch01", "kick", dict(hpon=0, hpf=0.3, dyn_on=0, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("everything fine", "ch01", "vocal", dict(hpon=1, hpf=0.3, dyn_on=1, dyn_thr=0.7, dyn_ratio=5, gate_on=1, gate_thr=0.1875, gate_range=0.25, eq_on=1, bands=[(2, .5)] * 4)),
    ("low cut at 20 Hz and at 400 Hz", "ch02", "snare", dict(hpon=1, hpf=0.0, dyn_on=0, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("low cut at the top", "ch02", "snare", dict(hpon=1, hpf=1.0, dyn_on=0, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("compressor barely doing anything (threshold)", "ch03", "bass", dict(hpon=1, hpf=0.2, dyn_on=1, dyn_thr=0.95, dyn_ratio=3, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("compressor barely doing anything (ratio)", "ch03", "bass", dict(hpon=1, hpf=0.2, dyn_on=1, dyn_thr=0.6666, dyn_ratio=0, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("compressor like a limiter", "ch03", "bass", dict(hpon=1, hpf=0.2, dyn_on=1, dyn_thr=0.25, dyn_ratio=9, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("compressor ratio 100 and index past the end", "ch03", "bass", dict(hpon=1, hpf=0.2, dyn_on=1, dyn_thr=0.25, dyn_ratio=15, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("compressor 2.5 to 1", "ch04", "guitar", dict(hpon=1, hpf=0.4, dyn_on=1, dyn_thr=0.5, dyn_ratio=4, gate_on=0, eq_on=1, bands=[(2, .5)] * 4)),
    ("gate threshold high", "ch04", "guitar", dict(hpon=1, hpf=0.4, dyn_on=0, gate_on=1, gate_thr=0.6, gate_range=0.2, eq_on=1, bands=[(2, .5)] * 4)),
    ("gate range deep", "ch04", "guitar", dict(hpon=1, hpf=0.4, dyn_on=0, gate_on=1, gate_thr=0.1, gate_range=1.0, eq_on=1, bands=[(2, .5)] * 4)),
    ("EQ boosts", "ch05", "keys", dict(hpon=1, hpf=0.3, dyn_on=0, gate_on=0, eq_on=1, bands=[(2, 22 / 30), (2, 0.75), (0, 0.9), (5, 0.95)])),
    ("EQ switched off with settings", "ch05", "keys", dict(hpon=1, hpf=0.3, dyn_on=0, gate_on=0, eq_on=0, bands=[(2, 0.6), (2, .5), (2, .5), (2, .5)])),
    ("EQ switched off and flat", "ch05", "keys", dict(hpon=1, hpf=0.3, dyn_on=0, gate_on=0, eq_on=0, bands=[(2, .5)] * 4)),
    ("EQ switched off, only cuts and low cut band", "ch05", "keys", dict(hpon=1, hpf=0.3, dyn_on=0, gate_on=0, eq_on=0, bands=[(0, 0.9), (2, 0.2), (5, .5), (2, .5)])),
    ("bus (not a channel)", "bus1", "vocal", dict(eq_on=1, bands=[(2, 22 / 30), (2, .5), (4, 0.9), (2, .5), (2, .5), (2, .5)])),
]
for (name, strip, target, d) in CASES:
    base = m.STRIPS[strip][0]
    for k in list(m.state):
        if k.startswith(base + "/"): del m.state[k]
    if strip.startswith("ch"):
        m.state[base + "/preamp/hpon"] = d["hpon"]; m.state[base + "/preamp/hpf"] = d["hpf"]
        m.state[base + "/dyn/on"] = d["dyn_on"]
        if d["dyn_on"]:
            m.state[base + "/dyn/thr"] = d["dyn_thr"]; m.state[base + "/dyn/ratio"] = d["dyn_ratio"]
        m.state[base + "/gate/on"] = d["gate_on"]
        if d["gate_on"]:
            m.state[base + "/gate/thr"] = d["gate_thr"]; m.state[base + "/gate/range"] = d["gate_range"]
    m.state[base + "/eq/on"] = d["eq_on"]
    for i, (t, gx) in enumerate(d["bands"], 1):
        m.state[f"{base}/eq/{i}/type"] = t; m.state[f"{base}/eq/{i}/g"] = gx
    res = g["inspect"]({"strip": strip, "target": target})["lines"]
    hint = g["HPF"].get(target, 0)
    lines.append("    do {")
    lines.append("        var i = InspectInput()")
    lines.append(f"        i.isChannel = {'true' if strip.startswith('ch') else 'false'}")
    if strip.startswith("ch"):
        lines.append(f"        i.lowCutOn = {'true' if d['hpon'] else 'false'}")
        lines.append(f"        i.lowCutX = {D(d['hpf'])}")
        lines.append(f"        i.compOn = {'true' if d['dyn_on'] else 'false'}")
        if d["dyn_on"]:
            lines.append(f"        i.compThrX = {D(d['dyn_thr'])}")
            lines.append(f"        i.compRatioIndex = {d['dyn_ratio']}")
        lines.append(f"        i.gateOn = {'true' if d['gate_on'] else 'false'}")
        if d["gate_on"]:
            lines.append(f"        i.gateThrX = {D(d['gate_thr'])}")
            lines.append(f"        i.gateRangeX = {D(d['gate_range'])}")
    lines.append(f"        i.eqOn = {'true' if d['eq_on'] else 'false'}")
    lines.append("        i.bandKinds = [" + ", ".join(str(t) for t, _ in d["bands"]) + "]")
    lines.append("        i.bandGainX = [" + ", ".join(D(gx) for _, gx in d["bands"]) + "]")
    exp = ", ".join(f"({S(r['level'])}, {S(r['text'])})" for r in res)
    lines.append(f"        out.append(InspectCase(name: {S(name)}, input: i, hint: {D(hint) if hint else 'nil'}, expected: [{exp}]))")
    lines.append("    }")
lines += ["    return out", "}", ""]

# ---------------------------------------------------------------- noise lines
NOISE = [
    ("very quiet", [-78.0] * 9 + [-71.0]),
    ("fine", [-66.0, -65.0, -67.0, -64.4, -66.2]),
    ("a little noisy", [-55.3, -54.0, -56.0, -53.1]),
    ("noisy", [-40.0, -38.0, -41.0]),
    ("filters -128 readings", [-128.0, -128.0, -75.2, -74.9]),
    ("even count median", [-62.0, -61.0, -59.0, -58.0]),
]
lines += ["struct NoiseCase {", "    let name: String", "    let readings: [Double]", "    let expectedFirst: String", "    let level: String", "}", "",
          "func makeNoiseCases() -> [NoiseCase] {", "    var out: [NoiseCase] = []"]
for name, vals in NOISE:
    v = [x for x in vals if x > -127]
    med, top = float(np.median(v)), max(v)                       # same lines as noise_check in soundcheck.py
    verdict = ("very quiet" if med < -75 else "fine" if med < -60 else "a little noisy" if med < -50
               else "noisy. Is something still playing, or is the gain very high?")
    text = f"With nothing playing, this input sits at {med:.0f} dBFS (peaks {top:.0f}). That is {verdict}."
    text = text.replace("?.", "?")                                # the Swift text does not repeat the full stop after a question mark
    level = "ok" if med < -60 else "warn"
    lines.append(f"    out.append(NoiseCase(name: {S(name)}, readings: [{', '.join(D(x) for x in vals)}], expectedFirst: {S(text)}, level: {S(level)}))")
lines += ["    return out", "}", ""]

# ---------------------------------------------------------------- hum
def py_hum(avg, binw=m.RATE / m.N):
    """The hum loop from noise_check in soundcheck.py, copied as it is."""
    found = []
    for base in (50, 60):
        for k in range(1, 5):
            i = int(round(base * k / binw))
            if i + 12 >= len(avg): continue
            around = np.r_[avg[i-10:i-3], avg[i+4:i+11]]
            if avg[i-1:i+2].max() - np.median(around) >= 12: found.append(base * k)
    return found

def spectrum(kind):
    n = m.N // 2 + 1
    k = np.arange(n)
    base = -60 + 1.5 * np.sin(k * 0.7) + 1.0 * np.sin(k * 2.3)
    binw = m.RATE / m.N
    def bump(f, db):
        i = int(round(f / binw)); base[i] += db
    if kind == "hum50": bump(50, 25); bump(100, 22)
    elif kind == "hum60": [bump(f, 20) for f in (60, 120, 180, 240)]
    elif kind == "none": pass
    elif kind == "rumble": base[:9] += 30; bump(50, 25)
    elif kind == "edge": bump(100, 11.5); bump(150, 13.5)
    return np.float32(base)

HUM = ["hum50", "hum60", "none", "rumble", "edge"]
lines += ["func humSpectrum(_ kind: String) -> [Float] {",
          "    let n = 4097",
          "    let binHz = 48000.0 / 8192.0",
          "    var base = [Float](repeating: 0, count: n)",
          "    for k in 0..<n {",
          "        let kk = Double(k)",
          "        base[k] = Float(-60 + 1.5 * sin(kk * 0.7) + 1.0 * sin(kk * 2.3))",
          "    }",
          "    func bump(_ f: Double, _ db: Float) {",
          "        let i = Int((f / binHz).rounded())",
          "        base[i] += db",
          "    }",
          "    switch kind {",
          '    case "hum50": bump(50, 25); bump(100, 22)',
          '    case "hum60": bump(60, 20); bump(120, 20); bump(180, 20); bump(240, 20)',
          '    case "rumble": for i in 0..<9 { base[i] += 30 }; bump(50, 25)',
          '    case "edge": bump(100, 11.5); bump(150, 13.5)',
          "    default: break",
          "    }",
          "    return base",
          "}", "",
          "let humCases: [(String, [Int])] = ["]
for kind in HUM:
    # the Python reference works on the same 32-bit numbers the Swift side uses
    avg = spectrum(kind).astype(np.float64)
    lines.append(f"    ({S(kind)}, [{', '.join(str(x) for x in py_hum(avg))}]),")
lines += ["]", ""]

# ---------------------------------------------------------------- room check
# centre Hz, depth dB, width in octaves: two big peaks, a peak at 5 kHz, and two deep dips, so the room check has real work to do
ROOM_BUMPS = [(63, 18, 0.2), (250, 14, 0.2), (125, -30, 0.3), (2000, -25, 0.3), (5000, 12, 0.2)]

def pinkish(kind):
    f = m.freqs.copy(); f[0] = f[1]
    db = -50 - 10 * np.log10(f / 1000.0)                    # the power in each FFT bin of pink noise falls 3 dB every octave
    if kind == "room":
        for c, depth, width in ROOM_BUMPS:
            d = np.log2(f / c) / width
            db = db + depth * np.exp(-d * d)
    return np.float32(db)

bump_rows = ", ".join("(%s, %s, %s)" % (D(c), D(d), D(w)) for c, d, w in ROOM_BUMPS)
lines += ["func roomSpectrum(_ kind: String) -> [Float] {",
          "    let n = 4097",
          "    let binHz = 48000.0 / 8192.0",
          "    let bumps: [(Double, Double, Double)] = [" + bump_rows + "]",
          "    var out = [Float](repeating: 0, count: n)",
          "    for k in 0..<n {",
          "        var f = Double(k) * binHz",
          "        if k == 0 { f = binHz }",
          "        var db = -50 - 10 * log10(f / 1000.0)",
          '        if kind == "room" {',
          "            for b in bumps {",
          "                let d = log2(f / b.0) / b.2",
          "                db += b.1 * exp(-d * d)",
          "            }",
          "        }",
          "        out[k] = Float(db)",
          "    }",
          "    return out",
          "}", ""]

def room_stmts(name, spectrum, cs, lv, res):
    L = ["    do {", "        var rows: [(Int, Double, Bool, String, Int, Double, Double)] = []"]
    for r in res["rows"]:
        c = r.get("cut")
        L.append("        rows.append((%d, %s, %s, %s, %d, %s, %s))" % (r["f"], D(r["dev"]), "true" if r["kind"] == "peak" else "false", S(r["text"]),
                                                                       c["f"] if c else r["f"], D(c["g"]) if c else "0.0", D(c["q"]) if c else "4.0"))
    L.append("        let cs: [Double] = [" + ", ".join(D(x) for x in cs) + "]")
    L.append("        let lv: [Double] = [" + ", ".join(D(x) for x in lv) + "]")
    L.append("        let devs: [Double] = [" + ", ".join(D(b["dev"]) for b in res["bands"]) + "]")
    L.append("        out.append(RoomCase(name: %s, spectrum: %s, centres: cs, levels: lv, rows: rows, bandDevs: devs))" % (S(name), S(spectrum)))
    L.append("    }")
    return L

lines += ["struct RoomCase {", "    let name: String", "    let spectrum: String",
          "    let centres: [Double]", "    let levels: [Double]",
          "    let rows: [(Int, Double, Bool, String, Int, Double, Double)]", "    let bandDevs: [Double]", "}", "",
          "func makeRoomCases() -> [RoomCase] {", "    var out: [RoomCase] = []"]
for kind in ("room", "even"):
    cs, lv = g["bands_of"](pinkish(kind).astype(np.float64))
    res = g["room_result"](cs, lv)
    lines += room_stmts("bands from a spectrum: " + kind, kind, cs, lv, res)
# explicit band levels, including peaks and dips at the very ends and a close pair
cs = 1000 * 2 ** (np.arange(-14, 13) / 3)
lv = -40 + 0.5 * np.sin(np.arange(27) * 1.7)
lv[0] += 12; lv[26] -= 14; lv[5] += 8; lv[13] -= 11; lv[14] -= 9; lv[20] += 7.5; lv[21] += 6.2
res = g["room_result"](cs, lv)
lines += room_stmts("explicit levels with edges and neighbours", "", cs, lv, res)
lines += ["    return out", "}", ""]

# ---------------------------------------------------------------- saved sounds: describe and compare
def mk(kind):
    v = {}
    f2x, q2x = m.f_to_x, m.q_to_x
    def band(base, i, t, f, gdb, q):
        v[f"{base}/eq/{i}/type"] = t; v[f"{base}/eq/{i}/f"] = f2x(f); v[f"{base}/eq/{i}/g"] = (gdb + 15) / 30; v[f"{base}/eq/{i}/q"] = q2x(q)
    if kind in ("A", "B"):
        b = "/ch/01"
        v["/headamp/01/gain"] = 32 / 72 if kind == "A" else 40 / 72
        v[b + "/config/name"] = "Lead Vox"
        v[b + "/preamp/hpon"] = 1; v[b + "/preamp/hpf"] = 0.3
        v[b + "/eq/on"] = 1
        band(b, 1, 0, 100, 0, 0.7); band(b, 2, 2, 250, -4 if kind == "A" else -6, 2); band(b, 3, 4, 8000, 3, 1); band(b, 4, 5, 16000, 0, 0.7)
        v[b + "/dyn/on"] = 1; v[b + "/dyn/thr"] = 0.7; v[b + "/dyn/ratio"] = 5
        v[b + "/gate/on"] = 1 if kind == "A" else 0; v[b + "/gate/thr"] = 0.1875; v[b + "/gate/range"] = 0.5
        b = "/ch/02"
        v[b + "/config/name"] = "Kick"
        v[b + "/eq/on"] = 0
        band(b, 1, 2, 60, 5, 1.5); band(b, 2, 2, 400, -3, 3); band(b, 3, 1, 90, 0.3, 1); band(b, 4, 3, 3000, 2, 1)
        b = "/ch/03"
        v[b + "/config/name"] = "Snare" if kind == "A" else "Snare top"
        for i in range(1, 5): band(b, i, 2, 1000, 0, 2)
        b = "/bus/1"
        v[b + "/config/name"] = "Mon 1"
        v[b + "/eq/on"] = 1
        for i in range(1, 7): band(b, i, 2, 1000, 0, 2)
        band(b, 3, 2, 2500, -6 if kind == "A" else 0, 8)
        b = "/lr"
        v[b + "/eq/on"] = 1
        for i in range(1, 7): band(b, i, 2, 1000, 0, 2)
        band(b, 2, 2, 63, -3, 4)
    return v

def sv_stmts(v, pad):
    out = []
    for k, x in sorted(v.items()):
        if isinstance(x, str): out.append(f'{pad}d[{S(k)}] = SavedValue(kind: "s", n: 0.0, s: {S(x)})')
        elif isinstance(x, int): out.append(f'{pad}d[{S(k)}] = SavedValue(kind: "i", n: {D(x)}, s: "")')
        else: out.append(f'{pad}d[{S(k)}] = SavedValue(kind: "f", n: {D(x)}, s: "")')
    return out

lines += ["struct DescribeCase {", "    let strip: String", "    let sound: String", "    let expected: [String]", "}", "",
          "func makeSoundValues(_ kind: String) -> [String: SavedValue] {",
          "    var d: [String: SavedValue] = [:]",
          '    if kind == "A" {'] + sv_stmts(mk("A"), "        ") + ["    } else {"] + sv_stmts(mk("B"), "        ") + ["    }", "    return d", "}", "",
          "func makeDescribeCases() -> [DescribeCase] {", "    var out: [DescribeCase] = []"]
for kind in ("A", "B"):
    v = mk(kind)
    for strip in ("ch01", "ch02", "ch03", "ch04", "bus1", "lr"):
        exp = g["describe"](v, strip)
        lines.append(f"    out.append(DescribeCase(strip: {S(strip)}, sound: {S(kind)}, expected: [{', '.join(S(x) for x in exp)}]))")
lines += ["    return out", "}", ""]

a, b = mk("A"), mk("B")
rows = []
for s, (base, _) in m.STRIPS.items():
    ta, tb = g["describe"](a, s), g["describe"](b, s)
    if ta != tb:
        name = a.get(base + "/config/name") or b.get(base + "/config/name") or ""
        rows.append((s, name, " | ".join(ta) or "Flat", " | ".join(tb) or "Flat"))
lines += ["let compareExpected: [(String, String, String, String)] = [" + ", ".join(f"({S(s)}, {S(n)}, {S(x)}, {S(y)})" for s, n, x, y in rows) + "]", ""]

# ---------------------------------------------------------------- pink noise (same algorithm in Python)
MASK = (1 << 64) - 1
class XS:
    def __init__(self, seed): self.s = seed if seed else 0x9E3779B97F4A7C15
    def next(self):
        s = self.s
        s ^= s >> 12; s ^= (s << 25) & MASK; s ^= s >> 27
        self.s = s
        return (s * 2685821657736338717) & MASK
    def unit(self): return (self.next() >> 11) / 9007199254740992.0
    def gauss(self):
        u1 = self.unit()
        if u1 < 1e-300: u1 = 1e-300
        u2 = self.unit()
        return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)
def py_pink(n, rate, seed):
    rng = XS(seed); half = n // 2
    re = np.zeros(n); im = np.zeros(n)
    for k in range(1, half):
        f = k * rate / n; sc = 1 / math.sqrt(f)
        a = rng.gauss() * sc; b = rng.gauss() * sc
        re[k] = a; im[k] = b; re[n - k] = a; im[n - k] = -b
    re[half] = rng.gauss() / math.sqrt(rate / 2)
    x = np.fft.ifft(re + 1j * im).real * n
    return (x / math.sqrt(np.mean(x * x))).astype(np.float32)
N = 1 << 18
loop = py_pink(N, 48000.0, 12345)
lines += [f"let pinkSeed: UInt64 = 12345", f"let pinkFirst: [Float] = [{', '.join(repr(float(x)) for x in loop[:8])}]",
          f"let pinkMid: [Float] = [{', '.join(repr(float(x)) for x in loop[100000:100008])}]", ""]

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w").write("\n".join(lines) + "\n")
print("wrote", OUT, len(lines), "lines")
