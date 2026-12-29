package app.finode.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp

/** The top of an account's and an envelope's page: the figure straight on the page under the title, with the page's
 * buttons beside it, then a quiet line or two and the months' bars. It has no card (the owner's choice, 2026-12-29: the card
 * took up to half of the screen; docs/developer/reference/ui-look.md, "The hero card"). [says] is what the figure is, for
 * TalkBack: on the page the title and the line under it say so. */
@Composable
fun PageHero(
    figure: String,
    says: String,
    color: Color = LocalTokens.current.text,
    buttons: (@Composable RowScope.() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    Column(Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 8.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.weight(1f).semantics(mergeDescendants = true) { contentDescription = "$says, $figure" }) {
                HeroFigure(figure, color, MaterialTheme.typography.displaySmall)
            }
            buttons?.invoke(this)
        }
        content()
    }
}

/** One piece of a quiet line: "₹8,000 filled", the figure in ink; or only words ("Spent so far"). */
data class Fact(val figure: String?, val words: String, val ink: Color? = null, val quiet: Color? = null)

/** "₹8,000 filled · ₹7,250 spent". It breaks between two facts, not between a figure and its word. */
@Composable
fun FactLine(facts: List<Fact>, modifier: Modifier = Modifier) {
    val t = LocalTokens.current
    val line = buildAnnotatedString {
        facts.forEachIndexed { i, fact ->
            if (i > 0) append(" · ")
            fact.figure?.let {
                withStyle(SpanStyle(color = fact.ink ?: t.text, fontFamily = FigureFont, fontWeight = FontWeight.Medium)) { append(it) }
                append("\u00A0")
            }
            withStyle(SpanStyle(color = fact.quiet ?: t.muted)) { append(fact.words) }
        }
    }
    Text(line, color = t.muted, style = MaterialTheme.typography.bodyLarge, modifier = modifier)
}

/** The bars under a page's figure and its line. */
@Composable
fun HeroBars(bars: List<PeriodBar>, selected: String, books: Books, state: LazyListState, owed: Boolean = false, onPick: (String) -> Unit) {
    if (bars.isEmpty()) return
    PeriodBars(bars, selected, books, state, Modifier.padding(top = 6.dp), owed = owed, onPick = onPick)
}
