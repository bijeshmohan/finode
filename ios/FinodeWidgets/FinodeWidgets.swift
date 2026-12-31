import SwiftUI
import WidgetKit

// finode's home screen and lock screen widgets (2026-12-12): Left to spend, with the month's bar, and Coming up. They
// draw what the app last saved (Shared/WidgetSnapshot.swift); opening the app brings it up to date.

@main
struct FinodeWidgets: WidgetBundle {
    var body: some Widget {
        LeftToSpendWidget()
        ComingUpWidget()
    }
}

struct SnapshotEntry: TimelineEntry {
    let date: Date
    let snapshot: WidgetSnapshot?
}

struct SnapshotProvider: TimelineProvider {
    // no test can run this: WidgetKit alone calls it, and draws what comes of it, outside the app
    func placeholder(in context: Context) -> SnapshotEntry { SnapshotEntry(date: .now, snapshot: .sample) }

    // no test can run this: WidgetKit alone calls it, and draws what comes of it, outside the app
    func getSnapshot(in context: Context, completion: @escaping (SnapshotEntry) -> Void) {
        completion(Self.entry(preview: context.isPreview))
    }

    // no test can run this: WidgetKit alone calls it, and draws what comes of it, outside the app
    func getTimeline(in context: Context, completion: @escaping (Timeline<SnapshotEntry>) -> Void) {
        completion(Self.timeline())
    }

    /// What the app last saved; an example in the widget gallery, before it has saved anything.
    static func entry(preview: Bool) -> SnapshotEntry {
        SnapshotEntry(date: .now, snapshot: WidgetSnapshot.load() ?? (preview ? .sample : nil))
    }

    /// The app asks for a redraw whenever it saves a new snapshot; this only rereads it now and then.
    static func timeline() -> Timeline<SnapshotEntry> {
        Timeline(entries: [entry(preview: false)], policy: .after(.now.addingTimeInterval(60 * 60)))
    }
}

/// Draws a widget for the size it stands in.
private struct Sized<Content: View>: View {
    @Environment(\.widgetFamily) private var family
    @ViewBuilder let content: (WidgetFamily) -> Content
    var body: some View { content(family) } // no test can run this: it stands only in the two below, which WidgetKit draws
}

private enum Ink {
    static let text = Color.primary
    static let muted = Color.secondary
    static let negative = Color(red: 0.71, green: 0.22, blue: 0.17)
}

/// A thin bar: what is spent, red when over, and a tick where the month has got to.
private struct Bar: View {
    let percent: Int
    let pace: Int?
    let over: Bool
    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.12))
                Capsule().fill(over ? Ink.negative : Color.primary)
                    .frame(width: geo.size.width * CGFloat(min(max(percent, 0), 100)) / 100)
                if let pace {
                    Capsule().fill(Ink.muted).frame(width: 2, height: 9)
                        .offset(x: geo.size.width * CGFloat(min(max(pace, 0), 100)) / 100 - 1)
                }
            }
        }
        .frame(height: 5)
    }
}

private struct Empty: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("finode").font(.headline)
            Text("Open finode to fill this in.").font(.caption).foregroundStyle(Ink.muted)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

// MARK: - Left to spend

struct LeftToSpendWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "LeftToSpend", provider: SnapshotProvider()) { entry in
            // no test can run this: WidgetKit alone calls it, and draws what comes of it, outside the app
            Sized { LeftToSpendView(snapshot: entry.snapshot, family: $0) }
                .containerBackground(.fill.tertiary, for: .widget)
                .widgetURL(URL(string: "finode:budgets"))
        }
        .configurationDisplayName("Left to spend")
        .description("What is left in this month's budget.")
        .supportedFamilies([.systemSmall, .systemMedium, .accessoryRectangular, .accessoryInline])
    }
}

struct LeftToSpendView: View {
    let snapshot: WidgetSnapshot?
    let family: WidgetFamily

    var body: some View {
        if let s = snapshot {
            switch family {
            case .accessoryInline:
                if s.hint != nil { Text(s.figure) } else if s.percent == nil { Text("\(s.label) \(s.figure)") } else {
                    Text("\(s.figure) \(s.over ? "over" : "left")")
                }
            case .accessoryRectangular:
                VStack(alignment: .leading, spacing: 2) {
                    Text(s.label).font(.caption2).foregroundStyle(.secondary)
                    Text(s.figure).font(.system(.title3, weight: .semibold).monospacedDigit())
                    if let hint = s.hint { Text(hint).font(.caption2).foregroundStyle(.secondary) }
                    if let percent = s.percent { Bar(percent: percent, pace: s.pace, over: s.over) }
                }
            default:
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text(s.label).font(.caption.weight(.medium)).foregroundStyle(Ink.muted)
                        Spacer()
                        if s.hint == nil { Text(s.month).font(.caption).foregroundStyle(Ink.muted) }
                    }
                    Spacer(minLength: 0)
                    Text(s.figure)
                        .font(s.hint != nil ? .headline : .system(size: family == .systemSmall ? 30 : 36, weight: .semibold).monospacedDigit())
                        .foregroundStyle(s.over ? Ink.negative : Ink.text)
                        .minimumScaleFactor(0.5)
                        .lineLimit(1)
                        .contentTransition(.numericText())
                    if let hint = s.hint { Text(hint).font(.footnote).foregroundStyle(Ink.muted) }
                    if let percent = s.percent { Bar(percent: percent, pace: s.pace, over: s.over) }
                    if family == .systemMedium, let next = s.coming.first {
                        Text("Next: \(next.title) · \(next.amount) · \(next.day)")
                            .font(.caption).foregroundStyle(Ink.muted).lineLimit(1)
                    }
                }
            }
        } else {
            Empty()
        }
    }
}

// MARK: - Coming up

struct ComingUpWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "ComingUp", provider: SnapshotProvider()) { entry in
            // no test can run this: WidgetKit alone calls it, and draws what comes of it, outside the app
            Sized { ComingUpView(snapshot: entry.snapshot, family: $0) }
                .containerBackground(.fill.tertiary, for: .widget)
        }
        .configurationDisplayName("Coming up")
        .description("Bills and payments due before the month ends.")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}

struct ComingUpView: View {
    let snapshot: WidgetSnapshot?
    let family: WidgetFamily

    var body: some View {
        if let s = snapshot {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("Coming up").font(.caption.weight(.medium)).foregroundStyle(Ink.muted)
                    Spacer()
                    if s.comingCount > 0 { Text("\(s.comingCount)").font(.caption.monospacedDigit()).foregroundStyle(Ink.muted) }
                }
                if s.coming.isEmpty {
                    Spacer(minLength: 0)
                    Text("Nothing due before \(s.month) ends.").font(.subheadline).foregroundStyle(Ink.muted)
                    Spacer(minLength: 0)
                } else {
                    ForEach(s.coming.prefix(family == .systemSmall ? 2 : 3), id: \.self) { item in
                        HStack(alignment: .firstTextBaseline) {
                            VStack(alignment: .leading, spacing: 0) {
                                Text(item.title).font(.subheadline.weight(.medium)).lineLimit(1)
                                Text(item.day).font(.caption2).foregroundStyle(Ink.muted)
                            }
                            Spacer(minLength: 6)
                            Text(item.amount).font(.subheadline.monospacedDigit()).lineLimit(1)
                        }
                    }
                    Spacer(minLength: 0)
                }
            }
        } else {
            Empty()
        }
    }
}
