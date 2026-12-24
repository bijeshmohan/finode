import SwiftUI
import UIKit

/// Temporary: Categories' top drawn in several ways, moved by real drags (FinodeUITests) and noted frame by frame.
struct SwitchTrial: View {
    static var asked: String? { UserDefaults.standard.string(forKey: "trial") }
    let kind: String
    @State private var tab = "income"
    private static let base = "http://127.0.0.1:9"

    private var kinds: some View {
        Picker("Kind", selection: $tab) { Text("Income").tag("income"); Text("Expense").tag("expense") }
            .pickerStyle(.segmented).glassEffect(.regular.interactive(), in: Capsule())
            .padding(.horizontal, 20).padding(.top, titleGap).padding(.bottom, 8)
    }

    @State private var pulled: CGFloat = 0
    private var rows: some View { List { ForEach(0..<40) { Text("\(tab) \($0 + 1)") } } }
    private var list: some View { rows.pageList() }

    @State private var top: CGFloat = 0
    private var flat: some View {
        Picker("Kind", selection: $tab) { Text("Income").tag("income"); Text("Expense").tag("expense") }
            .pickerStyle(.segmented).padding(.horizontal, 20).padding(.top, titleGap).padding(.bottom, 8)
    }

    /// The switch over the list, in each of the ways tried.
    @ViewBuilder private var over: some View {
        switch kind {
        case "plain": kinds.offset(y: pulled)
        case "geo", "geoNoBar": kinds.offset(y: top).frame(maxHeight: .infinity, alignment: .top).ignoresSafeArea(edges: .top)
        case "geoFlat": flat.offset(y: top).frame(maxHeight: .infinity, alignment: .top).ignoresSafeArea(edges: .top)
        case "geoPad", "soft": kinds.padding(.top, top).frame(maxHeight: .infinity, alignment: .top).ignoresSafeArea(edges: .top)
        case "split": flat.padding(.top, top).frame(maxHeight: .infinity, alignment: .top).ignoresSafeArea(edges: .top)
        default: EmptyView()
        }
    }

    @ViewBuilder private var page: some View {
        switch kind {
        case "real":
            CategoriesScreen(api: Api(base: URL(string: Self.base)!, outbox: Outbox(), changes: Changes(), onSignedOut: {}), changes: 0, changed: {})
        case "old": list.safeAreaBar(edge: .top, spacing: 0) { kinds }.navigationTitle("Categories").bigTitle()
        case "none": list.navigationTitle("Categories").bigTitle()
        default:
            rows.pageList(room: 47)
                .onScrollGeometryChange(for: CGFloat.self) { max($0.contentInsets.top, -$0.contentOffset.y) } action: { top = $1 }
                .onScrollGeometryChange(for: CGFloat.self) { max(0, -($0.contentOffset.y + $0.contentInsets.top)) } action: { pulled = $1 }
                .modifier(TrialBar(kind: kind, pulled: pulled, kinds: kinds, flat: flat))
                .overlay(alignment: .top) { over }
                .navigationTitle("Categories").bigTitle()
        }
    }

    init(kind: String) {
        self.kind = kind
        for tab in ["income", "expense"] {
            let rows = (1...40).map { #"{"id": "\#(tab)\#($0)", "name": "\#(tab) \#($0)", "icon": "tag", "built_in": false}"# }
            ViewCache().write("\(Self.base)/api/views/categories?tab=\(tab)",
                              Data(#"{"tab": "\#(tab)", "rows": [\#(rows.joined(separator: ","))]}"#.utf8))
        }
    }

    var body: some View {
        TabView {
            Tab("Categories", systemImage: "tag") {
                NavigationStack { page.toolbar { ToolbarItem(placement: .topBarTrailing) { Button {} label: { Avatar(initial: "A") } } } }
            }
            Tab("Other", systemImage: "number") { Color.clear }
        }
        .tabBarMinimizeBehavior(.onScrollDown)
        .onAppear { TrialNotes.shared.start(kind) }
    }
}

private struct TrialBar<Kinds: View, Flat: View>: ViewModifier {
    let kind: String
    let pulled: CGFloat
    let kinds: Kinds
    let flat: Flat

    func body(content: Content) -> some View {
        switch kind {
        case "plain", "geoNoBar": content
        case "zeroPad": content.safeAreaBar(edge: .top, spacing: 0) { kinds.offset(y: pulled).frame(height: 47).padding(.bottom, -47) }
        case "soft": content.safeAreaBar(edge: .top, spacing: 0) { none { kinds.opacity(0.02).allowsHitTesting(false).accessibilityHidden(true).offset(y: pulled) } }
        case "split": content.safeAreaBar(edge: .top, spacing: 0) {
            none { flat.hidden().overlay { Capsule().fill(.clear).glassEffect(.regular, in: Capsule()).padding(.horizontal, 20).padding(.top, titleGap).padding(.bottom, 8) }.offset(y: pulled) }
        }
        default: content.safeAreaBar(edge: .top, spacing: 0) { none { kinds.hidden() } }
        }
    }

    private func none(@ViewBuilder _ bar: () -> some View) -> some View {
        Color.clear.frame(height: 0).overlay(alignment: .top) { bar().fixedSize(horizontal: false, vertical: true) }
    }
}

/// Writes a line for every frame in which something moved: time, offset, inset, bar's bottom, switch's top, finger down, titles.
@MainActor
private final class TrialNotes: NSObject {
    static let shared = TrialNotes()
    private var file: FileHandle?, last = "", began = CACurrentMediaTime(), link: CADisplayLink?

    func start(_ kind: String) {
        guard link == nil else { return }
        let path = "/tmp/finode-trial-\(kind).txt"
        FileManager.default.createFile(atPath: path, contents: nil)
        file = FileHandle(forWritingAtPath: path)
        link = CADisplayLink(target: self, selector: #selector(tick))
        link?.add(to: .main, forMode: .common)
    }

    private func all<V: UIView>(_ type: V.Type, _ view: UIView) -> [V] { ((view as? V).map { [$0] } ?? []) + view.subviews.flatMap { all(type, $0) } }

    private var ticks = 0
    private func noteTouch(_ window: UIWindow) {
        ticks += 1
        guard ticks % 120 == 0, let control = all(UISegmentedControl.self, window).last else { return }
        let frame = control.convert(control.bounds, to: window)
        let hit = window.hitTest(CGPoint(x: frame.midX + 60, y: frame.midY), with: nil)
        let chain = sequence(first: hit ?? window, next: \.superview).prefix(5).map { "\(type(of: $0))\($0.frame)" }.joined(separator: " < ")
        file?.write(Data("HIT controls \(all(UISegmentedControl.self, window).count) at \(frame): \(chain)\n".utf8))
    }

    @objc private func tick() {
        guard let window = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first,
              let list = all(UICollectionView.self, window).first(where: { $0.contentSize.height > window.bounds.height }) else { return }
        noteTouch(window)
        func at(_ view: UIView?) -> CGRect {
            guard let view else { return .zero }
            let layer = view.layer.presentation() ?? view.layer
            return layer.convert(layer.bounds, to: window.layer.presentation() ?? window.layer)
        }
        let titles = all(UILabel.self, window).filter { $0.text == "Categories" && at($0).minY < 400 }.map { label in
            let shown = sequence(first: label as UIView, next: \.superview).reduce(1.0) { $1.isHidden ? 0 : $0 * Double($1.layer.presentation()?.opacity ?? $1.layer.opacity) }
            return String(format: "%.1f/%.1f/%.2f", at(label).minY, at(label).height, shown)
        }
        let line = String(format: "%.1f,%.1f,%.1f,%.1f,%d,", list.contentOffset.y, list.adjustedContentInset.top, at(all(UINavigationBar.self, window).first).maxY,
                          at(all(UISegmentedControl.self, window).first { sequence(first: $0 as UIView, next: \.superview).allSatisfy { !$0.isHidden && $0.alpha > 0.5 } }).minY, list.isTracking ? 1 : 0) + titles.joined(separator: ";")
        guard line != last else { return }
        last = line
        file?.write(Data("\(Int((CACurrentMediaTime() - began) * 1000)),\(line)\n".utf8))
    }
}
