#!/usr/bin/env python3
"""Makes a set of synthetic test clips (and the labels file for them) with fixed random seeds, so the same clips come out every time.

    python3 make_test_clips.py OUTPUT_FOLDER [--secs 20] [--app FOLDER_WITH_soundcheck.py]

These clips are made by a computer. They are good for two things only: proving that clip_test.py works, and catching gross bugs
in Sound Check's listening. They are NOT a measure of how Sound Check behaves on real voices and instruments. Only real recordings
can tell us that, and only real recordings should be used to change how sensitive Sound Check is.
Copyright (c) 2026 Darren Morgan, PP Records UK.
"""
import argparse, csv, os, sys, wave
import numpy as np

RATE = 48000
VOWELS = [(730, 1090, 2440), (530, 1840, 2480), (270, 2290, 3010), (570, 840, 2410), (300, 870, 2240)]

def db(x): return 10 ** (x / 20.0)
def rms_db(x): return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
def norm(x, rms=-24.0, peak_max=-4.0):
    x = x * db(rms - rms_db(x))
    pk = 20 * np.log10(np.max(np.abs(x)) + 1e-12)
    return x * db(peak_max - pk) if pk > peak_max else x

# ------------------------------------------------------------------ sources
def voice(rng, secs, f0=140.0, vib_cents=0.0, syll=(0.14, 0.36), gap=(0.02, 0.14), cons=0.5):
    """Speech or singing made from a harmonic source shaped by vowel formants, with short consonant noise bursts."""
    n = int(secs * RATE); out = np.zeros(n + RATE); pos = 0
    while pos < n:
        L = int(rng.uniform(*syll) * RATE); t = np.arange(L) / RATE
        f = f0 * rng.uniform(0.75, 1.35); F = VOWELS[rng.integers(len(VOWELS))]
        ft = f * (1 + 0.08 * np.sin(2 * np.pi * rng.uniform(1, 3) * t + rng.uniform(0, 6)))
        if vib_cents: ft = ft * 2 ** ((vib_cents / 1200) * np.sin(2 * np.pi * 5.5 * t))
        ph = 2 * np.pi * np.cumsum(ft) / RATE; seg = np.zeros(L)
        for k in range(1, int(7000 / f) + 1):
            fk = k * f; h = sum(g / (1 + ((fk - Fi) / Bi) ** 2) for Fi, Bi, g in zip(F, (90, 120, 160), (1.0, 0.7, 0.4)))
            seg += (h / k ** 1.1) * np.sin(k * ph)
        env = np.minimum(1, np.minimum(t / 0.02, (t[-1] - t) / 0.05 + 0.001)) ** 1.5
        out[pos:pos + L] += seg * env
        if rng.random() < cons:                                   # a consonant: a short burst of high-pass noise
            m = int(rng.uniform(0.04, 0.12) * RATE); nz = rng.standard_normal(m); nz = np.diff(nz, prepend=0) * np.hanning(m)
            out[pos:pos + m] += nz * 0.25 * np.max(np.abs(seg)) / (np.max(np.abs(nz)) + 1e-9)
        pos += L + int(rng.uniform(*gap) * RATE)
    return out[:n]

def pure(secs, f, vib_cents=0.0, swell=False):
    t = np.arange(int(secs * RATE)) / RATE
    ft = f * 2 ** ((vib_cents / 1200) * np.sin(2 * np.pi * 5.0 * t)) if vib_cents else np.full_like(t, f)
    x = np.sin(2 * np.pi * np.cumsum(ft) / RATE)
    return x * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t)) if swell else x

def held_harmonics(secs, f, weights, vib_cents=0.0):
    t = np.arange(int(secs * RATE)) / RATE
    ft = f * 2 ** ((vib_cents / 1200) * np.sin(2 * np.pi * 5.0 * t)) if vib_cents else np.full_like(t, f)
    ph = 2 * np.pi * np.cumsum(ft) / RATE
    return sum(w * np.sin((k + 1) * ph) for k, w in enumerate(weights))

def band(rng, secs):
    """A small band: kick, snare, hi-hat, bass, strummed chords and a voice."""
    n = int(secs * RATE); out = np.zeros(n + 3 * RATE); beat = 0.5
    for i in range(int(secs / beat) + 1):
        p = int(i * beat * RATE)
        t = np.arange(int(0.25 * RATE)) / RATE
        if i % 2 == 0:                                             # kick
            k = np.sin(2 * np.pi * (50 + 90 * np.exp(-t * 30)).cumsum() / RATE) * np.exp(-t * 14); out[p:p + len(k)] += 0.9 * k
        else:                                                      # snare
            s = (rng.standard_normal(len(t)) * 0.4 + np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 18); out[p:p + len(s)] += 0.5 * s
        for h in range(2):                                         # hi-hat on the off-beats
            q = p + int(h * beat / 2 * RATE); th = np.arange(int(0.05 * RATE)) / RATE
            hh = np.diff(rng.standard_normal(len(th)), prepend=0) * np.exp(-th * 90); out[q:q + len(hh)] += 0.12 * hh
        root = [55.0, 55.0, 73.4, 82.4][(i // 4) % 4]
        tb = np.arange(int(0.45 * RATE)) / RATE
        b = sum(np.sin(2 * np.pi * root * k * tb) / k for k in (1, 2, 3)) * np.exp(-tb * 3); out[p:p + len(b)] += 0.5 * b
        if i % 4 == 0:                                             # strummed chord
            for j, r in enumerate((196.0, 247.0, 294.0)):
                q = p + int(j * 0.012 * RATE); tc = np.arange(int(1.6 * RATE)) / RATE
                c = sum(np.sin(2 * np.pi * r * k * tc) / k ** 1.3 for k in range(1, 9)) * np.exp(-tc * 1.6); out[q:q + len(c)] += 0.12 * c
    v = voice(rng, secs, 180.0)
    return out[:n] + 0.9 * v / (np.max(np.abs(v)) + 1e-9) * np.max(np.abs(out[:n])) * 0.6

def silence(rng, secs): return rng.standard_normal(int(secs * RATE)) * db(-110)

# ------------------------------------------------------------------ shaping
def smooth_log(f, p, width_oct=0.35):
    lf = np.log2(np.maximum(f, 1.0)); g = np.linspace(np.log2(20), np.log2(20000), 700); pg = np.interp(g, lf, p)
    k = np.exp(-0.5 * (np.arange(-60, 61) * (g[1] - g[0]) / width_oct) ** 2); k /= k.sum()
    pad = np.r_[np.full(60, pg[0]), pg, np.full(60, pg[-1])]
    return g, np.convolve(pad, k, mode="valid")

def to_target(x, pts):
    """Reshapes the long-term spectrum so it follows the target curve for the source (clean = on target)."""
    nfft = 8192; fr = np.arange(0, len(x) - nfft, nfft // 2)
    P = np.mean([np.abs(np.fft.rfft(x[i:i + nfft] * np.hanning(nfft))) ** 2 for i in fr], axis=0); fb = np.fft.rfftfreq(nfft, 1 / RATE)
    Pdb = 10 * np.log10(P + 1e-20); g, Ps = smooth_log(fb[1:], Pdb[1:])
    want = np.interp(g, np.log2([p[0] for p in pts]) , [p[1] for p in pts]) - 3 * (g - np.log2(1000))
    mask = (g >= np.log2(100)) & (g <= np.log2(10000)); off = np.median(Ps[mask] - want[mask])
    gain = np.clip(want + off - Ps, -12, 12)
    edge = np.clip((g - np.log2(70)) / (np.log2(100) - np.log2(70)), 0, 1) * np.clip((np.log2(14000) - g) / (np.log2(14000) - np.log2(10000)), 0, 1)
    gain = gain * edge                                        # leave alone the parts of the spectrum where the source has nothing to shape
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / RATE)
    gi = np.interp(np.log2(np.maximum(f, 20.0)), g, gain)
    return np.fft.irfft(X * 10 ** (gi / 20), len(x))

def bump(x, f0, gain_db, width_oct):
    """Raises (or lowers) a region of the spectrum: a smooth bump centred on f0."""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / RATE)
    g = gain_db * np.exp(-0.5 * ((np.log2(np.maximum(f, 1.0)) - np.log2(f0)) / width_oct) ** 2)
    return np.fft.irfft(X * 10 ** (g / 20), len(x))

def colour_noise(rng, n, lo, hi):
    """n samples of noise that only has energy between lo and hi Hz."""
    X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / RATE)
    X[(f < lo) | (f > hi)] = 0; return np.fft.irfft(X, n)

def grow_tone(secs, f, start=2.0, grow=6.0, a0=-70.0, a1=-22.0):
    """A tone that builds up the way feedback does: its level rises steadily in dB, then holds."""
    t = np.arange(int(secs * RATE)) / RATE
    a = np.where(t < start, -200.0, a0 + (a1 - a0) * np.minimum(1.0, (t - start) / grow))
    return np.sin(2 * np.pi * f * t) * db(a) * np.sqrt(2)

def add(x, y, level_db=None):
    return x + (y if level_db is None else y * db(level_db - rms_db(y)))

# ------------------------------------------------------------------ the set
def build(secs, targets):
    R = lambda s: np.random.default_rng(s)
    T = lambda src: targets[src]
    def speech(seed, f0, src="vocal", rms=-24.0): return norm(to_target(voice(R(seed), secs, f0), T(src)), rms)
    S = []   # name, signal, (what was happening, hz, source, notes)
    S.append(("clean-speech-male", speech(1, 120), ("clean", "", "vocal", "Synthetic male-like speech, on target")))
    S.append(("clean-speech-female", speech(2, 210), ("clean", "", "vocal", "Synthetic female-like speech, on target")))
    S.append(("clean-sung-sustained", norm(to_target(voice(R(3), secs, 262.0, vib_cents=40, syll=(0.6, 1.4), gap=(0.05, 0.2), cons=0.1), T("vocal")), -24), ("clean", "", "vocal", "Sustained sung vowels with vibrato")))
    S.append(("clean-band-full-mix", norm(to_target(band(R(4), secs), T("full")), -22), ("clean", "", "full", "Kick, snare, hats, bass, chords and a voice, on target")))
    S.append(("clean-organ-held-note", norm(held_harmonics(secs, 220.0, [1, .8, .6, .5, .4, .3, .25, .2], 0) + 0.02 * R(5).standard_normal(int(secs * RATE)), -26), ("clean", "", "organ", "A held organ chord tone with strong harmonics. A soft flag is acceptable")))
    S.append(("clean-flute-like-sustained", norm(held_harmonics(secs, 880.0, [1, .03, .01], 18) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * np.arange(int(secs * RATE)) / RATE)) + 0.01 * R(6).standard_normal(int(secs * RATE)), -28), ("clean", "", "woodwind", "Nearly pure sustained note with vibrato, like a flute. A soft flag is acceptable")))
    S.append(("clean-whistle-pure-tone", norm(pure(secs, 1300.0, 25, True) + 0.005 * R(7).standard_normal(int(secs * RATE)), -30), ("clean", "", "vocal", "A pure whistled tone with vibrato. A soft flag is acceptable")))
    # feedback over a voice or a band
    def fb(name, base, f, **kw): return (name, add(base, grow_tone(secs, f, **kw), None), ("feedback", f, "vocal", f"Tone at {f} Hz building up over speech"))
    sp = speech(11, 135, rms=-30)
    S.append(fb("feedback-3000Hz-over-speech", sp, 3000.0))
    S.append(("feedback-1200Hz-over-band", add(norm(to_target(band(R(12), secs), T("full")), -30), grow_tone(secs, 1200.0)), ("feedback", 1200, "full", "Tone at 1200 Hz building up over a band")))
    S.append(fb("feedback-250Hz-over-speech", sp, 250.0))
    S.append(fb("feedback-8000Hz-over-speech", sp, 8000.0))
    S.append(fb("feedback-fast-2500Hz-over-speech", sp, 2500.0, grow=2.0))
    S.append(fb("feedback-slow-1600Hz-over-speech", sp, 1600.0, grow=12.0, start=1.0))
    S.append(("feedback-two-tones-800-and-3100", add(add(sp, grow_tone(secs, 800.0, grow=5.0)), grow_tone(secs, 3100.0, start=3.0, grow=5.0)), ("feedback", 800, "vocal", "Two tones, 800 Hz and 3100 Hz, building up. Only the first frequency is checked")))
    # problems of tone and noise, on top of an on-target voice
    base = speech(21, 130)
    n = len(base)
    hum = lambda f: sum(db(-36 - 3 * k) * np.sqrt(2) * np.sin(2 * np.pi * f * k * np.arange(n) / RATE) for k in range(1, 5))
    S.append(("hum-50Hz", norm(add(base, hum(50.0)), -24), ("hum", 50, "vocal", "50 Hz mains hum and harmonics under speech, the hum about 12 dB below the voice")))
    S.append(("hum-60Hz", norm(add(base, hum(60.0)), -24), ("hum", 60, "vocal", "60 Hz mains hum and harmonics under speech, the hum about 12 dB below the voice")))
    tt = np.arange(n) / RATE
    S.append(("hum-alone-50Hz-no-speech", sum(db(-48 - 3 * k) * np.sqrt(2) * np.sin(2 * np.pi * 50.0 * k * tt) for k in range(1, 5)) + db(-80) * R(31).standard_normal(n),
              ("hum", 50, "vocal", "50 Hz hum and harmonics with nothing else playing, like a plugged-in but silent channel")))
    rb = colour_noise(R(32), n, 20, 55); rb = rb * db(-50) / (np.std(rb) + 1e-12) + db(-90) * R(33).standard_normal(n)
    S.append(("rumble-alone-no-speech", rb, ("rumble", "", "vocal", "Low rumble below 55 Hz with nothing else playing")))
    S.append(("boomy-140Hz", norm(bump(base, 140.0, 12.0, 0.35), -24), ("boom", 140, "vocal", "Speech with 12 dB too much at 140 Hz")))
    S.append(("muddy-320Hz", norm(bump(base, 320.0, 11.0, 0.4), -24), ("mud", 320, "vocal", "Speech with 11 dB too much at 320 Hz")))
    sib = np.zeros(n + RATE)
    r = R(22)
    for p in range(int(0.3 * RATE), n - int(0.3 * RATE), int(0.55 * RATE)):
        m = int(r.uniform(0.08, 0.16) * RATE); sib[p:p + m] += colour_noise(r, m, 5000, 9000) * np.hanning(m)
    S.append(("sibilant-5k-to-9k", norm(add(base, sib[:n], rms_db(base) - 9), -24), ("sibilance", "", "vocal", "Speech with harsh S sounds, 5 to 9 kHz")))
    S.append(("rumble-below-60Hz", norm(add(base, colour_noise(R(23), n, 20, 55), rms_db(base) + 4), -24), ("rumble", "", "vocal", "Speech with stage rumble or handling noise")))
    S.append(("hiss-high-frequency-noise", norm(add(base, colour_noise(R(24), n, 8000, 16000), rms_db(base) - 3), -24), ("hiss", "", "vocal", "Speech with a noisy microphone")))
    S.append(("clipping-distorted", np.clip(norm(base, -10, 12) * 3.0, -1, 1), ("clipping", "", "vocal", "Speech turned up and hard clipped")))
    q = norm(speech(25, 140), -48); cr = np.zeros(n); rr = R(26)
    for p in rr.integers(0, n - 4, int(secs * 12)): cr[p:p + rr.integers(1, 4)] = rr.choice([-1, 1]) * rr.uniform(0.5, 0.8)
    S.append(("crackle-pops-and-clicks", q + cr, ("crackle", "", "vocal", "Quiet speech with clicks, like a bad cable")))
    S.append(("silent-dead-channel", silence(R(27), secs), ("silent", "", "vocal", "Nothing at all, like a muted or unplugged channel")))
    S.append(("very-quiet-speech", norm(base, -66, -30), ("quiet", "", "vocal", "Speech at -66 dBFS, far too quiet")))
    return S

def write_wav(path, x):
    pcm = np.round(np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm.tobytes())

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--secs", type=float, default=20.0); ap.add_argument("--app")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
    from clip_test import load_engine
    m, sc, tmp = load_engine(a.app or next((d for d in (here, os.path.dirname(here), os.path.dirname(os.path.dirname(here)), os.getcwd()) if os.path.exists(os.path.join(d, "soundcheck.py"))), here))
    targets = {k: v for k, v in m.TARGETS.items()}
    os.makedirs(a.out, exist_ok=True)
    rows = []
    for name, x, (what, hz, src, note) in build(a.secs, targets):
        x = np.asarray(x, float)[: int(a.secs * RATE)]
        write_wav(os.path.join(a.out, name + ".wav"), x)
        rows.append([name, what, hz, src, note]); print(f"  {name:<40} {len(x)/RATE:.0f} s  peak {20*np.log10(np.max(np.abs(x))+1e-12):6.1f} dBFS  rms {rms_db(x):6.1f} dBFS")
    with open(os.path.join(a.out, "labels.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["file", "what_was_happening", "frequency_hz", "source", "notes"]); w.writerows(rows)
    print(f"\n{len(rows)} clips and labels.csv written to {os.path.abspath(a.out)}")

if __name__ == "__main__":
    main()
