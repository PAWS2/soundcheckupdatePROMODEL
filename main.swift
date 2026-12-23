import Foundation

// Self-test for the new iPhone/iPad checks. It runs the Swift code on fixed inputs and compares the answers with
// what the Mac app's own Python code gave for the same inputs (SelfTest/Expected.swift, made by gen_expected.py).
// Run it on a Mac with:  sh SelfTest/run.sh   (the "Self-test" job in the GitHub workflow does this).

var passes = 0
var failures = 0

func check(_ name: String, _ ok: Bool, _ detail: String = "") {
    if ok {
        passes += 1
        print("PASS \(name)")
    } else {
        failures += 1
        print("FAIL \(name) \(detail)")
    }
}

func near(_ a: Double, _ b: Double, _ tol: Double = 0.0001) -> Bool {
    return abs(a - b) <= tol
}

func levelName(_ l: CheckLevel) -> String {
    switch l {
    case .ok: return "ok"
    case .warn: return "warn"
    case .info: return "info"
    }
}

func show(_ lines: [CheckLine]) -> String {
    var parts: [String] = []
    for l in lines { parts.append(levelName(l.level) + " | " + l.text) }
    return parts.joined(separator: " // ")
}

// MARK: - Auto gain

check("gain: peak -18 at 20 dB suggests 26", near(GainMath.suggest(now: 20, peak: -18), 26))
check("gain: a very quiet source is limited to 6 dB up", near(GainMath.suggest(now: 20, peak: -40), 26))
check("gain: a loud peak goes down", near(GainMath.suggest(now: 20, peak: -6), 14))
check("gain: down by at most 12 dB", near(GainMath.suggest(now: 20, peak: 6), 8))
check("gain: never above 60", near(GainMath.suggest(now: 58, peak: -40), 60))
check("gain: never below -12", near(GainMath.suggest(now: -10, peak: 6), -12))
check("gain limit: never more than 6 dB up", near(GainMath.limited(wanted: 40, now: 20), 26))
check("gain limit: down is allowed", near(GainMath.limited(wanted: 10, now: 20), 10))
check("gain limit: never below -12", near(GainMath.limited(wanted: -50, now: 20), -12))
check("gain limit: never above 60", near(GainMath.limited(wanted: 70, now: 58), 60))
check("gain: mixer value 0.5 is 24 dB", near(GainMath.db(fromX: 0.5), 24))
check("gain: 24 dB is mixer value 0.5", near(GainMath.x(fromDB: 24), 0.5))

do {
    _ = try gainSuggestion(peak: -55, now: 20)
    check("gain: too quiet is refused", false)
} catch {
    check("gain: too quiet is refused", error.localizedDescription == "Too quiet. Check the source, cable and input, then try again.", error.localizedDescription)
}
do {
    _ = try gainSuggestion(peak: -128, now: 20)
    check("gain: no meter reading is refused", false)
} catch {
    check("gain: no meter reading is refused", error.localizedDescription == "No meter or gain reading from the mixer.", error.localizedDescription)
}
do {
    let g = try gainSuggestion(peak: -18.4, now: 20.04)
    check("gain: suggestion numbers", g.peak == -18 && near(g.now, 20.0) && near(g.new, 26.0), "\(g.peak) \(g.now) \(g.new)")
} catch {
    check("gain: suggestion numbers", false, error.localizedDescription)
}

// MARK: - Compressor, gate, low cut

for c in makeInspectCases() {
    let got = inspectLines(c.input, hint: c.hint)
    var same = got.count == c.expected.count
    if same {
        for (i, g) in got.enumerated() {
            if levelName(g.level) != c.expected[i].0 || g.text != c.expected[i].1 { same = false }
        }
    }
    var want: [String] = []
    for e in c.expected { want.append(e.0 + " | " + e.1) }
    check("inspect: \(c.name)", same, "got " + show(got) + " WANTED " + want.joined(separator: " // "))
}
do {
    var i = InspectInput()
    i.isChannel = true
    let lines = inspectLines(i, hint: 100)
    check("inspect: values the mixer has not sent yet are said plainly", lines.count >= 3 && lines[0].level == .info && lines[0].text.hasPrefix("Could not read"), show(lines))
}

// MARK: - Noise floor and hum

for c in makeNoiseCases() {
    do {
        let lines = try noiseLines(readings: c.readings, hum: [])
        check("noise: \(c.name)", lines[0].text == c.expectedFirst && levelName(lines[0].level) == c.level, lines[0].text + " WANTED " + c.expectedFirst)
    } catch {
        check("noise: \(c.name)", false, error.localizedDescription)
    }
}
do {
    let a = try noiseLines(readings: [-70, -71], hum: [50, 100])
    check("noise: hum is reported like the Mac app", a[1].level == .warn && a[1].text == "Hum at 50 Hz, 100 Hz. Check for a ground loop, an unbalanced cable or a dimmer on the same power.", a[1].text)
    let b = try noiseLines(readings: [-70, -71], hum: [])
    check("noise: no hum is reported like the Mac app", b[1].level == .ok && b[1].text == "No mains hum seen in the listening input.", b[1].text)
    let c = try noiseLines(readings: [-70, -71], hum: nil)
    check("noise: hum not looked for says so", c[1].level == .info, c[1].text)
} catch {
    check("noise: hum lines", false, error.localizedDescription)
}
do {
    _ = try noiseLines(readings: [], hum: nil)
    check("noise: no readings is refused", false)
} catch {
    check("noise: no readings is refused", error.localizedDescription == "No meter reading from the mixer.", error.localizedDescription)
}
do {
    _ = try noiseLines(readings: [-128, -128], hum: nil)
    check("noise: only silence readings is refused", false)
} catch {
    check("noise: only silence readings is refused", true)
}

for (kind, expected) in humCases {
    let got = humFrequencies(avgDB: humSpectrum(kind), binHz: 48000.0 / 8192.0)
    check("hum: \(kind)", got == expected, "got \(got) WANTED \(expected)")
}

// MARK: - Room check

for c in makeRoomCases() {
    var cs = c.centres
    var lv = c.levels
    if !c.spectrum.isEmpty {
        let b = roomBandLevels(avgDB: roomSpectrum(c.spectrum), binHz: 48000.0 / 8192.0)
        var same = b.centres.count == c.centres.count && b.levels.count == c.levels.count
        if same {
            for i in 0..<c.centres.count {
                if abs(b.centres[i] - c.centres[i]) > 0.000001 || abs(b.levels[i] - c.levels[i]) > 0.001 { same = false }
            }
        }
        check("room: band levels from a spectrum (\(c.spectrum)) match the Mac app", same, "\(b.centres.count) bands")
        cs = b.centres
        lv = b.levels
    }
    let r = roomResult(centres: cs, levels: lv)
    var same = r.rows.count == c.rows.count
    var detail = "got \(r.rows.count) rows, wanted \(c.rows.count)"
    if same {
        for (i, row) in r.rows.enumerated() {
            let w = c.rows[i]
            var ok = (row.f == w.0)
            if !near(row.dev, w.1) { ok = false }
            if row.isPeak != w.2 { ok = false }
            if row.text != w.3 { ok = false }
            if row.cutF != w.4 { ok = false }
            if !near(row.cutG, w.5) { ok = false }
            if !near(row.cutQ, w.6) { ok = false }
            if !ok {
                same = false
                detail = "row \(i): got \(row.f) \(row.dev) \(row.isPeak) \(row.text) WANTED \(w.0) \(w.1) \(w.2) \(w.3)"
            }
        }
    }
    check("room: peaks and dips (\(c.name))", same, detail)
    var devSame = r.bands.count == c.bandDevs.count
    if devSame {
        for (i, b) in r.bands.enumerated() { if !near(b.dev, c.bandDevs[i]) { devSame = false } }
    }
    check("room: band deviations (\(c.name))", devSame)
}

// MARK: - Saved sounds

let soundA = SavedSound(name: "A", model: "XR18", notes: "", date: "", types: [:], mixer: makeSoundValues("A"))
let soundB = SavedSound(name: "B", model: "XR18", notes: "", date: "", types: [:], mixer: makeSoundValues("B"))
let xr18 = MixerModel.XR18

for c in makeDescribeCases() {
    guard let s = xr18.strips.first(where: { $0.id == c.strip }) else {
        check("describe: strip \(c.strip) exists", false)
        continue
    }
    let sound = (c.sound == "A") ? soundA : soundB
    let got = describeSound(sound.mixer, base: s.base, bands: s.bands, isChannel: s.id.hasPrefix("ch"),
                            headampKey: headampKey(for: s, model: xr18))
    check("describe: \(c.strip) of sound \(c.sound)", got == c.expected, "got \(got) WANTED \(c.expected)")
}

let diffs = compareSounds(soundA, soundB, strips: xr18.strips, model: xr18)
var diffIDs: [String] = []
for d in diffs { diffIDs.append(d.id) }
var wantIDs: [String] = []
for e in compareExpected { wantIDs.append(e.0) }
check("compare: the same strips differ as in the Mac app", diffIDs == wantIDs, "got \(diffIDs) WANTED \(wantIDs)")
if diffs.count == compareExpected.count {
    for (i, d) in diffs.enumerated() {
        let w = compareExpected[i]
        check("compare: \(d.id) texts", d.a == w.2 && d.b == w.3 && (w.1.isEmpty || d.name == w.1), "\(d.name) | \(d.a) | \(d.b)")
    }
}

check("saved sounds: name is made safe", cleanSoundName("My/../Sound!? 1  ") == "MySound 1", cleanSoundName("My/../Sound!? 1  "))
check("saved sounds: an empty name stays empty", cleanSoundName("  ../ ").isEmpty)

do {
    let enc = JSONEncoder()
    let data = try enc.encode(soundA)
    let back = try JSONDecoder().decode(SavedSound.self, from: data)
    check("saved sounds: file round trip", back.mixer == soundA.mixer && back.model == "XR18")
} catch {
    check("saved sounds: file round trip", false, error.localizedDescription)
}

switch oscValue(from: SavedValue(kind: "i", n: 1, s: "")) {
case .int(let v): check("saved sounds: whole numbers go back as whole numbers", v == 1)
default: check("saved sounds: whole numbers go back as whole numbers", false)
}
switch oscValue(from: SavedValue(kind: "f", n: 0.25, s: "")) {
case .float(let v): check("saved sounds: decimals go back as decimals", near(Double(v), 0.25))
default: check("saved sounds: decimals go back as decimals", false)
}
switch oscValue(from: SavedValue(kind: "s", n: 0, s: "Kick")) {
case .string(let v): check("saved sounds: names go back as text", v == "Kick")
default: check("saved sounds: names go back as text", false)
}
check("saved sounds: a meter blob is never saved", savedValue(from: .blob(Data())) == nil)
let nanInt = safeInt(Double.nan, fallback: 7)
let hugeInt = safeInt(1e30, fallback: 3)
let plainInt = safeInt(4.9, fallback: 0)
check("saved sounds: bad numbers do not crash", nanInt == 7 && hugeInt == 3 && plainInt == 4)

let ch5 = Strip(id: "ch05", base: "/ch/05", bands: 4, title: "Ch 5")
let bus1 = Strip(id: "bus1", base: "/bus/1", bands: 6, title: "Bus 1")
check("preamp: channel 5 has one on an XR18", headampKey(for: ch5, model: .XR18) == "/headamp/05/gain")
check("preamp: channel 5 has none on an XR12", headampKey(for: ch5, model: .XR12) == nil)
check("preamp: a bus has none", headampKey(for: bus1, model: .XR18) == nil)
let smallMics = (MixerModel.XR12.mics == 4) && (MixerModel.MR12.mics == 4)
let bigMics = (MixerModel.XR18.mics == 16) && (MixerModel.MR18.mics == 16)
check("preamp: counts per model", smallMics && bigMics && MixerModel.XR16.mics == 8)
check("compressor, gate and low cut addresses", dynKeyList(base: "/ch/03", isChannel: true).count == 8 && dynKeyList(base: "/bus/1", isChannel: false).isEmpty)

// MARK: - Pink noise

check("pink: level is never above -15 dB", near(cappedLevelDB(-5), -15) && near(cappedLevelDB(0), -15))
check("pink: level is never below -60 dB", near(cappedLevelDB(-90), -60) && near(cappedLevelDB(Double.nan), -60))
let amp15 = levelAmplitude(-15)
let ampLoud = levelAmplitude(10)
check("pink: the sound size at -15 dB", near(Double(amp15), 0.177828, 0.0001) && ampLoud == amp15)

do {
    // The FFT against a plain slow sum on 64 points, and back again.
    let n = 64
    var re = [Double](repeating: 0, count: n)
    var im = [Double](repeating: 0, count: n)
    for k in 0..<n {
        re[k] = sin(Double(k) * 0.37) + 0.5 * cos(Double(k) * 1.9)
        im[k] = 0.25 * sin(Double(k) * 0.11)
    }
    let re0 = re
    let im0 = im
    fftInPlace(&re, &im, inverse: false)
    var worst = 0.0
    for k in 0..<n {
        var sr = 0.0
        var si = 0.0
        for t in 0..<n {
            let ang = -2 * Double.pi * Double(k * t) / Double(n)
            sr += re0[t] * cos(ang) - im0[t] * sin(ang)
            si += re0[t] * sin(ang) + im0[t] * cos(ang)
        }
        worst = max(worst, abs(sr - re[k]), abs(si - im[k]))
    }
    check("fft: matches a plain slow sum", worst < 1e-9, "worst \(worst)")
    fftInPlace(&re, &im, inverse: true)
    var back = 0.0
    for k in 0..<n { back = max(back, abs(re[k] / Double(n) - re0[k]), abs(im[k] / Double(n) - im0[k])) }
    check("fft: forward then backward gives the start again", back < 1e-12, "worst \(back)")
}

do {
    let n = 262144
    let loop = makePinkLoop(count: n, sampleRate: 48000.0, seed: pinkSeed)
    var same = loop.count == n
    if same {
        for i in 0..<8 {
            if abs(loop[i] - pinkFirst[i]) > 0.0005 || abs(loop[100000 + i] - pinkMid[i]) > 0.0005 { same = false }
        }
    }
    check("pink: the noise is the same as the Mac app's method makes", same, "\(loop[0]) \(loop[1]) wanted \(pinkFirst[0]) \(pinkFirst[1])")

    var sumSquares = 0.0
    var peak = 0.0
    for v in loop {
        sumSquares += Double(v) * Double(v)
        peak = max(peak, abs(Double(v)))
    }
    check("pink: loudness (RMS) is 1", near((sumSquares / Double(n)).squareRoot(), 1.0, 0.001))
    check("pink: no huge spikes (peak under 6 times the RMS)", peak < 6.0, "peak \(peak)")

    // The same power in every octave, 62.5 Hz up to 16 kHz.
    var re = [Double](repeating: 0, count: n)
    var im = [Double](repeating: 0, count: n)
    for i in 0..<n { re[i] = Double(loop[i]) }
    fftInPlace(&re, &im, inverse: false)
    var octaves: [Double] = []
    var lo = 62.5
    while lo < 16000 {
        let k0 = Int((lo * Double(n) / 48000.0).rounded())
        let k1 = Int((2 * lo * Double(n) / 48000.0).rounded())
        var p = 0.0
        for k in k0..<k1 { p += re[k] * re[k] + im[k] * im[k] }
        octaves.append(10 * log10(p))
        lo *= 2
    }
    let top = octaves.max() ?? 0
    let bottom = octaves.min() ?? 0
    check("pink: every octave has the same power (within 1.5 dB)", top - bottom < 1.5, "spread \(top - bottom) dB over \(octaves.count) octaves")
}

print("")
print("\(passes) passed, \(failures) failed")
if failures == 0 {
    print("SELF-TEST: ALL PASSED")
    exit(0)
} else {
    print("SELF-TEST: FAILED")
    exit(1)
}
