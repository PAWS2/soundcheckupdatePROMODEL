import Foundation
import AVFoundation

/// Plays pink noise (or a short 1 kHz beep) through whatever the iPhone or iPad is sending sound to
/// (speaker, headphone socket, USB audio interface), quietly and with a slow fade.
/// The level can never be above -15 dB, whatever is asked for (see cappedLevelDB in PinkMaths.swift).
final class PinkPlayer {
    static let loopCount = 262144            // 2^18 samples: about 5.5 seconds of noise that repeats without a click
    static let rate = 48000.0                // the noise is made at 48 kHz; the engine converts if the device runs at 44.1 kHz

    // These live outside Swift's normal memory handling because the audio thread reads them.
    private let loop: UnsafeMutablePointer<Float>
    private let control: UnsafeMutablePointer<Float>
    private let position: UnsafeMutablePointer<Int>
    private var node: AVAudioSourceNode?

    // control[0] gain now (0...1)      control[1] gain it is heading for     control[2] size of the sound for the chosen level
    // control[3] gain step up, per sample   control[4] gain step down, per sample
    // control[5] 1 for the beep, 0 for pink noise    control[6] beep phase    control[7] beep phase step per sample

    /// Makes the sound. Pink noise takes a moment to make, so call this away from the main thread.
    init(levelDB: Double, beep: Bool) {
        let n = PinkPlayer.loopCount
        loop = UnsafeMutablePointer<Float>.allocate(capacity: n)
        control = UnsafeMutablePointer<Float>.allocate(capacity: 8)
        position = UnsafeMutablePointer<Int>.allocate(capacity: 1)
        position.initialize(to: 0)
        control.initialize(repeating: 0, count: 8)

        if beep {
            loop.initialize(repeating: 0, count: n)
            control[5] = 1
            control[7] = Float(2 * Double.pi * 1000 / PinkPlayer.rate)
        } else {
            let seed = UInt64.random(in: 1...UInt64.max)
            let samples = makePinkLoop(count: n, sampleRate: PinkPlayer.rate, seed: seed)
            loop.initialize(from: samples, count: n)
        }
        control[2] = levelAmplitude(levelDB)
    }

    deinit {
        loop.deallocate()
        control.deallocate()
        position.deallocate()
    }

    /// Changes the level while it plays. Still never louder than -15 dB.
    func setLevel(_ db: Double) {
        control[2] = levelAmplitude(db)
    }

    /// Fades up over this many seconds.
    func fadeIn(seconds: Double) {
        control[3] = Float(1.0 / (max(0.01, seconds) * PinkPlayer.rate))
        control[1] = 1
    }

    /// Fades to silence over this many seconds.
    func fadeOut(seconds: Double) {
        control[4] = Float(1.0 / (max(0.01, seconds) * PinkPlayer.rate))
        control[1] = 0
    }

    /// Adds the sound to the audio engine. Call before the engine starts.
    func attach(to engine: AVAudioEngine) {
        guard let format = AVAudioFormat(standardFormatWithSampleRate: PinkPlayer.rate, channels: 2) else { return }
        let n = makeNode(format: format)
        node = n
        engine.attach(n)
        engine.connect(n, to: engine.mainMixerNode, format: format)
    }

    /// Takes the sound out of the audio engine. Call after the engine has stopped.
    func detach(from engine: AVAudioEngine) {
        if let n = node {
            engine.disconnectNodeOutput(n)
            engine.detach(n)
            node = nil
        }
    }

    private func makeNode(format: AVAudioFormat) -> AVAudioSourceNode {
        let loop = self.loop
        let control = self.control
        let position = self.position
        let count = PinkPlayer.loopCount
        return AVAudioSourceNode(format: format) { _, _, frameCount, audioBufferList -> OSStatus in
            let buffers = UnsafeMutableAudioBufferListPointer(audioBufferList)
            let frames = Int(frameCount)
            let startPos = position.pointee
            let startGain = control[0]
            let target = control[1]
            let amp = control[2]
            let up = control[3]
            let down = control[4]
            let tone = control[5] > 0.5
            let startPhase = control[6]
            let phaseStep = control[7]
            var endPos = startPos
            var endGain = startGain
            var endPhase = startPhase
            // Every output channel gets the same sound.
            for buffer in buffers {
                guard let raw = buffer.mData else { continue }
                let out = raw.assumingMemoryBound(to: Float.self)
                var p = startPos
                var g = startGain
                var ph = startPhase
                for i in 0..<frames {
                    if g < target {
                        g = min(target, g + up)
                    } else if g > target {
                        g = max(target, g - down)
                    }
                    var v: Float
                    if tone {
                        v = sinf(ph) * amp * g
                        ph += phaseStep
                        if ph > 6.2831853 { ph -= 6.2831853 }
                    } else {
                        v = loop[p] * amp * g
                        p += 1
                        if p >= count { p = 0 }
                    }
                    out[i] = max(-1, min(1, v))
                }
                endPos = p
                endGain = g
                endPhase = ph
            }
            position.pointee = endPos
            control[0] = endGain
            control[6] = endPhase
            return noErr
        }
    }
}
