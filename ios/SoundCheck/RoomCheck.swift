import SwiftUI
import AVFoundation

/// The room check (pink noise out, microphone in, 30 seconds), plain pink noise, and the speaker beep.
/// Safety, same as the Mac app: never louder than -15 dB, a 3 second fade-in, and pink noise stops by itself after 10 minutes.
final class RoomCheck: ObservableObject {
    enum Phase {
        case idle
        case starting
        case running
        case done
    }

    private enum Kind {
        case room
        case pink
        case beep
    }

    static let fadeSeconds = 3
    static let measureSeconds = 30
    static let pinkAutoStopSeconds = 600.0

    @Published var phase: Phase = .idle
    @Published var secondsLeft = 0
    @Published var level: Double = -35
    @Published var result: RoomResult?
    @Published var message = ""
    @Published var pinkOn = false
    @Published var beeping = false
    @Published var outputName = ""
    @Published var preparing = false      // pink noise or the beep is being made and the audio is starting (no sound yet)

    private var player: PinkPlayer?
    private var ticker: Timer?
    private var runStart = Date()
    private var power: [Double] = []
    private var frameCount = 0
    private var job = 0          // goes up on every start and stop, so a late timer knows it is out of date

    var busy: Bool { phase == .starting || phase == .running || pinkOn || beeping || preparing }

    /// True while sound is actually coming out (not just getting ready).
    var playing: Bool { phase == .running || pinkOn || beeping }

    // MARK: Level

    func levelChanged() {
        level = cappedLevelDB(level)
        player?.setLevel(level)
    }

    // MARK: Room check

    func startRoomCheck(analyzer: Analyzer) {
        if busy { return }
        message = ""
        result = nil
        outputName = ""
        job += 1
        let myJob = job
        let total = Double(RoomCheck.fadeSeconds + RoomCheck.measureSeconds)

        if analyzer.demo {
            // The demo plays no sound and makes up a room.
            phase = .running
            runStart = Date()
            secondsLeft = 6
            message = "Demo: no sound is played. Made-up room data."
            startTicker(job: myJob, total: 6, analyzer: analyzer)
            return
        }

        phase = .starting
        message = "Getting ready..."
        analyzer.frozen = false
        if analyzer.listening { analyzer.stop() }
        let lvl = cappedLevelDB(level)
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let p = PinkPlayer(levelDB: lvl, beep: false)
            DispatchQueue.main.async {
                guard let self = self, self.job == myJob else { return }
                self.player = p
                self.power = []
                self.frameCount = 0
                self.begin(player: p, kind: .room, analyzer: analyzer, job: myJob, total: total)
            }
        }
    }

    private func take(_ db: [Float]) {
        if phase != .running { return }
        if Date().timeIntervalSince(runStart) < Double(RoomCheck.fadeSeconds) { return }   // skip the fade-in
        if power.count != db.count {
            power = [Double](repeating: 0, count: db.count)
            frameCount = 0
        }
        for i in 0..<db.count { power[i] += pow(10.0, Double(db[i]) / 10.0) }
        frameCount += 1
    }

    private func startTicker(job myJob: Int, total: Double, analyzer: Analyzer) {
        ticker?.invalidate()
        ticker = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] t in
            guard let self = self, self.job == myJob, self.phase == .running else {
                t.invalidate()
                return
            }
            let elapsed = Date().timeIntervalSince(self.runStart)
            self.secondsLeft = max(0, Int((total - elapsed).rounded(.up)))
            if elapsed >= total {
                t.invalidate()
                self.finish(analyzer: analyzer)
            }
        }
    }

    private func finish(analyzer: Analyzer) {
        if analyzer.demo {
            let d = demoRoomLevels()
            result = roomResult(centres: d.centres, levels: d.levels)
            phase = .done
            secondsLeft = 0
            message = "Demo result. No sound was played."
            return
        }

        analyzer.onFrame = nil
        player?.fadeOut(seconds: 0.3)
        let keep = player
        player = nil
        let n = frameCount
        if n == 0 {
            result = nil
            message = "No sound was measured. Check that the microphone is allowed, then try again."
        } else {
            let avg: [Float] = power.map { Float(10 * log10($0 / Double(n) + 1e-20)) }
            let bands = roomBandLevels(avgDB: avg, binHz: analyzer.rate / Double(Analyzer.N))
            result = roomResult(centres: bands.centres, levels: bands.levels)
            message = "Done."
        }
        phase = .done
        secondsLeft = 0
        let doneJob = job
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
            // Only stop the audio if nothing new has been started in the meantime.
            if let me = self, me.job != doneJob { _ = keep; return }
            analyzer.stop()
            _ = keep      // keeps the sound alive until the audio has stopped
        }
    }

    // MARK: Plain pink noise

    func startPink(analyzer: Analyzer) {
        if busy { return }
        message = ""
        outputName = ""
        job += 1
        let myJob = job

        if analyzer.demo {
            pinkOn = true
            message = "Demo: no sound is played."
            scheduleAutoStop(job: myJob, analyzer: analyzer)
            return
        }

        message = "Getting ready..."
        preparing = true
        analyzer.frozen = false
        if analyzer.listening { analyzer.stop() }
        let lvl = cappedLevelDB(level)
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let p = PinkPlayer(levelDB: lvl, beep: false)
            DispatchQueue.main.async {
                guard let self = self, self.job == myJob else { return }
                self.player = p
                self.begin(player: p, kind: .pink, analyzer: analyzer, job: myJob, total: 0)
            }
        }
    }

    private func scheduleAutoStop(job myJob: Int, analyzer: Analyzer) {
        DispatchQueue.main.asyncAfter(deadline: .now() + RoomCheck.pinkAutoStopSeconds) { [weak self] in
            guard let self = self, self.job == myJob, self.pinkOn else { return }
            self.stop(analyzer: analyzer)
            self.message = "Pink noise stopped by itself after 10 minutes."
        }
    }

    // MARK: Beep

    /// A 1.5 second 1 kHz beep, so you can tell the output works before a room check.
    func beep(analyzer: Analyzer) {
        if busy { return }
        message = ""
        outputName = ""
        job += 1
        let myJob = job

        if analyzer.demo {
            message = "Demo: no sound is played."
            return
        }

        message = "Getting ready..."
        preparing = true
        analyzer.frozen = false
        if analyzer.listening { analyzer.stop() }
        let lvl = cappedLevelDB(level)
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let p = PinkPlayer(levelDB: lvl, beep: true)
            DispatchQueue.main.async {
                guard let self = self, self.job == myJob else { return }
                self.player = p
                self.begin(player: p, kind: .beep, analyzer: analyzer, job: myJob, total: 0)
            }
        }
    }

    // MARK: Starting the audio and stopping it

    private func begin(player p: PinkPlayer, kind: Kind, analyzer: Analyzer, job myJob: Int, total: Double) {
        analyzer.resetAverage()
        if kind == .room {
            analyzer.onFrame = { [weak self] db in self?.take(db) }
        } else {
            analyzer.onFrame = nil
        }
        analyzer.start(player: p)
        var tries = 0
        let t = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self, self.job == myJob else {
                timer.invalidate()
                return
            }
            // The time does not count while iOS is still asking whether the microphone may be used.
            if AVAudioSession.sharedInstance().recordPermission != .undetermined { tries += 1 }
            if analyzer.listening {
                timer.invalidate()
                self.ready(player: p, kind: kind, analyzer: analyzer, job: myJob, total: total)
            } else if let e = analyzer.error {
                timer.invalidate()
                self.fail(e, analyzer: analyzer)
            } else if tries > 80 {
                timer.invalidate()
                self.fail("The audio did not start. Check that Sound Check may use the microphone (Settings, Sound Check).", analyzer: analyzer)
            }
        }
        _ = t
    }

    private func ready(player p: PinkPlayer, kind: Kind, analyzer: Analyzer, job myJob: Int, total: Double) {
        preparing = false
        let names = AVAudioSession.sharedInstance().currentRoute.outputs.map { $0.portName }
        outputName = names.joined(separator: ", ")
        switch kind {
        case .room:
            p.fadeIn(seconds: Double(RoomCheck.fadeSeconds))
            runStart = Date()
            secondsLeft = Int(total)
            phase = .running
            message = "Pink noise is playing. Keep quiet and keep still."
            startTicker(job: myJob, total: total, analyzer: analyzer)
        case .pink:
            p.fadeIn(seconds: Double(RoomCheck.fadeSeconds))
            pinkOn = true
            message = "Pink noise is on. It stops by itself after 10 minutes."
            scheduleAutoStop(job: myJob, analyzer: analyzer)
        case .beep:
            beeping = true
            p.fadeIn(seconds: 0.05)
            message = "Playing a short beep."
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) { p.fadeOut(seconds: 0.1) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { [weak self] in
                guard let self = self, self.job == myJob else { return }
                self.stop(analyzer: analyzer)
                self.message = "The beep played through \(self.outputName). If you did not hear it, check the cable and the output."
            }
        }
    }

    private func fail(_ text: String, analyzer: Analyzer) {
        job += 1
        ticker?.invalidate()
        analyzer.onFrame = nil
        analyzer.stop()
        player = nil
        phase = .idle
        pinkOn = false
        beeping = false
        preparing = false
        secondsLeft = 0
        message = text
    }

    /// Stops whatever is playing (room check, pink noise or beep) with a short fade.
    func stop(analyzer: Analyzer) {
        job += 1
        ticker?.invalidate()
        analyzer.onFrame = nil
        player?.fadeOut(seconds: 0.2)
        let keep = player
        player = nil
        phase = .idle
        pinkOn = false
        beeping = false
        preparing = false
        secondsLeft = 0
        message = "Stopped."
        let stopJob = job
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in
            // Only stop the audio if nothing else has started since.
            if let me = self, me.job != stopJob { _ = keep; return }
            analyzer.stop()
            _ = keep
        }
    }
}
