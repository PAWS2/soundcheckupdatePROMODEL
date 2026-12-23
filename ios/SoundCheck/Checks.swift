import Foundation

// Plain Swift, no screens and no audio. This file holds the sums and the wording for the checks
// (auto gain, compressor / gate / low cut, noise floor, room check). It is a straight copy of what
// the Mac app does, so both apps give the same answers. Nothing here talks to the mixer.

// MARK: - What the checks say

enum CheckLevel {
    case ok
    case warn
    case info
}

struct CheckLine: Identifiable {
    let id = UUID()
    let level: CheckLevel
    let text: String
}

func fmt0(_ v: Double) -> String { String(format: "%.0f", v) }
func fmt1(_ v: Double) -> String { String(format: "%.1f", v) }
func fmtSigned1(_ v: Double) -> String { String(format: "%+.1f", v) }
func fmtG(_ v: Double) -> String { String(format: "%g", v) }

func round1(_ v: Double) -> Double { (v * 10).rounded() / 10 }

/// Whole-number rounding like Python's round(): a half goes to the even number (62.5 gives 62, 63.5 gives 64).
func pythonRound(_ v: Double) -> Int {
    if !v.isFinite || abs(v) > 1e9 { return 0 }
    return Int(v.rounded(.toNearestOrEven))
}

/// The middle value. With an even count it is the average of the two middle ones (same as the Mac app).
func exactMedian(_ values: [Double]) -> Double {
    if values.isEmpty { return 0 }
    let s = values.sorted()
    let n = s.count
    if n % 2 == 1 { return s[n / 2] }
    return (s[n / 2 - 1] + s[n / 2]) / 2
}

let compressorRatios: [Double] = [1.1, 1.3, 1.5, 2, 2.5, 3, 4, 5, 7, 10, 20, 100]
let eqTypeNames: [Int: String] = [0: "Low cut", 1: "Low shelf", 2: "Peak", 3: "VEQ", 4: "High shelf", 5: "High cut"]

extension MixerModel {
    /// How many inputs have a mic preamp. Only those have a gain this app can read and set.
    var mics: Int {
        switch self {
        case .XR12, .MR12: return 4
        case .XR16: return 8
        default: return 16
        }
    }
}

// MARK: - Auto gain

enum GainMath {
    /// The mixer sends the preamp gain as 0...1. On the X Air that is -12 dB to +60 dB.
    static func db(fromX x: Double) -> Double { x * 72 - 12 }
    static func x(fromDB g: Double) -> Double { (g + 12) / 72 }

    /// The gain that would put the loudest peak at -12 dBFS. One step is never more than 6 dB up or 12 dB down.
    static func suggest(now: Double, peak: Double) -> Double {
        let step = max(-12.0, min(6.0, -12.0 - peak))
        return max(-12.0, min(60.0, now + step))
    }

    /// What is allowed to be written: never more than 6 dB above where the gain is now, and always inside -12...60.
    static func limited(wanted: Double, now: Double) -> Double {
        return max(-12.0, min(wanted, now + 6.0, 60.0))
    }
}

struct GainSuggestion {
    let peak: Int         // loudest level seen, dBFS
    let now: Double       // gain now, dB
    let new: Double       // suggested gain, dB
}

enum CheckProblem: LocalizedError {
    case notAMic
    case noReading
    case noMeter
    case tooQuiet

    var errorDescription: String? {
        switch self {
        case .notAMic: return "Auto gain works on mic preamp channels only."
        case .noReading: return "No meter or gain reading from the mixer."
        case .noMeter: return "No meter reading from the mixer."
        case .tooQuiet: return "Too quiet. Check the source, cable and input, then try again."
        }
    }
}

/// Turns what was measured into a suggestion, or says why not.
func gainSuggestion(peak: Double, now: Double) throws -> GainSuggestion {
    if peak <= -127 { throw CheckProblem.noReading }
    if peak < -50 { throw CheckProblem.tooQuiet }
    let new = GainMath.suggest(now: now, peak: peak)
    return GainSuggestion(peak: pythonRound(peak), now: round1(now), new: round1(new))
}

// MARK: - Compressor, gate and low cut

/// Everything the check needs, already read from the mixer. nil means the mixer has not answered yet.
struct InspectInput {
    var isChannel = true
    var lowCutOn: Bool? = nil
    var lowCutX: Double? = nil
    var compOn: Bool? = nil
    var compThrX = 0.0
    var compRatioIndex = 3
    var gateOn: Bool? = nil
    var gateThrX = 0.0
    var gateRangeX = 0.0
    var eqOn = true
    var bandKinds: [Int] = []
    var bandGainX: [Double] = []
}

func inspectLines(_ i: InspectInput, hint: Double?) -> [CheckLine] {
    var out: [CheckLine] = []
    if !i.isChannel {
        out.append(CheckLine(level: .info, text: "Compressor, gate and low cut are checked on input channels only."))
    } else {
        let hintHz = hint ?? 0

        if let on = i.lowCutOn {
            if !on {
                let extra = hintHz > 0 ? " Try about \(Int(hintHz)) Hz for this source." : ""
                out.append(CheckLine(level: hintHz > 0 ? .warn : .info, text: "Low cut is off." + extra))
            } else if let x = i.lowCutX {
                let hz = fmt0(20 * pow(20.0, x))
                out.append(CheckLine(level: .ok, text: "Low cut is on at about \(hz) Hz."))
            } else {
                out.append(CheckLine(level: .info, text: "Low cut is on. The mixer has not said where yet, try again."))
            }
        } else {
            out.append(CheckLine(level: .info, text: "Could not read the low cut from the mixer. Try again."))
        }

        if let on = i.compOn {
            if on {
                let thr = i.compThrX * 60 - 60
                let idx = max(0, min(11, i.compRatioIndex))
                let ratio = compressorRatios[idx]
                let line = "Compressor on: threshold \(fmt0(thr)) dB, ratio \(fmtG(ratio)):1."
                if thr > -6 || ratio < 1.5 {
                    out.append(CheckLine(level: .warn, text: line + " This is barely doing anything."))
                } else if ratio >= 10 && thr < -30 {
                    out.append(CheckLine(level: .warn, text: line + " This acts like a limiter and may squash the sound."))
                } else {
                    out.append(CheckLine(level: .ok, text: line))
                }
            } else {
                out.append(CheckLine(level: .info, text: "Compressor is off."))
            }
        } else {
            out.append(CheckLine(level: .info, text: "Could not read the compressor from the mixer. Try again."))
        }

        if let on = i.gateOn {
            if on {
                let thr = i.gateThrX * 80 - 80
                let rng = i.gateRangeX * 57 + 3
                let line = "Gate on: threshold \(fmt0(thr)) dB, range \(fmt0(rng)) dB."
                if thr > -35 {
                    out.append(CheckLine(level: .warn, text: line + " The threshold is high and may cut quiet notes and word endings."))
                } else if rng > 40 {
                    out.append(CheckLine(level: .warn, text: line + " A deep range can sound chopped. 10 to 20 dB is gentler."))
                } else {
                    out.append(CheckLine(level: .ok, text: line))
                }
            } else {
                out.append(CheckLine(level: .info, text: "Gate is off."))
            }
        } else {
            out.append(CheckLine(level: .info, text: "Could not read the gate from the mixer. Try again."))
        }
    }

    // Boosts on the EQ bands (the low cut and high cut bands are not boosts).
    var bands: [(Int, Double)] = []
    for (n, kind) in i.bandKinds.enumerated() where kind != 0 && kind != 5 {
        let gx = n < i.bandGainX.count ? i.bandGainX[n] : 0.5
        bands.append((n + 1, gx * 30 - 15))
    }
    for b in bands where b.1 >= 6 {
        let gtxt = fmtSigned1(b.1)
        out.append(CheckLine(level: .warn, text: "EQ\(b.0) boosts \(gtxt) dB. Big boosts raise the risk of feedback."))
    }
    if !i.eqOn && bands.contains(where: { abs($0.1) >= 0.5 }) {
        out.append(CheckLine(level: .warn, text: "The EQ is switched off, so its settings do nothing."))
    }
    return out
}

// MARK: - Noise floor

func noiseVerdict(_ med: Double) -> String {
    if med < -75 { return "very quiet" }
    if med < -60 { return "fine" }
    if med < -50 { return "a little noisy" }
    return "noisy. Is something still playing, or is the gain very high?"
}

/// readings: the input level (dBFS) read about every 50 ms with nothing playing. hum: mains hum found in the
/// listening input (nil if the app was not listening, so it could not look).
func noiseLines(readings: [Double], hum: [Int]?) throws -> [CheckLine] {
    let vals = readings.filter { $0 > -127 }
    if vals.isEmpty { throw CheckProblem.noMeter }
    let med = exactMedian(vals)
    let top = vals.max() ?? med
    var out: [CheckLine] = []
    let verdict = noiseVerdict(med)
    let end = verdict.hasSuffix("?") ? "" : "."
    out.append(CheckLine(level: med < -60 ? .ok : .warn,
                         text: "With nothing playing, this input sits at \(fmt0(med)) dBFS (peaks \(fmt0(top))). That is \(verdict)\(end)"))
    if let h = hum {
        if h.isEmpty {
            out.append(CheckLine(level: .ok, text: "No mains hum seen in the listening input."))
        } else {
            let list = h.map { "\($0) Hz" }.joined(separator: ", ")
            out.append(CheckLine(level: .warn, text: "Hum at \(list). Check for a ground loop, an unbalanced cable or a dimmer on the same power."))
        }
    } else {
        out.append(CheckLine(level: .info, text: "To look for mains hum as well, start listening on the Listen tab first, then run this check again."))
    }
    return out
}

/// Looks for the mains hum (50 or 60 Hz and the next three harmonics) standing out of the spectrum by 12 dB or more.
func humFrequencies(avgDB avg: [Float], binHz: Double) -> [Int] {
    var found: [Int] = []
    if binHz <= 0 { return found }
    for base in [50, 60] {
        for k in 1...4 {
            let f = base * k
            let i = pythonRound(Double(f) / binHz)
            if i < 1 || i + 12 >= avg.count { continue }
            var around: [Double] = []
            // Below bin 10 there is no room on the left, so only the right side is used (the Mac app does the same).
            if i - 10 >= 0 {
                for j in (i - 10)...(i - 4) { around.append(Double(avg[j])) }
            }
            for j in (i + 4)...(i + 10) { around.append(Double(avg[j])) }
            let top = max(avg[i - 1], avg[i], avg[i + 1])
            if Double(top) - exactMedian(around) >= 12 { found.append(f) }
        }
    }
    return found
}

// MARK: - Room check

struct RoomRow: Identifiable {
    let id = UUID()
    let f: Int
    let dev: Double
    let isPeak: Bool
    let text: String
    let cutF: Int
    let cutG: Double
    let cutQ: Double
}

struct RoomBand: Identifiable {
    let id: Int
    let f: Int
    let dev: Double
}

struct RoomResult {
    let rows: [RoomRow]
    let bands: [RoomBand]
}

/// Adds up the power in each 1/3-octave band (31 Hz to 20 kHz). Pink noise has the same power in every band,
/// so a flat room shows a flat line. avgDB is the averaged spectrum in dB, one value per FFT bin.
func roomBandLevels(avgDB avg: [Float], binHz: Double) -> (centres: [Double], levels: [Double]) {
    var cs: [Double] = []
    var lv: [Double] = []
    let edge = pow(2.0, 1.0 / 6.0)
    for k in -14...12 {
        let c = 1000 * pow(2.0, Double(k) / 3.0)
        let lo = c / edge
        let hi = c * edge
        var sum = 0.0
        var n = 0
        for i in 0..<avg.count {
            let f = Double(i) * binHz
            if f >= lo && f < hi {
                sum += pow(10.0, Double(avg[i]) / 10.0)
                n += 1
            }
        }
        if n == 0 { continue }
        cs.append(c)
        lv.append(10 * log10(sum + 1e-12))
    }
    return (cs, lv)
}

/// Finds the sharp peaks (cut candidates) and dips (do not boost) among the band levels.
func roomResult(centres cs: [Double], levels lv: [Double]) -> RoomResult {
    var refSet: [Double] = []
    for (i, c) in cs.enumerated() where c >= 100 && c <= 8000 { refSet.append(lv[i]) }
    let ref = exactMedian(refSet)
    let dev = lv.map { $0 - ref }

    var found: [RoomRow] = []
    for i in 0..<cs.count {
        let c = cs[i]
        let dv = dev[i]
        var nb: [Double] = []
        if i > 0 {
            for j in max(0, i - 2)..<i { nb.append(dev[j]) }
        }
        if i + 1 < dev.count {
            for j in (i + 1)..<min(dev.count, i + 3) { nb.append(dev[j]) }
        }
        let mean = nb.isEmpty ? 0.0 : nb.reduce(0.0, +) / Double(nb.count)
        let sharp = dv - mean
        let fr = pythonRound(c)   // the Mac app calls the 62.5 Hz band "62 Hz" (it rounds halves to the even number)
        if dv >= 6 && sharp >= 4 {
            var text = "\(fr) Hz is \(fmt0(dv)) dB above the average."
            if c < 300 {
                text += " This low down it is probably a room mode. Cut it on the main left and right EQ, not on the channels."
            } else {
                text += " Try a gentle cut on the main EQ."
            }
            let depth = round1(min(6.0, dv * 0.5))
            found.append(RoomRow(f: fr, dev: round1(dv), isPeak: true, text: text, cutF: fr, cutG: -depth, cutQ: 4))
        } else if dv <= -8 && sharp <= -4 {
            let text = "\(fr) Hz is \(fmt0(-dv)) dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more."
            found.append(RoomRow(f: fr, dev: round1(dv), isPeak: false, text: text, cutF: fr, cutG: 0, cutQ: 4))
        }
    }

    // Biggest first. Rows with the same size keep their order (low frequencies first).
    var order = Array(0..<found.count)
    order.sort { a, b in
        let da = abs(found[a].dev)
        let db = abs(found[b].dev)
        if da != db { return da > db }
        return a < b
    }
    var rows: [RoomRow] = []
    for idx in order.prefix(6) { rows.append(found[idx]) }

    var bands: [RoomBand] = []
    for (i, c) in cs.enumerated() {
        bands.append(RoomBand(id: i, f: pythonRound(c), dev: round1(dev[i])))
    }
    return RoomResult(rows: rows, bands: bands)
}

/// Made-up room data for the demo (no sound is played in the demo).
func demoRoomLevels() -> (centres: [Double], levels: [Double]) {
    var cs: [Double] = []
    var lv: [Double] = []
    for k in -14...12 {
        let c = 1000 * pow(2.0, Double(k) / 3.0)
        var v = -40.0 + Double.random(in: -0.6...0.6)
        if abs(log2(c / 63)) < 0.17 { v += 9 }
        if abs(log2(c / 250)) < 0.17 { v += 7 }
        if abs(log2(c / 125)) < 0.17 { v -= 10 }
        cs.append(c)
        lv.append(v)
    }
    return (cs, lv)
}
