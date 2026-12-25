package app.finode.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import app.finode.entry.typedInto
import app.finode.money.Grouping
import app.finode.money.formatMoney

/** An amount typed on the phone's own number pad (2026-12-25, the owner's choice, in place of finode's keypad): digits and
 * one point, grouped as they are typed. It is as wide as what it says, so the caller places it. */
@Composable
internal fun AmountField(
    value: String,
    onChange: (String) -> Unit,
    books: Books,
    /** What stands there while nothing is typed: "0", or what the row comes to. */
    placeholder: String,
    label: String,
    style: TextStyle,
    modifier: Modifier = Modifier,
    /** Set once to give it the number pad. */
    wanted: Boolean = false,
    /** Before the digits, drawn but never typed. */
    prefix: String = "",
    /** Whether [placeholder] is a figure that holds, and not a hint. */
    settled: Boolean = false,
    onFocus: () -> Unit = {},
    /** What the pad's own Next does; none: it says Done. */
    onNext: (() -> Unit)? = null,
) {
    val t = LocalTokens.current
    val focus = remember { FocusRequester() }
    val manager = LocalFocusManager.current
    var active by remember { mutableStateOf(false) }
    LaunchedEffect(wanted) { if (wanted) focus.requestFocus() }
    BasicTextField(
        value = value,
        onValueChange = { onChange(typedInto(value, it)) },
        singleLine = true,
        textStyle = style,
        cursorBrush = SolidColor(t.text),
        visualTransformation = remember(books.grouping, prefix) { Grouped(books.grouping, prefix) },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = if (onNext == null) ImeAction.Done else ImeAction.Next),
        keyboardActions = KeyboardActions(onDone = { manager.clearFocus() }, onNext = { onNext?.invoke() }),
        modifier = modifier
            .width(IntrinsicSize.Max)
            .focusRequester(focus)
            .onFocusChanged {
                if (it.isFocused && !active) onFocus()
                active = it.isFocused
            }
            .semantics { contentDescription = label },
        decorationBox = { field ->
            Box(contentAlignment = if (style.textAlign == TextAlign.End) Alignment.CenterEnd else Alignment.CenterStart) {
                if (value.isEmpty()) Text(placeholder, style = style, color = if (settled && !active) t.text else t.faint, maxLines = 1, softWrap = false)
                field()
            }
        },
    )
}

/** Commas between the digits as they are drawn; what is typed never has them. */
private class Grouped(private val grouping: Grouping, private val prefix: String) : VisualTransformation {
    override fun filter(text: AnnotatedString): TransformedText {
        val typed = text.text
        if (typed.isEmpty()) return TransformedText(text, OffsetMapping.Identity)
        val whole = typed.substringBefore(".")
        val drawn = formatMoney(whole.ifEmpty { "0" }, grouping).takeIf { it.replace(",", "") == whole } ?: whole
        val shown = prefix + drawn + typed.drop(whole.length)
        // Where each typed character stands once drawn, and the end after the last.
        val places = shown.indices.filter { it >= prefix.length && shown[it] != ',' } + shown.length
        return TransformedText(
            AnnotatedString(shown),
            object : OffsetMapping {
                override fun originalToTransformed(offset: Int) = places[offset.coerceIn(0, typed.length)]
                override fun transformedToOriginal(offset: Int) = places.indexOfFirst { it >= offset }.coerceIn(0, typed.length)
            },
        )
    }

    override fun equals(other: Any?) = other is Grouped && other.grouping == grouping && other.prefix == prefix

    override fun hashCode() = 31 * grouping.hashCode() + prefix.hashCode()
}
