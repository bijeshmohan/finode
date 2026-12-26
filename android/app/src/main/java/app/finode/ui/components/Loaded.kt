package app.finode.ui.components

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.ApiError
import app.finode.data.api.savedCopy
import app.finode.money.Sign
import app.finode.money.signOf

/** Reads a view (again whenever [keys] change) and shows it. The copy the phone kept of it shows at once, and the
 * server's answer replaces it when it comes (2026-12-13: pages open instantly); placeholder shapes only when the phone
 * has no copy yet, the error with Try again only when there is nothing to show. [fresh] waits for the server: for a
 * form whose fields start from what it reads. [gone] is what the page is about ("account") when that can have been
 * deleted meanwhile, with the way back from it. */
@Composable
fun <T : Any> Loaded(
    vararg keys: Any?,
    load: suspend () -> T,
    modifier: Modifier = Modifier,
    fresh: Boolean = false,
    gone: Pair<String, () -> Unit>? = null,
    content: @Composable (T) -> Unit,
) {
    var value by remember { mutableStateOf<T?>(null) }
    var error by remember { mutableStateOf<ApiError?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(*keys, attempt) {
        error = null
        if (!fresh) savedCopy(load)?.let { value = it }
        try {
            value = load()
        } catch (e: ApiError) {
            // What is showing stays (the phone's copy, offline); the error only where there is nothing.
            if (value == null) error = e
        }
    }
    val v = value
    if (v == null) {
        val failed = error
        Box(modifier.fillMaxSize().statusBarsPadding(), contentAlignment = if (failed == null) Alignment.TopCenter else Alignment.Center) {
            when {
                failed == null -> Placeholder()
                gone != null && failed.status in listOf(404, 422) -> GoneError(gone.first, gone.second)
                else -> LoadError(failed.message.orEmpty()) { attempt++ }
            }
        }
    } else {
        content(v)
    }
}

/** How many rows before the end of a list the next part is asked for, so that the scroll rarely meets the end. */
private const val EARLY = 10

/** The row whose coming into view asks for the next part. */
fun <T> earlyRow(rows: List<T>): T? = rows.getOrNull(rows.size - EARLY)

/** The end of a list with more to come: the next part comes by itself as this comes into view, with nothing to tap (the
 * owner's choice, 2026-12-24, replacing "Show more"). A button only when that failed. [listed] is how many rows there
 * are: each part ends in a new item, which is there only once the person gets that far. */
fun LazyListScope.loadsMore(listed: Int, failed: Boolean, retry: () -> Unit, more: () -> Unit) {
    item(key = "more-$listed") {
        Column(Modifier.fillMaxWidth().padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            if (failed) {
                Text("Couldn’t load the rest.", color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium)
                TextButton(onClick = retry) { Text("Try again") }
            } else {
                LaunchedEffect(Unit) { more() }
                CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
            }
        }
    }
}

/** A page ([Page]) that is one scrolling list, with room at the bottom for the Add button. */
@Composable
fun PageList(
    modifier: Modifier,
    title: String,
    sub: String? = null,
    onBack: (() -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {},
    state: LazyListState = rememberLazyListState(),
    content: LazyListScope.() -> Unit,
) {
    Page(modifier, title, sub, onBack, actions) {
        LazyColumn(Modifier.fillMaxSize(), state = state) {
            content()
            item { Spacer(Modifier.height(96.dp)) }
        }
    }
}

/** A balance signed as it stands for the person: "+" held, "−" owed (and the other way once past zero). */
fun owedSign(balance: String, owed: Boolean): Sign {
    val sign = signOf(balance)
    if (!owed || sign == Sign.NONE) return sign
    return if (sign == Sign.IN) Sign.OUT else Sign.IN
}
