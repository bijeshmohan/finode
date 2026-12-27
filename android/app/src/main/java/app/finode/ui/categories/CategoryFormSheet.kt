package app.finode.ui.categories

import androidx.compose.runtime.Composable
import app.finode.data.api.Api
import app.finode.data.api.CategoryFormView
import app.finode.data.api.CategoryUpdate
import app.finode.data.api.NewCategory
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Done
import app.finode.ui.components.NameIconFields
import app.finode.ui.components.SheetData

/** A new category of one kind (`expense` or `income`, as the Categories tab shows). */
@Composable
fun NewCategorySheet(api: Api, tab: String, onDismiss: () -> Unit, done: Done, startName: String = "") =
    CategoryFormSheet(api, tab, onDismiss, done, startName = startName)

/** The category form: a name, one of finode's icons (the built-in Uncategorised keeps its own) and
 * a colour. It has no note (2026-12-24). */
@Composable
fun CategoryFormSheet(api: Api, tab: String, onDismiss: () -> Unit, done: Done, categoryId: String? = null, startName: String = "") {
    val kind = if (tab == "income") "income" else "expense"
    val title = if (categoryId != null) "Edit category" else "New $kind category"
    ActionSheet(title, onDismiss) {
        SheetData("category-form-$categoryId", load = { api.categoryForm(categoryId, tab) }) { form: CategoryFormView ->
            NameIconFields(
                form.name.ifEmpty { startName }, startDetails = null, form.icon, form.tint, form.iconFixed, form.tints,
                button = if (categoryId != null) "Save changes" else "Add category",
            ) { name, _, icon, tint ->
                if (categoryId != null) {
                    api.updateCategory(
                        categoryId,
                        CategoryUpdate(
                            name.takeIf { it != form.name },
                            icon = icon.takeIf { !form.iconFixed && it != form.icon },
                            tint = tint.takeIf { it != form.tint },
                            sendsTint = !form.iconFixed && tint != form.tint,
                        ),
                    )
                    onDismiss()
                    done("Category saved")
                } else {
                    api.newCategory(NewCategory(name, kind, icon ?: "", tint = tint))
                    onDismiss()
                    done("Category added")
                }
            }
        }
    }
}
