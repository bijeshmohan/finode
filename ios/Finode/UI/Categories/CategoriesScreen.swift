import SwiftUI

/// Categories: a sliding switch at the top picks Income or Expense (the owner's choice, 2026-12-20), then that kind's
/// categories. The switch scrolls away with the list, and the small title then says which kind it is (2026-12-25). Only
/// the bar's + adds a category, with no line for it after the list. A category opens its own page, the only place it is
/// changed or deleted (the owner's choices, 2026-12-24). Envelopes are apart from categories and live on the
/// Envelopes tab.
struct CategoriesScreen: View {
    let api: Api
    let changes: Int
    let changed: () -> Void
    @State private var tab = "income"
    @State private var adding = false

    private var kind: String { tab == "income" ? "Income" : "Expense" }

    var body: some View {
        Loaded(key: "\(tab)-\(changes)", load: { try await api.categories(tab: tab) }) { (v: CategoriesView) in
            List {
                // Plain: it is part of the page, and glass is for what floats over one. It stands at the top of its row,
                // which iOS makes taller than the switch, so that the page starts where every other does.
                Section {
                    Picker("Kind of category", selection: $tab) {
                        Text("Income").tag("income")
                        Text("Expense").tag("expense")
                    }
                    .pickerStyle(.segmented)
                    .frame(minHeight: 52, alignment: .top)
                    .onPaper()
                }
                .listSectionSpacing(0)
                Section {
                    ForEach(v.rows) { c in
                        NavigationLink(value: Page.category(c.id)) {
                            ListRow(icon: c.icon.isEmpty ? nil : c.icon, title: c.name, tint: c.tint, compact: true)
                        }
                    }
                }
            }
            .pageList()
            .whenEmpty(v.rows.isEmpty, under: 60) {
                EmptyPage(symbol: "tag", title: "No \(v.tab) categories",
                          text: v.tab == "income" ? "Say where money comes from, such as Salary." : "Say what money went on, such as Food.") {
                    Button("Add category") { adding = true }.buttonStyle(.inkProminent)
                }
            }
        }
        .navigationTitle("Categories")
        .navigationSubtitle(kind)
        .bigTitle()
        .toolbar {
            // The kind is said under the small title only: under the big one the switch says it.
            ToolbarItem(placement: .largeSubtitle) { Color.clear.frame(height: 0).accessibilityHidden(true) }
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("New category")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
        }
        .sheet(isPresented: $adding) { NewCategorySheet(api: api, tab: tab, done: changed) }
    }
}
