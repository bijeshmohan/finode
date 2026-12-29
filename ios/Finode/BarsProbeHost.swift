import SwiftUI

struct BarsProbeHost: View {
    var body: some View {
        NavigationStack {
            List { ForEach(["plain", "still", "settle", "card", "few"], id: \.self) { k in NavigationLink("open \(k)") { BarsProbePage(kind: k) } } }
        }
    }
}

struct BarsProbePage: View {
    let kind: String
    @State private var month = "2026-12"
    @State private var from: Double?
    private let books = Books(today: "2026-12-28", currency: "INR")
    private var bars: [PeriodBar] {
        let amounts = ["52000", "18000.5", "33462", "41800", "30100", "35400", "28750", "31200", "9000", "0", "-300", "24000", "61000", "192070.5", "12000", "7250"]
        let all = amounts.enumerated().map { i, a in
            let at = 2026 * 12 + 11 - (amounts.count - 1 - i)
            return MonthBar(month: String(format: "%04d-%02d", at / 12, at % 12 + 1), amount: a)
        }
        return PeriodBar.months(kind == "few" ? Array(all.suffix(3)) : all, shown: month)
    }

    var body: some View {
        List {
            if kind == "card" {
                HeroCard {
                    Text("Balance").foregroundStyle(Tokens.muted)
                    Text("₹1,92,070.50").font(.largeTitle)
                    CardBars(bars: bars, selected: month, books: books, start: $from) { month = $0 }
                }
            } else {
                PeriodBars(bars: bars, selected: month, books: books, start: $from) { month = $0 }.onPaper()
            }
            Section {
                Text(month).accessibilityIdentifier("shown")
                TimelineView(.periodic(from: .now, by: 0.2)) { _ in Text("from \(PeriodBars.probeLeft)").accessibilityIdentifier("window") }
                Button("far") { month = "2025-10" }
                ForEach(0..<20) { Text("Row \($0)") }
            }
        }
        .onAppear { (PeriodBars.probeStill, PeriodBars.probeSettles) = (kind == "still", kind == "settle") }
        .pageList()
        .id(month)
        .navigationTitle("Groceries")
        .navigationSubtitle("5 transactions")
        .bigTitle()
    }
}
