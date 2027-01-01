package app.finode.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import app.finode.data.api.ApiError
import app.finode.data.api.PickGroup
import app.finode.entry.optionOf
import app.finode.money.cleanAmount
import app.finode.money.formatMoney
import app.finode.ui.entry.ChoiceField
import app.finode.ui.entry.FilledField
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

/** Called after a save, with what to say in the snackbar; the pages then read the books again. */
typealias Done = (String) -> Unit

/** A save in progress and its refusal. */
class Saving(private val scope: CoroutineScope, private val refused: () -> Unit = {}) {
    var busy by mutableStateOf(false)
        private set
    var problem by mutableStateOf<String?>(null)

    fun run(block: suspend () -> Unit) {
        if (busy) return
        problem = null
        busy = true
        scope.launch {
            try {
                block()
            } catch (e: ApiError) {
                refused()
                problem = e.message
            } finally {
                busy = false
            }
        }
    }
}

@Composable
fun rememberSaving(): Saving {
    val scope = rememberCoroutineScope()
    // A refusal gives a warning tap under the finger (2026-12-12), as a save gives a firm one (App.kt).
    val haptics = LocalHapticFeedback.current
    return remember { Saving(scope) { haptics.performHapticFeedback(HapticFeedbackType.Reject) } }
}

/** An amount as the sheet starts it: the figure without its sign, or empty for nothing. */
internal fun startAmount(value: String?, places: Int): String {
    val clean = cleanAmount((value ?: "").trimStart('-', '−'), places)
    return if (clean.any { it in '1'..'9' }) clean else ""
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ActionSheet(title: String, onDismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    val t = LocalTokens.current
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = t.bg,
    ) {
        Column(
            Modifier.fillMaxWidth().imePadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(title, style = MaterialTheme.typography.headlineSmall, color = t.text)
            content()
        }
    }
}

@Composable
private fun SheetLoading() {
    Box(Modifier.fillMaxWidth().height(160.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
}

/** What a sheet needs from the server before it can show, with a retry when it could not be read. */
@Composable
internal fun <T : Any> SheetData(key: Any, load: suspend () -> T, content: @Composable (T) -> Unit) {
    var value by remember(key) { mutableStateOf<T?>(null) }
    var error by remember(key) { mutableStateOf<String?>(null) }
    var attempt by remember(key) { mutableStateOf(0) }
    LaunchedEffect(key, attempt) {
        error = null
        try {
            value = load()
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val v = value
    val message = error
    when {
        v != null -> content(v)
        message != null -> LoadError(message) { attempt++ }
        else -> SheetLoading()
    }
}

/** The number pad for an amount: without a point where the currency has no decimals. */
internal fun amountPad(places: Int): KeyboardType = if (places == 0) KeyboardType.Number else KeyboardType.Decimal

@Composable
fun MoneyField(value: String, onChange: (String) -> Unit, label: String, books: Books) {
    FilledField(
        value = value,
        onValueChange = { onChange(cleanAmount(it, books.places)) },
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = amountPad(books.places)),
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
internal fun DayField(value: String, onChange: (String) -> Unit, label: String, modifier: Modifier) {
    FilledField(
        value = value,
        onValueChange = { typed -> onChange(typed.filter { it.isDigit() }.take(2)) },
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        modifier = modifier,
    )
}

@Composable
fun SaveButton(label: String, saving: Saving, onClick: () -> Unit) {
    val t = LocalTokens.current
    saving.problem?.let { Text(it, color = t.danger) }
    Button(enabled = !saving.busy, onClick = onClick, modifier = Modifier.fillMaxWidth().padding(top = 4.dp).height(56.dp)) {
        Text(if (saving.busy) "Saving…" else label, style = MaterialTheme.typography.bodyLarge)
    }
}

/** A picker group's heading: the categories under Expenses and Income are called what they are. */
internal fun groupTitle(title: String): String = when (title) {
    "Expenses" -> "Expense categories"
    "Income" -> "Income categories"
    else -> title
}

/** A field that opens a list of [groups] to pick one from. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PickField(label: String, groups: List<PickGroup>, selected: String?, books: Books, onPick: (String) -> Unit) {
    val t = LocalTokens.current
    var open by remember { mutableStateOf(false) }
    ChoiceField(label, optionOf(selected, groups)?.label) { open = true }
    if (!open) return
    ModalBottomSheet(onDismissRequest = { open = false }, containerColor = t.bg) {
        LazyColumn(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
            groups.forEach { group ->
                item(key = "g-${group.title}") {
                    Text(groupTitle(group.title), color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                }
                itemsIndexed(group.options, key = { _, x -> "${group.title}-${x.id}" }) { i, option ->
                    Piece(i, group.options.size) {
                        ListCell(
                            onClick = {
                                onPick(option.id)
                                open = false
                            },
                            trailing = option.balance?.let { { Text(formatMoney(it, books.grouping), color = t.muted, fontFamily = FigureFont, style = MaterialTheme.typography.bodyMedium) } },
                        ) { Text(option.label) }
                    }
                }
            }
            if (groups.all { it.options.isEmpty() }) {
                item { Text("Nothing to choose yet.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            }
        }
    }
}
