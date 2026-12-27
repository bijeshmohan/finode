import SwiftUI
import UIKit

// Choosing a month or a card's billing cycle (the owner's choice, 2026-12-12, replacing the ‹ › arrows): the period
// alone in the top bar, "December ⌄", which opens a glass sheet with the system month-and-year wheel; a card's
// cycles open a pull-down menu listing each one with what it billed. The bar gives each its own glass.

/// "December", with the year when it is not this year's: "March 2025".
func monthLabel(_ month: String, thisMonth: String) -> String {
    monthName(month) + (month.prefix(4) != thisMonth.prefix(4) ? " \(month.prefix(4))" : "")
}

/// "December · 7 transactions · ₹7,250 spent": the quiet line under the title of a page that shows a month or a cycle.
/// With nothing in it only "December": the page itself says so.
func periodLine(_ period: String, _ count: Int, _ one: String, _ many: String, _ more: String...) -> String {
    ([period, count == 0 ? "" : "\(count) \(count == 1 ? one : many)"] + more).filter { !$0.isEmpty }.joined(separator: " · ")
}

/// The month in the top bar, in the bar's own glass; tapping it asks for the month wheel (`monthSheet`).
struct MonthButton: View {
    let month: String
    let thisMonth: String
    @Binding var choosing: Bool

    var body: some View {
        Button { choosing = true } label: {
            MonthButtonLabel(text: monthLabel(month, thisMonth: thisMonth))
        }
        .accessibilityLabel("\(monthName(month)) \(month.prefix(4)), choose a month")
    }
}

extension View {
    /// The month wheel of a page whose bar has a `MonthButton`: no month still to come. `onPick` gets the month chosen,
    /// nil for this one, never the one already shown.
    func monthSheet(_ choosing: Binding<Bool>, month: String, thisMonth: String, onPick: @escaping (String?) -> Void) -> some View {
        sheet(isPresented: choosing) {
            MonthSheet(month: month, thisMonth: thisMonth, max: thisMonth) { picked in
                choosing.wrappedValue = false
                if picked != month { onPick(picked == thisMonth ? nil : picked) }
            }
        }
    }
}

/// The month and a small chevron, as the toolbar's glass button and the pill show it.
struct MonthButtonLabel: View {
    let text: String

    var body: some View {
        HStack(spacing: 5) {
            Text(text).font(.subheadline.weight(.medium)).foregroundStyle(Tokens.text)
            Image(systemName: "chevron.down").font(.caption2.weight(.semibold)).foregroundStyle(Tokens.muted)
        }
    }
}

/// The glass sheet: the system wheel of months and years, ✓ to show the one turned to, × to leave, and This month.
struct MonthSheet: View {
    let month: String
    let thisMonth: String
    let max: String?
    let onPick: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var turned: String = ""

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                MonthWheel(month: Binding(get: { turned.isEmpty ? month : turned }, set: { turned = $0 }), max: max)
                    .frame(height: 216)
                if month != thisMonth && (max.map { thisMonth <= $0 } ?? true) {
                    Button { onPick(thisMonth) } label: {
                        Text("This month").frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.glass)
                    .controlSize(.large)
                }
            }
            .padding(.horizontal)
            .navigationTitle("Month")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(role: .cancel) { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Close")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(role: .confirm) { onPick(turned.isEmpty ? month : turned) } label: {
                        Image(systemName: "checkmark")
                    }
                    .accessibilityLabel("Show this month")
                }
            }
        }
        .presentationDetents([.height(month == thisMonth ? 320 : 380)])
    }
}

/// UIDatePicker's month-and-year wheel (what Calendar uses), on the UTC calendar the app counts days in. Months past
/// `max` are greyed and spring back.
struct MonthWheel: UIViewRepresentable {
    @Binding var month: String
    let max: String?

    private static let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "UTC")!
        return c
    }()

    private static func date(_ month: String) -> Date? {
        guard let first = Day(month + "-01") else { return nil }
        return first.date
    }

    func makeUIView(context: Context) -> UIDatePicker {
        let picker = UIDatePicker()
        picker.datePickerMode = .yearAndMonth
        picker.preferredDatePickerStyle = .wheels
        picker.calendar = Self.calendar
        picker.timeZone = Self.calendar.timeZone
        picker.minimumDate = Self.date("1900-01")
        picker.maximumDate = Self.date(max ?? "2999-12")
        picker.addTarget(context.coordinator, action: #selector(Coordinator.turned(_:)), for: .valueChanged)
        return picker
    }

    func updateUIView(_ picker: UIDatePicker, context: Context) {
        context.coordinator.wheel = self
        if let date = Self.date(month), picker.date != date { picker.setDate(date, animated: false) }
    }

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    final class Coordinator: NSObject {
        var wheel: MonthWheel

        init(_ wheel: MonthWheel) { self.wheel = wheel }

        @objc func turned(_ picker: UIDatePicker) {
            wheel.month = String(Day(picker.date).iso.prefix(7))
        }
    }
}

/// A card's billing cycle in the top bar; tapping it opens a menu of every cycle with what it billed.
struct CycleButton: View {
    let cycle: CardCycle
    let today: String
    let money: (String) -> String
    /// The statement date of the cycle chosen, nil for this one.
    let onPick: (String?) -> Void

    var body: some View {
        Menu {
            ForEach(cycle.cycles ?? [], id: \.end) { choice in
                Button {
                    if choice.end != cycle.end { onPick(choice.current ? nil : choice.end) }
                } label: {
                    if choice.end == cycle.end {
                        Label(cycleLabel(choice.start, choice.end, current: choice.current, today: today), systemImage: "checkmark")
                    } else {
                        Text(cycleLabel(choice.start, choice.end, current: choice.current, today: today))
                    }
                    Text(choice.statementBalance.map { "Statement \(money($0))" } ?? "This cycle · \(money(choice.spent)) spent so far")
                }
            }
        } label: {
            MonthButtonLabel(text: cycleLabel(cycle.start, cycle.end, current: cycle.current, today: today))
        }
        .accessibilityLabel("\(cycleLabel(cycle.start, cycle.end, current: cycle.current, today: today)), choose a cycle")
    }
}

/// "2 Nov – 1 Dec", and "16 Nov – Today" for the cycle still open.
func cycleLabel(_ start: String, _ end: String, current: Bool, today: String) -> String {
    "\(shortDate(start, today: today)) – " + (current ? "Today" : shortDate(end, today: today))
}
