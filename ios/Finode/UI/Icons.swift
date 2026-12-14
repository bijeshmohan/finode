import SwiftUI

// The fixed category icon set (frontend/src/components/category-icons.json), bundled from its one source so the web
// app and this one draw a category with the same mark. The app's own controls use SF Symbols, as iOS apps do.

enum IconBook {
    private static let book: (paths: [String: String], types: [String: String], tints: [String: String]) = {
        guard let url = Bundle.main.url(forResource: "category-icons", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
        else { return ([:], [:], [:]) }
        return ((json["paths"] as? [String: String]) ?? [:], (json["types"] as? [String: String]) ?? [:],
                (json["tints"] as? [String: String]) ?? [:])
    }()

    /// The soft tint an icon's tile takes (category-icons.json's `tints`, as on the web): slate for system marks and
    /// anything the set does not know.
    static func tint(_ name: String) -> String {
        book.tints[name] ?? book.types[name].flatMap { book.tints[$0] } ?? "slate"
    }

    /// The icons a new category can take, in their groups ("Food and home": shopping-cart, utensils…).
    static let groups: [(name: String, icons: [String])] = {
        guard let url = Bundle.main.url(forResource: "category-icons", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let groups = json["groups"] as? [[String: Any]]
        else { return [] }
        return groups.compactMap { g in
            guard let name = g["name"] as? String, let icons = g["icons"] as? [String] else { return nil }
            return (name, icons)
        }
    }()

    nonisolated(unsafe) private static var cache: [String: Path] = [:]
    private static let lock = NSLock()

    /// A category icon by its name, or an account type's (`assets.cash`); the dashed circle when it is not in the set.
    static func path(_ name: String) -> Path {
        lock.lock()
        defer { lock.unlock() }
        if let hit = cache[name] { return hit }
        let markup = book.paths[name] ?? book.types[name].flatMap { book.paths[$0] } ?? book.paths["circle-dashed"] ?? ""
        let built = SVGMarkup.path(markup)
        cache[name] = built
        return built
    }
}

/// A finode icon drawn as a 24-point stroke, scaled to `size`.
struct FinIcon: View {
    let name: String
    var size: CGFloat = 22
    var color: Color = Tokens.text

    var body: some View {
        IconBook.path(name)
            .applying(CGAffineTransform(scaleX: size / 24, y: size / 24))
            .stroke(color, style: StrokeStyle(lineWidth: 2 * size / 24, lineCap: .round, lineJoin: .round))
            .frame(width: size, height: size)
            .accessibilityHidden(true)
    }
}

/// An icon in its tile: the iOS rounded square (continuous corners, as Settings draws its icons) in the icon's soft
/// tint, the icon in the tint's deep shade. The tints are the web's and Android's; the shape is each platform's own
/// (the owner's choice, 2026-12-13: a rounded square here, a circle on Android).
struct IconTile: View {
    let name: String
    var size: CGFloat = 40
    /// The colour picked for the category (2026-12-13); nil: the icon's own.
    var tint: String? = nil

    var body: some View {
        let (ground, ink) = Tokens.tints[tint ?? IconBook.tint(name)] ?? (Tokens.surface2, Tokens.muted)
        FinIcon(name: name, size: size / 2, color: ink)
            .frame(width: size, height: size)
            .background(ground, in: RoundedRectangle(cornerRadius: size * 0.26, style: .continuous))
    }
}

/// A category's icon on its own, in its tint's deep shade, nothing behind it: how an entry leads in a day card (the
/// owner's choice, 2026-12-13, direction B of project files txn-list/). A fixed 24pt column, so names line up.
struct IconGlyph: View {
    let name: String
    /// The colour picked for the category (2026-12-13); nil: the icon's own.
    var tint: String? = nil

    var body: some View {
        let ink = Tokens.tints[tint ?? IconBook.tint(name)]?.1 ?? Tokens.muted
        FinIcon(name: name, size: 22, color: ink).frame(width: IconGlyph.width)
    }

    static let width: CGFloat = 24
}

/// Plain SVG (path, circle, ellipse, rect, line, polyline, polygon) to a SwiftUI path, in a 24×24 box.
enum SVGMarkup {
    private static let element = try! NSRegularExpression(pattern: "<(path|circle|rect|line|polyline|polygon|ellipse)\\b([^>]*)>")
    private static let attribute = try! NSRegularExpression(pattern: "([\\w-]+)=\"([^\"]*)\"")

    static func path(_ markup: String) -> Path {
        var out = Path()
        let ns = markup as NSString
        for m in element.matches(in: markup, range: NSRange(location: 0, length: ns.length)) {
            let tag = ns.substring(with: m.range(at: 1))
            let attrs = ns.substring(with: m.range(at: 2)) as NSString
            var a: [String: String] = [:]
            for am in attribute.matches(in: attrs as String, range: NSRange(location: 0, length: attrs.length)) {
                a[attrs.substring(with: am.range(at: 1))] = attrs.substring(with: am.range(at: 2))
            }
            func f(_ k: String) -> CGFloat { CGFloat(Double(a[k] ?? "") ?? 0) }
            switch tag {
            case "path": out.addPath(PathData.parse(a["d"] ?? ""))
            case "circle": out.addEllipse(in: CGRect(x: f("cx") - f("r"), y: f("cy") - f("r"), width: 2 * f("r"), height: 2 * f("r")))
            case "ellipse": out.addEllipse(in: CGRect(x: f("cx") - f("rx"), y: f("cy") - f("ry"), width: 2 * f("rx"), height: 2 * f("ry")))
            case "rect":
                let r = a["rx"] != nil ? f("rx") : f("ry")
                out.addRoundedRect(in: CGRect(x: f("x"), y: f("y"), width: f("width"), height: f("height")), cornerSize: CGSize(width: r, height: r))
            case "line":
                out.move(to: CGPoint(x: f("x1"), y: f("y1")))
                out.addLine(to: CGPoint(x: f("x2"), y: f("y2")))
            default:
                let n = (a["points"] ?? "").split(whereSeparator: { $0 == " " || $0 == "," }).compactMap { Double($0) }.map { CGFloat($0) }
                var points: [CGPoint] = []
                var i = 0
                while i + 1 < n.count { points.append(CGPoint(x: n[i], y: n[i + 1])); i += 2 }
                if let first = points.first {
                    out.move(to: first)
                    points.dropFirst().forEach { out.addLine(to: $0) }
                    if tag == "polygon" { out.closeSubpath() }
                }
            }
        }
        return out
    }
}

/// SVG path data (M L H V C S Q T A Z, absolute and relative) to a path.
enum PathData {
    static func parse(_ d: String) -> Path {
        var tokens: [String] = []
        var number = ""
        func flush() { if !number.isEmpty { tokens.append(number); number = "" } }
        for ch in d {
            if ch.isLetter && ch != "e" && ch != "E" {
                flush(); tokens.append(String(ch))
            } else if ch == "," || ch == " " || ch == "\n" || ch == "\t" {
                flush()
            } else if ch == "-" && !number.isEmpty && !number.hasSuffix("e") && !number.hasSuffix("E") {
                flush(); number = "-"
            } else if ch == "." && number.contains(".") {
                flush(); number = "."
            } else {
                number.append(ch)
            }
        }
        flush()

        var path = Path()
        var i = 0
        var cmd: Character = "M"
        var current = CGPoint.zero
        var start = CGPoint.zero
        var lastControl: CGPoint?
        var lastCmd: Character = "M"

        func next() -> CGFloat {
            defer { i += 1 }
            return i < tokens.count ? CGFloat(Double(tokens[i]) ?? 0) : 0
        }
        func hasNumber() -> Bool { i < tokens.count && Double(tokens[i]) != nil }
        func flag() -> Bool {
            // Arc flags may be written without separators ("a1 1 0 011 1"): take one digit.
            guard i < tokens.count else { return false }
            let t = tokens[i]
            if t.count > 1, let first = t.first, first == "0" || first == "1" {
                tokens[i] = String(t.dropFirst())
                return first == "1"
            }
            i += 1
            return t == "1"
        }

        while i < tokens.count {
            if let c = tokens[i].first, tokens[i].count == 1, c.isLetter {
                cmd = c
                i += 1
            }
            let rel = cmd.isLowercase
            let base = rel ? current : .zero
            switch cmd.uppercased().first! {
            case "M":
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                path.move(to: p); current = p; start = p
                cmd = rel ? "l" : "L"
                lastControl = nil
            case "L":
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                path.addLine(to: p); current = p; lastControl = nil
            case "H":
                let p = CGPoint(x: (rel ? current.x : 0) + next(), y: current.y)
                path.addLine(to: p); current = p; lastControl = nil
            case "V":
                let p = CGPoint(x: current.x, y: (rel ? current.y : 0) + next())
                path.addLine(to: p); current = p; lastControl = nil
            case "C":
                let c1 = CGPoint(x: base.x + next(), y: base.y + next())
                let c2 = CGPoint(x: base.x + next(), y: base.y + next())
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                path.addCurve(to: p, control1: c1, control2: c2); current = p; lastControl = c2
            case "S":
                let c1 = (lastCmd == "C" || lastCmd == "S") && lastControl != nil
                    ? CGPoint(x: 2 * current.x - lastControl!.x, y: 2 * current.y - lastControl!.y) : current
                let c2 = CGPoint(x: base.x + next(), y: base.y + next())
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                path.addCurve(to: p, control1: c1, control2: c2); current = p; lastControl = c2
            case "Q":
                let c = CGPoint(x: base.x + next(), y: base.y + next())
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                path.addQuadCurve(to: p, control: c); current = p; lastControl = c
            case "T":
                let c = (lastCmd == "Q" || lastCmd == "T") && lastControl != nil
                    ? CGPoint(x: 2 * current.x - lastControl!.x, y: 2 * current.y - lastControl!.y) : current
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                path.addQuadCurve(to: p, control: c); current = p; lastControl = c
            case "A":
                let rx = abs(next()), ry = abs(next()), rotation = next()
                let large = flag(), sweep = flag()
                let p = CGPoint(x: base.x + next(), y: base.y + next())
                arc(&path, from: current, to: p, rx: rx, ry: ry, degrees: rotation, large: large, sweep: sweep)
                current = p; lastControl = nil
            case "Z":
                path.closeSubpath(); current = start; lastControl = nil
            default:
                i += 1
            }
            lastCmd = cmd.uppercased().first!
            // A command letter with no numbers after it (Z) must not loop on the same token.
            if cmd.uppercased() == "Z", hasNumber() { cmd = rel ? "l" : "L" }
        }
        return path
    }

    /// An SVG elliptical arc, by the endpoint-to-centre conversion of the SVG spec (appendix B.2.4).
    private static func arc(_ path: inout Path, from p0: CGPoint, to p1: CGPoint, rx rx0: CGFloat, ry ry0: CGFloat,
                            degrees: CGFloat, large: Bool, sweep: Bool) {
        if p0 == p1 { return }
        if rx0 == 0 || ry0 == 0 { path.addLine(to: p1); return }
        let phi = degrees * .pi / 180
        let cosP = cos(phi), sinP = sin(phi)
        let dx = (p0.x - p1.x) / 2, dy = (p0.y - p1.y) / 2
        let x1 = cosP * dx + sinP * dy, y1 = -sinP * dx + cosP * dy
        var rx = rx0, ry = ry0
        let lambda = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry)
        if lambda > 1 { rx *= sqrt(lambda); ry *= sqrt(lambda) }
        let num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
        let den = rx * rx * y1 * y1 + ry * ry * x1 * x1
        var coef = sqrt(max(0, num / den))
        if large == sweep { coef = -coef }
        let cx1 = coef * rx * y1 / ry, cy1 = -coef * ry * x1 / rx
        let cx = cosP * cx1 - sinP * cy1 + (p0.x + p1.x) / 2
        let cy = sinP * cx1 + cosP * cy1 + (p0.y + p1.y) / 2
        func angle(_ ux: CGFloat, _ uy: CGFloat, _ vx: CGFloat, _ vy: CGFloat) -> CGFloat {
            let a = atan2(ux * vy - uy * vx, ux * vx + uy * vy)
            return a
        }
        let theta1 = angle(1, 0, (x1 - cx1) / rx, (y1 - cy1) / ry)
        var delta = angle((x1 - cx1) / rx, (y1 - cy1) / ry, (-x1 - cx1) / rx, (-y1 - cy1) / ry)
        if !sweep && delta > 0 { delta -= 2 * .pi }
        if sweep && delta < 0 { delta += 2 * .pi }
        // Draw as cubic segments of at most a quarter turn each, on the unit circle mapped onto the ellipse.
        let segments = max(1, Int(ceil(abs(delta) / (.pi / 2))))
        let step = delta / CGFloat(segments)
        let k = 4 / 3 * tan(step / 4)
        func point(_ t: CGFloat) -> CGPoint {
            CGPoint(x: cx + rx * cos(t) * cosP - ry * sin(t) * sinP, y: cy + rx * cos(t) * sinP + ry * sin(t) * cosP)
        }
        func derivative(_ t: CGFloat) -> CGPoint {
            CGPoint(x: -rx * sin(t) * cosP - ry * cos(t) * sinP, y: -rx * sin(t) * sinP + ry * cos(t) * cosP)
        }
        var t = theta1
        for _ in 0..<segments {
            let t2 = t + step
            let a = point(t), b = point(t2), da = derivative(t), db = derivative(t2)
            path.addCurve(to: b,
                          control1: CGPoint(x: a.x + k * da.x, y: a.y + k * da.y),
                          control2: CGPoint(x: b.x - k * db.x, y: b.y - k * db.y))
            t = t2
        }
    }
}
