package app.finode.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp

/** How many digits an authenticator app shows. */
const val CODE_LENGTH = 6

/** Only the digits of what was typed or pasted, no more than fit. */
internal fun codeOf(text: String): String = text.filter { it in '0'..'9' }.take(CODE_LENGTH)

/** The six digits an authenticator app shows, in six boxes. Material has no part for this: it is Compose's own text field
 * that draws the boxes in place of its text, so typing, pasting and TalkBack work as in any other. [start]: the page
 * starts in it. */
@Composable
fun CodeField(label: String, code: String, onChange: (String) -> Unit, start: Boolean = false) {
    val t = LocalTokens.current
    val touches = remember { MutableInteractionSource() }
    val typing by touches.collectIsFocusedAsState()
    val focus = remember { FocusRequester() }
    if (start) LaunchedEffect(Unit) { focus.requestFocus() }
    val shape = RoundedCornerShape(12.dp)
    BasicTextField(
        // The cursor stays behind the last digit, wherever a tap lands: the boxes show no other place.
        value = TextFieldValue(code, TextRange(code.length)),
        onValueChange = { onChange(codeOf(it.text)) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword, imeAction = ImeAction.Done),
        interactionSource = touches,
        modifier = Modifier.fillMaxWidth().focusRequester(focus).semantics { contentDescription = label },
        decorationBox = {
            Row(Modifier.fillMaxWidth().clearAndSetSemantics {}, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                repeat(CODE_LENGTH) { place ->
                    val next = typing && place == minOf(code.length, CODE_LENGTH - 1)
                    Box(
                        Modifier.weight(1f).heightIn(min = 56.dp).background(t.surface, shape)
                            .border(if (next) 2.dp else 1.dp, if (next) t.text else t.border, shape),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            code.getOrNull(place)?.toString().orEmpty(),
                            color = t.text,
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.padding(vertical = 4.dp),
                        )
                    }
                }
            }
        },
    )
}
