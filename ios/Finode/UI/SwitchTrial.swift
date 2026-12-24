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
    private var rows: some View { List { ForEach(0..<40) { Text("Row \($0)") } } }
    private var list: some View { rows.pageList() }

    @ViewBuilder private var page: some View {
        switch kind {
        case "real":
            CategoriesScreen(api: Api(base: URL(string: Self.base)!, outbox: Outbox(), changes: Changes(), onSignedOut: {}), changes: 0, changed: {})
        case "overlay", "edge":
            rows.pageList(under: 47)
                .onScrollGeometryChange(for: CGFloat.self) { max(0, -($0.contentOffset.y + $0.contentInsets.top)) } action: { pulled = $1 }
                .overlay(alignment: .top) {
                    Group { if kind == "edge" { EdgeBar { kinds } } else { kinds } }.fixedSize(horizontal: false, vertical: true).offset(y: pulled)
                }
                .navigationTitle("Categories").bigTitle()
        case "zero":
            rows.pageList(under: 47)
                .onScrollGeometryChange(for: CGFloat.self) { max(0, -($0.contentOffset.y + $0.contentInsets.top)) } action: { pulled = $1 }
                .safeAreaBar(edge: .top, spacing: 0) { Color.clear.frame(height: 0).overlay(alignment: .top) { kinds.fixedSize(horizontal: false, vertical: true).offset(y: pulled) } }
                .navigationTitle("Categories").bigTitle()
        case "outer":
            VStack(spacing: 0) { list }.safeAreaBar(edge: .top, spacing: 0) { kinds }.navigationTitle("Categories").bigTitle()
        default: list.navigationTitle("Categories").bigTitle()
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

/// UIKit's own way to carry the top's soft edge down to a bar that sits over a list.
private struct EdgeBar<Bar: View>: UIViewRepresentable {
    @ViewBuilder let bar: () -> Bar

    final class Holder: UIView {
        let edge = UIScrollEdgeElementContainerInteraction()
        override func didMoveToWindow() {
            super.didMoveToWindow()
            var above = superview
            while let view = above, edge.scrollView == nil {
                edge.scrollView = Self.list(in: view)
                above = view.superview
            }
        }
        private static func list(in view: UIView) -> UIScrollView? {
            if let list = view as? UICollectionView { return list }
            for sub in view.subviews { if let list = list(in: sub) { return list } }
            return nil
        }
    }

    func makeUIView(context: Context) -> Holder {
        let holder = Holder()
        holder.edge.edge = .top
        holder.addInteraction(holder.edge)
        let inside = UIHostingConfiguration { bar() }.margins(.all, 0).makeContentView()
        inside.translatesAutoresizingMaskIntoConstraints = false
        holder.addSubview(inside)
        NSLayoutConstraint.activate([
            inside.topAnchor.constraint(equalTo: holder.topAnchor), inside.bottomAnchor.constraint(equalTo: holder.bottomAnchor),
            inside.leadingAnchor.constraint(equalTo: holder.leadingAnchor), inside.trailingAnchor.constraint(equalTo: holder.trailingAnchor),
        ])
        return holder
    }

    func updateUIView(_ holder: Holder, context: Context) {
        (holder.subviews.first as? UIView & UIContentView)?.configuration = UIHostingConfiguration { bar() }.margins(.all, 0)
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

    @objc private func tick() {
        guard let window = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first,
              let list = all(UICollectionView.self, window).first(where: { $0.contentSize.height > window.bounds.height }) else { return }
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
                          at(all(UISegmentedControl.self, window).first).minY, list.isTracking ? 1 : 0) + titles.joined(separator: ";")
        guard line != last else { return }
        last = line
        file?.write(Data("\(Int((CACurrentMediaTime() - began) * 1000)),\(line)\n".utf8))
    }
}
