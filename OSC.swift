import Foundation

/// One OSC argument. The X Air mixers use int, float, string and (for meters) blob.
enum OSCValue {
    case int(Int32)
    case float(Float)
    case string(String)
    case blob(Data)

    var asFloat: Float? {
        switch self {
        case .float(let f): return f
        case .int(let i): return Float(i)
        default: return nil
        }
    }

    var asInt: Int? {
        switch self {
        case .int(let i): return Int(i)
        case .float(let f): return Int(f)
        default: return nil
        }
    }

    var asString: String? {
        if case .string(let s) = self { return s }
        return nil
    }

    var asBlob: Data? {
        if case .blob(let d) = self { return d }
        return nil
    }
}

private func padded(_ d: Data) -> Data {
    var out = d
    out.append(contentsOf: [UInt8](repeating: 0, count: 4 - d.count % 4))
    return out
}

func oscEncode(_ address: String, _ args: [OSCValue]) -> Data {
    var tags = ","
    var body = Data()
    for a in args {
        switch a {
        case .int(let i):
            tags += "i"
            var v = i.bigEndian
            withUnsafeBytes(of: &v) { body.append(contentsOf: $0) }
        case .float(let f):
            tags += "f"
            var v = f.bitPattern.bigEndian
            withUnsafeBytes(of: &v) { body.append(contentsOf: $0) }
        case .string(let s):
            tags += "s"
            body.append(padded(Data(s.utf8)))
        case .blob(let d):
            tags += "b"
            var n = Int32(d.count).bigEndian
            withUnsafeBytes(of: &n) { body.append(contentsOf: $0) }
            var p = d
            while p.count % 4 != 0 { p.append(0) }
            body.append(p)
        }
    }
    var out = padded(Data(address.utf8))
    out.append(padded(Data(tags.utf8)))
    out.append(body)
    return out
}

func oscDecode(_ data: Data) -> (String, [OSCValue])? {
    let b = [UInt8](data)

    func text(_ start: Int) -> (String, Int)? {
        guard start < b.count else { return nil }
        var end = start
        while end < b.count && b[end] != 0 { end += 1 }
        guard end < b.count else { return nil }
        let s = String(decoding: b[start..<end], as: UTF8.self)
        return (s, (end / 4 + 1) * 4)
    }

    func int32(_ i: Int) -> Int32? {
        guard i >= 0, i + 4 <= b.count else { return nil }
        let u = (UInt32(b[i]) << 24) | (UInt32(b[i + 1]) << 16) | (UInt32(b[i + 2]) << 8) | UInt32(b[i + 3])
        return Int32(bitPattern: u)
    }

    guard let first = text(0) else { return nil }
    guard let second = text(first.1) else { return nil }
    let address = first.0
    let tags = second.0
    var i = second.1
    var out: [OSCValue] = []

    for t in tags.dropFirst() {
        switch t {
        case "i":
            guard let v = int32(i) else { return nil }
            out.append(.int(v))
            i += 4
        case "f":
            guard let v = int32(i) else { return nil }
            out.append(.float(Float(bitPattern: UInt32(bitPattern: v))))
            i += 4
        case "s":
            guard let s = text(i) else { return nil }
            out.append(.string(s.0))
            i = s.1
        case "b":
            guard let n32 = int32(i) else { return nil }
            let n = Int(n32)
            guard n >= 0, i + 4 + n <= b.count else { return nil }
            out.append(.blob(Data(b[(i + 4)..<(i + 4 + n)])))
            i += 4 + (n + 3) / 4 * 4
        default:
            return (address, out)
        }
    }
    return (address, out)
}
