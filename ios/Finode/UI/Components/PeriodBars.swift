import Charts
import SwiftUI

// A page's months as bars (the owner's choice, 2026-12-28; docs/developer/reference/ui-look.md, "Months as bars"): six at a
// time in Apple's own chart, swiped sideways for older ones; a tap goes to that month. Swiping only looks: the page
// stays on its month until a bar is tapped. There is no other way to choose a month.

/// One bar: a month, or a card's bill.
struct PeriodBar: Equatable, Identifiable {
    /// The month ("2026-12"), or the statement date of a card's cycle.
    let id: String
    /// "Dec", and "Now" for a card's cycle still open.
    let name: String
    let year: String
    let amount: String

    static func months(_ months: [MonthBar]?) -> [PeriodBar] {
        (months ?? []).map { bar in
            PeriodBar(id: bar.month, name: String(monthName(bar.month).prefix(3)), year: String(bar.month.prefix(4)), amount: bar.amount)
        }
    }

    /// Each bill by its statement's month; for the cycle still open, what was spent so far.
    static func bills(_ cycles: [CycleChoice]?) -> [PeriodBar] {
        let cycles = cycles ?? []
        guard cycles.count > 1 else { return [] }
        return cycles.reversed().map { cycle in
            PeriodBar(id: cycle.end, name: cycle.current ? "Now" : String(monthName(cycle.end).prefix(3)),
                      year: String(cycle.end.prefix(4)), amount: cycle.statementBalance ?? cycle.spent)
        }
    }
}

/// Where the bars stand: which six are looked at. Bar `i` fills the chart from `i` to `i + 1`.
struct BarWindow {
    static let shown = leastBars
    let bars: [PeriodBar]

    /// Fewer than six stand at the right, where the newest always is.
    var domain: ClosedRange<Double> { Double(min(0, bars.count - BarWindow.shown))...Double(bars.count) }

    /// The left edge once `id` has to be seen: where it was if the bar is in view, else with the bar in the middle.
    func start(_ id: String, from start: Double?) -> Double {
        let newest = Double(bars.count - BarWindow.shown)
        guard let i = bars.firstIndex(where: { $0.id == id }).map(Double.init), newest > 0 else { return newest }
        let now = start ?? newest
        if i >= now - 0.5, i + 1 <= now + Double(BarWindow.shown) + 0.5 { return min(max(now, 0), newest) }
        return min(max(i - 2, 0), newest)
    }

    /// The bars in view.
    func seen(_ start: Double) -> Range<Int> {
        let first = min(max(Int(start.rounded()), 0), max(bars.count - 1, 0))
        return first..<min(max(Int(start.rounded()) + BarWindow.shown, first), bars.count)
    }

    /// The year is said under the first bar in view and where another starts, and not at all while all of them are this
    /// year's (the owner's choice, 2026-12-28).
    func year(under i: Int, seen: Range<Int>, thisYear: String) -> String? {
        guard seen.contains(where: { bars[$0].year != thisYear }), i == seen.lowerBound || startsYear(i) else { return nil }
        return bars[i].year
    }

    func startsYear(_ i: Int) -> Bool { i > 0 && bars[i].year != bars[i - 1].year }
}

/// The room the bars take at the top of a page whose month has nothing in it, which says so in the middle of the rest.
let barsRoom: CGFloat = 130

struct PeriodBars: View {
    let bars: [PeriodBar]
    /// The bar of the month or the cycle the page shows.
    let selected: String
    let books: Books
    /// The left edge when the bars came or one was last tapped, kept by the page: its list is made anew for every month.
    @Binding var start: Double?
    let onPick: (String) -> Void
    /// The left edge now.
    @State private var left: Double
    /// The bars grow from the foot once, when their page is opened: nil in `start` says that they were not here yet.
    @State private var grown: Bool
    @ScaledMetric(relativeTo: .caption) private var plot: CGFloat = 72
    @ScaledMetric(relativeTo: .caption) private var line: CGFloat = 16
    @State private var tapped: Double?
    /// How wide one month is, and the amount over the month shown.
    @State private var month: CGFloat = 0
    @State private var amount: CGFloat = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    init(bars: [PeriodBar], selected: String, books: Books, start: Binding<Double?>, onPick: @escaping (String) -> Void) {
        self.bars = bars
        self.selected = selected
        self.books = books
        _start = start
        self.onPick = onPick
        _left = State(initialValue: BarWindow(bars: bars).start(selected, from: start.wrappedValue))
        _grown = State(initialValue: start.wrappedValue != nil)
    }

    private var thisYear: String { String(books.today.prefix(4)) }

    var body: some View {
        let window = BarWindow(bars: bars)
        let seen = window.seen(left)
        // As tall as the tallest in view, with room over it for the figure.
        let top = max(seen.map { height(bars[$0]) }.max() ?? 0, 0.01)
        // The room for the years never comes or goes under a finger, which would move the chart (it then loses its place).
        let years = bars.contains { $0.year != thisYear }
        let names = line * (years ? 2 : 1) + 6
        // The amount goes over the months beside it when it is wider than its own, but at either end of the chart only
        // inwards, or the chart would cut it (2026-12-29). Only the annotation's own alignment does that: the chart draws
        // what is in it in the middle, whatever its frame says, and `fit` heeds the end of all months, not of those in view.
        let wide = amount > month
        Chart {
            ForEach(Array(bars.enumerated()), id: \.element.id) { i, bar in
                if window.startsYear(i) {
                    RuleMark(x: .value("Year", Double(i)), yStart: .value("Foot", 0), yEnd: .value("Top", top * 1.28))
                        .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
                        .foregroundStyle(Tokens.muted.opacity(0.5))
                        .accessibilityHidden(true)
                }
                // Nothing, or less than nothing, is a stub: the month is still there to tap.
                BarMark(x: .value("Month", Double(i) + 0.5), y: .value("Amount", grown ? max(height(bar), top * 0.05) : top * 0.001), width: .fixed(34))
                    .cornerRadius(6)
                    .foregroundStyle(bar.id == selected ? Tokens.text : Tokens.text.opacity(0.17))
                    .annotation(position: .top, alignment: !wide ? .center : i == Int(left.rounded()) ? .leading : i == seen.last ? .trailing : .center,
                                spacing: 2, overflowResolution: .init(x: .disabled, y: .disabled)) {
                        if bar.id == selected {
                            figure(bar).foregroundStyle(Tokens.text).opacity(grown ? 1 : 0)
                        }
                    }
                    // The names go with the bars: as the chart's axis they were gone while the bars moved.
                    .annotation(position: .bottom, spacing: 4, overflowResolution: .init(x: .disabled, y: .disabled)) {
                        VStack(spacing: 1) {
                            Text(bar.name)
                                .font(.caption.weight(bar.id == selected ? .semibold : .regular))
                            if years { Text(window.year(under: i, seen: seen, thisYear: thisYear) ?? " ").font(.caption2) }
                        }
                        .foregroundStyle(bar.id == selected ? Tokens.text : Tokens.muted)
                    }
                    .accessibilityLabel(bar.name == "Now" ? "This cycle" : "\(monthName(bar.id)) \(bar.year)")
                    .accessibilityValue(withCurrency(formatMoney(bar.amount, books.grouping), books.currency))
            }
        }
        .chartXScale(domain: window.domain)
        .chartYScale(domain: (-top * 1.28 * Double(names / plot))...(top * 1.28))
        .chartYAxis(.hidden)
        .chartXAxis(.hidden)
        .chartScrollableAxes(.horizontal)
        .chartXVisibleDomain(length: Double(BarWindow.shown))
        .chartScrollTargetBehavior(.valueAligned(unit: 1))
        .chartScrollPosition(x: $left)
        // The chart's own alignment stops a little beside a month (tried on the simulator, 2026-12-29), so once the bars
        // stand still they are put on the nearest one.
        .task(id: left) {
            guard left != left.rounded() else { return }
            try? await Task.sleep(for: .milliseconds(150))
            if !Task.isCancelled { withAnimation(reduceMotion ? nil : .snappy) { left = left.rounded() } }
        }
        // A page that opens sometimes has its chart at the oldest months, whatever it was told (seen on the simulator,
        // 2026-12-31). Only a place that changes is heeded, so it is told again, a hair beside, which the task above ends:
        // at once, and when the page has come in.
        .task {
            for wait in [0, 500] where bars.count > BarWindow.shown {
                try? await Task.sleep(for: .milliseconds(wait))
                if !Task.isCancelled, left == left.rounded() { left -= 0.01 }
            }
        }
        // A tap picks; the chart's own selection would also follow a finger held on it, a page for every bar passed.
        .chartXSelection(value: $tapped)
        .chartGesture { chart in
            SpatialTapGesture().onEnded { chart.selectXValue(at: $0.location.x) }
        }
        .onChange(of: tapped) { _, at in
            guard let at else { return }
            tapped = nil
            let i = Int(at.rounded(.down))
            if bars.indices.contains(i), bars[i].id != selected {
                start = left.rounded()
                onPick(bars[i].id)
            }
        }
        // A month gone to another way (an empty month's button) brings its bar into view.
        .onChange(of: selected) { _, id in left = window.start(id, from: left) }
        .animation(reduceMotion ? nil : .smooth(duration: 0.25), value: top)
        .onAppear {
            guard !grown else { return }
            start = left
            // A moment late, so that it is seen while the page comes in from the right.
            withAnimation(reduceMotion ? nil : .smooth(duration: 0.35).delay(0.12)) { grown = true }
        }
        .frame(height: plot + names)
        .onGeometryChange(for: CGFloat.self) { $0.size.width / CGFloat(BarWindow.shown) } action: { month = $0 }
        .background {
            if let bar = bars.first(where: { $0.id == selected }) {
                figure(bar).hidden().onGeometryChange(for: CGFloat.self) { $0.size.width } action: { amount = $0 }
            }
        }
        .dynamicTypeSize(...DynamicTypeSize.accessibility1)
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Months")
    }

    private func figure(_ bar: PeriodBar) -> some View {
        Text(shortAmount(bar.amount, books.currency)).font(.figure(.caption2, weight: .semibold)).fixedSize()
    }

    /// Only for drawing: what is written is the amount itself. What is owed comes above zero too, as on its page.
    private func height(_ bar: PeriodBar) -> Double { max(Double(bar.amount) ?? 0, 0) }
}

/// The bars at the top of a list with no figure (Transactions, a category, a tag).
struct PageBars: View {
    let bars: [PeriodBar]
    let selected: String
    let books: Books
    @Binding var start: Double?
    let onPick: (String) -> Void

    var body: some View {
        if !bars.isEmpty {
            // The section's header, not a row, as in PageHero: iOS cuts a section's rows to the shape of a card, which took
            // the corner off the last month's amount (2026-12-29).
            Section {} header: {
                PeriodBars(bars: bars, selected: selected, books: books, start: $start, onPick: onPick)
                    .textCase(nil)
                    .listRowInsets(EdgeInsets())
            }
        }
    }
}

/// The bars under a page's figure and its line.
struct HeroBars: View {
    let bars: [PeriodBar]
    let selected: String
    let books: Books
    @Binding var start: Double?
    let onPick: (String) -> Void

    var body: some View {
        if !bars.isEmpty {
            PeriodBars(bars: bars, selected: selected, books: books, start: $start, onPick: onPick)
                .padding(.top, 6)
        }
    }
}
