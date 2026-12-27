import Foundation
import WidgetKit

/// Keeps the home screen widgets' snapshot (Shared/WidgetSnapshot.swift) up to date: read when the app comes to the
/// front and after every change to the books, worded and formatted here so the widgets only draw it.
@MainActor
enum WidgetFeed {
    static func refresh(api: Api, books: Books) async {
        guard let home = try? await api.home() else { return }
        let days = (try? await api.comingUp())?.days ?? []
        let coming = days.flatMap { day in
            day.rows.map { row in
                WidgetSnapshot.Coming(
                    day: friendlyDate(day.date, today: books.today),
                    title: row.title,
                    amount: signedMoney(row.amount, books.grouping, books.currency, sign(ofKind: row.kind)))
            }
        }
        if snapshot(home, coming: coming, books: books).save() { WidgetCenter.shared.reloadAllTimelines() }
    }

    static func snapshot(_ home: HomeView, coming: [WidgetSnapshot.Coming], books: Books) -> WidgetSnapshot {
        let g = home.glance
        let over = g.hasBudget && g.left.hasPrefix("-")
        let figureValue = g.hasBudget ? (over ? String(g.left.dropFirst()) : g.left) : home.spent
        // Before a budget and with nothing spent, a ₹0 would say nothing: the widget says what fills it.
        let nothing = !g.hasBudget && sign(of: home.spent) == .none
        return WidgetSnapshot(
            label: g.hasBudget || nothing ? (over ? "Over budget" : "Left to spend") : "Spent",
            figure: nothing ? "No budget yet" : withCurrency(formatMoney(figureValue, books.grouping), books.currency),
            over: over,
            percent: g.hasBudget ? g.percent : nil,
            pace: g.hasBudget ? g.pace : nil,
            month: monthName(home.month),
            coming: Array(coming.prefix(3)),
            comingCount: coming.count,
            updated: .now,
            hint: nothing ? "Fill an envelope to see what is left." : nil)
    }
}
