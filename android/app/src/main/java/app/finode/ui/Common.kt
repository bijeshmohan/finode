@file:OptIn(ExperimentalMaterial3ExpressiveApi::class)

package app.finode.ui

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.material3.FilledTonalButton
import androidx.compose.ui.draw.alpha
import app.finode.money.withCurrency
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.heading
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.ui.text.style.TextAlign
import kotlinx.coroutines.delay
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LinearWavyProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.LinePart
import app.finode.api.TransactionRow
import app.finode.money.Grouping
import app.finode.money.formatMoney
import app.finode.money.friendlyDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney

/** How far under its title every page starts, whatever comes first: its card, a heading or a switch (2026-12-24: it had
 * differed from page to page). */
val TITLE_GAP = 12.dp

/** The part of [TITLE_GAP] that a pinned header (a day's heading, Categories' switch) brings itself, so that it keeps
 * some air above it once it is pinned at the top. */
val PINNED_TOP = 8.dp

/** Who is signed in and how they write money and days: the server's today, the person's one currency. */
data class Books(val today: String, val currency: String?, val grouping: Grouping)

/** A page's hero: its one card, a tonal container with the expressive large corner. */
@Composable
fun HeroCard(content: @Composable ColumnScope.() -> Unit) {
    val t = LocalTokens.current
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(28.dp)).background(t.container).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = content,
    )
}

/** A big figure in the hero. */
@Composable
fun HeroFigure(text: String, color: Color = LocalTokens.current.text, size: Int = 46) {
    // Whatever stands before the digits (a sign, the ₹) is smaller and quieter, so the number leads.
    val lead = text.takeWhile { !it.isDigit() }
    val muted = LocalTokens.current.muted
    val figure = buildAnnotatedString {
        if (lead.isNotEmpty()) withStyle(SpanStyle(fontSize = (size * 0.61f).sp, fontWeight = FontWeight.Medium, color = muted)) { append(lead) }
        append(text.drop(lead.length))
    }
    // A new amount slides up into place as the old one leaves (2026-12-12). Android's "Remove animations" setting
    // stops it, as it stops every Compose animation.
    AnimatedContent(
        targetState = figure,
        transitionSpec = {
            (slideInVertically(spring(dampingRatio = 0.8f, stiffness = Spring.StiffnessMediumLow)) { it / 2 } + fadeIn())
                .togetherWith(slideOutVertically { -it / 2 } + fadeOut())
                .using(SizeTransform(clip = true))
        },
        label = "hero figure",
    ) { shown ->
        Text(
            shown,
            color = color,
            fontFamily = FigureFont,
            fontSize = size.sp,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = (-0.6).sp,
            maxLines = 1,
            autoSize = TextAutoSize.StepBased(minFontSize = (size * 0.61f).sp, maxFontSize = size.sp),
        )
    }
}

/** An icon in its tile: a circle (Android's own shape for a list's leading icon; the iPhone draws its rounded square,
 * 2026-12-13) filled with a soft tint and the icon in the tint's deep shade. The tint is the one picked for the
 * category ([tint]), else the icon's own (the same tints as the web and iOS). */
@Composable
fun IconTile(name: String, size: Dp = 40.dp, tint: String? = null) {
    val t = LocalTokens.current
    IconBook.load(LocalContext.current)
    val (ground, ink) = t.tints[tint ?: IconBook.tint(name)] ?: t.tints.getValue("slate")
    Box(Modifier.size(size).clip(CircleShape).background(ground), contentAlignment = Alignment.Center) {
        FinIcon(name, size = size / 2, tint = ink)
    }
}

/** A category's icon on its own, in its tint's deep shade, nothing behind it: how an entry leads in a day card (the
 * owner's choice, 2026-12-13, direction B of project files txn-list/). A fixed 24dp column, so names line up. */
@Composable
fun IconGlyph(name: String, tint: String? = null) {
    val t = LocalTokens.current
    IconBook.load(LocalContext.current)
    val ink = (t.tints[tint ?: IconBook.tint(name)] ?: t.tints.getValue("slate")).second
    Box(Modifier.width(24.dp), contentAlignment = Alignment.Center) { FinIcon(name, size = 22.dp, tint = ink) }
}

/** The shared row: an icon, the name, a quiet second line, the figure at the right; rows parted by a hairline. In a
 * day card ([bare]) the icon has no tile; in any card ([inCard]: every list whose rows open something, the owner's
 * choice, 2026-12-13) the card's pieces part the rows, so there is no hairline. */
@Composable
fun ListRow(
    icon: String?,
    title: String,
    line: String?,
    figure: String? = null,
    figureColor: Color = LocalTokens.current.text,
    subFigure: String? = null,
    onClick: (() -> Unit)? = null,
    tint: String? = null,
    bare: Boolean = false,
    inCard: Boolean = bare,
    /** Drawn before the name in place of a category icon (an account type's own icon on Pinned, 2026-12-14). */
    leading: (@Composable () -> Unit)? = null,
) {
    val t = LocalTokens.current
    Row(
        Modifier
            .fillMaxWidth()
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .heightIn(min = if (bare) 56.dp else 64.dp)
            .padding(vertical = 10.dp, horizontal = if (inCard) 18.dp else 0.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        if (leading != null) {
            leading()
        } else if (icon != null) {
            if (bare) IconGlyph(icon, tint) else IconTile(icon, tint = tint)
        }
        Column(Modifier.weight(1f)) {
            Text(title, color = t.text, fontSize = 16.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (!line.isNullOrEmpty()) {
                Text(line, color = t.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        if (figure != null) {
            Column(horizontalAlignment = Alignment.End) {
                Text(figure, color = figureColor, fontFamily = FigureFont, fontSize = 15.sp, maxLines = 1)
                if (subFigure != null) Text(subFigure, color = t.muted, fontSize = 12.sp, maxLines = 1)
            }
        }
    }
    if (!inCard) HorizontalDivider(color = t.border)
}

/** An entry as a row: money in is green with a +, money out has a −, a transfer has no sign. In a day card ([bare]) it
 * leads with the bare icon and says a second line only when the server has one (2026-12-13). */
@Composable
fun EntryRowView(row: TransactionRow, books: Books, bare: Boolean = true, onClick: (() -> Unit)? = null) {
    val t = LocalTokens.current
    ListRow(
        icon = row.icon.ifEmpty { null },
        title = row.title,
        line = lineText(row.line),
        figure = signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind)),
        figureColor = if (row.kind == "income") t.positive else t.text,
        onClick = onClick,
        tint = row.tint,
        bare = bare,
    )
}

fun lineText(line: List<LinePart>): String = line.joinToString("") { it.joint + it.text }

/**
 * A day's heading over its card (2026-12-13, day cards): Today, Yesterday, Mon, 28 Sep (the year only for another
 * year's day), in sentence case, with what the day spent quiet at the right when it had more than one entry. It sits on
 * the page's paper, so it covers the rows when it is pinned as a sticky header. [first]: it starts the page.
 */
@Composable
fun DayHeading(date: String, books: Books, spent: String? = null, first: Boolean = false) {
    val t = LocalTokens.current
    Row(
        Modifier.fillMaxWidth().background(t.bg).padding(start = 20.dp, end = 20.dp, top = if (first) PINNED_TOP else 18.dp, bottom = 8.dp).semantics { heading() },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(friendlyDate(date, books.today), color = t.text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        if (spent != null) {
            Text("${withCurrency(formatMoney(spent, books.grouping), books.currency)} spent", color = t.muted, fontSize = 13.sp)
        }
    }
}

/** One piece of a list's card, by its place in the list: every list whose rows open something sits in one. */
@Composable
fun Modifier.listCardPiece(index: Int, count: Int): Modifier =
    dayCardPiece(first = index == 0, last = index == count - 1, surface = LocalTokens.current.surface)

/** One piece of a day card, as Material 3 Expressive splits a list (2026-12-13): the rows of a day stand as separate
 * tonal pieces 3dp apart, the day's first and last with the card's big outer corners. */
fun Modifier.dayCardPiece(first: Boolean, last: Boolean, surface: Color): Modifier {
    val big = 24.dp
    val small = 4.dp
    val shape = RoundedCornerShape(
        topStart = if (first) big else small,
        topEnd = if (first) big else small,
        bottomStart = if (last) big else small,
        bottomEnd = if (last) big else small,
    )
    return this.padding(start = 16.dp, end = 16.dp, bottom = if (last) 0.dp else 3.dp).clip(shape).background(surface)
}

/** Rows in a card per day under a sticky heading, in the order they came (newest first), as the web lists them.
 * [first]: the days start the page. */
@OptIn(ExperimentalFoundationApi::class)
fun <T> LazyListScope.byDay(
    rows: List<T>,
    books: Books,
    date: (T) -> String,
    key: ((T) -> Any)? = null,
    spent: Map<String, String> = emptyMap(),
    first: Boolean = false,
    row: @Composable (T) -> Unit,
) {
    rows.groupBy(date).entries.forEachIndexed { at, (day, dayRows) ->
        stickyHeader(key = "day-$day") { DayHeading(day, books, spent[day], first = first && at == 0) }
        itemsIndexed(dayRows, key = key?.let { k -> { _, r -> k(r) } }) { i, r ->
            val surface = LocalTokens.current.surface
            Box(Modifier.dayCardPiece(first = i == 0, last = i == dayRows.lastIndex, surface = surface)) { row(r) }
        }
    }
}

/** A section's heading inside a page; [first] when it starts the page, right under the title. */
@Composable
fun SectionHeading(
    text: String,
    modifier: Modifier = Modifier,
    first: Boolean = false,
    leading: (@Composable () -> Unit)? = null,
    trailing: @Composable RowScope.() -> Unit = {},
) {
    Row(modifier.fillMaxWidth().padding(top = if (first) 0.dp else 22.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        if (leading != null) {
            leading()
            Spacer(Modifier.width(10.dp))
        }
        Text(text, color = LocalTokens.current.muted, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        trailing()
    }
}

/**
 * The expressive large top app bar: a row of actions (and the back arrow on a pushed page), then the page's title in
 * the big emphasized face with an optional quiet line under it, then [TITLE_GAP]. [pinned]: a pinned header comes next.
 */
@Composable
fun PageTitle(
    title: String,
    sub: String? = null,
    onBack: (() -> Unit)? = null,
    pinned: Boolean = false,
    actions: @Composable RowScope.() -> Unit = {},
) {
    val t = LocalTokens.current
    Column(Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth().height(64.dp).padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            if (onBack != null) {
                IconButton(onClick = onBack) { FinIcon("back", label = "Back") }
            }
            Spacer(Modifier.weight(1f))
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically, content = actions)
        }
        // A page whose card says what it is (an entry) has no title, and no empty line for one.
        if (title.isNotEmpty()) {
            Text(title, style = MaterialTheme.typography.headlineLarge, color = t.text, modifier = Modifier.padding(horizontal = 16.dp))
        }
        if (sub != null) Text(sub, color = t.muted, fontSize = 16.sp, modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 2.dp))
        Spacer(Modifier.height(if (title.isEmpty()) 4.dp else if (pinned) TITLE_GAP - PINNED_TOP else TITLE_GAP))
    }
}

/** A tonal icon button for a page's actions. */
@Composable
fun ActionButton(icon: String, label: String, onClick: () -> Unit) {
    val t = LocalTokens.current
    IconButton(
        onClick = onClick,
        colors = IconButtonDefaults.iconButtonColors(containerColor = t.container),
    ) { FinIcon(icon, label = label) }
}

/** The small caret beside a hero's label that opens how its figure is worked out (the "i" until 2026-12-12). */
@Composable
fun CaretButton(label: String, onClick: () -> Unit) {
    val t = LocalTokens.current
    Box(
        Modifier.size(32.dp).clip(CircleShape).clickable(onClickLabel = label, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { FinIcon("caret", label = label, tint = t.muted, size = 18.dp) }
}

/** The avatar that opens Settings. */
@Composable
fun AvatarButton(initial: String, onClick: () -> Unit) {
    val t = LocalTokens.current
    Box(
        Modifier.padding(4.dp).size(40.dp).clip(RoundedCornerShape(14.dp)).background(t.text).clickable(onClickLabel = "Settings", onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Text(initial, color = t.onInk, fontSize = 16.sp, fontWeight = FontWeight.SemiBold) }
}

/**
 * A budget bar as Material 3 Expressive draws progress: a wavy line for what is spent, a flat track for what is left,
 * red when over.
 */
@Composable
fun BudgetBar(percent: Int, over: Boolean = false) {
    val t = LocalTokens.current
    // The bar grows from empty when it first shows and springs to a new amount (2026-12-12).
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { shown = true }
    val progress by animateFloatAsState(
        if (shown) percent.coerceIn(0, 100) / 100f else 0f,
        spring(dampingRatio = 0.85f, stiffness = Spring.StiffnessLow),
        label = "budget bar",
    )
    Box(Modifier.fillMaxWidth().height(14.dp), contentAlignment = Alignment.CenterStart) {
        LinearWavyProgressIndicator(
            progress = { progress },
            color = if (over) t.negative else t.text,
            trackColor = t.containerHigh,
            modifier = Modifier.fillMaxWidth(),
        )
    }
}

/** One button in a connected group. */
data class GroupButton(val label: String, val primary: Boolean = false, val onClick: () -> Unit)

/** Material 3 Expressive connected buttons: the outer corners round, the inner ones tight. */
@Composable
fun ConnectedButtons(buttons: List<GroupButton>, modifier: Modifier = Modifier) {
    val t = LocalTokens.current
    Row(modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        buttons.forEachIndexed { i, b ->
            val shape = when {
                buttons.size == 1 -> RoundedCornerShape(28.dp)
                i == 0 -> RoundedCornerShape(topStart = 28.dp, bottomStart = 28.dp, topEnd = 8.dp, bottomEnd = 8.dp)
                i == buttons.lastIndex -> RoundedCornerShape(topStart = 8.dp, bottomStart = 8.dp, topEnd = 28.dp, bottomEnd = 28.dp)
                else -> RoundedCornerShape(8.dp)
            }
            Box(
                Modifier
                    .weight(1f)
                    .height(56.dp)
                    .clip(shape)
                    .background(if (b.primary) t.text else t.containerHigh)
                    .clickable(onClick = b.onClick),
                contentAlignment = Alignment.Center,
            ) {
                Text(b.label, color = if (b.primary) t.onInk else t.text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

/** A choice of one, as Material 3 Expressive connected toggle buttons: the chosen one fills with ink and rounds fully. */
@Composable
fun KindToggle(options: List<Pair<String, String>>, selected: String, modifier: Modifier = Modifier, onSelect: (String) -> Unit) {
    val t = LocalTokens.current
    Row(modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        options.forEachIndexed { i, (key, label) ->
            val on = key == selected
            val shape = when {
                on -> RoundedCornerShape(24.dp)
                i == 0 -> RoundedCornerShape(topStart = 24.dp, bottomStart = 24.dp, topEnd = 8.dp, bottomEnd = 8.dp)
                i == options.lastIndex -> RoundedCornerShape(topStart = 8.dp, bottomStart = 8.dp, topEnd = 24.dp, bottomEnd = 24.dp)
                else -> RoundedCornerShape(8.dp)
            }
            Row(
                Modifier
                    .weight(1f)
                    .height(48.dp)
                    .clip(shape)
                    .background(if (on) t.text else t.container)
                    .clickable(onClickLabel = label) { onSelect(key) },
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (on) {
                    FinIcon("check", size = 18.dp, tint = t.onInk)
                    Spacer(Modifier.width(6.dp))
                }
                Text(label, color = if (on) t.onInk else t.text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

/** When a screen could not be read: calm and centred, a quiet mark, a heading, the server's words and Try again (2026-12-12). */
@Composable
fun LoadError(message: String, onRetry: () -> Unit) {
    val t = LocalTokens.current
    Column(
        Modifier.fillMaxWidth().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(Modifier.size(48.dp).clip(CircleShape).background(t.surface2), contentAlignment = Alignment.Center) {
            Text("!", color = t.muted, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
        }
        Spacer(Modifier.height(4.dp))
        Text("Couldn’t load this", color = t.text, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
        Text(message, color = t.muted, textAlign = TextAlign.Center)
        Spacer(Modifier.height(8.dp))
        FilledTonalButton(onClick = onRetry) { Text("Try again") }
    }
}

/**
 * While a screen is on its way: grey shapes where its hero and rows will be, instead of a spinner (2026-12-12). They
 * show only after a moment, so a quick load never flashes them, and pulse softly.
 */
@Composable
fun Placeholder(hero: Boolean = true, rows: Int = 6) {
    val t = LocalTokens.current
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        delay(300)
        shown = true
    }
    val appear by animateFloatAsState(if (shown) 1f else 0f, tween(250), label = "placeholder")
    val pulse by rememberInfiniteTransition(label = "placeholder pulse").animateFloat(
        initialValue = 1f,
        targetValue = 0.55f,
        animationSpec = infiniteRepeatable(tween(900), RepeatMode.Reverse),
        label = "placeholder alpha",
    )
    @Composable
    fun Bar(width: Dp, height: Dp, radius: Dp = 6.dp) =
        Box(Modifier.width(width).height(height).clip(RoundedCornerShape(radius)).background(t.surface2))
    Column(
        Modifier
            .fillMaxWidth()
            .padding(top = 8.dp)
            .alpha(appear * pulse)
            .semantics { contentDescription = "Loading" },
    ) {
        if (hero) {
            Column(
                Modifier.padding(horizontal = 16.dp).fillMaxWidth().clip(RoundedCornerShape(28.dp)).background(t.container).padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Bar(90.dp, 12.dp)
                Bar(170.dp, 40.dp, 8.dp)
                Bar(210.dp, 12.dp)
            }
            Spacer(Modifier.height(20.dp))
        }
        repeat(rows) { row ->
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Box(Modifier.size(44.dp).clip(CircleShape).background(t.surface2))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Bar((110 + (row * 37) % 80).dp, 13.dp)
                    Bar(70.dp, 10.dp)
                }
                Bar(64.dp, 13.dp)
            }
        }
    }
}

@Composable
fun Centered(content: @Composable () -> Unit) {
    Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) { content() }
}
