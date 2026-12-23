import Foundation

// The checks that need the mixer: auto gain, compressor / gate / low cut, noise floor, saved sounds.
// The sums and the wording are in Checks.swift and SavedSounds.swift. This file only reads from and writes to the mixer.
// Reading is always allowed. Writing needs Allow changes, and every write can be undone.

extension MixerClient {
    // MARK: Which settings belong to a channel

    func channelNumber(_ s: Strip) -> Int? {
        if !s.id.hasPrefix("ch") { return nil }
        return Int(s.id.dropFirst(2))
    }

    func headampAddress(_ s: Strip) -> String? {
        return headampKey(for: s, model: model)
    }

    func dynKeys(_ s: Strip) -> [String] {
        return dynKeyList(base: s.base, isChannel: s.id.hasPrefix("ch"))
    }

    /// Every setting a saved sound keeps.
    func allSoundKeys() -> [String] {
        var out: [String] = []
        for s in strips {
            out.append(contentsOf: params(s))
            out.append(contentsOf: dynKeys(s))
        }
        for n in 1...model.mics {
            out.append(String(format: "/headamp/%02d/gain", n))
        }
        return out
    }

    // MARK: Meters

    func requestMeters() {
        send("/meters", [.string("/meters/1")])
    }

    /// The newest input level of a channel in dBFS, straight from the mixer's meter message.
    func meterDB(channel ch: Int) -> Double? {
        if ch < 1 { return nil }
        guard let blob = value("/meters/1")?.asBlob else { return nil }
        let bytes = [UInt8](blob)
        let o = 4 + 2 * (ch - 1)
        if o + 2 > bytes.count { return nil }
        let raw = Int16(bitPattern: UInt16(bytes[o]) | (UInt16(bytes[o + 1]) << 8))
        return Double(raw) / 256
    }

    private func forgetMeters() {
        lock.lock()
        state.removeValue(forKey: "/meters/1")
        lock.unlock()
    }

    // MARK: Auto gain

    /// Watches the channel's input meter for 8 seconds and suggests a gain that puts the loudest peak at -12 dBFS.
    /// Only reads. Nothing is changed on the mixer.
    func gainCheck(strip: Strip,
                   progress: @escaping (Double) -> Void,
                   done: @escaping (Result<GainSuggestion, Error>) -> Void) {
        guard let ch = channelNumber(strip), ch <= model.mics, let addr = headampAddress(strip) else {
            done(.failure(CheckProblem.notAMic))
            return
        }

        if demo {
            // The demo singer gets louder as the gain goes up.
            let nowDB = GainMath.db(fromX: Double(float(addr) ?? Float(32.0 / 72.0)))
            let peak = -18.0 + (nowDB - 20.0)
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                progress(1)
                let r = Result<GainSuggestion, Error> { try gainSuggestion(peak: peak, now: nowDB) }
                done(r)
            }
            return
        }

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            self.send(addr, [])
            self.forgetMeters()
            var peak = -128.0
            for i in 0..<160 {
                if i % 100 == 0 { self.requestMeters() }
                Thread.sleep(forTimeInterval: 0.05)
                if let p = self.meterDB(channel: ch) { peak = max(peak, p) }
                if i % 8 == 7 {
                    let fraction = Double(i + 1) / 160.0
                    DispatchQueue.main.async { progress(fraction) }
                }
            }
            var result: Result<GainSuggestion, Error> = .failure(CheckProblem.noReading)
            if let x = self.float(addr) {
                let nowDB = GainMath.db(fromX: Double(x))
                result = Result<GainSuggestion, Error> { try gainSuggestion(peak: peak, now: nowDB) }
            }
            DispatchQueue.main.async { done(result) }
        }
    }

    /// Sets the preamp gain. Needs Allow changes. Never more than 6 dB up at once. Can be undone.
    func setGain(strip: Strip, gainDB: Double) throws -> Double {
        guard allowChanges else { throw MixerError.listenOnly }
        guard let addr = headampAddress(strip), let oldX = float(addr) else { throw MixerError.runGainCheckFirst }
        let now = GainMath.db(fromX: Double(oldX))
        let limited = GainMath.limited(wanted: gainDB, now: now)
        var undo: [(String, OSCValue?)] = []
        undo.append((addr, value(addr)))
        write(addr, .float(Float(GainMath.x(fromDB: limited))))
        history.append(undo)
        return round1(limited)
    }

    // MARK: Compressor, gate, low cut, EQ boosts

    func inspectInput(_ s: Strip) -> InspectInput {
        var i = InspectInput()
        i.isChannel = s.id.hasPrefix("ch")
        let b = s.base
        if i.isChannel {
            if let on = int(b + "/preamp/hpon") { i.lowCutOn = (on != 0) }
            if let x = float(b + "/preamp/hpf") { i.lowCutX = Double(x) }
            if let on = int(b + "/dyn/on") { i.compOn = (on != 0) }
            i.compThrX = Double(float(b + "/dyn/thr") ?? 0)
            i.compRatioIndex = int(b + "/dyn/ratio") ?? 3
            if let on = int(b + "/gate/on") { i.gateOn = (on != 0) }
            i.gateThrX = Double(float(b + "/gate/thr") ?? 0)
            i.gateRangeX = Double(float(b + "/gate/range") ?? 0)
        }
        i.eqOn = (int(b + "/eq/on") ?? 1) != 0
        for band in 1...s.bands {
            let p = b + "/eq/" + String(band)
            i.bandKinds.append(int(p + "/type") ?? 2)
            i.bandGainX.append(Double(float(p + "/g") ?? 0.5))
        }
        return i
    }

    /// Asks the mixer for this channel's settings, waits a moment, then says what stands out.
    func inspect(strip: Strip, hint: Double?, done: @escaping ([CheckLine]) -> Void) {
        let keys = params(strip) + dynKeys(strip)
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            if !self.demo {
                for k in keys {
                    self.send(k, [])
                    usleep(4000)
                }
                Thread.sleep(forTimeInterval: 0.8)
            }
            let lines = inspectLines(self.inspectInput(strip), hint: hint)
            DispatchQueue.main.async { done(lines) }
        }
    }

    // MARK: Noise floor

    /// Reads the channel's input level for 5 seconds. Nothing should be playing. Only reads.
    func noiseReadings(strip: Strip,
                       progress: @escaping (Double) -> Void,
                       done: @escaping (Result<[Double], Error>) -> Void) {
        guard let ch = channelNumber(strip) else {
            done(.failure(CheckProblem.noMeter))
            return
        }

        if demo {
            var fake = [Double](repeating: -78.0, count: 10)
            fake.append(-71.0)
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                progress(1)
                done(.success(fake))
            }
            return
        }

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            self.forgetMeters()
            var vals: [Double] = []
            for i in 0..<100 {
                if i % 60 == 0 { self.requestMeters() }
                Thread.sleep(forTimeInterval: 0.05)
                if let p = self.meterDB(channel: ch) { vals.append(p) }
                if i % 5 == 4 {
                    let fraction = Double(i + 1) / 100.0
                    DispatchQueue.main.async { progress(fraction) }
                }
            }
            DispatchQueue.main.async { done(.success(vals)) }
        }
    }

    // MARK: Saved sounds

    /// Reads every setting a saved sound keeps. Asks twice, so a few lost messages do not matter.
    func snapshot(done: @escaping ([String: SavedValue], Int) -> Void) {
        let keys = allSoundKeys()
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            if !self.demo {
                for round in 0..<2 {
                    for k in keys {
                        if round == 1 && self.value(k) != nil { continue }
                        self.send(k, [])
                        usleep(4000)
                    }
                    Thread.sleep(forTimeInterval: round == 0 ? 0.8 : 0.5)
                }
            }
            var out: [String: SavedValue] = [:]
            var missing = 0
            for k in keys {
                if let v = self.value(k), let sv = savedValue(from: v) {
                    out[k] = sv
                } else {
                    missing += 1
                }
            }
            DispatchQueue.main.async { done(out, missing) }
        }
    }

    /// Puts a saved sound back on the mixer. Needs Allow changes. Faders, mutes and preamp gains only if asked for.
    /// Everything it changes can be undone in one go.
    func applySound(_ sound: SavedSound, only: Strip?, faders: Bool, gains: Bool) throws -> Int {
        guard allowChanges else { throw MixerError.listenOnly }
        if sound.model != model.rawValue { throw MixerError.wrongModel(sound.model) }
        let allowed = Set(allSoundKeys())
        var ownGain: String? = nil
        if let o = only { ownGain = headampKey(for: o, model: model) }

        var list: [(String, OSCValue)] = []
        var undo: [(String, OSCValue?)] = []
        for a in sound.mixer.keys.sorted() {
            guard let sv = sound.mixer[a] else { continue }
            if !allowed.contains(a) { continue }
            if let o = only {
                let mine = a.hasPrefix(o.base + "/") || (ownGain != nil && a == ownGain!)
                if !mine { continue }
            }
            if a.hasPrefix("/headamp/") && !gains { continue }
            if !faders && a.contains("/mix/") { continue }
            undo.append((a, value(a)))
            list.append((a, oscValue(from: sv)))
        }
        if list.isEmpty { return 0 }
        history.append(undo)
        writeMany(list)
        return list.count
    }
}
