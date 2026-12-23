import SwiftUI

// MARK: - Small shared pieces

private func lineColor(_ l: CheckLevel) -> Color {
    switch l {
    case .ok: return Color(red: 0.37, green: 0.78, blue: 0.72)
    case .warn: return Color(red: 1.0, green: 0.62, blue: 0.3)
    case .info: return Color(red: 0.72, green: 0.61, blue: 1.0)
    }
}

private func lineBadge(_ l: CheckLevel) -> String {
    switch l {
    case .ok: return "OK"
    case .warn: return "CHECK"
    case .info: return "INFO"
    }
}

/// A short list of results, each with a coloured tag (OK, CHECK, INFO).
struct CheckLinesView: View {
    let lines: [CheckLine]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(lines) { l in
                HStack(alignment: .top, spacing: 8) {
                    Text(lineBadge(l.level))
                        .font(.caption2).bold()
                        .padding(.horizontal, 6).padding(.vertical, 2)
                        .background(lineColor(l.level))
                        .foregroundColor(.black)
                        .cornerRadius(3)
                    Text(l.text).font(.footnote)
                    Spacer(minLength: 0)
                }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color(white: 0.17))
                .cornerRadius(6)
            }
        }
    }
}

// MARK: - Checks tab

struct ChecksView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var analyzer: Analyzer
    @ObservedObject var room: RoomCheck
    @Binding var stripID: String
    let instrument: Instrument

    @State private var gainBusy = false
    @State private var gainProgress = 0.0
    @State private var gainResult: GainSuggestion?
    @State private var gainMessage = ""

    @State private var inspectBusy = false
    @State private var inspectOut: [CheckLine] = []

    @State private var noiseBusy = false
    @State private var noiseProgress = 0.0
    @State private var noiseOut: [CheckLine] = []
    @State private var noiseMessage = ""

    private var strip: Strip { mixer.strips.first { $0.id == stripID } ?? mixer.strips[0] }

    var body: some View {
        NavigationView {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    ChannelStrip(mixer: mixer, stripID: $stripID)
                        .onChange(of: stripID) { _ in clearResults() }
                    gainSection
                    inspectSection
                    noiseSection
                    roomSection
                }
                .padding()
            }
            .navigationTitle("Checks")
        }
        .navigationViewStyle(.stack)
    }

    private func clearResults() {
        gainResult = nil
        gainMessage = ""
        inspectOut = []
        noiseOut = []
        noiseMessage = ""
    }

    // MARK: Auto gain

    private var gainSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Auto gain").font(.headline)
            Text("Play or sing as loud as you will in the show. Sound Check watches \(mixer.displayName(strip)) for 8 seconds and suggests a preamp gain that puts the loudest peak at -12 dBFS. It never raises the gain by more than 6 dB at a time.")
                .font(.footnote).foregroundColor(.secondary)
            Button(gainBusy ? "Watching..." : "Check gain (8 s)") { runGain() }
                .buttonStyle(.borderedProminent)
                .disabled(gainBusy)
            if gainBusy { ProgressView(value: gainProgress) }
            if let g = gainResult {
                Text("Peak \(g.peak) dB. Gain is \(fmt1(g.now)) dB. Try \(fmt1(g.new)) dB.").bold()
                if mixer.allowChanges {
                    Button("Set gain to \(fmt1(g.new)) dB") { applyGain(g) }
                        .buttonStyle(.bordered)
                } else {
                    Text("To let this app set the gain, turn on Allow changes in the More tab. Or set it on the mixer.")
                        .font(.footnote).foregroundColor(.secondary)
                }
            }
            if !gainMessage.isEmpty {
                Text(gainMessage).foregroundColor(Color(red: 0.91, green: 0.87, blue: 0.66))
            }
        }
    }

    private func runGain() {
        gainResult = nil
        gainMessage = ""
        gainBusy = true
        gainProgress = 0
        mixer.gainCheck(strip: strip, progress: { p in
            gainProgress = p
        }, done: { r in
            gainBusy = false
            switch r {
            case .success(let g): gainResult = g
            case .failure(let e): gainMessage = e.localizedDescription
            }
        })
    }

    private func applyGain(_ g: GainSuggestion) {
        do {
            let newGain = try mixer.setGain(strip: strip, gainDB: g.new)
            gainMessage = "Gain set to \(fmt1(newGain)) dB. You can undo it with Undo last change in the More tab."
        } catch {
            gainMessage = error.localizedDescription
        }
    }

    // MARK: Compressor, gate and low cut

    private var inspectSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Compressor, gate and low cut").font(.headline)
            Text("Reads \(mixer.displayName(strip)) from the mixer and says what stands out: low cut, compressor, gate and big EQ boosts. Choose the source on the Listen tab to get a low-cut tip for it.")
                .font(.footnote).foregroundColor(.secondary)
            Button(inspectBusy ? "Reading..." : "Check this channel") { runInspect() }
                .buttonStyle(.bordered)
                .disabled(inspectBusy)
            if !inspectOut.isEmpty { CheckLinesView(lines: inspectOut) }
        }
    }

    private func runInspect() {
        inspectOut = []
        inspectBusy = true
        mixer.inspect(strip: strip, hint: instrument.highPass) { lines in
            inspectOut = lines
            inspectBusy = false
        }
    }

    // MARK: Noise floor

    private var noiseSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Noise floor").font(.headline)
            Text("Mute or stop everything that feeds \(mixer.displayName(strip)), then press the button. Sound Check reads the quiet level for 5 seconds. If it is also listening (Listen tab), it looks for mains hum.")
                .font(.footnote).foregroundColor(.secondary)
            Button(noiseBusy ? "Measuring..." : "Check noise (5 s)") { runNoise() }
                .buttonStyle(.bordered)
                .disabled(noiseBusy)
            if noiseBusy { ProgressView(value: noiseProgress) }
            if !noiseMessage.isEmpty {
                Text(noiseMessage).foregroundColor(Color(red: 0.91, green: 0.87, blue: 0.66))
            }
            if !noiseOut.isEmpty { CheckLinesView(lines: noiseOut) }
        }
    }

    private func humNow() -> [Int]? {
        if mixer.demo { return [50, 100] }
        guard analyzer.listening, let avg = analyzer.avgDB else { return nil }
        return humFrequencies(avgDB: avg, binHz: analyzer.rate / Double(Analyzer.N))
    }

    private func runNoise() {
        noiseOut = []
        noiseMessage = "Keep everything quiet for 5 seconds..."
        noiseBusy = true
        noiseProgress = 0
        mixer.noiseReadings(strip: strip, progress: { p in
            noiseProgress = p
        }, done: { r in
            noiseBusy = false
            switch r {
            case .failure(let e):
                noiseMessage = e.localizedDescription
            case .success(let vals):
                noiseMessage = ""
                do {
                    noiseOut = try noiseLines(readings: vals, hum: humNow())
                } catch {
                    noiseMessage = error.localizedDescription
                }
            }
        })
    }

    // MARK: Room check

    private var roomSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Room check with pink noise").font(.headline)
            Text("Plays quiet pink noise through the speakers and listens for 30 seconds to find boomy spots in the room. Warn people first.")
                .font(.footnote).foregroundColor(.secondary)
            NavigationLink(destination: RoomCheckView(mixer: mixer, analyzer: analyzer, room: room)) {
                Text("Open the room check")
            }
        }
    }
}

// MARK: - Room check screen

struct RoomCheckView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var analyzer: Analyzer
    @ObservedObject var room: RoomCheck
    @State private var applyMessage = ""

    private var lrStrip: Strip? { mixer.strips.first { $0.id == "lr" } }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Text("Plays pink noise through whatever this device sends sound to (the speaker, the headphone socket or a USB audio interface), so warn people first. Put a measurement microphone where the audience sits, and keep the mixer's main fader down until you hear it at a safe level. The noise fades in over 3 seconds and is never louder than -15 dB.")
                    .font(.footnote).foregroundColor(.secondary)

                VStack(alignment: .leading, spacing: 4) {
                    Text("Level \(Int(room.level)) dB")
                    Slider(value: $room.level, in: -60 ... -15, step: 1)
                        .onChange(of: room.level) { _ in room.levelChanged() }
                }

                HStack {
                    Button("Test speakers (1 beep)") { room.beep(analyzer: analyzer) }
                        .buttonStyle(.bordered)
                        .disabled(room.busy)
                    Button(room.pinkOn ? "Stop pink noise" : "Play pink noise") {
                        if room.pinkOn {
                            room.stop(analyzer: analyzer)
                        } else {
                            room.startPink(analyzer: analyzer)
                        }
                    }
                    .buttonStyle(.bordered)
                    .disabled(room.phase == .starting || room.phase == .running || room.beeping || room.preparing)
                }

                if room.phase == .running || room.phase == .starting {
                    Button("Stop the room check") { room.stop(analyzer: analyzer) }
                        .buttonStyle(.borderedProminent)
                        .tint(.red)
                    Text(room.phase == .running ? "\(room.secondsLeft) seconds left" : "Getting ready...")
                } else {
                    Button("Run room check (30 s)") { room.startRoomCheck(analyzer: analyzer) }
                        .buttonStyle(.borderedProminent)
                        .disabled(room.pinkOn || room.beeping || room.preparing)
                }

                if !room.outputName.isEmpty {
                    Text("Playing through: \(room.outputName). If you hear nothing, raise the volume or check the cable.")
                        .font(.footnote).foregroundColor(.secondary)
                }
                if !room.message.isEmpty {
                    Text(room.message).foregroundColor(Color(red: 0.91, green: 0.87, blue: 0.66))
                }

                if let r = room.result {
                    resultSection(r)
                }
            }
            .padding()
        }
        .navigationTitle("Room check")
    }

    @ViewBuilder
    private func resultSection(_ r: RoomResult) -> some View {
        Text("Result").font(.headline)
        RoomBars(bands: r.bands)
        Text("Each bar is one third of an octave, from 31 Hz on the left to 20 kHz on the right. Bars above the line are louder than the room's average, bars below are quieter.")
            .font(.footnote).foregroundColor(.secondary)
        if r.rows.isEmpty {
            Text("No sharp peaks or dips. The room looks even at this spot.")
        }
        ForEach(r.rows) { row in
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text(row.isPeak ? "PEAK" : "DIP")
                        .font(.caption2).bold()
                        .padding(.horizontal, 6).padding(.vertical, 2)
                        .background(row.isPeak ? Color(red: 0.72, green: 0.61, blue: 1.0) : Color(red: 0.91, green: 0.87, blue: 0.66))
                        .foregroundColor(.black)
                        .cornerRadius(3)
                    Text("\(row.f) Hz, \(fmtSigned1(row.dev)) dB").bold()
                }
                Text(row.text).font(.footnote).foregroundColor(.secondary)
                if row.isPeak && mixer.allowChanges, let lr = lrStrip {
                    Button("Cut \(row.f) Hz on the main LR EQ") { applyCut(row, lr) }
                        .buttonStyle(.bordered)
                }
            }
            .padding(10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color(white: 0.17))
            .cornerRadius(6)
        }
        if !mixer.allowChanges && r.rows.contains(where: { $0.isPeak }) {
            Text("To let this app make a cut, turn on Allow changes in the More tab. Or set the cut on the mixer's main EQ.")
                .font(.footnote).foregroundColor(.secondary)
        }
        if !applyMessage.isEmpty {
            Text(applyMessage).foregroundColor(Color(red: 0.91, green: 0.87, blue: 0.66))
        }
    }

    private func applyCut(_ row: RoomRow, _ lr: Strip) {
        let s = Suggestion(f: row.cutF, g: row.cutG, q: row.cutQ, kind: .cut, why: "")
        do {
            let n = try mixer.applyCuts(strip: lr, cuts: [s])
            applyMessage = "Applied \(n) cut to the main LR EQ. You can undo it with Undo last change in the More tab."
        } catch {
            applyMessage = error.localizedDescription
        }
    }
}

/// One bar for each third of an octave: how far that band is above or below the room's average.
struct RoomBars: View {
    let bands: [RoomBand]

    var body: some View {
        Canvas { ctx, size in
            let n = max(1, bands.count)
            let w = size.width / CGFloat(n)
            let mid = size.height / 2
            var axis = Path()
            axis.move(to: CGPoint(x: 0, y: mid))
            axis.addLine(to: CGPoint(x: size.width, y: mid))
            ctx.stroke(axis, with: .color(Color.gray.opacity(0.6)), lineWidth: 1)
            for (i, b) in bands.enumerated() {
                let clipped = max(-12.0, min(12.0, b.dev))
                let h = CGFloat(abs(clipped)) / 12 * (size.height / 2 - 2)
                let y = clipped >= 0 ? mid - h : mid
                let r = CGRect(x: CGFloat(i) * w + 1, y: y, width: max(1, w - 2), height: max(1, h))
                var color = Color(red: 0.37, green: 0.78, blue: 0.72)
                if b.dev >= 6 { color = Color.red }
                if b.dev <= -8 { color = Color.purple }
                ctx.fill(Path(r), with: .color(color.opacity(0.85)))
            }
        }
        .frame(height: 140)
        .background(Color(white: 0.12))
        .cornerRadius(6)
    }
}
