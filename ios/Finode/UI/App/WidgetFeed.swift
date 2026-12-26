import Foundation
import WidgetKit

/// Keeps the home screen widgets' snapshot (Shared/WidgetSnapshot.swift) up to date: read when the app comes to the
/// front and after every change to the books, worded and formatted here so the widgets only draw it.
@MainActor
enum WidgetFeed {
    static func refresh(api: Api, books: Books) async {
        guard let home = try? await api.home() else { return }
        let days = (try? await api.comingUp())?.days ?? []
        let g = home.glance
        let over = g.hasBudget && g.left.hasPrefix("-")
        let figureValue = g.hasBudget ? (over ? String(g.left.dropFirst()) : g.left) : home.spent
        let coming = days.flatMap { day in
            day.rows.map { row in
                WidgetSnapshot.Coming(
                    day: friendlyDate(day.date, today: books.today),
                    title: row.title,
                    amount: signedMoney(row.amount, books.grouping, books.currency, sign(ofKind: row.kind)))
            }
        }
        let snapshot = WidgetSnapshot(
            label: g.hasBudget ? (over ? "Over budget" : "Left to spend") : "Spent",
            figure: withCurrency(formatMoney(figureValue, books.grouping), books.currency),
            over: over,
            percent: g.hasBudget ? g.percent : nil,
            pace: g.hasBudget ? g.pace : nil,
            month: monthName(home.month),
            coming: Array(coming.prefix(3)),
            comingCount: coming.count,
            updated: .now)
        if snapshot.save() { WidgetCenter.shared.reloadAllTimelines() }
    }

    /// Signing out: the widgets go back to "Open finode".
    static func clear() {
        WidgetSnapshot.clear()
        WidgetCenter.shared.reloadAllTimelines()
    }
}
