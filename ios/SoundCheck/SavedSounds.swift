import Foundation

// Plain Swift, no screens. What a saved sound looks like, how it is described in words, and how two are compared.
// A saved sound is kept as a small .json file on this iPhone or iPad (see SoundStore.swift).

struct SavedValue: Codable, Equatable {
    var kind: String      // "i" whole number, "f" decimal number, "s" text
    var n: Double
    var s: String
}

struct SavedSound: Codable {
    var name: String
    var model: String
    var notes: String
    var date: String
    var types: [String: String]
    var mixer: [String: SavedValue]
}

struct SoundDiff: Identifiable {
    let id: String
    let name: String
    let a: String
    let b: String
}

/// Keeps letters, digits, spaces, dashes and underscores, so the name is safe as a file name.
func cleanSoundName(_ raw: String) -> String {
    var out = ""
    for ch in raw {
        if ch.isLetter || ch.isNumber || ch == "_" || ch == " " || ch == "-" { out.append(ch) }
    }
    return out.trimmingCharacters(in: .whitespaces)
}

/// A whole number from a Double without ever crashing on odd values from a damaged file.
func safeInt(_ d: Double, fallback: Int) -> Int {
    if !d.isFinite || abs(d) > 1_000_000_000 { return fallback }
    return Int(d)
}

func savedValue(from v: OSCValue) -> SavedValue? {
    switch v {
    case .int(let i): return SavedValue(kind: "i", n: Double(i), s: "")
    case .float(let f): return SavedValue(kind: "f", n: Double(f), s: "")
    case .string(let t): return SavedValue(kind: "s", n: 0, s: t)
    case .blob: return nil
    }
}

func oscValue(from v: SavedValue) -> OSCValue {
    switch v.kind {
    case "i": return .int(Int32(clamping: safeInt(v.n, fallback: 0)))
    case "s": return .string(v.s)
    default: return .float(Float(v.n))
    }
}

/// The mixer address of the preamp gain behind an input channel, or nil if that channel has no mic preamp.
func headampKey(for strip: Strip, model: MixerModel) -> String? {
    guard strip.id.hasPrefix("ch"), let n = Int(strip.id.dropFirst(2)) else { return nil }
    if n < 1 || n > model.mics { return nil }
    return String(format: "/headamp/%02d/gain", n)
}

/// The compressor, gate and low cut settings are only on input channels.
func dynKeyList(base: String, isChannel: Bool) -> [String] {
    if !isChannel { return [] }
    let tails = ["/dyn/on", "/dyn/thr", "/dyn/ratio", "/gate/on", "/gate/thr", "/gate/range", "/preamp/hpon", "/preamp/hpf"]
    return tails.map { base + $0 }
}

/// Plain-language list of one strip's settings from a saved sound.
func describeSound(_ mixer: [String: SavedValue], base: String, bands: Int, isChannel: Bool, headampKey gk: String?) -> [String] {
    func num(_ key: String) -> Double? {
        guard let v = mixer[key], v.kind != "s" else { return nil }
        return v.n
    }

    var out: [String] = []
    if isChannel {
        if let key = gk, let g = num(key) {
            out.append("Gain \(fmt1(g * 72 - 12)) dB")
        }
        if let on = num(base + "/preamp/hpon"), on != 0 {
            let x = num(base + "/preamp/hpf") ?? 0
            out.append("Low cut \(fmt0(20 * pow(20.0, x))) Hz")
        }
    }

    let eqOn = num(base + "/eq/on") ?? 1
    for i in 1...bands {
        let p = base + "/eq/" + String(i)
        let kind = safeInt(num(p + "/type") ?? 2, fallback: 2)
        let f = xToF(Float(num(p + "/f") ?? 0.5))
        let g = (num(p + "/g") ?? 0.5) * 30 - 15
        let q = 10 * pow(0.3 / 10, num(p + "/q") ?? 0.5)
        let tname = eqTypeNames[kind] ?? "Band"
        if kind == 0 || kind == 5 {
            if (kind == 0 && f > 25) || (kind == 5 && f < 18000) {
                out.append("EQ\(i): \(tname) \(fmt0(f)) Hz")
            }
        } else if abs(g) >= 0.5 {
            out.append("EQ\(i): \(tname) \(fmt0(f)) Hz, \(fmtSigned1(g)) dB, Q \(fmt1(q))")
        }
    }
    if !out.isEmpty && eqOn == 0 { out.append("(EQ switched off)") }

    if isChannel {
        if let on = num(base + "/dyn/on"), on != 0 {
            let thr = (num(base + "/dyn/thr") ?? 0) * 60 - 60
            let idx = max(0, min(11, safeInt(num(base + "/dyn/ratio") ?? 3, fallback: 3)))
            out.append("Compressor \(fmt0(thr)) dB, \(fmtG(compressorRatios[idx])):1")
        }
        if let on = num(base + "/gate/on"), on != 0 {
            let thr = (num(base + "/gate/thr") ?? 0) * 80 - 80
            let rng = (num(base + "/gate/range") ?? 0) * 57 + 3
            out.append("Gate \(fmt0(thr)) dB, range \(fmt0(rng)) dB")
        }
    }
    return out
}

/// The strips where two saved sounds differ, with what each one says.
func compareSounds(_ a: SavedSound, _ b: SavedSound, strips: [Strip], model: MixerModel) -> [SoundDiff] {
    var rows: [SoundDiff] = []
    for s in strips {
        let isCh = s.id.hasPrefix("ch")
        let hk = headampKey(for: s, model: model)
        let ta = describeSound(a.mixer, base: s.base, bands: s.bands, isChannel: isCh, headampKey: hk)
        let tb = describeSound(b.mixer, base: s.base, bands: s.bands, isChannel: isCh, headampKey: hk)
        if ta != tb {
            var name = a.mixer[s.base + "/config/name"]?.s ?? ""
            if name.isEmpty { name = b.mixer[s.base + "/config/name"]?.s ?? "" }
            if name.isEmpty { name = s.title }
            rows.append(SoundDiff(id: s.id,
                                  name: name,
                                  a: ta.isEmpty ? "Flat" : ta.joined(separator: " | "),
                                  b: tb.isEmpty ? "Flat" : tb.joined(separator: " | ")))
        }
    }
    return rows
}
