package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.entry.TagRules
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** The Add page's tag row (the owner's choice, 2026-12-14), right above the keypad: a search chip, then the tags on the
 * entry and the ones suggested for it (the payee's usual tags first, then the most recent); a tap puts a tag on or takes
 * it off. Search turns the row into a field: the matching tags show above it, Create last for a new name, and a name
 * that breaks a rule says why (TagRules). M3 filter chips on the kind's colour, with a check when chosen. */
@Composable
internal fun TagRow(api: Api, tags: List<String>, onTags: (List<String>) -> Unit, payee: String, paint: KindPaint) {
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
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).semantics { contentDescription = "Tags" },
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .size(34.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .border(1.dp, paint.ink.copy(alpha = 0.6f), RoundedCornerShape(8.dp))
                    .clickable(onClickLabel = "Find or add a tag") {
                        searching = true
                        scope.launch { all = runCatching { api.tags().map { it.tag } }.getOrDefault(emptyList()) }
                    },
                contentAlignment = Alignment.Center,
            ) { FinIcon("search", size = 18.dp, tint = paint.ink, label = "Find or add a tag") }
            (tags + suggested.filter { it !in tags }).forEach { name ->
                TagChip(name, name in tags, enabled = name in tags || !full, paint) { toggle(name) }
            }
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
            matches.forEach { name -> TagChip(name, name in tags, enabled = name in tags || !full, paint) { toggle(name) } }
            if (creatable) {
                val usable = problem == null && !full
                Row(
                    Modifier
                        .alpha(if (usable) 1f else 0.45f)
                        .clip(RoundedCornerShape(8.dp))
                        .background(paint.ink)
                        .clickable(enabled = usable, onClickLabel = "Create $wanted", role = Role.Button) { create() }
                        .padding(horizontal = 12.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    FinIcon("plus", size = 16.dp, tint = paint.page)
                    Spacer(Modifier.width(6.dp))
                    Text("Create $wanted", color = paint.page, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }
        val line = problem ?: if (full) "An entry can have at most ${TagRules.MAX_PER_ENTRY} tags" else null
        line?.let { Text(it, color = paint.ink, fontSize = 13.sp, fontWeight = FontWeight.SemiBold) }
        Row(
            Modifier
                .fillMaxWidth()
                .height(48.dp)
                .clip(RoundedCornerShape(24.dp))
                .background(paint.ink.copy(alpha = 0.14f))
                .padding(start = 14.dp, end = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FinIcon("search", size = 18.dp, tint = paint.ink)
            Spacer(Modifier.width(10.dp))
            Box(Modifier.weight(1f)) {
                if (typed.isEmpty()) Text("Find or create a tag", color = paint.ink.copy(alpha = 0.6f), fontSize = 16.sp)
                BasicTextField(
                    value = typed,
                    onValueChange = { typed = it.take(40) },
                    singleLine = true,
                    textStyle = TextStyle(color = paint.ink, fontSize = 16.sp),
                    cursorBrush = SolidColor(paint.ink),
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false, imeAction = ImeAction.Done),
                    keyboardActions = KeyboardActions(onDone = { if (creatable && problem == null) create() else close() }),
                    modifier = Modifier.fillMaxWidth().focusRequester(focus).semantics { contentDescription = "Find or create a tag" },
                )
            }
            Box(
                Modifier.size(36.dp).clip(CircleShape).clickable(onClickLabel = "Close the search") { close() },
                contentAlignment = Alignment.Center,
            ) { FinIcon("close", size = 16.dp, tint = paint.ink, label = "Close the search") }
        }
    }
}

/** A filter chip: outlined on the page's colour, filled in its ink with a check when the tag is on the entry. */
@Composable
private fun TagChip(name: String, on: Boolean, enabled: Boolean, paint: KindPaint, onClick: () -> Unit) {
    val haptics = LocalHapticFeedback.current
    Row(
        Modifier
            .alpha(if (enabled) 1f else 0.45f)
            .clip(RoundedCornerShape(8.dp))
            .background(if (on) paint.ink else Color.Transparent)
            .border(1.dp, if (on) paint.ink else paint.ink.copy(alpha = 0.6f), RoundedCornerShape(8.dp))
            .clickable(enabled = enabled, role = Role.Checkbox) {
                haptics.performHapticFeedback(HapticFeedbackType.SegmentTick)
                onClick()
            }
            .semantics { selected = on }
            .padding(horizontal = 12.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (on) {
            FinIcon("check", size = 16.dp, tint = paint.page)
            Spacer(Modifier.width(6.dp))
        }
        Text(name, color = if (on) paint.page else paint.ink, fontSize = 14.sp, fontWeight = FontWeight.Medium)
    }
}
