import SwiftUI
import UIKit

// The ledger look (frontend/src/styles/tokens.css, the owner's choice) under Liquid Glass (the iOS design the owner
// approved, 2026-12-07): ink on near-white paper, controls on glass floating over the content, green only for money in,
// red only for a real negative, figures with tabular digits so they line up, category tiles in soft tints.

private func token(_ light: UInt32, _ dark: UInt32) -> Color {
    func ui(_ hex: UInt32) -> UIColor {
        UIColor(red: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
    }
    return Color(UIColor { $0.userInterfaceStyle == .dark ? ui(dark) : ui(light) })
}

enum Tokens {
    // Dark is true black behind (2026-12-13, the mock-up's OLED dark), so the cards and the glass lift off it.
    static let bg = token(0xF4F5F2, 0x000000)
    static let surface = token(0xFFFFFF, 0x1C1C1E)
    static let surface2 = token(0xE9EBE6, 0x2C2C2E)
    static let text = token(0x16181D, 0xECEDEA)
    static let muted = token(0x565B64, 0xA4A9B0)
    static let faint = token(0x71767E, 0x8A8F96)
    static let border = token(0xE3E5E0, 0x2C2C2E)
    static let positive = token(0x1B7A4B, 0x5BC48A)
    static let negative = token(0xB4372B, 0xF08A7E)
    static let danger = token(0xB4372B, 0xF08A7E)

    /// Category tiles: (tint, ink) by hue, the same eight as the web's tokens.css (2026-12-12). None is the green of
    /// money in or the red of a real negative.
    /// The eight in the order the category form offers them (the server's category_icons.TINTS).
    static let tintNames = ["amber", "orange", "rose", "violet", "blue", "cyan", "olive", "slate"]
    static let tints: [String: (Color, Color)] = [
        "amber": (token(0xF7EBD3, 0x3A2E17), token(0x8A5A00, 0xF0C46A)),
        "orange": (token(0xFBE6D9, 0x3C2519), token(0xA84B16, 0xF5A06E)),
        "rose": (token(0xF8E3EA, 0x38212A), token(0x9E3A62, 0xF09ABA)),
        "violet": (token(0xECE5F8, 0x2A2338), token(0x5E43A3, 0xB9A3F2)),
        "blue": (token(0xE1EAF7, 0x1C2738), token(0x2C5696, 0x8DB4F0)),
        "cyan": (token(0xDDEFF3, 0x172C31), token(0x1E6A7A, 0x7FCBDD)),
        "olive": (token(0xECEEDB, 0x2B2D1C), token(0x5B6418, 0xC7CF7E)),
        "slate": (token(0xE9EBE6, 0x25282D), token(0x565B64, 0x9DA2A9)),
    ]
}

extension Font {
    /// Amounts: SF Pro with monospaced (tabular) digits, so they line up without a typewriter face (the owner's choice,
    /// 2026-12-12, in place of SF Mono).
    static func figure(_ size: CGFloat, weight: Font.Weight = .medium) -> Font {
        .system(size: size, weight: weight).monospacedDigit()
    }
}

/// Who is signed in and how they write money and days: the server's today, the person's one currency.
struct Books {
    let today: String
    let currency: String?
    var grouping: Grouping { Finode.grouping(for: currency) }
}

/// A page's hero: its one card, with the large continuous corner the glass controls are concentric with.
struct HeroCard<Content: View>: View {
    @ViewBuilder let content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 10) { content }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(20)
            .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 28, style: .continuous))
    }
}

/// A big figure in a hero.
struct HeroFigure: View {
    let text: String
    var color: Color = Tokens.text
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    var body: some View {
        // Whatever stands before the digits (a sign, the ₹) is smaller and quieter, so the number leads.
        let lead = String(text.prefix { !$0.isNumber })
        let digits = String(text.dropFirst(lead.count))
        Text("\(Text(lead).font(.figure(28, weight: .medium)).foregroundStyle(Tokens.muted))\(Text(digits))")
            .font(.figure(46, weight: .semibold))
            .tracking(-1)
            .foregroundStyle(color)
            .lineLimit(1)
            .minimumScaleFactor(0.55)
            // A new amount rolls its digits into place (2026-12-12); with Reduce Motion it simply changes.
            .contentTransition(reduceMotion ? .identity : .numericText())
            .animation(reduceMotion ? nil : .snappy(duration: 0.5), value: text)
            .accessibilityLabel(text)
    }
}

/// The phone's taps under the finger (2026-12-12): a firm one when something is saved, a warning when it was refused,
/// a light tick when a choice changes. iOS leaves them out itself when System Haptics is off.
@MainActor
enum Haptics {
    static func saved() { UINotificationFeedbackGenerator().notificationOccurred(.success) }
    static func refused() { UINotificationFeedbackGenerator().notificationOccurred(.error) }
    static func tick() { UISelectionFeedbackGenerator().selectionChanged() }
}

/// The shared row: an icon in its tile, the name, a quiet second line, the figure at the right.
struct ListRow: View {
    let icon: String?
    let title: String
    var line: String? = nil
    var figure: String? = nil
    var figureColor: Color = Tokens.text
    var subFigure: String? = nil
    /// The colour picked for the category the row leads with; nil: the icon's own.
    var tint: String? = nil
    /// The icon bare, with no tile behind it: an entry in a day card (2026-12-13).
    var bare = false

    var body: some View {
        HStack(spacing: 14) {
            if let icon {
                if bare { IconGlyph(name: icon, tint: tint) } else { IconTile(name: icon, tint: tint) }
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(title).foregroundStyle(Tokens.text).lineLimit(1)
                if let line, !line.isEmpty { Text(line).font(.footnote).foregroundStyle(Tokens.muted).lineLimit(1) }
            }
            Spacer(minLength: 8)
            if let figure {
                VStack(alignment: .trailing, spacing: 2) {
                    Text(figure).font(.figure(15)).foregroundStyle(figureColor).lineLimit(1)
                    if let subFigure { Text(subFigure).font(.caption).foregroundStyle(Tokens.muted) }
                }
            }
        }
        .padding(.vertical, 6)
        .contentShape(Rectangle())
    }
}

/// An entry as a row: money in is green with a +, money out has a −, a transfer has no sign. In a day card it leads
/// with the bare icon and says a second line only when the server has one (2026-12-13).
struct EntryRowView: View {
    let row: TransactionRow
    let books: Books
    var bare = true
    var body: some View {
        ListRow(
            icon: row.icon.flatMap { $0.isEmpty ? nil : $0 },
            title: row.title,
            line: row.line.map { $0.joint + $0.text }.joined(),
            figure: signedMoney(row.amount, books.grouping, books.currency, sign(ofKind: row.kind)),
            figureColor: row.kind == "income" ? Tokens.positive : Tokens.text,
            tint: row.tint,
            bare: bare)
    }
}

/// A budget bar: ink for what is spent, red when over, a tick at where the month has got to.
struct BudgetBar: View {
    let percent: Int
    var pace: Int? = nil
    var over = false
    /// The bar grows from empty when it first shows and springs to a new amount (2026-12-12); not with Reduce Motion.
    @State private var grown = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Tokens.surface2)
                Capsule().fill(over ? Tokens.negative : Tokens.text)
                    .frame(width: grown || reduceMotion ? geo.size.width * CGFloat(min(max(percent, 0), 100)) / 100 : 0)
                    .animation(reduceMotion ? nil : .spring(duration: 0.6, bounce: 0.15), value: percent)
                if let pace {
                    Capsule().fill(Tokens.muted).frame(width: 2, height: 14)
                        .offset(x: geo.size.width * CGFloat(min(max(pace, 0), 100)) / 100 - 1)
                }
            }
        }
        .frame(height: 8) // thicker (2026-12-13), as the mock-up draws it
        .onAppear {
            guard !grown else { return }
            withAnimation(reduceMotion ? nil : .spring(duration: 0.7, bounce: 0.15).delay(0.05)) { grown = true }
        }
        .accessibilityLabel("\(percent)% used")
    }
}

/// A plain list on the page's paper, rows parted by hairlines.
extension View {
    func pageList() -> some View {
        self.listStyle(.plain)
            .scrollContentBackground(.hidden)
            .background(Tokens.bg)
            // Room under the last card (2026-12-15): the tab bar shrinks while a page scrolls down and grows back when
            // it scrolls up, and at the end of a list the full bar sat over the last card. This keeps the last card
            // clear of the full bar, with a little air above it.
            .contentMargins(.bottom, 32, for: .scrollContent)
            // No › at the end of a row that opens something (the owner's choice, 2026-12-14).
            .navigationLinkIndicatorVisibility(.hidden)
    }

    /// A page's big title: it moves up into the bar as the page scrolls, small and at the left on every page (the
    /// owner's choice, 2026-12-23). Left alone, iOS centres a title when it fits between the bar's buttons and puts it
    /// at the left when it does not, so it differed from page to page. Before iOS 27.2 it still does.
    @ViewBuilder func bigTitle() -> some View {
        if #available(iOS 27.2, *) {
            self.navigationBarTitleDisplayMode(.large).toolbarTitleAlignment(.leading)
        } else {
            self.navigationBarTitleDisplayMode(.large)
        }
    }

    /// A row of a plain list: the paper behind it, the page's margins, a hairline under it.
    func pageRow() -> some View {
        self.listRowBackground(Tokens.bg)
            .listRowInsets(EdgeInsets(top: 0, leading: 20, bottom: 0, trailing: 20))
            .listRowSeparatorTint(Tokens.border)
    }

    /// A row of rows grouped on one rounded card (Budgets): the card's top corners on the first, its bottom ones on the
    /// last, a hairline between that starts after the icon.
    func cardRow(first: Bool, last: Bool, textInset: CGFloat = 48) -> some View {
        let r: CGFloat = 22
        return self
            .listRowBackground(
                UnevenRoundedRectangle(topLeadingRadius: first ? r : 0, bottomLeadingRadius: last ? r : 0,
                                       bottomTrailingRadius: last ? r : 0, topTrailingRadius: first ? r : 0,
                                       style: .continuous)
                    .fill(Tokens.surface)
                    .padding(.horizontal, 16)
            )
            .listRowInsets(EdgeInsets(top: 0, leading: 32, bottom: 0, trailing: 32))
            .listRowSeparator(last ? .hidden : .visible, edges: .bottom)
            .listRowSeparator(.hidden, edges: .top)
            .listRowSeparatorTint(Tokens.border)
            .alignmentGuide(.listRowSeparatorLeading) { _ in textInset }
            .alignmentGuide(.listRowSeparatorTrailing) { d in d.width }
    }

    /// A row of a list in a card (the owner's choice, 2026-12-13: every list whose rows open something sits in one),
    /// by its place in the list; `tiled` when the rows lead with a 40pt tile, so the hairline starts at the text.
    func listCardRow(_ index: Int, of count: Int, tiled: Bool = true) -> some View {
        cardRow(first: index == 0, last: index == count - 1, textInset: tiled ? 54 : 0)
    }

    /// A row of a day card (2026-12-13): the card's corners on its first and last rows, the hairline from the text,
    /// after the bare icon.
    func dayCardRow(first: Bool, last: Bool) -> some View {
        cardRow(first: first, last: last, textInset: IconGlyph.width + 14)
    }

    /// A hero or heading in a plain list: no separator, no row background.
    func pageBlock() -> some View {
        self.listRowBackground(Color.clear)
            .listRowInsets(EdgeInsets(top: 4, leading: 20, bottom: 4, trailing: 20))
            .listRowSeparator(.hidden)
    }
}

/// A day's heading over its card (2026-12-13, day cards): Today, Yesterday, Mon, 28 Sep (the year only for another
/// year's day), in sentence case, with what the day spent quiet at the right when it had more than one entry. Used as a
/// Section's header, so it stays pinned at the top while its day scrolls by, on the page's paper.
struct DayHeader: View {
    let date: String
    let books: Books
    var spent: String? = nil
    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(friendlyDate(date, today: books.today)).font(.subheadline.weight(.semibold)).foregroundStyle(Tokens.text)
            Spacer(minLength: 12)
            if let spent {
                Text("\(withCurrency(formatMoney(spent, books.grouping), books.currency)) spent")
                    .font(.footnote).foregroundStyle(Tokens.muted)
            }
        }
        .padding(.horizontal, 24)
        .padding(.top, 16)
        .padding(.bottom, 8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Tokens.bg)
        .listRowInsets(EdgeInsets())
        .accessibilityAddTraits(.isHeader)
    }
}

/// Rows by day in the order they came (newest first), for a list under day headings.
func byDay<Row>(_ rows: [Row], date: (Row) -> String) -> [(day: String, rows: [Row])] {
    var order: [String] = []
    var days: [String: [Row]] = [:]
    for row in rows {
        let day = date(row)
        if days[day] == nil { order.append(day) }
        days[day, default: []].append(row)
    }
    return order.map { ($0, days[$0]!) }
}

/// A section's heading inside a page.
struct SectionHeading: View {
    let text: String
    var body: some View {
        Text(text).font(.title3.weight(.bold)).foregroundStyle(Tokens.text).padding(.top, 14)
    }
}

/// The avatar that opens Settings, on glass in the toolbar.
struct Avatar: View {
    let initial: String
    var body: some View {
        Text(initial).font(.body.weight(.semibold)).foregroundStyle(Tokens.text).accessibilityLabel("Settings")
    }
}

/// When a screen could not be read: calm and centred, a quiet mark, a heading, the server's words and Try again
/// (2026-12-12). Nothing was lost, so no red.
struct LoadError: View {
    let message: String
    let retry: () -> Void
    var body: some View {
        VStack(spacing: 6) {
            Image(systemName: "icloud.slash")
                .font(.title3)
                .foregroundStyle(Tokens.muted)
                .frame(width: 48, height: 48)
                .background(Tokens.surface2, in: Circle())
                .padding(.bottom, 6)
                .accessibilityHidden(true)
            Text("Couldn’t load this").font(.headline).foregroundStyle(Tokens.text)
            Text(message).foregroundStyle(Tokens.muted).multilineTextAlignment(.center)
                .padding(.bottom, 10)
            Button("Try again", action: retry)
                .buttonStyle(.glass)
                .controlSize(.large)
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// While a screen is on its way: grey shapes where its hero and rows will be, instead of a spinner (2026-12-12).
/// They show only after a moment, so a quick load never flashes them, and pulse softly (still with Reduce Motion).
struct Placeholder: View {
    var hero = true
    var rows = 6
    @State private var shown = false
    @State private var dim = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if hero {
                    VStack(alignment: .leading, spacing: 12) {
                        bar(width: 90, height: 12)
                        bar(width: 170, height: 40, radius: 8)
                        bar(width: 210, height: 12)
                    }
                    .padding(20)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 28, style: .continuous))
                    .padding(.horizontal)
                    .padding(.bottom, 20)
                }
                ForEach(0..<rows, id: \.self) { row in
                    HStack(spacing: 14) {
                        RoundedRectangle(cornerRadius: 11, style: .continuous).fill(Tokens.surface2).frame(width: 44, height: 44)
                        VStack(alignment: .leading, spacing: 7) {
                            bar(width: CGFloat(110 + (row * 37) % 80), height: 13)
                            bar(width: 70, height: 10)
                        }
                        Spacer()
                        bar(width: 64, height: 13)
                    }
                    .padding(.horizontal)
                    .padding(.vertical, 8)
                }
            }
            .padding(.top, 8)
        }
        .scrollDisabled(true)
        .opacity(shown ? (dim ? 0.55 : 1) : 0)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Loading")
        .task {
            try? await Task.sleep(for: .milliseconds(300))
            withAnimation(.easeOut(duration: 0.25)) { shown = true }
            guard !reduceMotion else { return }
            withAnimation(.easeInOut(duration: 0.9).repeatForever(autoreverses: true)) { dim = true }
        }
    }

    private func bar(width: CGFloat, height: CGFloat, radius: CGFloat = 6) -> some View {
        RoundedRectangle(cornerRadius: radius).fill(Tokens.surface2).frame(width: width, height: height)
    }
}

/// A view's load: nothing yet, the answer, or why not.
enum Load<T> {
    case loading
    case loaded(T)
    case failed(String)

    /// Which of the three it is, so a change between them can be animated (the answer fades in over the placeholder).
    var phase: Int {
        switch self {
        case .loading: 0
        case .failed: 1
        case .loaded: 2
        }
    }
}

/// How a screen's answer arrives (2026-12-13): it fades in with a small rise over the placeholder, instead of
/// appearing at once. Nothing moves with Reduce Motion.
extension AnyTransition {
    static var arrive: AnyTransition { .opacity.combined(with: .offset(y: 10)) }
}

/// The Add page's bold colour for each kind (2026-12-13, the owner's choice, after Cash App): Expense red, Income
/// green, Transfer yellow, as the web's tokens.css draws them. Light pages are the full colour; dark ones a deep shade
/// with the bright colour on Save. Fixed colours, not dynamic ones: the page sets its own colour scheme for the
/// controls on it, so the colours are picked for the phone's scheme before that.
struct KindPaint {
    let page: Color
    let ink: Color
    let button: Color
    let buttonInk: Color
    /// The round mark in the kind sheet.
    let dot: Color
    let dotInk: Color
    /// The scheme the page's own controls (date picker, segmented controls) are drawn in.
    let scheme: ColorScheme

    var muted: Color { ink.opacity(0.78) }
    var faint: Color { ink.opacity(0.6) }
    /// Behind a row or a field on the page.
    var field: Color { ink.opacity(0.12) }
}

private func hex(_ value: UInt32) -> Color {
    Color(red: Double((value >> 16) & 0xFF) / 255, green: Double((value >> 8) & 0xFF) / 255, blue: Double(value & 0xFF) / 255)
}

extension Kind {
    func paint(dark: Bool) -> KindPaint {
        switch (self, dark) {
        case (.expense, false):
            KindPaint(page: hex(0xD6342A), ink: .white, button: .white, buttonInk: hex(0xB3261E), dot: hex(0xD6342A),
                      dotInk: .white, scheme: .dark)
        case (.income, false):
            KindPaint(page: hex(0x0C8446), ink: .white, button: .white, buttonInk: hex(0x0A6B39), dot: hex(0x0C8446),
                      dotInk: .white, scheme: .dark)
        case (.transfer, false):
            KindPaint(page: hex(0xFFC928), ink: hex(0x241C00), button: hex(0x241C00), buttonInk: hex(0xFFC928),
                      dot: hex(0xFFC928), dotInk: hex(0x241C00), scheme: .light)
        case (.expense, true):
            KindPaint(page: hex(0x4A1410), ink: hex(0xFFE4E0), button: hex(0xFF7A6B), buttonInk: hex(0x3A0703),
                      dot: hex(0xFF7A6B), dotInk: hex(0x3A0703), scheme: .dark)
        case (.income, true):
            KindPaint(page: hex(0x0B3A23), ink: hex(0xDAF8E7), button: hex(0x47D98F), buttonInk: hex(0x03230F),
                      dot: hex(0x47D98F), dotInk: hex(0x03230F), scheme: .dark)
        case (.transfer, true):
            KindPaint(page: hex(0x3A3003), ink: hex(0xFFF1BF), button: hex(0xFFC928), buttonInk: hex(0x241C00),
                      dot: hex(0xFFC928), dotInk: hex(0x241C00), scheme: .dark)
        }
    }

    /// The kind sheet's glyph and its line.
    var symbol: String {
        switch self {
        case .expense: "arrow.up.right"
        case .income: "arrow.down.left"
        case .transfer: "arrow.left.arrow.right"
        }
    }

    var hint: String {
        switch self {
        case .expense: "Money going out"
        case .income: "Money coming in"
        case .transfer: "Money between your accounts"
        }
    }
}

/// The app's prominent button: Liquid Glass's prominent style in the app's ink (near-black in light, near-white in
/// dark), with its label in the paper's colour. The system style picks the label's colour itself, and in dark mode it
/// settled on white a moment after the page showed, white on the near-white ink (2026-12-19: Fill envelopes and Cover
/// went blank). The label's colour set here, on the label itself, is the one it keeps.
struct InkProminentButtonStyle: PrimitiveButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        Button(role: configuration.role, action: configuration.trigger) {
            configuration.label.foregroundStyle(Tokens.bg)
        }
        .buttonStyle(.glassProminent)
    }
}

extension PrimitiveButtonStyle where Self == InkProminentButtonStyle {
    static var inkProminent: InkProminentButtonStyle { InkProminentButtonStyle() }
}

/// Views laid out left to right, wrapping onto as many lines as they need (Home's legend).
struct Wrap: Layout {
    var spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? .infinity
        var x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > width {
                y += line + spacing
                x = 0
                line = 0
            }
            x += size.width + spacing
            line = max(line, size.height)
            widest = max(widest, x - spacing)
        }
        return CGSize(width: proposal.width ?? widest, height: subviews.isEmpty ? 0 : y + line)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, line: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > bounds.minX && x + size.width > bounds.maxX {
                y += line + spacing
                x = bounds.minX
                line = 0
            }
            view.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            line = max(line, size.height)
        }
    }
}
