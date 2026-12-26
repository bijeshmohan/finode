package app.finode.ui.entry

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.entry.TagRules
import app.finode.ui.components.Done
import app.finode.ui.components.FinIcon
import app.finode.ui.components.LocalTokens
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Choosing an entry's tags, in its Tags row (2026-12-25): a search button, then the tags on the entry and the ones
 * suggested for it (the payee's usual tags first, then the most recent); a tap puts a tag on or takes it off, and the check
 * ends it. Search turns the row into a field: the matching tags show above it, Create last for a new name, and a name that
 * breaks a rule says why (TagRules). M3 filter chips, with a check when chosen. */
@Composable
internal fun TagRow(api: Api, tags: List<String>, onTags: (List<String>) -> Unit, payee: String, onDone: () -> Unit) {
    val t = LocalTokens.current
    var suggested by remember { mutableStateOf(emptyList<String>()) }
    var all by remember { mutableStateOf(emptyList<String>()) }
    var searching by remember { mutableStateOf(false) }
    var typed by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val full = tags.size >= TagRules.MAX_PER_ENTRY
    LaunchedEffect(payee.lowercase()) {
        delay(250) // typing the payee asks again only once it rests
        runCatching { api.tagSuggestions(payee.trim()) }.onSuccess { suggested = it }
    }
    val toggle = { name: String ->
        if (name in tags) onTags(tags - name) else if (!full) onTags(tags + name)
    }

    if (!searching) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Row(
                Modifier.weight(1f).horizontalScroll(rememberScrollState()).semantics { contentDescription = "Tags" },
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                FilledTonalIconButton(
                    onClick = {
                        searching = true
                        scope.launch { all = runCatching { api.tags().map { it.tag } }.getOrDefault(emptyList()) }
                    },
                    modifier = Modifier.size(IconButtonDefaults.extraSmallContainerSize()),
                ) { FinIcon("search", size = 18.dp, tint = t.text, label = "Find or add a tag") }
                (tags + suggested.filter { it !in tags }).forEach { name ->
                    TagChip(name, name in tags, enabled = name in tags || !full) { toggle(name) }
                }
            }
            IconButton(onClick = onDone) { FinIcon("check", size = 20.dp, tint = t.text, label = "Done with tags") }
        }
        return
    }

    val wanted = TagRules.clean(typed)
    val names = (tags + all + suggested).distinct()
    val matches = if (wanted.isEmpty()) names else names.filter { wanted in it }
    val creatable = wanted.isNotEmpty() && wanted !in names
    val problem = if (creatable) TagRules.problem(typed) else null
    val close = {
        typed = ""
        searching = false
    }
    val create = {
        if (TagRules.isTag(typed) && !full) {
            if (wanted !in tags) onTags(tags + wanted)
            typed = ""
        }
    }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            matches.forEach { name -> TagChip(name, name in tags, enabled = name in tags || !full) { toggle(name) } }
            if (creatable) {
                val usable = problem == null && !full
                Button(
                    onClick = { create() },
                    enabled = usable,
                    modifier = Modifier.height(FilterChipDefaults.Height),
                    shape = FilterChipDefaults.shape,
                    contentPadding = PaddingValues(horizontal = 12.dp),
                ) {
                    FinIcon("plus", size = 18.dp, tint = LocalContentColor.current)
                    Spacer(Modifier.width(6.dp))
                    Text("Create $wanted")
                }
            }
        }
        val line = problem ?: if (full) "An entry can have at most ${TagRules.MAX_PER_ENTRY} tags" else null
        line?.let { Text(it, color = t.text, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold) }
        TextField(
            value = typed,
            onValueChange = { typed = it.take(40) },
            placeholder = { Text("Find or create a tag") },
            leadingIcon = { FinIcon("search", size = 20.dp, tint = t.text) },
            trailingIcon = { IconButton(onClick = { close() }) { FinIcon("close", size = 20.dp, tint = t.text, label = "Close the search") } },
            singleLine = true,
            shape = CircleShape,
            colors = TextFieldDefaults.colors(
                focusedContainerColor = t.container,
                unfocusedContainerColor = t.container,
                focusedIndicatorColor = Color.Transparent,
                unfocusedIndicatorColor = Color.Transparent,
            ),
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { if (creatable && problem == null) create() else close() }),
            modifier = Modifier.fillMaxWidth().focusRequester(focus),
        )
    }
}

/** Material's filter chip: outlined on the page's colour, filled in its ink with a check when the tag is on the entry. */
@Composable
private fun TagChip(name: String, on: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val t = LocalTokens.current
    val haptics = LocalHapticFeedback.current
    FilterChip(
        selected = on,
        onClick = {
            haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
            onClick()
        },
        label = { Text(name) },
        enabled = enabled,
        leadingIcon = if (on) ({ FinIcon("check", size = FilterChipDefaults.IconSize, tint = t.onInk) }) else null,
        colors = FilterChipDefaults.filterChipColors(
            labelColor = t.text,
            selectedContainerColor = t.text,
            selectedLabelColor = t.onInk,
        ),
        border = FilterChipDefaults.filterChipBorder(enabled, on, borderColor = t.outline),
    )
}
