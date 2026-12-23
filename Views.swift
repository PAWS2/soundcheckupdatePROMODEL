import SwiftUI

// MARK: - Connect screen

struct ConnectView: View {
    @EnvironmentObject var session: Session
    @AppStorage("mixerHost") private var host = "192.168.1.1"
    @AppStorage("mixerModel") private var modelName = MixerModel.XR18.rawValue

    private var model: MixerModel { MixerModel(rawValue: modelName) ?? .XR18 }

    var body: some View {
        NavigationView {
            Form {
                Section(header: Text("Your mixer")) {
                    TextField("Mixer IP address", text: $host)
                        .keyboardType(.numbersAndPunctuation)
                        .autocorrectionDisabled(true)
                        .textInputAutocapitalization(.never)
                    Picker("Model", selection: $modelName) {
                        ForEach(MixerModel.allCases) { m in Text(m.rawValue).tag(m.rawValue) }
                    }
                    Button("Connect") {
                        session.connect(host: host.trimmingCharacters(in: .whitespaces), model: model, demo: false)
                    }
                }
                Section(header: Text("No mixer handy?"), footer: Text("The demo uses made-up audio and a made-up mixer. Nothing is connected.")) {
                    Button("Try the demo") {
                        session.connect(host: "demo", model: model, demo: true)
                    }
                }
                Section(footer: Text("The first time, iOS asks to allow Local Network and Microphone access. Both are needed. The iPhone or iPad must be on the same Wi-Fi as the mixer.")) {
                    EmptyView()
                }
            }
            .navigationTitle("Sound Check")
        }
        .navigationViewStyle(.stack)
    }
}

// MARK: - Main tabs

struct MainView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var analyzer: Analyzer
    @ObservedObject var room: RoomCheck
    @ObservedObject var store: SoundStore
    let onDisconnect: () -> Void

    @State private var stripID = "ch01"
    @State private var instrument: Instrument = .vocal

    var body: some View {
        TabView {
            ListenView(mixer: mixer, analyzer: analyzer, stripID: $stripID, instrument: $instrument)
                .tabItem { Label("Listen", systemImage: "waveform") }
            MixerView(mixer: mixer)
                .tabItem { Label("Mixer", systemImage: "slider.vertical.3") }
            ChecksView(mixer: mixer, analyzer: analyzer, room: room, stripID: $stripID, instrument: instrument)
                .tabItem { Label("Checks", systemImage: "checkmark.seal") }
            SoundsView(mixer: mixer, store: store, stripID: $stripID)
                .tabItem { Label("Sounds", systemImage: "tray.full") }
            MoreView(mixer: mixer, analyzer: analyzer, onDisconnect: onDisconnect)
                .tabItem { Label("More", systemImage: "gearshape") }
        }
    }
}

// MARK: - Listen

struct ListenView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var analyzer: Analyzer
    @Binding var stripID: String
    @Binding var instrument: Instrument

    @State private var mode: SpectrumMode = .line
    @State private var suggestions: [Suggestion] = []
    @State private var message = ""
    @State private var inputChannel = 1
    @State private var chosenSource: [String: Instrument] = [:]
    @State private var sourceNote = ""

    /// Uses your own choice for this channel if you made one, otherwise guesses from the channel name.
    private func pickSource() {
        if let c = chosenSource[stripID] { instrument = c; sourceNote = ""; return }
        if let g = Instrument.guess(fromName: mixer.displayName(strip)) {
            instrument = g; sourceNote = "Source set to \(g.title) from the channel name. Change it if that is wrong."
        } else { sourceNote = "" }
    }

    private var strip: Strip { mixer.strips.first { $0.id == stripID } ?? mixer.strips[0] }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if !mixer.answering {
                    Text("The mixer is not answering. Check that this device is on the same Wi-Fi as the mixer, that the IP address is right, and that Local Network is allowed for Sound Check in Settings.")
                        .padding(10)
                        .background(Color.red.opacity(0.35))
                        .cornerRadius(6)
                }

                ChannelStrip(mixer: mixer, stripID: $stripID)
                    .onChange(of: stripID) { _ in pickSource() }

                HStack {
                    Picker("Source", selection: Binding(get: { instrument },
                                                        set: { instrument = $0; chosenSource[stripID] = $0 })) {
                        ForEach(Instrument.allCases) { i in Text(i.title).tag(i) }
                    }
                    .pickerStyle(.menu)
                    Spacer()
                }

                if !sourceNote.isEmpty { Text(sourceNote).font(.footnote).foregroundColor(.secondary) }

                HStack {
                    Button(analyzer.listening ? "Stop listening" : "Listen with this device's mic") {
                        if analyzer.listening { analyzer.stop() } else {
                            analyzer.inputChannel = inputChannel - 1
                            analyzer.start()
                        }
                    }
                    .buttonStyle(.borderedProminent)
                    Stepper("Input \(inputChannel)", value: $inputChannel, in: 1...8)
                        .onChange(of: inputChannel) { analyzer.inputChannel = $0 - 1 }
                }

                if let e = analyzer.error {
                    Text(e).foregroundColor(.orange)
                }
                if !message.isEmpty {
                    Text(message).foregroundColor(Color(red: 0.91, green: 0.87, blue: 0.66))
                }

                Picker("Display", selection: $mode) {
                    ForEach(SpectrumMode.allCases) { m in Text(m.rawValue).tag(m) }
                }
                .pickerStyle(.segmented)

                SpectrumCanvas(spectrum: analyzer.spectrum,
                               avg: analyzer.avg,
                               bars: analyzer.bars,
                               target: analyzer.targetCurve(instrument),
                               after: suggestions.isEmpty ? [] : analyzer.previewCurve(suggestions),
                               mode: mode,
                               marks: marks())

                Toggle("Freeze display", isOn: Binding(get: { analyzer.frozen }, set: { analyzer.frozen = $0 }))

                Text("Teal: now. White dashed: target. Purple: after the suggested changes.")
                    .font(.footnote).foregroundColor(.secondary)

                Text("EQ on \(mixer.displayName(strip))").font(.headline)
                EQCurveCanvas(curve: mixer.eqCurve(strip),
                              after: suggestions.isEmpty ? [] : analyzer.previewCurve(suggestions))
                Text("Yellow: the mixer's EQ now. Purple: with the suggested changes added.")
                    .font(.footnote).foregroundColor(.secondary)

                suggestionsSection
                feedbackSection
            }
            .padding()
        }
    }

    // MARK: Suggestions

    private var suggestionsSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Suggestions").font(.headline)
            Button("Check this channel (10 s)") { check() }
                .buttonStyle(.bordered)

            ForEach(suggestions) { s in
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text(s.badge)
                            .font(.caption2).bold()
                            .padding(.horizontal, 6).padding(.vertical, 2)
                            .background(badgeColor(s.kind))
                            .foregroundColor(.black)
                            .cornerRadius(3)
                        Text(s.title).bold()
                    }
                    Text(s.why).font(.footnote).foregroundColor(.secondary)
                    if mixer.allowChanges && s.kind == .cut {
                        Button("Apply this cut") { apply([s]) }.buttonStyle(.bordered)
                    }
                }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color(white: 0.17))
                .cornerRadius(6)
            }

            if mixer.allowChanges && suggestions.contains(where: { $0.kind == .cut }) {
                Button("Apply all cuts") { apply(suggestions) }
                    .buttonStyle(.borderedProminent)
                    .tint(.red)
            }
        }
    }

    private func badgeColor(_ k: Suggestion.Kind) -> Color {
        switch k {
        case .cut: return Color(red: 0.72, green: 0.61, blue: 1.0)
        case .boost: return Color(red: 0.37, green: 0.78, blue: 0.72)
        case .highPass: return Color(red: 0.91, green: 0.87, blue: 0.66)
        }
    }

    private func check() {
        suggestions = []
        analyzer.resetAverage()
        message = analyzer.listening ? "Play or sing now..." : "Press Start listening first."
        if !analyzer.listening { return }
        mixer.requery(strip)
        let target = instrument
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) {
            do {
                suggestions = try analyzer.advise(target)
                message = suggestions.isEmpty ? "Sounds balanced. No changes suggested." : "Suggestions are below and marked on the graph."
            } catch {
                message = error.localizedDescription
            }
        }
    }

    private func apply(_ list: [Suggestion]) {
        do {
            let n = try mixer.applyCuts(strip: strip, cuts: list)
            message = "Applied \(n) cut(s) to \(mixer.displayName(strip))."
        } catch {
            message = error.localizedDescription
        }
    }

    private func marks() -> [SpectrumMark] {
        var out: [SpectrumMark] = []
        let yellow = Color(red: 0.91, green: 0.87, blue: 0.66)
        for (i, b) in mixer.eqBands(strip).enumerated() where b.kind != 0 && b.kind != 5 && abs(b.g) >= 0.5 {
            out.append(SpectrumMark(f: b.f, label: "EQ\(i + 1) \(String(format: "%.1f", b.g))", color: yellow, row: 2 + i))
        }
        for s in suggestions {
            let label = s.kind == .highPass ? "low cut" : String(format: "%+.1f", s.g)
            out.append(SpectrumMark(f: Double(s.f), label: label, color: Color(red: 0.72, green: 0.61, blue: 1.0), row: 1))
        }
        for r in analyzer.ring {
            out.append(SpectrumMark(f: Double(r.f), label: "ringing", color: Color(red: 1, green: 0.42, blue: 0.37), row: 0))
        }
        return out
    }

    // MARK: Feedback

    private var feedbackSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Feedback").font(.headline)
            Toggle("Ring-out mode (more sensitive)", isOn: $analyzer.ringOut)
            Text("Turn it on, then raise the monitor slowly. The log keeps what rang first.")
                .font(.footnote).foregroundColor(.secondary)

            if analyzer.ring.isEmpty {
                Text("No feedback detected.").foregroundColor(.secondary)
            } else {
                Text("Ringing now:")
                ForEach(analyzer.ring) { r in
                    HStack {
                        Text("\(r.f) Hz, \(r.db) dB")
                        Spacer()
                        Button("Cut \(r.f) Hz") {
                            apply([Suggestion(f: r.f, g: -6, q: 8, kind: .cut, why: "")])
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(.red)
                    }
                }
                if !mixer.allowChanges {
                    Text("To let this app make the cut, turn on Allow changes in the More tab. Or set a cut at that frequency on the mixer.")
                        .font(.footnote).foregroundColor(.secondary)
                }
            }

            if !analyzer.ringLog.isEmpty {
                Text("Log").font(.subheadline).bold()
                ForEach(analyzer.ringLog) { e in
                    HStack {
                        Text("\(e.f) Hz").frame(width: 80, alignment: .leading)
                        Text("\(e.db) dB").frame(width: 60, alignment: .leading)
                        Text(String(format: "%.1f s", Double(e.n) * 0.2)).frame(width: 70, alignment: .leading)
                        Spacer()
                    }
                    .font(.footnote)
                }
            }
        }
    }
}

// MARK: - Mixer

struct MixerView: View {
    @ObservedObject var mixer: MixerClient

    var body: some View {
        NavigationView {
            List {
                if !mixer.allowChanges {
                    Text("Faders and mutes are read-only. Turn on Allow changes in the More tab to move them.")
                        .font(.footnote).foregroundColor(.secondary)
                }
                ForEach(Array(mixer.strips.enumerated()), id: \.element.id) { idx, s in
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text(mixer.displayName(s)).bold()
                            Spacer()
                            if s.id.hasPrefix("ch"), idx < mixer.meters.count, let lv = mixer.meters[idx] {
                                Text(String(format: "%.0f dB", lv))
                                    .font(.footnote)
                                    .foregroundColor(lv >= -1 ? .red : .secondary)
                                if lv >= -1 { Text("CLIP").font(.caption2).bold().foregroundColor(.red) }
                            }
                            Toggle("On", isOn: Binding(get: { mixer.isOn(s) }, set: { mixer.setOn(s, $0) }))
                                .labelsHidden()
                                .disabled(!mixer.allowChanges)
                        }
                        Slider(value: Binding(get: { Double(mixer.fader(s)) }, set: { mixer.setFader(s, Float($0)) }), in: 0...1)
                            .disabled(!mixer.allowChanges)
                        if s.id.hasPrefix("ch"), idx < mixer.meters.count, let lv = mixer.meters[idx] {
                            MeterBar(level: lv)
                        }
                    }
                    .padding(.vertical, 2)
                }
            }
            .navigationTitle("Mixer")
        }
        .navigationViewStyle(.stack)
    }
}

struct MeterBar: View {
    let level: Float

    var body: some View {
        GeometryReader { geo in
            let pct = CGFloat(max(0, min(1, (level + 60) / 60)))
            ZStack(alignment: .leading) {
                Rectangle().fill(Color(white: 0.12))
                Rectangle()
                    .fill(level > -3 ? Color.red : (level > -12 ? Color.orange : Color(red: 0.37, green: 0.78, blue: 0.72)))
                    .frame(width: geo.size.width * pct)
            }
        }
        .frame(height: 6)
    }
}

// MARK: - More

struct MoreView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var analyzer: Analyzer
    let onDisconnect: () -> Void
    @State private var message = ""

    private var versionText: String {
        let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let b = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "Sound Check version \(v) (build \(b))."
    }

    var body: some View {
        NavigationView {
            Form {
                Section(footer: Text("Off: this app only reads from the mixer. On: you can apply cuts, move faders and mutes, set preamp gain, load saved sounds, and undo.")) {
                    Toggle("Allow changes", isOn: $mixer.allowChanges)
                    Button("Undo last change") {
                        do {
                            try mixer.undo()
                            message = "Last change undone."
                        } catch {
                            message = error.localizedDescription
                        }
                    }
                    if !message.isEmpty { Text(message).font(.footnote).foregroundColor(.secondary) }
                }
                Section(header: Text("Connection")) {
                    Text(mixer.demo ? "Demo mode (nothing is connected)" : "\(mixer.model.rawValue) at \(mixer.host)")
                    Text(mixer.answering ? "Mixer is answering" : "No reply from the mixer")
                        .foregroundColor(mixer.answering ? .green : .red)
                    Button("Disconnect", role: .destructive) { onDisconnect() }
                }
                Section(header: Text("About"), footer: Text("Not affiliated with, or endorsed by, Behringer, Midas or Music Tribe. Behringer, Midas, X Air, X32 and M32 are trademarks of their owners.")) {
                    Text("\(versionText) Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.")
                        .font(.footnote)
                }
            }
            .navigationTitle("More")
        }
        .navigationViewStyle(.stack)
    }
}

// MARK: - Channel buttons (shows the names exactly as set on the mixer)

struct ChannelStrip: View {
    @ObservedObject var mixer: MixerClient
    @Binding var stripID: String

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 6) {
                    ForEach(mixer.strips) { s in
                        let selected = s.id == stripID
                        Button { stripID = s.id } label: {
                            HStack(spacing: 6) {
                                if s.id.hasPrefix("ch"), let n = Int(s.id.dropFirst(2)) {
                                    Text("\(n)").font(.caption.bold())
                                        .frame(minWidth: 22, minHeight: 22)
                                        .background(Circle().fill(selected ? Color.black : Color.gray.opacity(0.5)))
                                        .foregroundColor(selected ? Color.teal : .white)
                                    let name = mixer.displayName(s)
                                    if name != s.title { Text(name) }
                                } else {
                                    Text(mixer.displayName(s))
                                }
                            }
                            .padding(.vertical, 6).padding(.horizontal, 10)
                            .background(RoundedRectangle(cornerRadius: 8).fill(selected ? Color.teal : Color.gray.opacity(0.25)))
                            .foregroundColor(selected ? .black : .primary)
                        }
                        .id(s.id)
                    }
                }
                .padding(.vertical, 2)
            }
            .onChange(of: stripID) { id in withAnimation { proxy.scrollTo(id, anchor: .center) } }
        }
    }
}
