import Foundation
import Network
import Combine

enum MixerError: LocalizedError {
    case listenOnly
    case stillReading
    case noFreeBand
    case nothingToUndo
    case noCuts
    case runGainCheckFirst
    case wrongModel(String)

    var errorDescription: String? {
        switch self {
        case .listenOnly: return "Turn on Allow changes in the More tab first. Until then this app only reads from the mixer."
        case .stillReading: return "Still reading this channel's EQ from the mixer. Try again in a second."
        case .noFreeBand: return "No free EQ band. Flatten one on the mixer first."
        case .nothingToUndo: return "Nothing to undo."
        case .noCuts: return "Only cuts can be applied from here. Set boosts and the low cut yourself on the mixer."
        case .runGainCheckFirst: return "Run the gain check first."
        case .wrongModel(let m): return "That sound was saved on a \(m). It can only be loaded on the same model."
        }
    }
}

/// Talks to an X Air mixer (XR12, XR16, XR18, X18, MR12, MR18) over UDP on port 10024, or fakes one in demo mode.
final class MixerClient: ObservableObject {
    let model: MixerModel
    let host: String
    let demo: Bool
    let strips: [Strip]

    @Published var answering = false
    @Published var allowChanges = false
    @Published var tick = 0                       // bumps four times a second so screens refresh
    @Published var meters: [Float?] = []

    private var connection: NWConnection?
    let lock = NSLock()
    var state: [String: OSCValue] = [:]
    private var lastRx = Date.distantPast
    private var timers: [Timer] = []
    var history: [[(String, OSCValue?)]] = []
    let sendQueue = DispatchQueue(label: "soundcheck.mixer.send")

    init(model: MixerModel, host: String, demo: Bool) {
        self.model = model
        self.host = host
        self.demo = demo
        self.strips = model.strips
    }

    // MARK: Connecting

    func connect() {
        if demo {
            seedDemo()
            answering = true
        } else {
            let c = NWConnection(host: NWEndpoint.Host(host), port: 10024, using: .udp)
            connection = c
            c.start(queue: .global())
            receiveLoop()
            send("/xinfo", [])
            send("/xremote", [])
            queryAll()
        }
        addTimer(0.25, repeats: true) { [weak self] in self?.refresh() }
        if !demo {
            addTimer(8, repeats: true) { [weak self] in self?.send("/xremote", []) }
            addTimer(3, repeats: true) { [weak self] in self?.send("/meters", [.string("/meters/1")]) }
            send("/meters", [.string("/meters/1")])
        }
    }

    func disconnect() {
        for t in timers { t.invalidate() }
        timers = []
        connection?.cancel()
        connection = nil
    }

    private func addTimer(_ every: TimeInterval, repeats: Bool, _ block: @escaping () -> Void) {
        let t = Timer.scheduledTimer(withTimeInterval: every, repeats: repeats) { _ in block() }
        timers.append(t)
    }

    private func receiveLoop() {
        connection?.receiveMessage { [weak self] data, _, _, error in
            guard let self = self else { return }
            if let d = data, let msg = oscDecode(d) {
                self.lock.lock()
                if let first = msg.1.first { self.state[msg.0] = first }
                self.lastRx = Date()
                self.lock.unlock()
            }
            if error == nil {
                self.receiveLoop()
            } else {
                DispatchQueue.global().asyncAfter(deadline: .now() + 0.3) { self.receiveLoop() }
            }
        }
    }

    private func refresh() {
        lock.lock()
        let ago = Date().timeIntervalSince(lastRx)
        lock.unlock()
        let ok = demo || ago < 8
        if answering != ok { answering = ok }
        meters = readMeters()
        tick += 1
    }

    // MARK: Sending

    func send(_ address: String, _ args: [OSCValue]) {
        guard !demo, let c = connection else { return }
        c.send(content: oscEncode(address, args), completion: .contentProcessed { _ in })
    }

    func params(_ s: Strip) -> [String] {
        var keys = ["\(s.base)/mix/fader", "\(s.base)/mix/on", "\(s.base)/config/name", "\(s.base)/eq/on"]
        for b in 1...s.bands {
            for k in ["type", "f", "g", "q"] { keys.append("\(s.base)/eq/\(b)/\(k)") }
        }
        return keys
    }

    private func queryAll() {
        let list = strips
        sendQueue.async { [weak self] in
            guard let self = self else { return }
            for s in list {
                for a in self.params(s) {
                    self.send(a, [])
                    usleep(4000)
                }
            }
        }
    }

    func requery(_ s: Strip) {
        sendQueue.async { [weak self] in
            guard let self = self else { return }
            for a in self.params(s) {
                self.send(a, [])
                usleep(4000)
            }
        }
    }

    // MARK: Reading

    func value(_ a: String) -> OSCValue? {
        lock.lock()
        defer { lock.unlock() }
        return state[a]
    }

    func float(_ a: String) -> Float? { value(a)?.asFloat }
    func int(_ a: String) -> Int? { value(a)?.asInt }

    func displayName(_ s: Strip) -> String {
        if let n = value("\(s.base)/config/name")?.asString, !n.isEmpty { return n }
        return s.title
    }

    func fader(_ s: Strip) -> Float { float("\(s.base)/mix/fader") ?? 0 }
    func isOn(_ s: Strip) -> Bool { (int("\(s.base)/mix/on") ?? 1) != 0 }

    func eqBands(_ s: Strip) -> [EQBand] {
        var out: [EQBand] = []
        for b in 1...s.bands {
            let p = "\(s.base)/eq/\(b)"
            out.append(EQBand(kind: int(p + "/type") ?? 2,
                              f: xToF(float(p + "/f") ?? 0.5),
                              g: xToGain(float(p + "/g") ?? 0.5),
                              q: xToQ(float(p + "/q") ?? 0.5)))
        }
        return out
    }

    func eqCurve(_ s: Strip) -> [Float] {
        if (int("\(s.base)/eq/on") ?? 1) == 0 { return [Float](repeating: 0, count: Analyzer.xs.count) }
        return combinedCurve(eqBands(s), at: Analyzer.xs)
    }

    /// True if any strip has a cut near this frequency (used to switch off the demo's fake ringing).
    func hasCutNear(_ f: Double) -> Bool {
        for s in strips {
            for b in eqBands(s) where b.kind == 2 && b.g < -1 && abs(log2(b.f / f)) < 0.17 { return true }
        }
        return false
    }

    private func readMeters() -> [Float?] {
        if demo {
            let t = Date().timeIntervalSince1970
            return (0..<model.channels).map { i -> Float? in
                if i == 2 { return Float(min(0, -3 + 4 * sin(t * 1.3))) }
                if i < 8 { return Float(-28 + 10 * sin(t * (1 + Double(i) * 0.3) + Double(i))) }
                return nil
            }
        }
        guard let blob = value("/meters/1")?.asBlob else { return [] }
        let bytes = [UInt8](blob)
        var out: [Float?] = []
        for i in 0..<model.channels {
            let o = 4 + 2 * i
            if o + 2 > bytes.count { out.append(nil); continue }
            let raw = Int16(bitPattern: UInt16(bytes[o]) | (UInt16(bytes[o + 1]) << 8))
            let db = Float(raw) / 256
            out.append(db > -127 ? db : nil)
        }
        return out
    }

    // MARK: Writing (only ever with Allow changes on)

    func write(_ a: String, _ v: OSCValue) {
        lock.lock()
        state[a] = v
        lock.unlock()
        send(a, [v])
    }

    func setFader(_ s: Strip, _ v: Float) {
        guard allowChanges else { return }
        write("\(s.base)/mix/fader", .float(min(1, max(0, v))))
    }

    func setOn(_ s: Strip, _ on: Bool) {
        guard allowChanges else { return }
        write("\(s.base)/mix/on", .int(on ? 1 : 0))
    }

    @discardableResult
    func applyCuts(strip: Strip, cuts: [Suggestion]) throws -> Int {
        guard allowChanges else { throw MixerError.listenOnly }
        let real = cuts.filter { $0.kind == .cut }
        if real.isEmpty { throw MixerError.noCuts }

        if !demo {
            var missing = false
            for b in 1...strip.bands {
                for k in ["type", "f", "g", "q"] where value("\(strip.base)/eq/\(b)/\(k)") == nil { missing = true }
            }
            if missing {
                requery(strip)
                throw MixerError.stillReading
            }
        }

        var undo: [(String, OSCValue?)] = []
        var used = Set<Int>()

        func put(_ a: String, _ v: OSCValue) {
            undo.append((a, value(a)))
            write(a, v)
        }

        for c in real {
            let f = Double(c.f)
            var depth = max(-9.0, min(0.0, c.g))
            var choice: Int? = nil

            // Reuse a band already cutting near this frequency, else take a flat one.
            for b in stride(from: strip.bands, through: 1, by: -1) {
                let p = "\(strip.base)/eq/\(b)"
                let gain = xToGain(float(p + "/g") ?? 0.5)
                let fb = xToF(float(p + "/f") ?? 0.5)
                let near = abs(log2(fb / f)) < 0.17
                if !used.contains(b) && near && gain < -0.5 && (int(p + "/type") ?? 2) == 2 {
                    choice = b
                    depth = max(-12.0, gain + depth / 2)
                    break
                }
            }
            if choice == nil {
                for b in stride(from: strip.bands, through: 1, by: -1) {
                    let p = "\(strip.base)/eq/\(b)"
                    let flat = abs((float(p + "/g") ?? 0.5) - 0.5) < 0.02
                    let kind = int(p + "/type") ?? 2
                    if !used.contains(b) && flat && kind != 0 && kind != 5 {
                        choice = b
                        break
                    }
                }
            }
            guard let band = choice else { break }
            used.insert(band)
            let p = "\(strip.base)/eq/\(band)"
            put(p + "/type", .int(2))
            put(p + "/f", .float(fToX(f)))
            put(p + "/g", .float(gainToX(depth)))
            put(p + "/q", .float(qToX(c.q)))
        }

        if used.isEmpty { throw MixerError.noFreeBand }
        put("\(strip.base)/eq/on", .int(1))
        history.append(undo)
        return used.count
    }

    /// Writes many settings. The new values show at once on screen; the mixer gets them a few milliseconds apart
    /// so it does not drop any.
    func writeMany(_ list: [(String, OSCValue)]) {
        lock.lock()
        for item in list { state[item.0] = item.1 }
        lock.unlock()
        if demo { return }
        sendQueue.async { [weak self] in
            guard let self = self else { return }
            for item in list {
                self.send(item.0, [item.1])
                usleep(4000)
            }
        }
    }

    func undo() throws {
        guard allowChanges else { throw MixerError.listenOnly }
        guard let last = history.popLast() else { throw MixerError.nothingToUndo }
        var back: [(String, OSCValue)] = []
        for item in last.reversed() {
            if let v = item.1 {
                back.append((item.0, v))
            } else if demo {
                lock.lock()
                state.removeValue(forKey: item.0)
                lock.unlock()
            }
        }
        writeMany(back)
    }

    // MARK: Demo data

    private func seedDemo() {
        let names = ["Lead Vox", "Kick", "Snare", "Bass", "Guitar", "Keys", "Backing", "Overhead"]
        lock.lock()
        for s in strips {
            state["\(s.base)/mix/fader"] = .float(0.75)
            state["\(s.base)/mix/on"] = .int(1)
            state["\(s.base)/eq/on"] = .int(1)
            for b in 1...s.bands {
                let p = "\(s.base)/eq/\(b)"
                state[p + "/type"] = .int(2)
                state[p + "/f"] = .float(fToX(632))
                state[p + "/g"] = .float(0.5)
                state[p + "/q"] = .float(qToX(2))
            }
        }
        for (i, n) in names.enumerated() {
            state["/ch/\(String(format: "%02d", i + 1))/config/name"] = .string(n)
        }
        state["/ch/01/eq/1/type"] = .int(0)
        state["/ch/01/eq/1/f"] = .float(fToX(100))
        state["/ch/01/eq/2/f"] = .float(fToX(250))
        state["/ch/01/eq/2/g"] = .float(gainToX(-4))
        // Compressor, gate, low cut and preamp gain, so the new checks have something to read in the demo.
        state["/ch/01/dyn/on"] = .int(1)
        state["/ch/01/dyn/thr"] = .float(Float(60 - 18) / 60)
        state["/ch/01/dyn/ratio"] = .int(5)
        state["/ch/01/gate/on"] = .int(1)
        state["/ch/01/gate/thr"] = .float(Float(80 - 65) / 80)
        state["/ch/01/gate/range"] = .float(Float(45 - 3) / 57)
        state["/ch/01/preamp/hpon"] = .int(0)
        state["/ch/01/preamp/hpf"] = .float(0.3)
        for n in 1...model.mics {
            state[String(format: "/headamp/%02d/gain", n)] = .float(Float(32) / 72)
        }
        lock.unlock()
    }
}
