import Foundation

/// What the home screen widgets show (2026-12-12): the app writes it, already worded and formatted, whenever it reads
/// the books, and the widgets only draw it, so they never call the server or hold the sign-in. It travels through the
/// app group the two share (`FinodeAppGroup` in each Info.plist: group.<bundle id>).
struct WidgetSnapshot: Codable, Equatable {
    struct Coming: Codable, Equatable, Hashable {
        let day: String
        let title: String
        let amount: String
    }

    /// "Left to spend", "Over budget" or "Spent" (no budget yet).
    let label: String
    /// The figure, formatted with its currency; "No budget yet" before anything is filled or spent.
    let figure: String
    let over: Bool
    /// How far the bar runs, and where the month has got to; no bar without a budget.
    let percent: Int?
    let pace: Int?
    /// "December".
    let month: String
    /// What is coming up next (at most three), soonest first, and how many in all to the end of the month.
    let coming: [Coming]
    let comingCount: Int
    let updated: Date
    /// The sentence under "No budget yet", in the place of a month and a bar.
    var hint: String? = nil

    static let sample = WidgetSnapshot(
        label: "Left to spend", figure: "₹18,240", over: false, percent: 42, pace: 40, month: "December",
        coming: [Coming(day: "Tomorrow", title: "Rent", amount: "₹22,000"), Coming(day: "Fri 18", title: "Netflix", amount: "₹649")],
        comingCount: 2, updated: .now)

    private static let key = "widgetSnapshot"

    private static var store: UserDefaults? {
        guard let group = Bundle.main.object(forInfoDictionaryKey: "FinodeAppGroup") as? String, !group.isEmpty else { return nil }
        return UserDefaults(suiteName: group)
    }

    static func load() -> WidgetSnapshot? {
        guard let data = store?.data(forKey: key) else { return nil }
        return try? JSONDecoder().decode(WidgetSnapshot.self, from: data)
    }

    /// Saves it; true when it changed (the widgets are then asked to redraw).
    @discardableResult
    func save() -> Bool {
        guard let store = Self.store, let data = try? JSONEncoder().encode(self) else { return false }
        if let old = Self.load(), old.sameShown(as: self) { return false }
        store.set(data, forKey: Self.key)
        return true
    }

    private func sameShown(as other: WidgetSnapshot) -> Bool {
        label == other.label && figure == other.figure && over == other.over && percent == other.percent
            && pace == other.pace && month == other.month && coming == other.coming && comingCount == other.comingCount && hint == other.hint
    }
}
