// Made by gen_expected.py from the Mac app's own Python code. Do not edit by hand.
import Foundation

struct InspectCase {
    let name: String
    let input: InspectInput
    let hint: Double?
    let expected: [(String, String)]
}

func makeInspectCases() -> [InspectCase] {
    var out: [InspectCase] = []
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = false
        i.lowCutX = 0.3
        i.compOn = false
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "everything off, vocal", input: i, hint: 100.0, expected: [("warn", "Low cut is off. Try about 100 Hz for this source."), ("info", "Compressor is off."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = false
        i.lowCutX = 0.3
        i.compOn = false
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "everything off, kick (no tip)", input: i, hint: nil, expected: [("info", "Low cut is off."), ("info", "Compressor is off."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.3
        i.compOn = true
        i.compThrX = 0.7
        i.compRatioIndex = 5
        i.gateOn = true
        i.gateThrX = 0.1875
        i.gateRangeX = 0.25
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "everything fine", input: i, hint: 100.0, expected: [("ok", "Low cut is on at about 49 Hz."), ("ok", "Compressor on: threshold -18 dB, ratio 3:1."), ("ok", "Gate on: threshold -65 dB, range 17 dB.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.0
        i.compOn = false
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "low cut at 20 Hz and at 400 Hz", input: i, hint: 80.0, expected: [("ok", "Low cut is on at about 20 Hz."), ("info", "Compressor is off."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 1.0
        i.compOn = false
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "low cut at the top", input: i, hint: 80.0, expected: [("ok", "Low cut is on at about 400 Hz."), ("info", "Compressor is off."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.2
        i.compOn = true
        i.compThrX = 0.95
        i.compRatioIndex = 3
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "compressor barely doing anything (threshold)", input: i, hint: nil, expected: [("ok", "Low cut is on at about 36 Hz."), ("warn", "Compressor on: threshold -3 dB, ratio 2:1. This is barely doing anything."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.2
        i.compOn = true
        i.compThrX = 0.6666
        i.compRatioIndex = 0
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "compressor barely doing anything (ratio)", input: i, hint: nil, expected: [("ok", "Low cut is on at about 36 Hz."), ("warn", "Compressor on: threshold -20 dB, ratio 1.1:1. This is barely doing anything."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.2
        i.compOn = true
        i.compThrX = 0.25
        i.compRatioIndex = 9
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "compressor like a limiter", input: i, hint: nil, expected: [("ok", "Low cut is on at about 36 Hz."), ("warn", "Compressor on: threshold -45 dB, ratio 10:1. This acts like a limiter and may squash the sound."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.2
        i.compOn = true
        i.compThrX = 0.25
        i.compRatioIndex = 15
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "compressor ratio 100 and index past the end", input: i, hint: nil, expected: [("ok", "Low cut is on at about 36 Hz."), ("warn", "Compressor on: threshold -45 dB, ratio 100:1. This acts like a limiter and may squash the sound."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.4
        i.compOn = true
        i.compThrX = 0.5
        i.compRatioIndex = 4
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "compressor 2.5 to 1", input: i, hint: 80.0, expected: [("ok", "Low cut is on at about 66 Hz."), ("ok", "Compressor on: threshold -30 dB, ratio 2.5:1."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.4
        i.compOn = false
        i.gateOn = true
        i.gateThrX = 0.6
        i.gateRangeX = 0.2
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "gate threshold high", input: i, hint: 80.0, expected: [("ok", "Low cut is on at about 66 Hz."), ("info", "Compressor is off."), ("warn", "Gate on: threshold -32 dB, range 14 dB. The threshold is high and may cut quiet notes and word endings.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.4
        i.compOn = false
        i.gateOn = true
        i.gateThrX = 0.1
        i.gateRangeX = 1.0
        i.eqOn = true
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "gate range deep", input: i, hint: 80.0, expected: [("ok", "Low cut is on at about 66 Hz."), ("info", "Compressor is off."), ("warn", "Gate on: threshold -72 dB, range 60 dB. A deep range can sound chopped. 10 to 20 dB is gentler.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.3
        i.compOn = false
        i.gateOn = false
        i.eqOn = true
        i.bandKinds = [2, 2, 0, 5]
        i.bandGainX = [0.7333333333333333, 0.75, 0.9, 0.95]
        out.append(InspectCase(name: "EQ boosts", input: i, hint: 50.0, expected: [("ok", "Low cut is on at about 49 Hz."), ("info", "Compressor is off."), ("info", "Gate is off."), ("warn", "EQ1 boosts +7.0 dB. Big boosts raise the risk of feedback."), ("warn", "EQ2 boosts +7.5 dB. Big boosts raise the risk of feedback.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.3
        i.compOn = false
        i.gateOn = false
        i.eqOn = false
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.6, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "EQ switched off with settings", input: i, hint: 50.0, expected: [("ok", "Low cut is on at about 49 Hz."), ("info", "Compressor is off."), ("info", "Gate is off."), ("warn", "The EQ is switched off, so its settings do nothing.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.3
        i.compOn = false
        i.gateOn = false
        i.eqOn = false
        i.bandKinds = [2, 2, 2, 2]
        i.bandGainX = [0.5, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "EQ switched off and flat", input: i, hint: 50.0, expected: [("ok", "Low cut is on at about 49 Hz."), ("info", "Compressor is off."), ("info", "Gate is off.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = true
        i.lowCutOn = true
        i.lowCutX = 0.3
        i.compOn = false
        i.gateOn = false
        i.eqOn = false
        i.bandKinds = [0, 2, 5, 2]
        i.bandGainX = [0.9, 0.2, 0.5, 0.5]
        out.append(InspectCase(name: "EQ switched off, only cuts and low cut band", input: i, hint: 50.0, expected: [("ok", "Low cut is on at about 49 Hz."), ("info", "Compressor is off."), ("info", "Gate is off."), ("warn", "The EQ is switched off, so its settings do nothing.")]))
    }
    do {
        var i = InspectInput()
        i.isChannel = false
        i.eqOn = true
        i.bandKinds = [2, 2, 4, 2, 2, 2]
        i.bandGainX = [0.7333333333333333, 0.5, 0.9, 0.5, 0.5, 0.5]
        out.append(InspectCase(name: "bus (not a channel)", input: i, hint: 100.0, expected: [("info", "Compressor, gate and low cut are checked on input channels only."), ("warn", "EQ1 boosts +7.0 dB. Big boosts raise the risk of feedback."), ("warn", "EQ3 boosts +12.0 dB. Big boosts raise the risk of feedback.")]))
    }
    return out
}

struct NoiseCase {
    let name: String
    let readings: [Double]
    let expectedFirst: String
    let level: String
}

func makeNoiseCases() -> [NoiseCase] {
    var out: [NoiseCase] = []
    out.append(NoiseCase(name: "very quiet", readings: [-78.0, -78.0, -78.0, -78.0, -78.0, -78.0, -78.0, -78.0, -78.0, -71.0], expectedFirst: "With nothing playing, this input sits at -78 dBFS (peaks -71). That is very quiet.", level: "ok"))
    out.append(NoiseCase(name: "fine", readings: [-66.0, -65.0, -67.0, -64.4, -66.2], expectedFirst: "With nothing playing, this input sits at -66 dBFS (peaks -64). That is fine.", level: "ok"))
    out.append(NoiseCase(name: "a little noisy", readings: [-55.3, -54.0, -56.0, -53.1], expectedFirst: "With nothing playing, this input sits at -55 dBFS (peaks -53). That is a little noisy.", level: "warn"))
    out.append(NoiseCase(name: "noisy", readings: [-40.0, -38.0, -41.0], expectedFirst: "With nothing playing, this input sits at -40 dBFS (peaks -38). That is noisy. Is something still playing, or is the gain very high?", level: "warn"))
    out.append(NoiseCase(name: "filters -128 readings", readings: [-128.0, -128.0, -75.2, -74.9], expectedFirst: "With nothing playing, this input sits at -75 dBFS (peaks -75). That is very quiet.", level: "ok"))
    out.append(NoiseCase(name: "even count median", readings: [-62.0, -61.0, -59.0, -58.0], expectedFirst: "With nothing playing, this input sits at -60 dBFS (peaks -58). That is a little noisy.", level: "warn"))
    return out
}

func humSpectrum(_ kind: String) -> [Float] {
    let n = 4097
    let binHz = 48000.0 / 8192.0
    var base = [Float](repeating: 0, count: n)
    for k in 0..<n {
        let kk = Double(k)
        base[k] = Float(-60 + 1.5 * sin(kk * 0.7) + 1.0 * sin(kk * 2.3))
    }
    func bump(_ f: Double, _ db: Float) {
        let i = Int((f / binHz).rounded())
        base[i] += db
    }
    switch kind {
    case "hum50": bump(50, 25); bump(100, 22)
    case "hum60": bump(60, 20); bump(120, 20); bump(180, 20); bump(240, 20)
    case "rumble": for i in 0..<9 { base[i] += 30 }; bump(50, 25)
    case "edge": bump(100, 11.5); bump(150, 13.5)
    default: break
    }
    return base
}

let humCases: [(String, [Int])] = [
    ("hum50", [50, 100, 60]),
    ("hum60", [50, 60, 120, 180, 240]),
    ("none", []),
    ("rumble", [50]),
    ("edge", []),
]

func roomSpectrum(_ kind: String) -> [Float] {
    let n = 4097
    let binHz = 48000.0 / 8192.0
    let bumps: [(Double, Double, Double)] = [(63.0, 18.0, 0.2), (250.0, 14.0, 0.2), (125.0, -30.0, 0.3), (2000.0, -25.0, 0.3), (5000.0, 12.0, 0.2)]
    var out = [Float](repeating: 0, count: n)
    for k in 0..<n {
        var f = Double(k) * binHz
        if k == 0 { f = binHz }
        var db = -50 - 10 * log10(f / 1000.0)
        if kind == "room" {
            for b in bumps {
                let d = log2(f / b.0) / b.2
                db += b.1 * exp(-d * d)
            }
        }
        out[k] = Float(db)
    }
    return out
}

struct RoomCase {
    let name: String
    let spectrum: String
    let centres: [Double]
    let levels: [Double]
    let rows: [(Int, Double, Bool, String, Int, Double, Double)]
    let bandDevs: [Double]
}

func makeRoomCases() -> [RoomCase] {
    var out: [RoomCase] = []
    do {
        var rows: [(Int, Double, Bool, String, Int, Double, Double)] = []
        rows.append((125, -28.9, false, "125 Hz is 29 dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more.", 125, 0.0, 4.0))
        rows.append((2000, -22.2, false, "2000 Hz is 22 dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more.", 2000, 0.0, 4.0))
        rows.append((62, 15.1, true, "62 Hz is 15 dB above the average. This low down it is probably a room mode. Cut it on the main left and right EQ, not on the channels.", 62, -6.0, 4.0))
        rows.append((250, 11.7, true, "250 Hz is 12 dB above the average. This low down it is probably a room mode. Cut it on the main left and right EQ, not on the channels.", 250, -5.8, 4.0))
        rows.append((5040, 10.1, true, "5040 Hz is 10 dB above the average. Try a gentle cut on the main EQ.", 5040, -5.0, 4.0))
        rows.append((99, -8.6, false, "99 Hz is 9 dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more.", 99, 0.0, 4.0))
        let cs: [Double] = [39.37253280921478, 49.60628287400625, 62.5, 78.74506561842958, 99.21256574801247, 125.0, 157.49013123685916, 198.42513149602493, 250.0, 314.9802624737183, 396.8502629920499, 500.0, 629.9605249474366, 793.7005259840998, 1000.0, 1259.9210498948732, 1587.4010519681995, 2000.0, 2519.8420997897465, 3174.8021039363994, 4000.0, 5039.684199579493, 6349.604207872798, 8000.0, 10079.368399158986, 12699.208415745596, 16000.0]
        let lv: [Double] = [-32.77100042135804, -31.90767234027447, -18.943144991311247, -27.601165075792338, -42.66048727415214, -62.93532594748028, -40.20172584846212, -31.340893547650982, -22.34359849929951, -31.27716387828459, -33.971784323890226, -34.21825233547687, -34.013876032910744, -33.958350748396754, -34.10616268054532, -34.373031827786306, -40.021950702540835, -56.2080885149134, -40.01740844623357, -34.36772040342329, -31.837535887901637, -23.959582642531032, -32.418355663076355, -34.04194806169281, -34.0446753987637, -34.03975262045413, -34.036922789235504]
        let devs: [Double] = [1.3, 2.1, 15.1, 6.4, -8.6, -28.9, -6.2, 2.7, 11.7, 2.8, 0.1, -0.2, 0.0, 0.1, -0.1, -0.3, -6.0, -22.2, -6.0, -0.3, 2.2, 10.1, 1.6, 0.0, -0.0, 0.0, 0.0]
        out.append(RoomCase(name: "bands from a spectrum: room", spectrum: "room", centres: cs, levels: lv, rows: rows, bandDevs: devs))
    }
    do {
        var rows: [(Int, Double, Bool, String, Int, Double, Double)] = []
        let cs: [Double] = [39.37253280921478, 49.60628287400625, 62.5, 78.74506561842958, 99.21256574801247, 125.0, 157.49013123685916, 198.42513149602493, 250.0, 314.9802624737183, 396.8502629920499, 500.0, 629.9605249474366, 793.7005259840998, 1000.0, 1259.9210498948732, 1587.4010519681995, 2000.0, 2519.8420997897465, 3174.8021039363994, 4000.0, 5039.684199579493, 6349.604207872798, 8000.0, 10079.368399158986, 12699.208415745596, 16000.0]
        let lv: [Double] = [-32.77157266992298, -33.94734880417964, -34.870247480352646, -32.93122899620983, -34.07048410139441, -34.97051784695127, -33.517175708474134, -34.00654019914184, -34.45504157070608, -33.842036227182646, -33.97443496457931, -34.21825233547687, -34.013876032910744, -33.95834988218931, -34.104452419244154, -34.02398414837382, -34.02735345498053, -34.048632540109786, -34.068014876673615, -34.02333500363267, -34.04544471036061, -34.04594094412613, -34.04075683423403, -34.04385051982075, -34.0446753987637, -34.03975262045413, -34.036922789235504]
        let devs: [Double] = [1.3, 0.1, -0.8, 1.1, -0.0, -0.9, 0.5, 0.0, -0.4, 0.2, 0.1, -0.2, 0.0, 0.1, -0.1, 0.0, 0.0, -0.0, -0.0, 0.0, -0.0, -0.0, 0.0, -0.0, -0.0, 0.0, 0.0]
        out.append(RoomCase(name: "bands from a spectrum: even", spectrum: "even", centres: cs, levels: lv, rows: rows, bandDevs: devs))
    }
    do {
        var rows: [(Int, Double, Bool, String, Int, Double, Double)] = []
        rows.append((16000, -14.1, false, "16000 Hz is 14 dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more.", 16000, 0.0, 4.0))
        rows.append((39, 11.8, true, "39 Hz is 12 dB above the average. This low down it is probably a room mode. Cut it on the main left and right EQ, not on the channels.", 39, -5.9, 4.0))
        rows.append((794, -11.2, false, "794 Hz is 11 dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more.", 794, 0.0, 4.0))
        rows.append((1000, -9.7, false, "1000 Hz is 10 dB below the average. Do not boost it. A dip like this is usually a cancellation, and moving the speaker or microphone helps more.", 1000, 0.0, 4.0))
        rows.append((125, 8.2, true, "125 Hz is 8 dB above the average. This low down it is probably a room mode. Cut it on the main left and right EQ, not on the channels.", 125, -4.1, 4.0))
        rows.append((4000, 7.6, true, "4000 Hz is 8 dB above the average. Try a gentle cut on the main EQ.", 4000, -3.8, 4.0))
        let cs: [Double] = [39.37253280921478, 49.60628287400625, 62.5, 78.74506561842958, 99.21256574801247, 125.0, 157.49013123685916, 198.42513149602493, 250.0, 314.9802624737183, 396.8502629920499, 500.0, 629.9605249474366, 793.7005259840998, 1000.0, 1259.9210498948732, 1587.4010519681995, 2000.0, 2519.8420997897465, 3174.8021039363994, 4000.0, 5039.684199579493, 6349.604207872798, 8000.0, 10079.368399158986, 12699.208415745596, 16000.0]
        let lv: [Double] = [-28.0, -39.50416759477377, -40.12777055101341, -40.46290734116386, -39.752943324430696, -31.600756443688255, -40.34993734379677, -40.30906855611852, -39.570419092571754, -39.80162971343469, -40.480698745939776, -40.0744995129071, -39.50010354992867, -51.05431829771204, -49.48589922287193, -39.820470822988916, -39.56036346917464, -40.29281866998715, -40.364180383915794, -39.61333605521689, -32.23545865693999, -34.25483333591676, -40.14733580075013, -39.507199850604685, -39.97965337132507, -40.4980432515598, -53.89200636690589]
        let devs: [Double] = [11.8, 0.3, -0.3, -0.6, 0.1, 8.2, -0.5, -0.5, 0.3, 0.0, -0.7, -0.3, 0.3, -11.2, -9.7, 0.0, 0.3, -0.5, -0.5, 0.2, 7.6, 5.6, -0.3, 0.3, -0.2, -0.7, -14.1]
        out.append(RoomCase(name: "explicit levels with edges and neighbours", spectrum: "", centres: cs, levels: lv, rows: rows, bandDevs: devs))
    }
    return out
}

struct DescribeCase {
    let strip: String
    let sound: String
    let expected: [String]
}

func makeSoundValues(_ kind: String) -> [String: SavedValue] {
    var d: [String: SavedValue] = [:]
    if kind == "A" {
        d["/bus/1/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Mon 1")
        d["/bus/1/eq/1/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/1/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/2/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/2/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/2/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/3/f"] = SavedValue(kind: "f", n: 0.6989700043360189, s: "")
        d["/bus/1/eq/3/g"] = SavedValue(kind: "f", n: 0.3, s: "")
        d["/bus/1/eq/3/q"] = SavedValue(kind: "f", n: 0.06363606643562211, s: "")
        d["/bus/1/eq/3/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/4/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/4/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/4/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/5/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/5/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/5/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/5/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/6/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/6/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/6/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/6/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Lead Vox")
        d["/ch/01/dyn/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/dyn/ratio"] = SavedValue(kind: "i", n: 5.0, s: "")
        d["/ch/01/dyn/thr"] = SavedValue(kind: "f", n: 0.7, s: "")
        d["/ch/01/eq/1/f"] = SavedValue(kind: "f", n: 0.2329900014453396, s: "")
        d["/ch/01/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/01/eq/1/q"] = SavedValue(kind: "f", n: 0.7583676399483428, s: "")
        d["/ch/01/eq/1/type"] = SavedValue(kind: "i", n: 0.0, s: "")
        d["/ch/01/eq/2/f"] = SavedValue(kind: "f", n: 0.3656366710026855, s: "")
        d["/ch/01/eq/2/g"] = SavedValue(kind: "f", n: 0.36666666666666664, s: "")
        d["/ch/01/eq/2/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/01/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/01/eq/3/f"] = SavedValue(kind: "f", n: 0.8673533304426542, s: "")
        d["/ch/01/eq/3/g"] = SavedValue(kind: "f", n: 0.6, s: "")
        d["/ch/01/eq/3/q"] = SavedValue(kind: "f", n: 0.6566510978626313, s: "")
        d["/ch/01/eq/3/type"] = SavedValue(kind: "i", n: 4.0, s: "")
        d["/ch/01/eq/4/f"] = SavedValue(kind: "f", n: 0.9676966623306479, s: "")
        d["/ch/01/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/01/eq/4/q"] = SavedValue(kind: "f", n: 0.7583676399483428, s: "")
        d["/ch/01/eq/4/type"] = SavedValue(kind: "i", n: 5.0, s: "")
        d["/ch/01/eq/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/gate/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/gate/range"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/01/gate/thr"] = SavedValue(kind: "f", n: 0.1875, s: "")
        d["/ch/01/preamp/hpf"] = SavedValue(kind: "f", n: 0.3, s: "")
        d["/ch/01/preamp/hpon"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/02/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Kick")
        d["/ch/02/eq/1/f"] = SavedValue(kind: "f", n: 0.1590404182398875, s: "")
        d["/ch/02/eq/1/g"] = SavedValue(kind: "f", n: 0.6666666666666666, s: "")
        d["/ch/02/eq/1/q"] = SavedValue(kind: "f", n: 0.5410205792797051, s: "")
        d["/ch/02/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/02/eq/2/f"] = SavedValue(kind: "f", n: 0.4336766652213271, s: "")
        d["/ch/02/eq/2/g"] = SavedValue(kind: "f", n: 0.4, s: "")
        d["/ch/02/eq/2/q"] = SavedValue(kind: "f", n: 0.3433489021373688, s: "")
        d["/ch/02/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/02/eq/3/f"] = SavedValue(kind: "f", n: 0.21773750459178126, s: "")
        d["/ch/02/eq/3/g"] = SavedValue(kind: "f", n: 0.51, s: "")
        d["/ch/02/eq/3/q"] = SavedValue(kind: "f", n: 0.6566510978626313, s: "")
        d["/ch/02/eq/3/type"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/02/eq/4/f"] = SavedValue(kind: "f", n: 0.7253637530185604, s: "")
        d["/ch/02/eq/4/g"] = SavedValue(kind: "f", n: 0.5666666666666667, s: "")
        d["/ch/02/eq/4/q"] = SavedValue(kind: "f", n: 0.6566510978626313, s: "")
        d["/ch/02/eq/4/type"] = SavedValue(kind: "i", n: 3.0, s: "")
        d["/ch/02/eq/on"] = SavedValue(kind: "i", n: 0.0, s: "")
        d["/ch/03/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Snare")
        d["/ch/03/eq/1/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/1/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/03/eq/2/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/2/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/2/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/03/eq/3/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/3/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/3/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/3/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/03/eq/4/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/4/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/4/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/headamp/01/gain"] = SavedValue(kind: "f", n: 0.4444444444444444, s: "")
        d["/lr/eq/1/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/1/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/2/f"] = SavedValue(kind: "f", n: 0.16610351792986686, s: "")
        d["/lr/eq/2/g"] = SavedValue(kind: "f", n: 0.4, s: "")
        d["/lr/eq/2/q"] = SavedValue(kind: "f", n: 0.2613077435779585, s: "")
        d["/lr/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/3/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/3/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/3/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/3/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/4/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/4/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/4/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/5/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/5/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/5/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/5/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/6/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/6/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/6/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/6/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/on"] = SavedValue(kind: "i", n: 1.0, s: "")
    } else {
        d["/bus/1/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Mon 1")
        d["/bus/1/eq/1/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/1/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/2/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/2/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/2/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/3/f"] = SavedValue(kind: "f", n: 0.6989700043360189, s: "")
        d["/bus/1/eq/3/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/3/q"] = SavedValue(kind: "f", n: 0.06363606643562211, s: "")
        d["/bus/1/eq/3/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/4/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/4/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/4/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/5/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/5/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/5/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/5/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/6/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/bus/1/eq/6/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/bus/1/eq/6/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/bus/1/eq/6/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/bus/1/eq/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Lead Vox")
        d["/ch/01/dyn/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/dyn/ratio"] = SavedValue(kind: "i", n: 5.0, s: "")
        d["/ch/01/dyn/thr"] = SavedValue(kind: "f", n: 0.7, s: "")
        d["/ch/01/eq/1/f"] = SavedValue(kind: "f", n: 0.2329900014453396, s: "")
        d["/ch/01/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/01/eq/1/q"] = SavedValue(kind: "f", n: 0.7583676399483428, s: "")
        d["/ch/01/eq/1/type"] = SavedValue(kind: "i", n: 0.0, s: "")
        d["/ch/01/eq/2/f"] = SavedValue(kind: "f", n: 0.3656366710026855, s: "")
        d["/ch/01/eq/2/g"] = SavedValue(kind: "f", n: 0.3, s: "")
        d["/ch/01/eq/2/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/01/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/01/eq/3/f"] = SavedValue(kind: "f", n: 0.8673533304426542, s: "")
        d["/ch/01/eq/3/g"] = SavedValue(kind: "f", n: 0.6, s: "")
        d["/ch/01/eq/3/q"] = SavedValue(kind: "f", n: 0.6566510978626313, s: "")
        d["/ch/01/eq/3/type"] = SavedValue(kind: "i", n: 4.0, s: "")
        d["/ch/01/eq/4/f"] = SavedValue(kind: "f", n: 0.9676966623306479, s: "")
        d["/ch/01/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/01/eq/4/q"] = SavedValue(kind: "f", n: 0.7583676399483428, s: "")
        d["/ch/01/eq/4/type"] = SavedValue(kind: "i", n: 5.0, s: "")
        d["/ch/01/eq/on"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/01/gate/on"] = SavedValue(kind: "i", n: 0.0, s: "")
        d["/ch/01/gate/range"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/01/gate/thr"] = SavedValue(kind: "f", n: 0.1875, s: "")
        d["/ch/01/preamp/hpf"] = SavedValue(kind: "f", n: 0.3, s: "")
        d["/ch/01/preamp/hpon"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/02/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Kick")
        d["/ch/02/eq/1/f"] = SavedValue(kind: "f", n: 0.1590404182398875, s: "")
        d["/ch/02/eq/1/g"] = SavedValue(kind: "f", n: 0.6666666666666666, s: "")
        d["/ch/02/eq/1/q"] = SavedValue(kind: "f", n: 0.5410205792797051, s: "")
        d["/ch/02/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/02/eq/2/f"] = SavedValue(kind: "f", n: 0.4336766652213271, s: "")
        d["/ch/02/eq/2/g"] = SavedValue(kind: "f", n: 0.4, s: "")
        d["/ch/02/eq/2/q"] = SavedValue(kind: "f", n: 0.3433489021373688, s: "")
        d["/ch/02/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/02/eq/3/f"] = SavedValue(kind: "f", n: 0.21773750459178126, s: "")
        d["/ch/02/eq/3/g"] = SavedValue(kind: "f", n: 0.51, s: "")
        d["/ch/02/eq/3/q"] = SavedValue(kind: "f", n: 0.6566510978626313, s: "")
        d["/ch/02/eq/3/type"] = SavedValue(kind: "i", n: 1.0, s: "")
        d["/ch/02/eq/4/f"] = SavedValue(kind: "f", n: 0.7253637530185604, s: "")
        d["/ch/02/eq/4/g"] = SavedValue(kind: "f", n: 0.5666666666666667, s: "")
        d["/ch/02/eq/4/q"] = SavedValue(kind: "f", n: 0.6566510978626313, s: "")
        d["/ch/02/eq/4/type"] = SavedValue(kind: "i", n: 3.0, s: "")
        d["/ch/02/eq/on"] = SavedValue(kind: "i", n: 0.0, s: "")
        d["/ch/03/config/name"] = SavedValue(kind: "s", n: 0.0, s: "Snare top")
        d["/ch/03/eq/1/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/1/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/03/eq/2/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/2/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/2/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/03/eq/3/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/3/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/3/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/3/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/ch/03/eq/4/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/ch/03/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/ch/03/eq/4/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/ch/03/eq/4/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/headamp/01/gain"] = SavedValue(kind: "f", n: 0.5555555555555556, s: "")
        d["/lr/eq/1/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/1/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/1/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/1/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/2/f"] = SavedValue(kind: "f", n: 0.16610351792986686, s: "")
        d["/lr/eq/2/g"] = SavedValue(kind: "f", n: 0.4, s: "")
        d["/lr/eq/2/q"] = SavedValue(kind: "f", n: 0.2613077435779585, s: "")
        d["/lr/eq/2/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/3/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/3/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/3/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/3/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/4/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/4/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/4/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/4/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/5/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/5/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/5/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/5/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/6/f"] = SavedValue(kind: "f", n: 0.5663233347786729, s: "")
        d["/lr/eq/6/g"] = SavedValue(kind: "f", n: 0.5, s: "")
        d["/lr/eq/6/q"] = SavedValue(kind: "f", n: 0.4589794207202948, s: "")
        d["/lr/eq/6/type"] = SavedValue(kind: "i", n: 2.0, s: "")
        d["/lr/eq/on"] = SavedValue(kind: "i", n: 1.0, s: "")
    }
    return d
}

func makeDescribeCases() -> [DescribeCase] {
    var out: [DescribeCase] = []
    out.append(DescribeCase(strip: "ch01", sound: "A", expected: ["Gain 20.0 dB", "Low cut 49 Hz", "EQ1: Low cut 100 Hz", "EQ2: Peak 250 Hz, -4.0 dB, Q 2.0", "EQ3: High shelf 8000 Hz, +3.0 dB, Q 1.0", "EQ4: High cut 16000 Hz", "Compressor -18 dB, 3:1", "Gate -65 dB, range 32 dB"]))
    out.append(DescribeCase(strip: "ch02", sound: "A", expected: ["EQ1: Peak 60 Hz, +5.0 dB, Q 1.5", "EQ2: Peak 400 Hz, -3.0 dB, Q 3.0", "EQ4: VEQ 3000 Hz, +2.0 dB, Q 1.0", "(EQ switched off)"]))
    out.append(DescribeCase(strip: "ch03", sound: "A", expected: []))
    out.append(DescribeCase(strip: "ch04", sound: "A", expected: []))
    out.append(DescribeCase(strip: "bus1", sound: "A", expected: ["EQ3: Peak 2500 Hz, -6.0 dB, Q 8.0"]))
    out.append(DescribeCase(strip: "lr", sound: "A", expected: ["EQ2: Peak 63 Hz, -3.0 dB, Q 4.0"]))
    out.append(DescribeCase(strip: "ch01", sound: "B", expected: ["Gain 28.0 dB", "Low cut 49 Hz", "EQ1: Low cut 100 Hz", "EQ2: Peak 250 Hz, -6.0 dB, Q 2.0", "EQ3: High shelf 8000 Hz, +3.0 dB, Q 1.0", "EQ4: High cut 16000 Hz", "Compressor -18 dB, 3:1"]))
    out.append(DescribeCase(strip: "ch02", sound: "B", expected: ["EQ1: Peak 60 Hz, +5.0 dB, Q 1.5", "EQ2: Peak 400 Hz, -3.0 dB, Q 3.0", "EQ4: VEQ 3000 Hz, +2.0 dB, Q 1.0", "(EQ switched off)"]))
    out.append(DescribeCase(strip: "ch03", sound: "B", expected: []))
    out.append(DescribeCase(strip: "ch04", sound: "B", expected: []))
    out.append(DescribeCase(strip: "bus1", sound: "B", expected: []))
    out.append(DescribeCase(strip: "lr", sound: "B", expected: ["EQ2: Peak 63 Hz, -3.0 dB, Q 4.0"]))
    return out
}

let compareExpected: [(String, String, String, String)] = [("ch01", "Lead Vox", "Gain 20.0 dB | Low cut 49 Hz | EQ1: Low cut 100 Hz | EQ2: Peak 250 Hz, -4.0 dB, Q 2.0 | EQ3: High shelf 8000 Hz, +3.0 dB, Q 1.0 | EQ4: High cut 16000 Hz | Compressor -18 dB, 3:1 | Gate -65 dB, range 32 dB", "Gain 28.0 dB | Low cut 49 Hz | EQ1: Low cut 100 Hz | EQ2: Peak 250 Hz, -6.0 dB, Q 2.0 | EQ3: High shelf 8000 Hz, +3.0 dB, Q 1.0 | EQ4: High cut 16000 Hz | Compressor -18 dB, 3:1"), ("bus1", "Mon 1", "EQ3: Peak 2500 Hz, -6.0 dB, Q 8.0", "Flat")]

let pinkSeed: UInt64 = 12345
let pinkFirst: [Float] = [0.7063016295433044, -0.10777349025011063, 0.3395216464996338, -0.42319026589393616, -1.0363928079605103, -0.9576680064201355, -0.32160311937332153, 0.38448676466941833]
let pinkMid: [Float] = [-1.8252325057983398, -1.2002055644989014, -2.5518527030944824, -1.5712703466415405, -1.2755659818649292, -0.7341322302818298, -1.1390475034713745, -1.7920726537704468]

