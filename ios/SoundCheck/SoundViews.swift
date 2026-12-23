import SwiftUI

// MARK: - Sounds tab: save what the mixer is set to, look at it later, compare, put it back

struct SoundsView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var store: SoundStore
    @Binding var stripID: String

    @State private var name = ""
    @State private var notes = ""
    @State private var busy = false
    @State private var message = ""

    var body: some View {
        NavigationView {
            List {
                Section(header: Text("Save what the mixer is set to now"),
                        footer: Text("Keeps EQ, low cut, compressor, gate, channel names, faders, mutes and preamp gains on this device. Nothing is sent anywhere.")) {
                    TextField("Name, for example Sunday service", text: $name)
                    TextField("Notes (optional)", text: $notes)
                    Button(busy ? "Reading the mixer..." : "Save this sound") { save() }
                        .disabled(busy || cleanSoundName(name).isEmpty)
                    if !message.isEmpty {
                        Text(message).font(.footnote).foregroundColor(.secondary)
                    }
                }
                Section(header: Text("Saved sounds")) {
                    if store.names.isEmpty {
                        Text("Nothing saved yet.").foregroundColor(.secondary)
                    }
                    ForEach(store.names, id: \.self) { n in
                        NavigationLink(destination: SoundDetailView(mixer: mixer, store: store, name: n, stripID: $stripID)) {
                            Text(n)
                        }
                    }
                    .onDelete { offsets in
                        let victims = offsets.map { store.names[$0] }
                        for v in victims { store.delete(v) }
                    }
                }
            }
            .navigationTitle("Sounds")
        }
        .navigationViewStyle(.stack)
    }

    private func save() {
        let clean = cleanSoundName(name)
        if clean.isEmpty {
            message = "Type a name for this sound."
            return
        }
        busy = true
        message = "Reading every setting from the mixer. This takes a few seconds."
        let n = notes
        mixer.snapshot { values, missing in
            busy = false
            if values.count < 10 {
                message = "The mixer did not answer, so nothing was saved. Check the connection and try again."
                return
            }
            let sound = SavedSound(name: clean, model: mixer.model.rawValue, notes: n,
                                   date: SoundStore.nowText(), types: [:], mixer: values)
            do {
                let verb = store.exists(clean) ? "Replaced" : "Saved"
                try store.save(sound)
                var text = "\(verb) \(clean): \(values.count) settings."
                if missing > 0 { text += " \(missing) could not be read from the mixer and are left out." }
                message = text
                name = ""
                notes = ""
            } catch {
                message = error.localizedDescription
            }
        }
    }
}

struct SoundDetailView: View {
    @ObservedObject var mixer: MixerClient
    @ObservedObject var store: SoundStore
    let name: String
    @Binding var stripID: String

    @Environment(\.dismiss) private var dismiss

    @State private var sound: SavedSound?
    @State private var loadError = ""
    @State private var everything = false
    @State private var withFaders = false
    @State private var withGains = false
    @State private var message = ""
    @State private var otherName = ""
    @State private var diffs: [SoundDiff] = []
    @State private var compared = false
    @State private var askDelete = false

    private var strip: Strip { mixer.strips.first { $0.id == stripID } ?? mixer.strips[0] }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let s = sound {
                    detail(s)
                } else {
                    Text(loadError.isEmpty ? "Loading..." : loadError)
                }
            }
            .padding()
        }
        .navigationTitle(name)
        .onAppear { load() }
        .confirmationDialog("Delete \(name)?", isPresented: $askDelete, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                store.delete(name)
                dismiss()
            }
            Button("Cancel", role: .cancel) {}
        }
    }

    @ViewBuilder
    private func detail(_ s: SavedSound) -> some View {
        Text("\(s.model), saved \(s.date)").font(.footnote).foregroundColor(.secondary)
        if !s.notes.isEmpty { Text("Notes: \(s.notes)") }
        describeBlock(s)
        applyBlock(s)
        compareBlock(s)
        Button("Delete this saved sound", role: .destructive) { askDelete = true }
            .buttonStyle(.bordered)
    }

    @ViewBuilder
    private func describeBlock(_ s: SavedSound) -> some View {
        Text("What it says for one channel").font(.headline)
        ChannelStrip(mixer: mixer, stripID: $stripID)
        let hk = headampKey(for: strip, model: mixer.model)
        let lines = describeSound(s.mixer, base: strip.base, bands: strip.bands,
                                  isChannel: strip.id.hasPrefix("ch"), headampKey: hk)
        if lines.isEmpty {
            Text("Flat EQ, nothing else set").foregroundColor(.secondary)
        } else {
            ForEach(lines, id: \.self) { l in Text(l).font(.footnote) }
        }
    }

    @ViewBuilder
    private func applyBlock(_ s: SavedSound) -> some View {
        Text("Put it back on the mixer").font(.headline)
        if s.model != mixer.model.rawValue {
            Text("This sound was saved on a \(s.model). It can only be loaded on the same model.")
                .foregroundColor(.orange)
        } else {
            Picker("Apply to", selection: $everything) {
                Text("Selected channel").tag(false)
                Text("Everything").tag(true)
            }
            .pickerStyle(.segmented)
            Toggle("Include faders and mutes", isOn: $withFaders)
            Toggle("Include preamp gains", isOn: $withGains)
            Button("Apply to the mixer") { apply(s) }
                .buttonStyle(.borderedProminent)
                .tint(.red)
                .disabled(!mixer.allowChanges)
            if !mixer.allowChanges {
                Text("Turn on Allow changes in the More tab first. Until then this app only reads from the mixer.")
                    .font(.footnote).foregroundColor(.secondary)
            }
        }
        if !message.isEmpty {
            Text(message).foregroundColor(Color(red: 0.91, green: 0.87, blue: 0.66))
        }
    }

    @ViewBuilder
    private func compareBlock(_ s: SavedSound) -> some View {
        if store.names.count > 1 {
            Text("Compare with another saved sound").font(.headline)
            Picker("Other sound", selection: $otherName) {
                Text("Choose...").tag("")
                ForEach(store.names.filter { $0 != name }, id: \.self) { n in
                    Text(n).tag(n)
                }
            }
            Button("Compare") { compare(s) }
                .buttonStyle(.bordered)
                .disabled(otherName.isEmpty)
            if compared {
                if diffs.isEmpty {
                    Text("They are the same on every channel.")
                }
                ForEach(diffs) { d in
                    VStack(alignment: .leading, spacing: 4) {
                        Text(d.name).bold()
                        Text("\(name): \(d.a)").font(.footnote)
                        Text("\(otherName): \(d.b)").font(.footnote)
                    }
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color(white: 0.17))
                    .cornerRadius(6)
                }
            }
        }
    }

    private func load() {
        do {
            sound = try store.load(name)
        } catch {
            loadError = error.localizedDescription
        }
    }

    private func apply(_ s: SavedSound) {
        do {
            let n = try mixer.applySound(s, only: everything ? nil : strip, faders: withFaders, gains: withGains)
            if n == 0 {
                message = "Nothing to change."
            } else {
                message = "Sent \(n) settings to the mixer. Undo last change in the More tab puts them all back."
            }
        } catch {
            message = error.localizedDescription
        }
    }

    private func compare(_ a: SavedSound) {
        do {
            let b = try store.load(otherName)
            diffs = compareSounds(a, b, strips: mixer.strips, model: mixer.model)
            compared = true
        } catch {
            message = error.localizedDescription
        }
    }
}
