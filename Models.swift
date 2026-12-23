import Foundation

// MARK: - Mixer layout

struct Strip: Identifiable, Hashable {
    let id: String      // "ch01", "bus1", "lr", "fx1"
    let base: String    // "/ch/01"
    let bands: Int      // EQ bands on this strip
    let title: String
}

enum MixerModel: String, CaseIterable, Identifiable {
    case XR12, XR16, XR18, X18, MR12, MR18

    var id: String { rawValue }

    var channels: Int { (self == .XR12 || self == .MR12) ? 12 : 16 }

    var buses: Int {
        switch self {
        case .XR12, .MR12: return 2
        case .XR16: return 4
        default: return 6
        }
    }

    var strips: [Strip] {
        var out: [Strip] = []
        for i in 1...channels {
            let n = String(format: "%02d", i)
            out.append(Strip(id: "ch\(n)", base: "/ch/\(n)", bands: 4, title: "Ch \(i)"))
        }
        for i in 1...buses {
            out.append(Strip(id: "bus\(i)", base: "/bus/\(i)", bands: 6, title: "Bus \(i)"))
        }
        out.append(Strip(id: "lr", base: "/lr", bands: 6, title: "LR"))
        for i in 1...4 {
            out.append(Strip(id: "fx\(i)", base: "/rtn/\(i)", bands: 4, title: "FX \(i)"))
        }
        return out
    }
}

// MARK: - EQ value scaling (the mixer sends 0...1 for everything)

func fToX(_ f: Double) -> Float { Float(min(1, max(0, log(f / 20) / log(1000)))) }
func xToF(_ x: Float) -> Double { 20 * pow(1000, Double(x)) }
func qToX(_ q: Double) -> Float { Float(min(1, max(0, log(10 / q) / log(10 / 0.3)))) }
func xToQ(_ x: Float) -> Double { 10 * pow(0.3 / 10, Double(x)) }
func xToGain(_ x: Float) -> Double { Double(x) * 30 - 15 }
func gainToX(_ g: Double) -> Float { Float((g + 15) / 30) }

struct EQBand {
    var kind: Int      // 0 low cut, 1 low shelf, 2 peak, 3 VEQ, 4 high shelf, 5 high cut
    var f: Double
    var g: Double
    var q: Double
}

// MARK: - Suggestions

struct Suggestion: Identifiable {
    enum Kind { case cut, boost, highPass }

    let id = UUID()
    var f: Int
    var g: Double
    var q: Double
    var kind: Kind
    var why: String

    var title: String {
        switch kind {
        case .cut: return "Cut \(f) Hz by \(String(format: "%.1f", abs(g))) dB (Q \(String(format: "%.1f", q)))"
        case .boost: return "Boost \(f) Hz by \(String(format: "%.1f", g)) dB (Q \(String(format: "%.1f", q)))"
        case .highPass: return "High-pass at \(f) Hz"
        }
    }

    var badge: String {
        switch kind {
        case .cut: return "CUT"
        case .boost: return "BOOST"
        case .highPass: return "LOW CUT"
        }
    }
}

// MARK: - Instruments and their target shapes

enum Instrument: String, CaseIterable, Identifiable {
    case vocal, backing, speech, kick, snare, toms, hihat, overheads, percussion
    case bass, guitar, acoustic, keys, strings, brass, fx, full
    case piano, organ, synth, accordion, violin, cello, banjo, trumpet, sax, woodwind, harmonica, choir, room, track

    var id: String { rawValue }

    var title: String {
        switch self {
        case .vocal: return "Lead vocal"
        case .backing: return "Backing vocal"
        case .speech: return "Speech"
        case .kick: return "Kick drum"
        case .snare: return "Snare"
        case .toms: return "Toms"
        case .hihat: return "Hi-hat"
        case .overheads: return "Overheads"
        case .percussion: return "Percussion"
        case .bass: return "Bass"
        case .guitar: return "Electric guitar"
        case .acoustic: return "Acoustic guitar"
        case .keys: return "Keys"
        case .strings: return "Strings"
        case .brass: return "Brass"
        case .fx: return "FX return"
        case .full: return "Full mix"
        case .piano: return "Piano"
        case .organ: return "Organ"
        case .synth: return "Synth"
        case .accordion: return "Accordion"
        case .violin: return "Violin"
        case .cello: return "Cello"
        case .banjo: return "Banjo / mandolin"
        case .trumpet: return "Trumpet"
        case .sax: return "Saxophone"
        case .woodwind: return "Flute / clarinet"
        case .harmonica: return "Harmonica"
        case .choir: return "Choir"
        case .room: return "Room / ambient mic"
        case .track: return "Backing track / playback"
        }
    }

    /// (frequency, relative dB) shape points
    var target: [(Double, Double)] {
        switch self {
        case .vocal: return [(100, -8), (250, 0), (1000, 0), (3500, 1), (8000, -4), (12000, -9)]
        case .backing: return [(100, -12), (300, -3), (1000, 0), (3000, -1), (10000, -9)]
        case .speech: return [(100, -12), (250, -1), (1000, 0), (3000, 1), (8000, -7), (12000, -12)]
        case .kick: return [(100, 8), (400, -6), (1000, -4), (3500, 0), (10000, -12)]
        case .snare: return [(100, -3), (200, 4), (600, -4), (5000, 1), (10000, -8)]
        case .toms: return [(100, 6), (500, -5), (4000, -2), (10000, -14)]
        case .hihat: return [(100, -24), (500, -12), (3000, -2), (8000, 2), (12000, 0)]
        case .overheads: return [(100, -18), (500, -6), (2000, -1), (10000, 0)]
        case .percussion: return [(100, -8), (400, 0), (1000, 0), (4000, 0), (10000, -8)]
        case .bass: return [(100, 8), (400, 0), (1000, -4), (3000, -8), (10000, -20)]
        case .guitar: return [(100, -8), (250, 0), (1000, 0), (3000, 1), (10000, -10)]
        case .acoustic: return [(100, -8), (250, -2), (1000, 0), (5000, 0), (10000, -7)]
        case .keys: return [(100, -1), (500, 0), (2000, 0), (10000, -8)]
        case .strings: return [(100, -6), (300, 0), (1000, 0), (3000, 0), (8000, -6), (12000, -12)]
        case .brass: return [(100, -8), (300, 0), (1000, 1), (3000, 0), (8000, -8), (12000, -14)]
        case .fx: return [(100, -12), (400, -2), (1000, 0), (4000, -3), (10000, -14)]
        case .full: return [(60, 6), (200, 2), (1000, 0), (4000, -3), (12000, -8)]
        case .piano: return [(100, 0), (300, 0), (1000, -1), (4000, -2), (10000, -9)]
        case .organ: return [(100, 0), (300, 1), (1000, 0), (3000, -2), (8000, -10)]
        case .synth: return [(100, 0), (500, 0), (2000, 0), (6000, -3), (12000, -10)]
        case .accordion: return [(100, -6), (400, 1), (1500, 0), (4000, -2), (10000, -10)]
        case .violin: return [(100, -14), (400, 0), (1500, 1), (4000, 0), (8000, -7), (12000, -14)]
        case .cello: return [(100, -2), (300, 1), (1000, 0), (3000, -3), (8000, -12)]
        case .banjo: return [(100, -12), (300, 0), (1500, 1), (4000, 1), (10000, -8)]
        case .trumpet: return [(100, -12), (400, 0), (1500, 1), (4000, 0), (8000, -8), (12000, -15)]
        case .sax: return [(100, -10), (300, 1), (1000, 1), (3000, -1), (8000, -9), (12000, -15)]
        case .woodwind: return [(100, -14), (400, 0), (1500, 1), (4000, -1), (8000, -9), (12000, -16)]
        case .harmonica: return [(100, -14), (500, 0), (2000, 2), (5000, -1), (10000, -10)]
        case .choir: return [(100, -12), (300, -2), (1000, 0), (3000, -1), (10000, -10)]
        case .room: return [(100, -6), (400, -2), (1500, 0), (5000, -2), (12000, -10)]
        case .track: return [(100, 2), (500, 0), (2000, 0), (6000, -2), (12000, -8)]
        }
    }

    /// Starting point for a high-pass filter. Kick, bass and full mix are left alone on purpose.
    var highPass: Double? {
        switch self {
        case .vocal: return 100
        case .backing: return 120
        case .speech: return 100
        case .snare: return 80
        case .toms: return 60
        case .overheads: return 200
        case .hihat: return 300
        case .percussion: return 100
        case .strings: return 80
        case .brass: return 80
        case .keys: return 50
        case .acoustic: return 80
        case .guitar: return 80
        case .fx: return 150
        case .piano: return 40
        case .organ: return 40
        case .synth: return 40
        case .accordion: return 80
        case .violin: return 150
        case .cello: return 50
        case .banjo: return 100
        case .trumpet: return 120
        case .sax: return 100
        case .woodwind: return 150
        case .harmonica: return 150
        case .choir: return 120
        case .room: return 80
        case .kick, .bass, .full, .track: return nil
        }
    }
}

let tooMuchZones: [(Double, String)] = [
    (60, "sub-bass rumble"), (120, "boom"), (250, "boominess"), (500, "mud"), (1000, "boxiness"),
    (2000, "a nasal honk"), (4000, "harshness"), (8000, "edge and sibilance"), (1e9, "fizz")
]

let tooLittleZones: [(Double, String)] = [
    (120, "thin, without weight"), (250, "cold, without warmth"), (500, "lacking body"), (1000, "hollow"),
    (2000, "unclear"), (4000, "lacking presence"), (8000, "dull, without air"), (1e9, "dull")
]

func zoneText(_ table: [(Double, String)], _ f: Double) -> String {
    for z in table where f < z.0 { return z.1 }
    return table[table.count - 1].1
}

// MARK: - Small maths helpers

func medianOf(_ values: [Float]) -> Float {
    if values.isEmpty { return 0 }
    let s = values.sorted()
    return s[s.count / 2]
}

func medianOf(_ values: [Double]) -> Double {
    if values.isEmpty { return 0 }
    let s = values.sorted()
    return s[s.count / 2]
}

/// Straight-line interpolation of target points, in log frequency.
func interpTarget(_ f: Double, _ pts: [(Double, Double)]) -> Double {
    if f <= pts[0].0 { return pts[0].1 }
    for i in 1..<pts.count {
        if f <= pts[i].0 {
            let x0 = log(pts[i - 1].0), x1 = log(pts[i].0)
            let t = (log(f) - x0) / (x1 - x0)
            return pts[i - 1].1 + t * (pts[i].1 - pts[i - 1].1)
        }
    }
    return pts[pts.count - 1].1
}

// MARK: - EQ filter response (for drawing curves)

func biquadResponse(kind: Int, f: Double, gain: Double, q: Double, at freqs: [Double], rate: Double = 48000) -> [Double] {
    let A = pow(10, gain / 40)
    let w0 = 2 * Double.pi * min(f, rate * 0.45) / rate
    let cw = cos(w0), sw = sin(w0)
    var alpha = sw / (2 * max(q, 0.1))
    var b: [Double]
    var a: [Double]

    if kind == 2 || kind == 3 {
        b = [1 + alpha * A, -2 * cw, 1 - alpha * A]
        a = [1 + alpha / A, -2 * cw, 1 - alpha / A]
    } else if kind == 1 || kind == 4 {
        let sq = 2 * A.squareRoot() * alpha
        if kind == 1 {
            b = [A * ((A + 1) - (A - 1) * cw + sq), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sq)]
            a = [(A + 1) + (A - 1) * cw + sq, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sq]
        } else {
            b = [A * ((A + 1) + (A - 1) * cw + sq), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sq)]
            a = [(A + 1) - (A - 1) * cw + sq, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sq]
        }
    } else {
        alpha = sw / (2 * 0.707)
        if kind == 0 {
            b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
        } else {
            b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
        }
        a = [1 + alpha, -2 * cw, 1 - alpha]
    }

    var out: [Double] = []
    out.reserveCapacity(freqs.count)
    for x in freqs {
        let th = -2 * Double.pi * x / rate
        let c1 = cos(th), s1 = sin(th), c2 = cos(2 * th), s2 = sin(2 * th)
        let nr = b[0] + b[1] * c1 + b[2] * c2
        let ni = b[1] * s1 + b[2] * s2
        let dr = a[0] + a[1] * c1 + a[2] * c2
        let di = a[1] * s1 + a[2] * s2
        let mag = (nr * nr + ni * ni).squareRoot() / (dr * dr + di * di).squareRoot()
        out.append(20 * log10(mag + 1e-9))
    }
    return out
}

/// Combined response of a set of bands.
func combinedCurve(_ bands: [EQBand], at freqs: [Double]) -> [Float] {
    var total = [Double](repeating: 0, count: freqs.count)
    for b in bands {
        var part: [Double]? = nil
        if b.kind == 0 {
            if b.f > 25 { part = biquadResponse(kind: 0, f: b.f, gain: 0, q: 0.707, at: freqs) }
        } else if b.kind == 5 {
            if b.f < 18000 { part = biquadResponse(kind: 5, f: b.f, gain: 0, q: 0.707, at: freqs) }
        } else if abs(b.g) >= 0.1 {
            part = biquadResponse(kind: b.kind, f: b.f, gain: b.g, q: b.q, at: freqs)
        }
        if let p = part {
            for i in 0..<total.count { total[i] += p[i] }
        }
    }
    return total.map { Float($0) }
}

// MARK: - Guess the source from a channel name

extension Instrument {
    /// Picks a source from what the mixer channel is called. Returns nil if nothing matches.
    static func guess(fromName name: String) -> Instrument? {
        let n = name.lowercased()
        func has(_ pattern: String) -> Bool { n.range(of: pattern, options: .regularExpression) != nil }
        let table: [(String, Instrument)] = [
            ("kick|bass ?drum|\\bbd\\b", .kick), ("snare|\\bsn\\b", .snare), ("\\btoms?\\b|floor", .toms),
            ("hi-?hat|\\bhh\\b|\\bhats?\\b", .hihat), ("overhead|\\boh\\b", .overheads),
            ("perc|conga|bongo|cajon|shaker|tamb", .percussion), ("acoustic|\\bac\\b|\\bag\\b", .acoustic),
            ("bass|\\bbs\\b", .bass), ("guitar|\\bgtr\\b|\\beg\\b", .guitar),
            ("piano|\\bpno\\b|rhodes|wurli", .piano), ("organ|hammond|\\bb3\\b", .organ),
            ("synth|\\bpad\\b|\\bmoog\\b", .synth), ("accordion", .accordion),
            ("keys|\\bkb\\b|keyboard", .keys), ("violin|fiddle|viola", .violin), ("cello", .cello),
            ("string", .strings), ("banjo|mandolin|ukulele|\\buke\\b", .banjo),
            ("trumpet|\\btpt\\b|trombone|\\btbn\\b", .trumpet), ("\\bsax|saxophone", .sax),
            ("flute|clarinet|oboe|bassoon|recorder|whistle", .woodwind), ("brass|horn", .brass),
            ("harmonica|mouth ?harp", .harmonica), ("choir|chorus|gospel", .choir),
            ("backing|\\bbv|bgv|harmony", .backing),
            ("speech|talk|pastor|\\bmc\\b|podium|lectern|presenter|announce", .speech),
            ("vox|vocal|singer|lead|\\bmic\\b", .vocal), ("\\broom\\b|ambient|crowd|audience", .room),
            ("track|playback|\\bpb\\b|\\bclick\\b|laptop|\\bdj\\b|\\bcd\\b", .track),
            ("\\bfx\\b|reverb|delay|echo", .fx), ("main|\\blr\\b|master|\\bmix\\b", .full)
        ]
        for (pattern, inst) in table where has(pattern) { return inst }
        return nil
    }
}
