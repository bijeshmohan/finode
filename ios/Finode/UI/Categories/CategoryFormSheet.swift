import SwiftUI

/// A new category of one kind (`expense` or `income`, as the Categories tab shows).
struct NewCategorySheet: View {
    let api: Api
    let tab: String
    var startName = ""
    let done: () -> Void
    var body: some View { CategoryFormSheet(api: api, tab: tab, startName: startName, done: done) }
}

/// The category form: a name, one of finode's icons and a colour (the built-in Uncategorised keeps its own) and a note.
struct CategoryFormSheet: View {
    let api: Api
    let tab: String
    var categoryId: String? = nil
    var startName = ""
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "category-form-\(categoryId ?? "")", fresh: true, load: { try await api.categoryForm(categoryId, root: tab) }) { (form: CategoryFormView) in
                CategoryFields(api: api, form: form, tab: tab, categoryId: categoryId, startName: startName, done: done)
            }
        }
    }
}

private struct CategoryFields: View {
    let api: Api
    let form: CategoryFormView
    let tab: String
    let categoryId: String?
    let startName: String
    let done: () -> Void

    var body: some View {
        let kind = tab == "income" ? "income" : "expense"
        NameIconForm(
            title: categoryId != nil ? "Edit category" : "New \(kind) category",
            button: categoryId != nil ? "Save changes" : "Add category",
            name: form.name.isEmpty ? startName : form.name, details: nil, icon: form.icon, tint: form.tint,
            iconFixed: form.iconFixed,
            save: { name, _, icon, tint, tintChanged in
                if let categoryId {
                    try await api.updateCategory(categoryId, CategoryUpdate(name: name == form.name ? nil : name,
                                                                            icon: form.iconFixed || icon == form.icon ? nil : icon,
                                                                            tint: tintChanged ? tint : nil, sendsTint: !form.iconFixed && tintChanged))
                } else if let icon {
                    try await api.newCategory(NewCategory(name: name, kind: kind, icon: icon, tint: tint))
                }
            },
            done: done)
    }
}
