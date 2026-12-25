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
    /// 2026-12-12, in place of SF Mono). One of iOS's text styles, so an amount grows with the phone's text size as the
    /// words beside it do (2026-12-24).
    static func figure(_ style: Font.TextStyle, weight: Font.Weight = .medium) -> Font {
        .system(style, weight: weight).monospacedDigit()
    }

    /// A page's one big amount, larger than any text style. Whoever draws it scales `size` with the phone's text.
    static func bigFigure(_ size: CGFloat, weight: Font.Weight = .medium) -> Font {
        .system(size: size, weight: weight).monospacedDigit()
    }
}

/// Who is signed in and how they write money and days: the server's today, the person's one currency.
struct Books {
    let today: String
    let currency: String?
    var grouping: Grouping { Finode.grouping(for: currency) }
}

/// How far under its title every page starts (2026-12-24: it had differed from page to page). `pageList` sets it once
/// for every list; a page never adds its own.
let titleGap: CGFloat = 8

/// A page's hero: the list's first section, one row with the page's figure and what explains it. `notes` go under the
/// card as the section's footer (an account's description, a person's phone).
struct HeroCard<Content: View>: View {
    var notes: [String] = []
    @ViewBuilder let content: Content
    var body: some View {
        Section {
            VStack(alignment: .leading, spacing: 10) { content }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.vertical, 6)
        } footer: {
            if !notes.isEmpty {
                VStack(alignment: .leading, spacing: 4) { ForEach(notes, id: \.self) { Text($0) } }
            }
        }
    }
}

/// A big figure in a hero.
struct HeroFigure: View {
    let text: String
    var color: Color = Tokens.text
    var size: CGFloat = 46
    @ScaledMetric(relativeTo: .largeTitle) private var scale: CGFloat = 1
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    var body: some View {
        // Whatever stands before the digits (a sign, the ₹) is smaller and quieter, so the number leads.
        let lead = String(text.prefix { !$0.isNumber })
        let digits = String(text.dropFirst(lead.count))
        Text("\(Text(lead).font(.bigFigure(size * scale * 0.61)).foregroundStyle(Tokens.muted))\(Text(digits))")
            .font(.bigFigure(size * scale, weight: .semibold))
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
    /// A list of names alone (Categories): the smaller tile iOS Settings has, reaching into the row's own margins, so
    /// the row is no taller than one without an icon (the owner's choice, 2026-12-24).
    var compact = false
    @Environment(\.dynamicTypeSize) private var size

    var body: some View {
        RowStack(spacing: 14) {
            if let icon {
                if bare {
                    IconGlyph(name: icon, tint: tint)
                } else if compact {
                    // At the accessibility sizes the name goes under the tile, which then needs its whole height.
                    IconTile(name: icon, size: 30, tint: tint).padding(.vertical, size.isAccessibilitySize ? 0 : -5)
                } else {
                    IconTile(name: icon, tint: tint)
                }
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(title).foregroundStyle(Tokens.text).lineLimit(1)
                if let line, !line.isEmpty { Text(line).font(.footnote).foregroundStyle(Tokens.muted).lineLimit(1) }
            }
            Spacer(minLength: 8)
            if let figure {
                VStack(alignment: .trailing, spacing: 2) {
                    Text(figure).font(.figure(.callout)).foregroundStyle(figureColor).lineLimit(1)
                    if let subFigure { Text(subFigure).font(.caption).foregroundStyle(Tokens.muted) }
                }
            }
        }
        .contentShape(Rectangle())
    }
}

/// A row's parts side by side, or one under the other at the accessibility text sizes, where a name and an amount have
/// no room beside each other (as iOS's own Settings does).
struct RowStack<Content: View>: View {
    var spacing: CGFloat = 12
    @ViewBuilder let content: Content
    @Environment(\.dynamicTypeSize) private var size

    var body: some View {
        let layout = size.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: 4)) : AnyLayout(HStackLayout(spacing: spacing))
        layout { content }.frame(maxWidth: .infinity, alignment: .leading)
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

/// A budget bar: iOS's own progress bar, ink for what is spent, red when over.
struct BudgetBar: View {
    let percent: Int
    var over = false
    var body: some View {
        ProgressView(value: Double(min(max(percent, 0), 100)), total: 100)
            .tint(over ? Tokens.negative : Tokens.text)
            .animation(.default, value: percent)
            .accessibilityLabel("\(percent)% used")
    }
}

extension View {
    /// Every page's list: iOS's own inset grouped one (the owner's rule, 2026-12-24: the platform's parts, not our own),
    /// so its cards, margins, separators and headings are the system's. Only the paper behind it is ours.
    func pageList(room: CGFloat = 0) -> some View {
        self.listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Tokens.bg)
            .contentMargins(.top, titleGap + room, for: .scrollContent)
            // Room under the last card (2026-12-15): the tab bar shrinks while a page scrolls down and grows back when
            // it scrolls up, and at the end of a list the full bar sat over the last card. This keeps the last card
            // clear of the full bar, with a little air above it.
            .contentMargins(.bottom, 32, for: .scrollContent)
    }

    /// `pageList` with a bar that stays under the page's title as the list scrolls behind it (Categories' switch).
    func pageList(under bar: some View) -> some View {
        modifier(ListUnderBar(bar: bar))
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

    /// A row that is not a card's: a switch, a row of buttons or a quiet line, straight on the page's paper.
    func onPaper() -> some View {
        self.listRowBackground(Color.clear)
            .listRowInsets(EdgeInsets())
            .listRowSeparator(.hidden)
    }
}

/// A day's heading, the header of its section (2026-12-13, day cards): Today, Yesterday, Mon, 28 Sep (the year only for
/// another year's day), with what the day spent at the right when it had more than one entry. It looks as iOS draws a
/// section's header, and scrolls with its day.
struct DayHeader: View {
    let date: String
    let books: Books
    var spent: String? = nil
    var body: some View {
        TotalHeader(text: friendlyDate(date, today: books.today),
                    total: spent.map { "\(withCurrency(formatMoney($0, books.grouping), books.currency)) spent" })
    }
}

/// A section's header with a quiet total at the right.
struct TotalHeader: View {
    let text: String
    let total: String?
    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(text)
            Spacer(minLength: 12)
            if let total { Text(total).font(.footnote).monospacedDigit().foregroundStyle(Tokens.muted) }
        }
        .accessibilityElement(children: .combine)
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

/// The avatar that opens Settings, on glass in the toolbar.
struct Avatar: View {
    let initial: String
    var body: some View {
        Text(initial).font(.body.weight(.semibold)).foregroundStyle(Tokens.text).accessibilityLabel("Settings")
    }
}

/// When a screen could not be read: iOS's own page for that, with the server's words and Try again. Nothing was lost,
/// so no red.
struct LoadError: View {
    let message: String
    let retry: () -> Void
    var body: some View {
        EmptyPage(symbol: "icloud.slash", title: "Couldn’t load this", text: message) {
            Button("Try again", action: retry).buttonStyle(.glass)
        }
    }
}

/// A page about one thing (an account, a person) that is no longer there: trying again would not bring it back.
struct GoneError: View {
    /// What it was: "account", "envelope", "category", "person" or "transaction".
    let what: String
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        EmptyPage(symbol: "questionmark.circle", title: "This \(what) is gone", text: "It was deleted, or the link to it is wrong.") {
            Button("Go back") { dismiss() }.buttonStyle(.glass)
        }
    }
}

/// What a page or list shows when it has nothing to show (2026-12-25; ui-look.md, "Empty screens"): iOS's own view for
/// it, with a symbol, a short title, one sentence and at most one button. The button is `.inkProminent` for a first step
/// (it opens the form itself) and `.glass` when it only leads to where there is something; all done has none.
struct EmptyPage<Actions: View>: View {
    let symbol: String
    let title: String
    let text: String
    @ViewBuilder let actions: Actions

    var body: some View {
        ContentUnavailableView {
            Label(title, systemImage: symbol)
        } description: {
            Text(text)
        } actions: {
            actions.controlSize(.large)
        }
    }
}

extension EmptyPage where Actions == EmptyView {
    init(symbol: String, title: String, text: String) {
        self.init(symbol: symbol, title: title, text: text) { EmptyView() }
    }
}

extension View {
    /// What a list shows in the middle of the page when nothing else is on it. It scrolls at the accessibility text
    /// sizes, where it can be taller than the page. `under`: room for a bar over the list's top.
    func whenEmpty(_ empty: Bool, under bar: CGFloat = 0, @ViewBuilder _ page: () -> some View) -> some View {
        modifier(WhenEmpty(empty: empty, bar: bar, page: page()))
    }
}

private struct WhenEmpty<Page: View>: ViewModifier {
    let empty: Bool
    let bar: CGFloat
    let page: Page
    @Environment(\.dynamicTypeSize) private var size

    func body(content: Content) -> some View {
        content.overlay {
            if empty {
                if size.isAccessibilitySize {
                    ScrollView { page.padding(.vertical, 24) }.padding(.top, bar)
                } else {
                    page.padding(.top, bar)
                }
            }
        }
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
            .padding(.top, titleGap)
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

private func hex(_ value: UInt32) -> Color {
    Color(red: Double((value >> 16) & 0xFF) / 255, green: Double((value >> 8) & 0xFF) / 255, blue: Double(value & 0xFF) / 255)
}

/// The round mark of each kind (2026-12-25, the owner's choice): Expense red, Income green, Transfer yellow, as the web's
/// tokens.css draws them. It is the only place a kind's colour shows: the record page keeps the app's own colours.
struct KindDot: View {
    let kind: Kind
    var size: CGFloat = 24
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let (dot, ink) = colours
        Image(systemName: kind.symbol)
            .font(.system(size: size * 0.45, weight: .bold))
            .foregroundStyle(ink)
            .frame(width: size, height: size)
            .background(dot, in: Circle())
            .accessibilityHidden(true)
    }

    private var colours: (Color, Color) {
        switch (kind, scheme == .dark) {
        case (.expense, false): (hex(0xD6342A), .white)
        case (.expense, true): (hex(0xFF7A6B), hex(0x3A0703))
        case (.income, false): (hex(0x0C8446), .white)
        case (.income, true): (hex(0x47D98F), hex(0x03230F))
        case (.transfer, _): (hex(0xFFC928), hex(0x241C00))
        }
    }
}

extension Kind {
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

/// `pageList(under:)`. The bar takes no height of its own from the page: with one, iOS worked out the title's height and
/// the bar's in turns while the big title shrank, each undoing the other, and the title blinked (2026-12-24). The list
/// leaves the room instead, and the bar is drawn over it, placed by the list's own scroll. What brings the soft edge the
/// rows fade into down to the bar is a copy of it, too faint to see, in a `safeAreaBar` without height (iOS draws no edge
/// for a hidden one, and a bar shown there gets no taps); only while rows are behind it, or the edge blurs the big title.
private struct ListUnderBar<Bar: View>: ViewModifier {
    let bar: Bar
    /// The bar's height, as a segmented control with its gaps has until it is measured.
    @State private var height: CGFloat = 47
    /// Where the bar starts: under the top bar and its title, and further down while the page is pulled past its top.
    @State private var top: CGFloat?
    /// Whether rows are behind the bar.
    @State private var scrolled = false

    func body(content: Content) -> some View {
        content
            .pageList(room: height)
            .onScrollGeometryChange(for: CGFloat.self) { max($0.contentInsets.top, -$0.contentOffset.y) } action: { top = $1 }
            .onScrollGeometryChange(for: Bool.self) { $0.contentOffset.y + $0.contentInsets.top > 1 } action: { scrolled = $1 }
            .safeAreaBar(edge: .top, spacing: 0) {
                Color.clear.frame(height: 0).overlay(alignment: .top) {
                    if scrolled {
                        bar.fixedSize(horizontal: false, vertical: true)
                            .opacity(0.02).allowsHitTesting(false).accessibilityHidden(true)
                    }
                }
            }
            .overlay(alignment: .top) {
                bar.fixedSize(horizontal: false, vertical: true)
                    .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { height = $0 }
                    .offset(y: top ?? 0)
                    .opacity(top == nil ? 0 : 1)
                    .frame(maxHeight: .infinity, alignment: .top)
                    .ignoresSafeArea(edges: .top)
            }
    }
}
