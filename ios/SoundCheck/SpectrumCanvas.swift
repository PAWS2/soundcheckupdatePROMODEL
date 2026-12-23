import SwiftUI

enum SpectrumMode: String, CaseIterable, Identifiable {
    case line = "Line"
    case bars = "1/3 octave bars"
    case curve = "1/3 octave curve"
    var id: String { rawValue }
}

struct SpectrumMark: Identifiable {
    let id = UUID()
    let f: Double
    let label: String
    let color: Color
    let row: Int
}

/// The main graph: dB scale, live spectrum, target, "after" preview and markers.
struct SpectrumCanvas: View {
    let spectrum: [Float]
    let avg: [Float]
    let bars: [Band]
    let target: [Float]
    let after: [Float]
    let mode: SpectrumMode
    let marks: [SpectrumMark]

    var body: some View {
        Canvas { ctx, size in
            let left: CGFloat = 34, right: CGFloat = 6, top: CGFloat = 6, bottom: CGFloat = 32
            let w = size.width - left - right
            let h = size.height - top - bottom
            let xs = Analyzer.xs

            func px(_ f: Double) -> CGFloat { left + CGFloat(log(f / 20) / log(1000)) * w }
            func py(_ db: Float) -> CGFloat { top + CGFloat(min(100, max(0, -db))) / 100 * h }

            func polyline(_ values: [Float]) -> Path {
                var p = Path()
                for (i, v) in values.enumerated() where i < xs.count {
                    let pt = CGPoint(x: px(xs[i]), y: py(v))
                    if i == 0 { p.move(to: pt) } else { p.addLine(to: pt) }
                }
                return p
            }

            // dB grid and labels
            for d in stride(from: 0, through: 100, by: 20) {
                let y = py(Float(-d))
                var g = Path()
                g.move(to: CGPoint(x: left, y: y))
                g.addLine(to: CGPoint(x: left + w, y: y))
                ctx.stroke(g, with: .color(Color.gray.opacity(0.25)), lineWidth: 1)
                ctx.draw(Text("\(-d)").font(.system(size: 10)).foregroundColor(.gray), at: CGPoint(x: 16, y: y))
            }
            // every 1/3-octave centre, on two staggered rows so the numbers do not overlap
            let centres: [Double] = [20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800,
                                     1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000]
            let majors: Set<Double> = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
            var rowEnds: [CGFloat] = [-1000, -1000]
            for (i, f) in centres.enumerated() {
                var g = Path()
                g.move(to: CGPoint(x: px(f), y: top))
                g.addLine(to: CGPoint(x: px(f), y: top + h))
                ctx.stroke(g, with: .color(Color.gray.opacity(majors.contains(f) ? 0.3 : 0.12)), lineWidth: 1)
                let label: String = f >= 1000 ? "\(f / 1000 == (f / 1000).rounded() ? String(Int(f / 1000)) : String(f / 1000))k"
                                                : (f == f.rounded() ? String(Int(f)) : String(f))
                let row = i % 2
                let x = px(f), half = CGFloat(label.count) * 3 + 3
                if x - half < rowEnds[row] + 3 { continue }      // skip a number that would collide
                rowEnds[row] = x + half
                ctx.draw(Text(label).font(.system(size: 9)).foregroundColor(majors.contains(f) ? .white.opacity(0.8) : .gray),
                         at: CGPoint(x: x, y: size.height - 21 + CGFloat(row) * 11))
            }

            // target
            if target.count == xs.count {
                ctx.stroke(polyline(target), with: .color(.white.opacity(0.8)),
                           style: StrokeStyle(lineWidth: 1.5, dash: [6, 5]))
            }

            // the spectrum itself
            let teal = Color(red: 0.37, green: 0.78, blue: 0.72)
            switch mode {
            case .line:
                if spectrum.count == xs.count {
                    ctx.stroke(polyline(spectrum), with: .color(teal), lineWidth: 2)
                }
            case .bars:
                for b in bars {
                    let x0 = px(b.f / 1.122), x1 = px(b.f * 1.122)
                    let y = py(b.db)
                    let r = CGRect(x: x0 + 1, y: y, width: max(1, x1 - x0 - 2), height: top + h - y)
                    ctx.fill(Path(r), with: .color(teal.opacity(0.55)))
                }
            case .curve:
                if bars.count > 1 {
                    let pts = bars.map { CGPoint(x: px($0.f), y: py($0.db)) }
                    var p = Path()
                    p.move(to: pts[0])
                    for i in 0..<(pts.count - 1) {
                        let a = pts[max(0, i - 1)], c = pts[i], d = pts[i + 1], e = pts[min(pts.count - 1, i + 2)]
                        let c1 = CGPoint(x: c.x + (d.x - a.x) / 6, y: c.y + (d.y - a.y) / 6)
                        let c2 = CGPoint(x: d.x - (e.x - c.x) / 6, y: d.y - (e.y - c.y) / 6)
                        p.addCurve(to: d, control1: c1, control2: c2)
                    }
                    ctx.stroke(p, with: .color(teal), lineWidth: 3)
                    for pt in pts {
                        ctx.fill(Path(ellipseIn: CGRect(x: pt.x - 3, y: pt.y - 3, width: 6, height: 6)), with: .color(teal))
                    }
                }
            }

            // after the suggested changes
            if avg.count == xs.count && after.count == xs.count {
                var combined: [Float] = []
                for i in 0..<xs.count { combined.append(avg[i] + after[i]) }
                ctx.stroke(polyline(combined), with: .color(Color(red: 0.72, green: 0.61, blue: 1.0)), lineWidth: 2)
            }

            // markers
            for m in marks {
                let x = px(m.f)
                let y0 = top + CGFloat(m.row) * 14
                var g = Path()
                g.move(to: CGPoint(x: x, y: y0))
                g.addLine(to: CGPoint(x: x, y: top + h))
                ctx.stroke(g, with: .color(m.color), lineWidth: 1.5)
                ctx.draw(Text(m.label).font(.system(size: 10)).foregroundColor(m.color),
                         at: CGPoint(x: x + 3, y: y0 + 6), anchor: .leading)
            }
        }
        .frame(height: 280)
        .background(Color(white: 0.07))
        .cornerRadius(6)
    }
}

/// The channel's EQ response, plus the response with the suggested changes added.
struct EQCurveCanvas: View {
    let curve: [Float]
    let after: [Float]

    var body: some View {
        Canvas { ctx, size in
            let left: CGFloat = 34, right: CGFloat = 6
            let w = size.width - left - right
            let xs = Analyzer.xs

            func px(_ f: Double) -> CGFloat { left + CGFloat(log(f / 20) / log(1000)) * w }
            func py(_ db: Float) -> CGFloat {
                let c = CGFloat(min(14, max(-14, db)))
                return size.height / 2 - c / 15 * (size.height / 2 - 4)
            }

            for d in [-12, -6, 0, 6, 12] {
                let y = py(Float(d))
                var g = Path()
                g.move(to: CGPoint(x: left, y: y))
                g.addLine(to: CGPoint(x: left + w, y: y))
                ctx.stroke(g, with: .color(Color.gray.opacity(d == 0 ? 0.5 : 0.2)), lineWidth: 1)
                ctx.draw(Text("\(d > 0 ? "+" : "")\(d)").font(.system(size: 10)).foregroundColor(.gray), at: CGPoint(x: 16, y: y))
            }

            func path(_ v: [Float]) -> Path {
                var p = Path()
                for (i, val) in v.enumerated() where i < xs.count {
                    let pt = CGPoint(x: px(xs[i]), y: py(val))
                    if i == 0 { p.move(to: pt) } else { p.addLine(to: pt) }
                }
                return p
            }

            if curve.count == xs.count && after.count == xs.count {
                var combined: [Float] = []
                for i in 0..<xs.count { combined.append(curve[i] + after[i]) }
                ctx.stroke(path(combined), with: .color(Color(red: 0.72, green: 0.61, blue: 1.0)), lineWidth: 2)
            }
            if curve.count == xs.count {
                ctx.stroke(path(curve), with: .color(Color(red: 0.91, green: 0.87, blue: 0.66)), lineWidth: 2)
            }
        }
        .frame(height: 120)
        .background(Color(white: 0.07))
        .cornerRadius(6)
    }
}
