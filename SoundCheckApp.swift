import SwiftUI

@main
struct SoundCheckApp: App {
    @StateObject private var session = Session()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(session)
                .preferredColorScheme(.dark)
        }
    }
}

/// Holds the current mixer connection and the audio analyser.
final class Session: ObservableObject {
    @Published var mixer: MixerClient?
    let analyzer = Analyzer()
    let room = RoomCheck()
    let sounds = SoundStore()

    func connect(host: String, model: MixerModel, demo: Bool) {
        let m = MixerClient(model: model, host: host, demo: demo)
        analyzer.demo = demo
        if demo {
            analyzer.demoRingGate = { [weak m] in !(m?.hasCutNear(2480) ?? false) }
        } else {
            analyzer.demoRingGate = nil
        }
        m.connect()
        mixer = m
    }

    func disconnect() {
        if room.busy { room.stop(analyzer: analyzer) }
        analyzer.stop()
        mixer?.disconnect()
        mixer = nil
    }
}

struct RootView: View {
    @EnvironmentObject var session: Session
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        Group {
            if let m = session.mixer {
                MainView(mixer: m, analyzer: session.analyzer, room: session.room, store: session.sounds) { session.disconnect() }
            } else {
                ConnectView()
            }
        }
        .onChange(of: scenePhase) { phase in
            // Pink noise or a room check never carries on while the app is not on screen. (While iOS shows its
            // microphone question the app is "inactive" but nothing is playing yet, so that is let through.)
            if phase == .background && session.room.busy { session.room.stop(analyzer: session.analyzer) }
            if phase == .inactive && session.room.playing { session.room.stop(analyzer: session.analyzer) }
        }
    }
}
