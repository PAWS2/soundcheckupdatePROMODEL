#!/usr/bin/env python3
"""Sound Check clip tester.

Plays recordings (WAV files, or anything ffmpeg can read) through Sound Check's own listening engine, exactly as if the sound
had come in live, and reports what Sound Check flagged: feedback, hum, boom, mud, sibilance, rumble, hiss, clipping, crackle,
no signal. If you say what was really happening in each clip (a labels file), it also counts false alarms and misses.

    python3 clip_test.py CLIPS_FOLDER
    python3 clip_test.py CLIPS_FOLDER --labels labels.csv --app /path/to/the/folder/with/soundcheck.py

Nothing is sent anywhere, nothing is changed, no mixer is needed. Copyright (c) 2026 Darren Morgan, PP Records UK.
"""
import argparse, contextlib, csv, glob, io, json, math, os, re, shutil, subprocess, sys, tempfile, time, wave
import numpy as np

HARD = ["feedback", "hum", "boom", "mud", "sibilance", "rumble", "hiss", "clipping", "crackle", "silent", "quiet"]
SOFT = ["possible_feedback", "limit", "other"]
TITLE = {"Mains hum": "hum", "Boom": "boom", "Mud": "mud", "Sibilance": "sibilance", "Low rumble": "rumble",
         "Hiss / noisy microphone": "hiss", "Clipping (distorted)": "clipping", "Crackle or pops": "crackle",
         "No signal": "silent", "Very quiet signal": "quiet", "Over the level limit": "limit"}
ALIAS = {"feedback": "feedback", "feed back": "feedback", "ringing": "feedback", "howl": "feedback", "howling": "feedback", "squeal": "feedback",
         "hum": "hum", "buzz": "hum", "mains": "hum", "boom": "boom", "boomy": "boom", "mud": "mud", "muddy": "mud",
         "sibilance": "sibilance", "sibilant": "sibilance", "harsh": "sibilance", "rumble": "rumble", "handling": "rumble",
         "hiss": "hiss", "noisy": "hiss", "clipping": "clipping", "clip": "clipping", "distortion": "clipping", "distorted": "clipping",
         "crackle": "crackle", "pops": "crackle", "crackly": "crackle", "silent": "silent", "silence": "silent", "dead": "silent",
         "quiet": "quiet", "clean": "", "nothing": "", "none": "", "ok": "", "fine": "", "good": ""}
RATE = 48000

# ---------------------------------------------------------------- the engine
def load_engine(app_dir):
    """Loads Sound Check's real engine without starting its server, with a throw-away home folder."""
    app_dir = os.path.abspath(app_dir)
    if not (os.path.exists(os.path.join(app_dir, "soundcheck.py")) and os.path.exists(os.path.join(app_dir, "stagehand_mixer.py"))):
        sys.exit("I could not find soundcheck.py and stagehand_mixer.py in " + app_dir + ". Use --app to point at the folder that has them.")
    tmp = tempfile.mkdtemp(prefix="sc_cliptest_")
    for k in ("HOME", "USERPROFILE"): os.environ[k] = tmp
    sys.path.insert(0, app_dir)
    argv = sys.argv; sys.argv = ["soundcheck.py", "mic", "XR18"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import stagehand_mixer as m
            m.run = lambda: None
            import soundcheck as sc
    finally:
        sys.argv = argv
    return m, sc, tmp

def category(title):
    if title.startswith("Possible feedback"): return "possible_feedback"
    if title.startswith("Feedback"): return "feedback"
    return TITLE.get(title, "other")

def freq_of(title):
    g = re.search(r"(\d+(?:\.\d+)?) Hz", title)
    return float(g.group(1)) if g else None

def run_clip(m, sc, x, target="vocal", strip="ch01", block=2048):
    """Feeds one clip into the engine on a pretend clock, the way the sound card feeds it live, and returns what was flagged."""
    clock = [1_000_000.0]; real = time.time; time.time = lambda: clock[0]
    try:
        m.reset_state(); m.track = {}; m.cache[:] = [0, None]
        sc.istate.update({"t0": None, "last": 0.0, "dt": 0.2, "hits": {}, "seen": set(), "rms": []})
        for k in ("fbh", "hum"): sc.istate.pop(k, None)
        with sc.ilock: sc.issues.clear()
        with sc.rlock: sc.ringlog.clear()
        # The sound card is already running when a person presses Check, so the buffer is not silent at the start. A mirrored copy of the
        # first 0.7 seconds fills it, so the clip does not begin with a jump from silence (which would look like a low-frequency thump).
        pre = x[:m.NL][::-1]
        m.audio["buf"] = np.concatenate((np.zeros(m.NL - len(pre)), pre)) if len(pre) < m.NL else pre.copy()
        m.audio["L"] = np.zeros(0); m.audio["R"] = None; m.audio["on"] = True
        sc.issues_clear({})
        first_ring = {}
        for i in range(0, len(x) - block + 1, block):
            data = x[i:i + block]
            clock[0] += block / RATE
            m.audio["buf"] = np.concatenate((m.audio["buf"][block:], data))[-m.NL:]
            m.audio["L"] = np.concatenate((m.audio["L"], data))[-14400:]
            sc.live({"strip": strip, "target": target})
        issues = sc.issue_list()
        try: tone = [dict(kind=c.get("kind"), f=c.get("f"), g=c.get("g")) for c in m.auto_eq(target)]
        except Exception as e: tone = [{"error": str(e)}]
        secs = len(x) / RATE
        return {"issues": issues, "tone": tone, "secs": secs}
    finally:
        time.time = real
        m.audio["on"] = False

# ---------------------------------------------------------------- reading audio
def read_audio(path):
    """Returns mono float samples at 48 kHz. WAV is read directly; other formats need ffmpeg."""
    ext = os.path.splitext(path)[1].lower()
    x = None; rate = RATE
    if ext in (".wav", ".wave"):
        try:
            with wave.open(path, "rb") as w:
                nch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes(); raw = w.readframes(n)
            if sw == 2: x = np.frombuffer(raw, "<i2").astype(np.float64) / 32768
            elif sw == 1: x = (np.frombuffer(raw, "u1").astype(np.float64) - 128) / 128
            elif sw == 3:
                b = np.frombuffer(raw, "u1").reshape(-1, 3).astype(np.int32)
                v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16); v = np.where(v >= 1 << 23, v - (1 << 24), v); x = v / float(1 << 23)
            elif sw == 4: x = np.frombuffer(raw, "<i4").astype(np.float64) / float(1 << 31)
            if x is not None: x = x.reshape(-1, nch).mean(axis=1)
        except (wave.Error, EOFError):
            x = None
    if x is None:
        ff = shutil.which("ffmpeg")
        if not ff: raise RuntimeError("This file is not a plain WAV and ffmpeg is not installed, so it could not be read. Save it as a WAV file.")
        out = subprocess.run([ff, "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True)
        if out.returncode: raise RuntimeError("ffmpeg could not read this file: " + out.stderr.decode(errors="replace")[:200])
        x = np.frombuffer(out.stdout, "<f4").astype(np.float64); rate = RATE
    if abs(rate - RATE) > 1:
        try:
            from scipy.signal import resample_poly
            g = math.gcd(int(rate), RATE); x = resample_poly(x, RATE // g, int(rate) // g)
        except Exception:
            n = int(len(x) * RATE / rate); x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    return x

# ---------------------------------------------------------------- labels
def parse_cats(text):
    out = []
    for tok in re.split(r"[;+,/|]|\band\b", (text or "").lower()):
        tok = tok.strip()
        if not tok: continue
        c = ALIAS.get(tok)
        if c is None:
            hit = [ALIAS[k] for k in ALIAS if k in tok and ALIAS[k]]
            c = hit[0] if hit else "?" + tok
        if c: out.append(c)
    return sorted(set(out))

def read_labels(path):
    rows = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            r = {(k or "").strip().lower(): (" ".join(v) if isinstance(v, list) else (v or "")).strip() for k, v in r.items()}   # extra commas make a list
            raw = r.get("file", "").strip()
            if not raw or raw.startswith("#"): continue                      # blank lines and #comment lines
            name = os.path.splitext(os.path.basename(raw))[0]
            if not name: continue
            hz = None
            try: hz = float(r.get("frequency_hz") or "") if r.get("frequency_hz") else None
            except ValueError: pass
            rows[name] = {"cats": parse_cats(r.get("what_was_happening", "")), "hz": hz, "source": r.get("source") or "vocal", "notes": r.get("notes", "")}
    return rows

def read_sidecar(wav):
    p = os.path.splitext(wav)[0] + ".txt"
    if not os.path.exists(p): return None
    try:
        t = open(p, encoding="utf-8").read(); i = t.index("{")
        return json.loads(t[i:t.rindex("}") + 1])
    except Exception:
        return None

# ---------------------------------------------------------------- scoring
def score(label, res):
    """Compares what was really happening (label) with what Sound Check flagged."""
    seen = {}                                      # category -> first entry
    for e in res["issues"]:
        c = category(e["title"])
        if c not in seen: seen[c] = e
    hard = {c for c in seen if c in HARD}
    soft = sorted(c for c in seen if c in SOFT)
    out = {"flagged": sorted(hard), "soft": soft, "first": {c: seen[c]["t"] for c in seen}, "freq_ok": None, "freq_err": None}
    if label is None: return out
    exp = set(c for c in label["cats"] if not c.startswith("?"))
    out["expected"] = sorted(exp); out["unknown_words"] = [c[1:] for c in label["cats"] if c.startswith("?")]
    out["hits"] = sorted(exp & hard); out["misses"] = sorted(exp - hard); out["false_alarms"] = sorted(hard - exp)
    if label.get("hz") and ("feedback" in exp or "hum" in exp):
        want = "feedback" if "feedback" in exp else "hum"
        if want in seen and freq_of(seen[want]["title"]):
            f = freq_of(seen[want]["title"]); err = math.log2(f / label["hz"]) if f else None
            out["freq_err"] = err; out["freq_ok"] = abs(err) <= 1 / 6 if err is not None else None
    out["verdict"] = "right" if not out["misses"] and not out["false_alarms"] else ("missed" if out["misses"] and not out["false_alarms"] else
                     ("false alarm" if out["false_alarms"] and not out["misses"] else "missed and false alarm"))
    return out

def main():
    ap = argparse.ArgumentParser(description="Play recordings through Sound Check's listening engine and report what it flags.")
    ap.add_argument("folder", help="folder with the clips (WAV files)")
    ap.add_argument("--labels", help="labels.csv saying what was really happening in each clip (default: labels.csv in the clips folder)")
    ap.add_argument("--app", help="folder that has soundcheck.py and stagehand_mixer.py (default: next to this script, or the current folder)")
    ap.add_argument("--report", default="clip_report.md", help="where to write the report (default clip_report.md)")
    ap.add_argument("--csv", default="clip_results.csv", help="where to write the table (default clip_results.csv)")
    ap.add_argument("--max-secs", type=float, default=60, help="only use the first N seconds of each clip (default 60)")
    ap.add_argument("--only", help="only clips whose name contains this text")
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    app = a.app or next((d for d in (here, os.path.dirname(here), os.path.dirname(os.path.dirname(here)), os.getcwd()) if os.path.exists(os.path.join(d, "soundcheck.py"))), here)
    m, sc, tmp = load_engine(app)
    rev = getattr(sc, "APP_REV", "?")
    files = sorted(f for ext in ("wav", "WAV", "flac", "mp3", "m4a", "aiff", "ogg") for f in glob.glob(os.path.join(a.folder, "*." + ext)))
    if a.only: files = [f for f in files if a.only.lower() in os.path.basename(f).lower()]
    if not files: sys.exit("No audio files found in " + a.folder)
    lab_path = a.labels or os.path.join(a.folder, "labels.csv")
    labels = read_labels(lab_path) if os.path.exists(lab_path) else {}
    print(f"Sound Check {rev}: testing {len(files)} clip(s)" + (f" against {len(labels)} label(s)" if labels else " (no labels file, so nothing is scored)"))
    rows = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        side = read_sidecar(f); lab = labels.get(name)
        if lab is None and side and side.get("kind") in ("right", "false_alarm"):
            fl = sorted({category(e["title"]) for e in side.get("flagged", [])} & set(HARD))
            lab = {"cats": fl if side["kind"] == "right" else [], "hz": None, "source": side.get("source") or "vocal",
                   "notes": "label taken from the note saved with the clip (" + side["kind"] + ")", "from_sidecar": True}
        target = (lab or {}).get("source") or (side or {}).get("source") or "vocal"
        if target not in m.TARGETS: target = "vocal"
        t0 = time.time()
        try:
            x = read_audio(f)[: int(a.max_secs * RATE)]
            res = run_clip(m, sc, x, target)
            sco = score(lab, res)
            row = {"clip": name, "source": target, "secs": round(res["secs"], 1), "labelled": lab is not None, **sco, "tone": res["tone"], "issues": res["issues"],
                   "then": sorted({category(e["title"]) for e in (side or {}).get("flagged", [])}) if side else None,
                   "kind": (side or {}).get("kind"), "note": (side or {}).get("note") or (lab or {}).get("notes", ""), "error": None}
        except Exception as e:
            row = {"clip": name, "source": target, "secs": 0, "labelled": lab is not None, "error": str(e), "flagged": [], "soft": [], "issues": [], "tone": [], "first": {}}
        rows.append(row)
        verdict = row.get("verdict") or ("ERROR" if row["error"] else "-")
        print(f"  {name[:46]:<46} {verdict:<22} flagged: {', '.join(row['flagged']) or 'nothing'}" + (f"   (soft: {', '.join(row['soft'])})" if row["soft"] else "") + f"   [{time.time()-t0:.1f}s]")
    write_report(rows, rev, a.report, a.csv, bool(labels) or any(r["labelled"] for r in rows))
    shutil.rmtree(tmp, ignore_errors=True)
    print("\nReport:", os.path.abspath(a.report), "\nTable: ", os.path.abspath(a.csv))

def write_report(rows, rev, rpath, cpath, scored):
    L = [f"# Sound Check clip test ({rev})", "", f"Run on {time.strftime('%Y-%m-%d %H:%M')}. {len(rows)} clip(s).", ""]
    lab = [r for r in rows if r.get("verdict")]
    if scored and lab:
        right = sum(r["verdict"] == "right" for r in lab)
        L += ["## Summary", "", f"- Clips where Sound Check was completely right: **{right} of {len(lab)}**",
              f"- False alarms (it flagged something that was not happening): **{sum(len(r['false_alarms']) for r in lab)}** in {sum(bool(r['false_alarms']) for r in lab)} clip(s)",
              f"- Misses (a real problem it did not flag): **{sum(len(r['misses']) for r in lab)}** in {sum(bool(r['misses']) for r in lab)} clip(s)",
              f"- Soft flags (\"Possible feedback\", which asks the person to decide): {sum(bool(r['soft']) for r in lab)} clip(s)", "",
              "### By problem", "", "| Problem | Clips with it | Found | Missed | False alarms on other clips |", "|---|---|---|---|---|"]
        for c in HARD:
            with_c = [r for r in lab if c in r["expected"]]
            fa = [r for r in lab if c in r["false_alarms"]]
            if with_c or fa: L.append(f"| {c} | {len(with_c)} | {sum(c in r['hits'] for r in with_c)} | {sum(c in r['misses'] for r in with_c)} | {len(fa)} |")
        clean = [r for r in lab if not r["expected"]]
        L += ["", f"Clean clips (nothing wrong): {len(clean)}. Of these, Sound Check stayed quiet on {sum(not r['flagged'] for r in clean)}.", ""]
        times = [r["first"][c] for r in lab for c in r["hits"] if c == "feedback" and c in r["first"]]
        if times: L += [f"Feedback was flagged after a median of {np.median(times):.1f} s (fastest {min(times):.1f} s, slowest {max(times):.1f} s) from the start of the clip.", ""]
        fe = [abs(r["freq_err"]) for r in lab if r.get("freq_err") is not None]
        if fe: L += [f"Frequency of the flagged feedback or hum: within 1/6 octave of the label in {sum(e <= 1/6 for e in fe)} of {len(fe)} clip(s).", ""]
    L += ["## Clip by clip", "", "| Clip | Source | Really happening | Sound Check flagged | Result | First flag (s) | Notes |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        exp = ", ".join(r.get("expected", [])) or ("nothing" if r["labelled"] else "(not labelled)")
        fl = ", ".join(r["flagged"]) or "nothing"
        if r["soft"]: fl += " (soft: " + ", ".join(r["soft"]) + ")"
        first = ", ".join(f"{c} {t}" for c, t in r["first"].items() if c in r["flagged"]) if r.get("first") else ""
        extra = r["error"] or (f"then: {', '.join(r['then']) or 'nothing'}; " if r.get("then") is not None else "") + (r.get("note") or "")
        L.append(f"| {r['clip']} | {r['source']} | {exp} | {fl} | {r.get('verdict') or ('ERROR' if r['error'] else '-')} | {first} | {extra} |")
    bad = [r for r in lab if r["verdict"] != "right"]
    if bad:
        L += ["", "## What went wrong, with the app's own words", ""]
        for r in bad:
            L.append(f"### {r['clip']} ({r['verdict']})")
            L.append(f"Really happening: {', '.join(r['expected']) or 'nothing'}. Flagged: {', '.join(r['flagged']) or 'nothing'}.")
            for e in r["issues"]:
                if category(e["title"]) in r["false_alarms"]: L.append(f"- FALSE ALARM at +{e['t']} s: {e['title']}. {e['detail']}")
            for c in r["misses"]: L.append(f"- MISSED: {c}")
            L.append("")
    soft = [r for r in rows if r["soft"]]
    if soft:
        L += ["## Soft flags", "", "These are \"Possible feedback\" flags. They ask the person to decide, so they are not counted as errors. A held note can cause one.", ""]
        for r in soft:
            L.append(f"- {r['clip']}: " + "; ".join(e["title"] + f" (+{e['t']} s)" for e in r["issues"] if category(e["title"]) == "possible_feedback"))
    L += ["", "## What Sound Check would suggest for the tone", ""]
    for r in rows:
        if r["tone"]: L.append(f"- {r['clip']}: " + ", ".join((f"{c.get('kind')} {c.get('f')} Hz {c.get('g')} dB" if 'error' not in c else c['error']) for c in r["tone"]))
    open(rpath, "w", encoding="utf-8").write("\n".join(L) + "\n")
    with open(cpath, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["clip", "source", "seconds", "really_happening", "flagged", "soft_flags", "result", "first_flag_seconds", "freq_error_octaves", "error"])
        for r in rows:
            w.writerow([r["clip"], r["source"], r["secs"], ";".join(r.get("expected", [])) if r["labelled"] else "", ";".join(r["flagged"]), ";".join(r["soft"]), r.get("verdict", ""),
                        ";".join(f"{c}:{t}" for c, t in r.get("first", {}).items() if c in r["flagged"]), "" if r.get("freq_err") is None else round(r["freq_err"], 3), r["error"] or ""])

if __name__ == "__main__":
    main()
