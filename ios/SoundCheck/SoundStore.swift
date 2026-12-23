import SwiftUI

/// Keeps saved sounds as small .json files in this app's own Documents folder, one file per sound.
/// Nothing is sent anywhere. Deleting the app deletes them.
final class SoundStore: ObservableObject {
    @Published var names: [String] = []

    private let folder: URL

    init() {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        folder = docs.appendingPathComponent("SavedSounds", isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        refresh()
    }

    func refresh() {
        let files = (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        var found: [String] = []
        for f in files where f.hasSuffix(".json") {
            found.append(String(f.dropLast(5)))
        }
        names = found.sorted()
    }

    private func fileURL(_ name: String) throws -> URL {
        let clean = cleanSoundName(name)
        if clean.isEmpty { throw SoundStoreError.noName }
        return folder.appendingPathComponent(clean + ".json")
    }

    func exists(_ name: String) -> Bool {
        guard let url = try? fileURL(name) else { return false }
        return FileManager.default.fileExists(atPath: url.path)
    }

    func save(_ sound: SavedSound) throws {
        var s = sound
        s.name = cleanSoundName(sound.name)
        let url = try fileURL(s.name)
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try enc.encode(s)
        try data.write(to: url, options: .atomic)
        refresh()
    }

    func load(_ name: String) throws -> SavedSound {
        let url = try fileURL(name)
        if !FileManager.default.fileExists(atPath: url.path) { throw SoundStoreError.missing(name) }
        let data = try Data(contentsOf: url)
        return try JSONDecoder().decode(SavedSound.self, from: data)
    }

    func delete(_ name: String) {
        if let url = try? fileURL(name) {
            try? FileManager.default.removeItem(at: url)
        }
        refresh()
    }

    static func nowText() -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_GB")
        f.dateFormat = "yyyy-MM-dd HH:mm"
        return f.string(from: Date())
    }
}

enum SoundStoreError: LocalizedError {
    case noName
    case missing(String)

    var errorDescription: String? {
        switch self {
        case .noName: return "Type a name for this sound."
        case .missing(let n): return "There is no saved sound called \(n)."
        }
    }
}
