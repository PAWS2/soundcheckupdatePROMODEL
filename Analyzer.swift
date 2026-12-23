import Foundation
import Combine
import AVFoundation
import Accelerate

struct Band: Identifiable {
    let id: Int
    let f: Double
    let db: Float
}

struct RingHit: Identifiable {
    var id: Int { f }
    let f: Int
    let db: Int
}

struct RingLogEntry: Identifiable {
    let id: Int
    var f: Int
    var n: Int            // number of 0.2 s checks it was ringing
    var db: Int
    let first: Date
}

enum AnalyzerError: LocalizedError {
    case notListening
    case tooQuiet

    var errorDescription: String? {
        switch self {
        case .notListening: return "Start listening first, then play or speak for 10 seconds."
        case .tooQuiet: return "The signal is too quiet to judge."
        }
    }
}

/// Listens to the microphone (or a USB audio interface), draws the spectrum, spots feedback and suggests EQ.
final class Analyzer: ObservableObject {
    static let N = 8192
    static let xs: [Double] = (0..<200).map { 20 * pow(1000, Double($0) / 199) }

    @Published var spectrum: [Float] = []        // now, on the 200-point grid
    @Published var avg: [Float] = []             // averaged, same grid
    @Published var bars: [Band] = []             // 1/3 octave
    @Published var ring: [RingHit] = []          // ringing right now
    @Published var ringLog: [RingLogEntry] = []  // everything that rang this session
    @Published var listening = false
    @Published var error: String?
    @Published var ringOut = false {
        didSet {
            ringDB = ringOut ? 14 : 22
            track = [:]
        }
    }

    var demo = false
    var demoRingGate: (() -> Bool)?              // demo only: false once a cut covers the fake ringing
    var frozen = false
    var inputChannel = 0
    var onFrame: (([Float]) -> Void)?            // gets every new spectrum (in dB, one value per FFT bin); the room check uses it

    private(set) var avgDB: [Float]?
    private(set) var rate: Double = 48000
    private var outputPlayer: PinkPlayer?
    private let engine = AVAudioEngine()
    private let lock = NSLock()
    private var buffer = [Float](repeating: 0, count: Analyzer.N)
    private let window: [Float]
    private let fftSetup: FFTSetup
    private var track: [Int: Int] = [:]
    private var log: [Int: RingLogEntry] = [:]
    private var ringDB: Float = 22
    private let ringHits = 6
    private var timer: Timer?

    init() {
        let n = Analyzer.N
        var w = [Float](repeating: 0, count: n)
        for i in 0..<n {
            w[i] = 0.5 - 0.5 * cosf(2 * Float.pi * Float(i) / Float(n - 1))
        }
        window = w
        fftSetup = vDSP_create_fftsetup(13, FFTRadix(kFFTRadix2))!
    }

    deinit {
        vDSP_destroy_fftsetup(fftSetup)
    }

    // MARK: Start and stop

    /// Starts listening. With a player, the engine also plays its sound (pink noise or a beep) while it listens.
    func start(player: PinkPlayer? = nil) {
        error = nil
        if demo {
            listening = true
            beginTimer()
            return
        }
        AVAudioSession.sharedInstance().requestRecordPermission { [weak self] granted in
            DispatchQueue.main.async {
                guard let self = self else { return }
                if granted {
                    self.startEngine(player: player)
                } else {
                    self.error = "Microphone access is off. Turn it on in Settings, then Sound Check."
                }
            }
        }
    }

    private func startEngine(player: PinkPlayer?) {
        do {
            let session = AVAudioSession.sharedInstance()
            if player == nil {
                try session.setCategory(.record, mode: .measurement, options: [])
            } else {
                try session.setCategory(.playAndRecord, mode: .measurement, options: [.defaultToSpeaker])
            }
            try session.setActive(true)
            let input = engine.inputNode
            let format = input.inputFormat(forBus: 0)
            rate = format.sampleRate
            input.removeTap(onBus: 0)
            input.installTap(onBus: 0, bufferSize: 2048, format: format) { [weak self] buf, _ in
                self?.take(buf)
            }
            if let p = player {
                p.attach(to: engine)
                outputPlayer = p
            }
            engine.prepare()
            try engine.start()
            listening = true
            beginTimer()
        } catch {
            self.error = "Could not start the microphone: \(error.localizedDescription)"
        }
    }

    func stop() {
        timer?.invalidate()
        timer = nil
        if !demo {
            engine.inputNode.removeTap(onBus: 0)
            engine.stop()
            if let p = outputPlayer {
                p.detach(from: engine)
                outputPlayer = nil
            }
        }
        listening = false
    }

    private func beginTimer() {
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in
            self?.analyse()
        }
    }

    /// Runs on the audio thread: keep the newest 8192 samples.
    private func take(_ buf: AVAudioPCMBuffer) {
        guard let data = buf.floatChannelData else { return }
        let n = Int(buf.frameLength)
        let c = min(inputChannel, Int(buf.format.channelCount) - 1)
        let p = data[max(0, c)]
        let size = Analyzer.N
        lock.lock()
        if n >= size {
            buffer = Array(UnsafeBufferPointer(start: p + (n - size), count: size))
        } else {
            buffer.removeFirst(n)
            buffer.append(contentsOf: UnsafeBufferPointer(start: p, count: n))
        }
        lock.unlock()
    }

    func resetAverage() {
        avgDB = nil
        track = [:]
    }

    // MARK: Analysis

    private func analyse() {
        if frozen { return }
        let db: [Float]
        if demo {
            db = demoSpectrum()
        } else {
            lock.lock()
            let x = buffer
            lock.unlock()
            db = spectrumDB(x)
        }

        if let a = avgDB, a.count == db.count {
            var out = a
            for i in 0..<db.count { out[i] = 0.92 * a[i] + 0.08 * db[i] }
            avgDB = out
        } else {
            avgDB = db
        }

        onFrame?(db)
        detectRing(db)
        publish(db)
    }

    private func spectrumDB(_ x: [Float]) -> [Float] {
        let n = Analyzer.N
        let half = n / 2
        var windowed = [Float](repeating: 0, count: n)
        vDSP_vmul(x, 1, window, 1, &windowed, 1, vDSP_Length(n))

        var real = [Float](repeating: 0, count: half)
        var imag = [Float](repeating: 0, count: half)
        var out = [Float](repeating: -180, count: half + 1)
        let setup = fftSetup
        let scale = Float(n) / 2     // vDSP returns twice numpy's rfft; this matches the dB scale of the Mac app

        real.withUnsafeMutableBufferPointer { rp in
            imag.withUnsafeMutableBufferPointer { ip in
                var split = DSPSplitComplex(realp: rp.baseAddress!, imagp: ip.baseAddress!)
                windowed.withUnsafeBufferPointer { wp in
                    wp.baseAddress!.withMemoryRebound(to: DSPComplex.self, capacity: half) { cp in
                        vDSP_ctoz(cp, 2, &split, 1, vDSP_Length(half))
                    }
                }
                vDSP_fft_zrip(setup, &split, 1, 13, FFTDirection(kFFTDirection_Forward))
                for k in 1..<half {
                    let m = (rp[k] * rp[k] + ip[k] * ip[k]).squareRoot()
                    out[k] = 20 * log10f(m / scale + 1e-9)
                }
                out[0] = 20 * log10f(abs(rp[0]) / scale + 1e-9)
                out[half] = 20 * log10f(abs(ip[0]) / scale + 1e-9)
            }
        }
        return out
    }

    private func detectRing(_ db: [Float]) {
        let binHz = rate / Double(Analyzer.N)
        let hi = min(db.count - 14, Int(12000.0 / binHz))
        var fresh: [Int: Int] = [:]

        if hi > 14 {
            for i in 12..<hi {
                let v = db[i]
                if v < -55 || v < db[i - 1] || v <= db[i + 1] { continue }
                var around = Array(db[(i - 12)..<(i - 3)])
                around.append(contentsOf: db[(i + 4)...(i + 12)])
                if v - medianOf(around) < ringDB { continue }
                // Ringing has no strong second harmonic, unlike most voices and instruments.
                if 2 * i + 2 < db.count {
                    let h = db[(2 * i - 2)...(2 * i + 2)].max() ?? -200
                    if h > v - 20 { continue }
                }
                var old = 0
                for k in (i - 1)...(i + 1) {
                    if let t = track[k] { old = t; break }
                }
                fresh[i] = old + 1
            }
        }
        track = fresh

        var hits: [(Int, Float)] = []
        for (i, n) in fresh where n >= ringHits { hits.append((i, db[i])) }
        hits.sort { $0.1 > $1.1 }

        var now: [RingHit] = []
        for h in hits.prefix(3) {
            let f = Int((Double(h.0) * binHz).rounded())
            now.append(RingHit(f: f, db: Int(h.1.rounded())))
            let key = Int((6 * log2(Double(f) / 20)).rounded())
            if var e = log[key] {
                e.n += 1
                e.f = f
                e.db = max(e.db, Int(h.1.rounded()))
                log[key] = e
            } else {
                log[key] = RingLogEntry(id: key, f: f, n: 1, db: Int(h.1.rounded()), first: Date())
            }
        }
        ring = now
        ringLog = Array(log.values.sorted { $0.first < $1.first }.prefix(12))
    }

    private func valueAt(_ a: [Float], _ f: Double) -> Float {
        let binHz = rate / Double(Analyzer.N)
        let p = f / binHz
        let i = max(0, min(a.count - 2, Int(p)))
        let t = Float(p - Double(i))
        return a[i] * (1 - t) + a[i + 1] * t
    }

    private func publish(_ db: [Float]) {
        spectrum = Analyzer.xs.map { valueAt(db, $0) }
        if let a = avgDB {
            avg = Analyzer.xs.map { valueAt(a, $0) }
            bars = thirdOctave(a)
        }
    }

    private func thirdOctave(_ a: [Float]) -> [Band] {
        let binHz = rate / Double(Analyzer.N)
        var out: [Band] = []
        for (idx, k) in (-14...12).enumerated() {
            let c = 1000 * pow(2.0, Double(k) / 3)
            let lo = c / pow(2.0, 1.0 / 6)
            let hi = c * pow(2.0, 1.0 / 6)
            var i0 = Int((lo / binHz).rounded(.up))
            var i1 = min(Int((hi / binHz).rounded(.up)), a.count)
            if i1 <= i0 {
                i0 = min(a.count - 1, Int((c / binHz).rounded()))
                i1 = i0 + 1
            }
            var s: Float = 0
            for i in i0..<i1 { s += powf(10, a[i] / 10) }
            out.append(Band(id: idx, f: c, db: 10 * log10f(s / Float(i1 - i0))))
        }
        return out
    }

    // MARK: Target, preview and advice

    func targetCurve(_ inst: Instrument) -> [Float] {
        guard avg.count == Analyzer.xs.count else { return [] }
        let pts = inst.target
        var shape: [Double] = []
        for f in Analyzer.xs { shape.append(interpTarget(f, pts) - 3 * log2(f / 1000)) }
        var diffs: [Double] = []
        for i in 0..<Analyzer.xs.count where Analyzer.xs[i] >= 100 && Analyzer.xs[i] <= 10000 {
            diffs.append(Double(avg[i]) - shape[i])
        }
        let off = medianOf(diffs)
        return shape.map { Float($0 + off) }
    }

    func previewCurve(_ list: [Suggestion]) -> [Float] {
        var total = [Float](repeating: 0, count: Analyzer.xs.count)
        for s in list.prefix(8) {
            let part: [Double]
            if s.kind == .highPass {
                part = biquadResponse(kind: 0, f: Double(s.f), gain: 0, q: 0.707, at: Analyzer.xs)
            } else {
                part = biquadResponse(kind: 2, f: Double(s.f), gain: s.g, q: s.q, at: Analyzer.xs)
            }
            for i in 0..<total.count { total[i] += Float(part[i]) }
        }
        return total
    }

    /// Compare the averaged spectrum with the target shape: up to 3 cuts, 2 boosts and a low-cut tip.
    func advise(_ inst: Instrument) throws -> [Suggestion] {
        guard let a = avgDB, listening else { throw AnalyzerError.notListening }
        let binHz = rate / Double(Analyzer.N)
        let power: [Float] = a.map { powf(10, $0 / 10) }

        var centres: [Double] = []
        for i in 0...40 { centres.append(100 * pow(2.0, Double(i) / 6)) }

        var level: [Float] = []
        for c in centres {
            let lo = c / 1.12, hi = c * 1.12
            var s: Float = 0
            var n = 0
            for k in 0..<power.count {
                let f = Double(k) * binHz
                if f >= lo && f < hi { s += power[k]; n += 1 }
            }
            level.append(n > 0 ? 10 * log10f(s / Float(n)) : -120)
        }
        if (level.max() ?? -200) < -75 { throw AnalyzerError.tooQuiet }

        let pts = inst.target
        var excess: [Double] = []
        for (i, c) in centres.enumerated() {
            let want = interpTarget(c, pts)
            excess.append(Double(level[i]) + 3 * log2(c / 1000) - want)   // pink-noise corrected
        }
        let md = medianOf(excess)
        excess = excess.map { $0 - md }

        var out: [Suggestion] = []

        var ex = excess
        for _ in 0..<3 {
            guard let top = ex.max(), let i = ex.firstIndex(of: top) else { break }
            if top < 3 { break }
            let f = Int(centres[i].rounded())
            let depth = -((min(6, top * 0.6) * 10).rounded() / 10)
            out.append(Suggestion(f: f, g: depth, q: 2, kind: .cut,
                                  why: "About \(Int(top.rounded())) dB more energy than expected around \(f) Hz. That usually sounds like \(zoneText(tooMuchZones, Double(f)))."))
            for j in max(0, i - 5)...min(40, i + 5) { ex[j] = 0 }
        }

        var lack = excess.map { -$0 }
        for (i, c) in centres.enumerated() where c < 120 || c > 8000 { lack[i] = 0 }
        for _ in 0..<2 {
            guard let top = lack.max(), let i = lack.firstIndex(of: top) else { break }
            if top < 4 { break }
            let f = Int(centres[i].rounded())
            let lift = (min(4, top * 0.4) * 10).rounded() / 10
            out.append(Suggestion(f: f, g: lift, q: 1.5, kind: .boost,
                                  why: "About \(Int(top.rounded())) dB less energy than expected around \(f) Hz. The sound may feel \(zoneText(tooLittleZones, Double(f)))."))
            for j in max(0, i - 5)...min(40, i + 5) { lack[j] = 0 }
        }

        if let hp = inst.highPass {
            var low: Float = 0, mid: Float = 0
            for k in 0..<power.count {
                let f = Double(k) * binHz
                if f >= 25 && f < hp * 0.7 { low += power[k] }
                if f >= 250 && f < 1000 { mid += power[k] }
            }
            let ratio = 10 * log10f(low / max(mid, 1e-12) + 1e-12)
            if ratio > -25 {
                out.append(Suggestion(f: Int(hp), g: 0, q: 0.7, kind: .highPass,
                                      why: "There is a lot of energy below \(Int(hp)) Hz (\(Int(ratio.rounded())) dB compared with the mids). That is usually rumble or handling noise."))
            }
        }
        return out
    }

    // MARK: Demo signal

    static func demoShape(_ f: Double) -> Double {
        func bump(_ c: Double, _ w: Double, _ h: Double) -> Double {
            let d = log2(f / c) / w
            return h * exp(-d * d)
        }
        var lv = -52 - 3 * log2(max(f, 300) / 300)
        if f < 150 { lv -= 7 * log2(150 / f) }
        if f > 4000 { lv -= 4 * log2(f / 4000) }
        return lv + bump(250, 0.45, 9) + bump(3200, 0.35, 7) + bump(55, 0.5, 16)
    }

    private func demoSpectrum() -> [Float] {
        let binHz = rate / Double(Analyzer.N)
        let count = Analyzer.N / 2 + 1
        var out = [Float](repeating: -90, count: count)
        for k in 1..<count {
            out[k] = Float(Analyzer.demoShape(Double(k) * binHz) + Double.random(in: -2.5...2.5))
        }
        if demoRingGate?() ?? true {
            let i = Int((2480 / binHz).rounded())
            out[i] += 50
            out[i - 1] += 14
            out[i + 1] += 14
        }
        return out
    }
}
