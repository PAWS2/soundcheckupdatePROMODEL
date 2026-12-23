import Foundation

// Plain Swift, no audio frameworks. Makes the pink noise for the room check, the same way the Mac app does:
// every frequency gets a random strength and phase, scaled so each octave has the same power, then turned into
// sound with an inverse FFT. Because it is built from whole cycles, the loop repeats without a click.

/// Never louder than -15 dB, never quieter than -60 dB, whatever is asked for.
func cappedLevelDB(_ db: Double) -> Double {
    if !db.isFinite { return -60 }
    return max(-60.0, min(-15.0, db))
}

/// How big the samples are for a level in dB (the pink noise itself has a loudness (RMS) of 1).
func levelAmplitude(_ db: Double) -> Float {
    return Float(pow(10.0, cappedLevelDB(db) / 20.0))
}

struct XorShift64 {
    var state: UInt64

    init(seed: UInt64) {
        state = (seed == 0) ? 0x9E3779B97F4A7C15 : seed
    }

    mutating func next() -> UInt64 {
        state ^= state >> 12
        state ^= state << 25
        state ^= state >> 27
        return state &* 2685821657736338717
    }

    /// 0 up to, but not including, 1
    mutating func unit() -> Double {
        return Double(next() >> 11) / 9007199254740992.0
    }

    /// A bell-curve random number (average 0, spread 1).
    mutating func gaussian() -> Double {
        var u1 = unit()
        if u1 < 1e-300 { u1 = 1e-300 }
        let u2 = unit()
        return (-2 * log(u1)).squareRoot() * cos(2 * Double.pi * u2)
    }
}

/// A plain FFT. The number of points must be a power of two. inverse: true runs it backwards (no 1/n scaling).
func fftInPlace(_ re: inout [Double], _ im: inout [Double], inverse: Bool) {
    let n = re.count
    if n < 2 { return }

    var j = 0
    for i in 1..<n {
        var bit = n >> 1
        while (j & bit) != 0 {
            j ^= bit
            bit >>= 1
        }
        j ^= bit
        if i < j {
            re.swapAt(i, j)
            im.swapAt(i, j)
        }
    }

    var len = 2
    while len <= n {
        let ang = 2 * Double.pi / Double(len) * (inverse ? 1.0 : -1.0)
        let wr = cos(ang)
        let wi = sin(ang)
        let halfLen = len / 2
        var start = 0
        while start < n {
            var cr = 1.0
            var ci = 0.0
            for k in 0..<halfLen {
                let a = start + k
                let b = a + halfLen
                let vr = re[b] * cr - im[b] * ci
                let vi = re[b] * ci + im[b] * cr
                re[b] = re[a] - vr
                im[b] = im[a] - vi
                re[a] = re[a] + vr
                im[a] = im[a] + vi
                let nr = cr * wr - ci * wi
                ci = cr * wi + ci * wr
                cr = nr
            }
            start += len
        }
        len <<= 1
    }
}

/// A loop of pink noise (the same power in every octave) with a loudness (RMS) of 1.
/// count must be a power of two. seed picks the noise: the same seed always gives the same loop.
func makePinkLoop(count n: Int, sampleRate: Double, seed: UInt64) -> [Float] {
    var re = [Double](repeating: 0, count: n)
    var im = [Double](repeating: 0, count: n)
    var rng = XorShift64(seed: seed)
    let half = n / 2

    for k in 1..<half {
        let f = Double(k) * sampleRate / Double(n)
        let scale = 1.0 / f.squareRoot()
        let a = rng.gaussian() * scale
        let b = rng.gaussian() * scale
        re[k] = a
        im[k] = b
        re[n - k] = a
        im[n - k] = -b
    }
    re[half] = rng.gaussian() / (sampleRate / 2).squareRoot()

    fftInPlace(&re, &im, inverse: true)

    var sumSquares = 0.0
    for i in 0..<n { sumSquares += re[i] * re[i] }
    let rms = (sumSquares / Double(n)).squareRoot()
    let norm = rms > 0 ? 1.0 / rms : 1.0

    var out = [Float](repeating: 0, count: n)
    for i in 0..<n { out[i] = Float(re[i] * norm) }
    return out
}
