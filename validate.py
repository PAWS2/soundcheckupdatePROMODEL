"""Sound Check numerical self-check (needs numpy and scipy; scipy is only used here, not by the app).

Checks the analysis engine against independent references:
  1. A and C weighting against the published IEC 61672 table values.
  2. Levels (Z, A, C) of known signals against a whole-signal Parseval reference computed with scipy.
  3. 1/3-octave bands of pink noise against a scipy Butterworth filter bank.
  4. Calibration arithmetic.
  5. The Mac/Python engine against the phone/JavaScript engine on identical audio.
This is a numerical check of the maths. It is not a test with a real microphone, mixer or REW."""
import os, sys, json, subprocess, tempfile, math
import numpy as np
from scipy import signal as sg
sys.argv = ["validate", "mic", "XR18"]
os.environ["SOUNDCHECK_NO_BROWSER"] = "1"
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import stagehand_mixer as m

clock = [1_000_000.0]
m.time.time = lambda: clock[0]
FS, HOPS = 48000, 0.05
rows, fails = [], []

def check(name, got, want, tol, unit="dB"):
    ok = abs(got - want) <= tol
    rows.append((name, got, want, tol, ok))
    if not ok: fails.append(name)

def run_engine(x, avg_tau=3.0):
    """Feeds x (float, full scale 1.0) to the engine exactly as the microphone path does, with a fake clock."""
    m.AVG_TAU, m.LIVE_TAU = avg_tau, 0.125
    m.reset_state(); m.audio["buf"] = np.zeros(m.NL); m.audio["on"] = True
    n = int(HOPS * FS); x = np.round(x * 32767) / 32767       # same 16-bit steps the phone sends
    for o in range(0, len(x) - n + 1, n):
        m.audio["buf"] = np.concatenate((m.audio["buf"], x[o:o+n]))[-m.NL:]
        clock[0] += HOPS; m.cache[0] = 0; m.analyse()
    return m.levels(), m.bands("avg"), m.bands("live")

def pink(n, seed):
    r = np.random.default_rng(seed); X = np.fft.rfft(r.standard_normal(n)); f = np.fft.rfftfreq(n, 1/FS); f[0] = f[1]
    y = np.fft.irfft(X / np.sqrt(f), n); return y / np.sqrt(np.mean(y**2))

def weights_db(f, kind):
    f2 = f*f
    ra = 12194**2*f2*f2/((f2+20.6**2)*np.sqrt((f2+107.7**2)*(f2+737.9**2))*(f2+12194**2))
    rc = 12194**2*f2/((f2+20.6**2)*(f2+12194**2))
    return 20*np.log10(ra)+2.0 if kind == "A" else 20*np.log10(rc)+0.06

# 1. published IEC 61672 table (nominal values are rounded to 0.1 dB, so 0.2 dB is allowed; the standard itself allows a degree of tolerance of 1 dB or more)
TAB_A = {63: -26.2, 125: -16.1, 250: -8.6, 500: -3.2, 1000: 0.0, 2000: 1.2, 4000: 1.0, 8000: -1.1, 16000: -6.6}
TAB_C = {63: -0.8, 125: -0.2, 250: 0.0, 1000: 0.0, 4000: -0.8, 8000: -3.0, 16000: -8.5}
for f, v in TAB_A.items(): check(f"A weighting at {f} Hz", float(weights_db(float(f), "A")), v, 0.2)
for f, v in TAB_C.items(): check(f"C weighting at {f} Hz", float(weights_db(float(f), "C")), v, 0.2)

# 2. levels of known signals against a whole-signal reference
def ref_levels(x):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1/FS); p = np.abs(X)**2 / len(x)**2 * 2   # mean-square per bin
    p[0] /= 2; sel = (f >= 10) & (f < 20000); out = {}
    for k, w in (("z", np.zeros_like(f)), ("a", weights_db(np.maximum(f, 1e-3), "A")), ("c", weights_db(np.maximum(f, 1e-3), "C"))):
        out[k] = 10*np.log10(np.sum(p[sel] * 10**(w[sel]/10)))
    return out
t = np.arange(10 * FS) / FS
tests = {
  "sine 1 kHz -20 dBFS": 10**(-20/20)*np.sqrt(2)*np.sin(2*np.pi*1000*t),
  "sine 100 Hz -20 dBFS": 10**(-20/20)*np.sqrt(2)*np.sin(2*np.pi*100*t),
  "sine 8 kHz -20 dBFS": 10**(-20/20)*np.sqrt(2)*np.sin(2*np.pi*8000*t),
  "pink noise -18 dBFS": pink(len(t), 3) * 10**(-18/20),
  "two tones 250 Hz + 3 kHz": 0.1*np.sin(2*np.pi*250*t) + 0.05*np.sin(2*np.pi*3000*t),
}
for name, x in tests.items():
    L, _, _ = run_engine(x, 3.0)
    r = ref_levels(x[-5*FS:]) if False else ref_levels(x)
    # engine value is the steady fast level; steady signals make it equal to the long-term level
    for k, key in (("z", "zf"), ("a", "af"), ("c", "cf")):
        tol = 0.25 if "pink" not in name else 1.0                    # noise fluctuates in a 125 ms window
        check(f"{name}: L{k.upper()} (fast) vs reference", L[key], r[k], tol)
    check(f"{name}: L{'Aeq'} since start vs reference", L["aeq"], r["a"], 0.25 if "pink" not in name else 0.3)

# 3. 1/3-octave bands of pink noise against a Butterworth filter bank
x = pink(60 * FS, 11) * 10**(-20/20)
L, bavg, blive = run_engine(x, 0.0)                                      # 0 = average since the start
cent = m.BAND_C
for c, b in zip(cent, bavg):
    sos = sg.butter(6, [c/2**(1/6), min(c*2**(1/6), 22000)], btype="band", fs=FS, output="sos")
    y = sg.sosfilt(sos, x)[2*FS:]; ref = 10*np.log10(np.mean(y**2))
    check(f"band {b['f']} Hz (pink noise, 60 s average)", b["db"], ref, 1.0 if c >= 50 else 1.5)

# 4. calibration arithmetic: a 94 dB SPL tone at -26 dBFS gives offset 120, then a 104 dB SPL tone reads back as 104
L1, _, _ = run_engine(10**(-26/20)*np.sqrt(2)*np.sin(2*np.pi*1000*t), 3.0); off = 94 - L1["b1k"]
L2, _, _ = run_engine(10**(-16/20)*np.sqrt(2)*np.sin(2*np.pi*1000*t), 3.0)
check("calibrator offset (expect 120)", off, 120.0, 0.1); check("104 dB SPL tone after calibration", L2["zf"] + off, 104.0, 0.1)

# microphone calibration file: a mic that reads +6 dB high from 300 Hz to 3 kHz must be corrected by -6 dB
m.set_cal({"offset": None, "limit": None, "mic": [[20, 0], [300, 6], [3000, 6], [20000, 0]]})
L3, _, _ = run_engine(10**(-26/20)*np.sqrt(2)*np.sin(2*np.pi*1000*t), 3.0)
check("mic correction file (+6 dB at 300 Hz to 3 kHz removed)", L3["b1k"], L1["b1k"] - 6.0, 0.15)
m.set_cal({"offset": None, "limit": None, "mic": None})

# 5. Python engine against the JavaScript engine on identical audio
r = np.random.default_rng(5); y = 0.08*pink(20*FS, 8) + 0.1*np.sin(2*np.pi*440*np.arange(20*FS)/FS) + 0.03*np.sin(2*np.pi*63*np.arange(20*FS)/FS)
Lp, bp, _ = run_engine(y, 3.0)
raw = tempfile.NamedTemporaryFile(suffix=".raw", delete=False); raw.write(np.round(y*32767).astype("<i2").tobytes()); raw.close()
src = open(os.path.join(here, "phone_engine.js")).read()
if "__TARGETS__" in src:
    sim = open(os.path.join(here, "demo_sim.js")).read(); src = src.replace("const TARGETS=__TARGETS__,HPF=__HPF__;", sim[sim.index("const TARGETS="):sim.index("const TOO_MUCH=")])
eng = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False); eng.write(src); eng.close()
out = subprocess.run(["node", os.path.join(here, "validate_js.js"), eng.name, raw.name, "3"], capture_output=True, text=True)
if out.returncode: print(out.stderr); fails.append("node run")
else:
    J = json.loads(out.stdout.strip().splitlines()[-1])
    for k in ("zf", "af", "cf", "zeq", "aeq", "ceq", "aeq15", "amax", "peak", "b1k"):
        check(f"Python vs phone engine: {k}", J["levels"][k], Lp[k], 0.15)
    worst = max(abs(a["db"] - b["db"]) for a, b in zip(J["bars"], bp)); check("Python vs phone engine: worst of 31 averaged bands", worst, 0.0, 0.15)

# 6. Loudness (ITU-R BS.1770-4 / EBU R128) and true peak against an independent reference built with scipy
def ref_loud(chs):
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1, -1.69065929318241, 0.73248077421585]
    b2 = [1, -2, 1]; a2 = [1, -1.99004745483398, 0.99007225036621]
    zs = [sg.lfilter(b2, a2, sg.lfilter(b1, a1, c)) ** 2 for c in chs]
    hop = FS // 10; n = len(zs[0]) // hop
    h = [sum(z[i*hop:(i+1)*hop].mean() for z in zs) for i in range(n)]           # energy of each 100 ms
    blocks = [np.mean(h[i:i+4]) for i in range(n - 3)]
    lu = lambda e: -0.691 + 10*np.log10(e + 1e-18)
    g1 = [e for e in blocks if lu(e) > -70]; thr = lu(np.mean(g1)) - 10
    g2 = [e for e in g1 if lu(e) > thr]
    tp = max(float(np.max(np.abs(sg.resample_poly(c, 4, 1)))) for c in chs)
    return {"m": lu(blocks[-1]), "s": lu(np.mean(h[-30:])), "i": lu(np.mean(g2)), "tp": 20*np.log10(tp)}
yl = y; yr = 0.6*np.roll(y, 137)
for tag, chs in (("mono", [yl]), ("stereo", [yl, yr])):
    R_ = ref_loud(chs); m.loud.reset(len(chs) == 2)
    for i in range(0, len(yl), 2048): m.loud.feed(yl[i:i+2048], yr[i:i+2048] if len(chs) == 2 else None)
    V = m.loud.values()
    for k, nm in (("m", "momentary"), ("s", "short-term"), ("i", "integrated")): check(f"Loudness {tag}: {nm} LUFS", V[k], R_[k], 0.15, "LU")
    check(f"Loudness {tag}: true peak dBTP", V["tp"], R_["tp"], 0.25)
if not out.returncode and J.get("loud"):
    R_ = ref_loud([y])
    for k, nm in (("m", "momentary"), ("s", "short-term"), ("i", "integrated")): check(f"Loudness phone engine: {nm} LUFS", J["loud"][k], R_[k], 0.15, "LU")
    check("Loudness phone engine: true peak dBTP", J["loud"]["tp"], R_["tp"], 0.25)

w = max(len(r[0]) for r in rows)
lines = ["| Check | Engine | Reference | Allowed difference | Result |", "|---|---|---|---|---|"]
for name, got, want, tol, ok in rows:
    lines.append(f"| {name} | {got:.2f} | {want:.2f} | {tol} dB | {'pass' if ok else 'FAIL'} |"); print(f"{'PASS' if ok else 'FAIL'}  {name:<{w}}  engine {got:8.2f}  reference {want:8.2f}  (allowed {tol})")
open(os.path.join(here, "validation_table.md"), "w").write("\n".join(lines) + "\n")
print(f"\n{len(rows)-len(fails)} of {len(rows)} checks passed")
sys.exit(1 if fails else 0)
