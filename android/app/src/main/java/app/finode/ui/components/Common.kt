@file:OptIn(ExperimentalMaterial3ExpressiveApi::class)

package app.finode.ui.components

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.FastOutLinearInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonGroup
import androidx.compose.material3.ButtonGroupDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LargeFlexibleTopAppBar
import androidx.compose.material3.LinearWavyProgressIndicator
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.ToggleButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.R
import app.finode.data.api.LinePart
import app.finode.data.api.TransactionRow
import app.finode.money.Grouping
import app.finode.money.formatMoney
import app.finode.money.friendlyDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import kotlinx.coroutines.delay

/** Who is signed in and how they write money and days: the server's today, the person's one currency. */
data class Books(val today: String, val currency: String?, val grouping: Grouping) {
    /** The same books once the day is [day]; null while it still is [today]. */
    fun on(day: String): Books? = if (day == today) null else copy(today = day)
}

/** A page's hero: its one card, Material's filled card with the expressive large corner. */
@Composable
fun HeroCard(content: @Composable ColumnScope.() -> Unit) {
    val t = LocalTokens.current
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.extraLarge,
        colors = CardDefaults.cardColors(containerColor = t.container, contentColor = t.text),
    ) {
        Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
    }
}

/** A big figure in the hero. */
@Composable
fun HeroFigure(text: String, color: Color = LocalTokens.current.text, style: TextStyle = MaterialTheme.typography.displayMedium) {
    // Whatever stands before the digits (a sign, the ₹) is smaller and quieter, so the number leads.
    val lead = text.takeWhile { !it.isDigit() }
    val muted = LocalTokens.current.muted
    val figure = buildAnnotatedString {
        if (lead.isNotEmpty()) withStyle(SpanStyle(fontSize = style.fontSize * 0.61f, fontWeight = FontWeight.Medium, color = muted)) { append(lead) }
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
            style = style,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = (-0.6).sp,
            maxLines = 1,
            autoSize = TextAutoSize.StepBased(minFontSize = style.fontSize * 0.61f, maxFontSize = style.fontSize),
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

/** The shared row, Material's list item: an icon, the name, a quiet second line, the figure at the right. It stands in a
 * [ListPiece], which gives it its corners. An entry's row ([bare]) leads with the bare icon, the others with its tile. */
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
    /** Drawn before the name in place of a category icon (an account type's own icon on Pinned, 2026-12-14). */
    leading: (@Composable () -> Unit)? = null,
    /** Drawn under the second line (what an entry still needs, on To sort). */
    below: (@Composable () -> Unit)? = null,
) {
    val t = LocalTokens.current
    ListCell(
        onClick = onClick,
        leading = leading ?: icon?.let { name -> { if (bare) IconGlyph(name, tint) else IconTile(name, tint = tint) } },
        supporting = if (line.isNullOrEmpty() && below == null) null else ({
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (!line.isNullOrEmpty()) Text(line, maxLines = 1, overflow = TextOverflow.Ellipsis)
                below?.invoke()
            }
        }),
        trailing = figure?.let { amount ->
            {
                Column(horizontalAlignment = Alignment.End) {
                    Text(amount, color = figureColor, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge, maxLines = 1)
                    if (subFigure != null) Text(subFigure, color = t.muted, style = MaterialTheme.typography.bodySmall, maxLines = 1)
                }
            }
        },
        top = below != null,
    ) { Text(title, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis) }
}

/** An entry as a row: money in is green with a +, money out has a −, a transfer has no sign. In a day card ([bare]) it
 * leads with the bare icon and says a second line only when the server has one (2026-12-13). */
@Composable
fun EntryRowView(row: TransactionRow, books: Books, below: (@Composable () -> Unit)? = null, onClick: (() -> Unit)? = null) {
    val t = LocalTokens.current
    ListRow(
        icon = row.icon.ifEmpty { null },
        title = row.title,
        line = lineText(row.line),
        figure = signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind)),
        figureColor = if (row.kind == "income") t.positive else t.text,
        onClick = onClick,
        tint = row.tint,
        bare = true,
        below = below,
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
        Modifier.fillMaxWidth().background(t.bg).padding(start = 16.dp, end = 16.dp, top = if (first) 0.dp else 18.dp, bottom = 8.dp).semantics { heading() },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(friendlyDate(date, books.today), color = t.text, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        if (spent != null) {
            Text("${withCurrency(formatMoney(spent, books.grouping), books.currency)} spent", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        }
    }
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
            ListPiece(i, dayRows.size) { row(r) }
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
        Text(text, color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        trailing()
    }
}

/** Opens the panel of places, on a main page; null elsewhere. */
val LocalMenu = compositionLocalOf<(() -> Unit)?> { null }

/**
 * A page under Material's large top app bar: the way back (on a main page the ≡) and the page's actions, then its title in the big emphasized
 * face with an optional quiet line under it. As [body] scrolls the bar shrinks to one row that stays, the title in it
 * (2026-12-24, the owner's rule: Google's own part, not one of ours). What comes first in [body] starts right under the
 * bar, which leaves every page the same distance under its title. A page whose card says what it is (an entry) has no
 * title, and the small bar. [tabs] sit right under the bar and stay with it, on the ground they are given: the bar's
 * own, which changes as it shrinks.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Page(
    modifier: Modifier,
    title: String,
    sub: String? = null,
    onBack: (() -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {},
    tabs: (@Composable (Color) -> Unit)? = null,
    body: @Composable () -> Unit,
) {
    val large = title.isNotEmpty()
    val scroll = if (large) TopAppBarDefaults.exitUntilCollapsedScrollBehavior() else TopAppBarDefaults.pinnedScrollBehavior()
    val back: @Composable () -> Unit = {
        val menu = LocalMenu.current
        if (onBack != null) {
            IconButton(onClick = onBack) { Icon(painterResource(R.drawable.ic_back), contentDescription = "Back") }
        } else if (menu != null) {
            IconButton(onClick = menu) { Icon(painterResource(R.drawable.ic_menu), contentDescription = "Menu") }
        }
    }
    val bar: @Composable RowScope.() -> Unit = {
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically, content = actions)
    }
    Column(modifier.fillMaxSize().nestedScroll(scroll.nestedScrollConnection)) {
        if (large) {
            LargeFlexibleTopAppBar(
                title = {
                    // A long name (an account's) gets smaller before it is cut.
                    val size = LocalTextStyle.current.fontSize
                    Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis, autoSize = TextAutoSize.StepBased(minFontSize = size * 0.6f, maxFontSize = size))
                },
                subtitle = sub?.let { { Text(it, maxLines = 1, overflow = TextOverflow.Ellipsis) } },
                navigationIcon = back,
                actions = bar,
                scrollBehavior = scroll,
            )
        } else {
            TopAppBar(title = {}, navigationIcon = back, actions = bar, scrollBehavior = scroll)
        }
        if (tabs != null) {
            val colors = TopAppBarDefaults.topAppBarColors()
            tabs(lerp(colors.containerColor, colors.scrolledContainerColor, FastOutLinearInEasing.transform(scroll.state.collapsedFraction)))
        }
        body()
    }
}

/** A tonal icon button for a page's actions. */
@Composable
fun ActionButton(icon: String, label: String, onClick: () -> Unit) {
    FilledTonalIconButton(onClick = onClick) { FinIcon(icon, label = label) }
}

/** The small caret beside a hero's label that opens how its figure is worked out (the "i" until 2026-12-12). */
@Composable
fun CaretButton(label: String, onClick: () -> Unit) {
    IconButton(onClick = onClick) { FinIcon("caret", label = label, tint = LocalTokens.current.muted, size = 18.dp) }
}

/**
 * A budget bar as Material 3 Expressive draws progress: a wavy line over a flat track.
 */
@Composable
fun BudgetBar(percent: Int) {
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
            color = t.text,
            trackColor = t.containerHigh,
            modifier = Modifier.fillMaxWidth(),
        )
    }
}

/** One button in a group. */
data class GroupButton(val label: String, val primary: Boolean = false, val onClick: () -> Unit)

/** Actions side by side in Material's button group: separate buttons, the pressed one widening. Up to four share the
 * width; more keep their own, and those with no room go into the group's menu, so what matters most comes first. */
@Composable
fun ActionButtons(buttons: List<GroupButton>, modifier: Modifier = Modifier) {
    val share = buttons.size <= 4
    // The group fails to measure its menu button when it is made to fill a width, so only its box does.
    Box(modifier.fillMaxWidth()) {
        ButtonGroup(
            overflowIndicator = { ButtonGroupDefaults.OverflowIndicator(it, colors = IconButtonDefaults.filledTonalIconButtonColors()) },
            modifier = if (share) Modifier.fillMaxWidth() else Modifier,
        ) {
            buttons.forEach { b ->
                customItem(
                    buttonGroupContent = {
                        val presses = remember { MutableInteractionSource() }
                        val shape = (if (share) Modifier.weight(1f) else Modifier).animateWidth(presses).height(48.dp)
                        val padding = PaddingValues(horizontal = if (share) 8.dp else 16.dp)
                        if (b.primary) {
                            Button(b.onClick, shape, contentPadding = padding, interactionSource = presses) { Text(b.label, maxLines = 1) }
                        } else {
                            FilledTonalButton(b.onClick, shape, contentPadding = padding, interactionSource = presses) { Text(b.label, maxLines = 1) }
                        }
                    },
                    menuContent = { menu ->
                        DropdownMenuItem(
                            text = { Text(b.label) },
                            onClick = {
                                menu.dismiss()
                                b.onClick()
                            },
                        )
                    },
                )
            }
        }
    }
}

/** A choice of one, as Material's connected toggle buttons: the chosen one fills with ink and rounds fully. */
@Composable
fun KindToggle(options: List<Pair<String, String>>, selected: String, modifier: Modifier = Modifier, onSelect: (String) -> Unit) {
    Row(modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(ButtonGroupDefaults.ConnectedSpaceBetween)) {
        options.forEachIndexed { i, (key, label) ->
            val on = key == selected
            ToggleButton(
                checked = on,
                onCheckedChange = { onSelect(key) },
                modifier = Modifier.weight(1f).semantics { role = Role.RadioButton },
                shapes = when (i) {
                    0 -> ButtonGroupDefaults.connectedLeadingButtonShapes()
                    options.lastIndex -> ButtonGroupDefaults.connectedTrailingButtonShapes()
                    else -> ButtonGroupDefaults.connectedMiddleButtonShapes()
                },
                contentPadding = PaddingValues(horizontal = 8.dp),
            ) {
                // Four words leave no room for the tick; the ink and the shape say it too.
                if (on && options.size < 4) {
                    FinIcon("check", size = 18.dp, tint = LocalContentColor.current)
                    Spacer(Modifier.width(6.dp))
                }
                Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

/** When a screen could not be read: calm and centred, with the server's words and Try again (2026-12-12). */
@Composable
fun LoadError(message: String, onRetry: () -> Unit) =
    EmptyPage("cloud-off", "Couldn’t load this", message, EmptyAction("Try again", quiet = true, onRetry))

/** A page about one thing (an account, a contact: [what]) that is no longer there: trying again would not bring it back. */
@Composable
fun GoneError(what: String, onBack: () -> Unit) =
    EmptyPage("search", "This $what is gone", "It was deleted, or the link to it is wrong.", EmptyAction("Go back", quiet = true, onBack))

/** An empty page's one button: filled for a first step (it opens the form itself), tonal ([quiet]) when it only leads to
 * where there is something. */
class EmptyAction(val label: String, val quiet: Boolean = false, val onClick: () -> Unit)

/**
 * What a page or list shows when it has nothing to show (2026-12-25; ui-look.md, "Empty screens"): one symbol on a tonal
 * circle, a short title, one sentence and at most one button; all done has none. [ideas] stand between the two, and
 * [other] is a quiet second way on, for someone who already uses finode.
 */
@Composable
fun EmptyPage(icon: String, title: String, text: String, action: EmptyAction? = null, other: EmptyAction? = null, ideas: (@Composable () -> Unit)? = null) {
    val t = LocalTokens.current
    Column(Modifier.widthIn(max = 360.dp).padding(horizontal = 24.dp, vertical = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(88.dp).clip(CircleShape).background(t.container), contentAlignment = Alignment.Center) {
            FinIcon(icon, size = 36.dp)
        }
        Text(
            title,
            color = t.text,
            style = MaterialTheme.typography.headlineSmall,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(top = 20.dp).semantics { heading() },
        )
        Text(text, color = t.muted, style = MaterialTheme.typography.bodyLarge, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 8.dp))
        if (ideas != null) Box(Modifier.padding(top = 16.dp)) { ideas() }
        if (action != null) {
            val place = Modifier.padding(top = 20.dp)
            if (action.quiet) {
                FilledTonalButton(action.onClick, place) { Text(action.label) }
            } else {
                Button(action.onClick, place) { Text(action.label) }
            }
        }
        if (other != null) TextButton(other.onClick, Modifier.padding(top = 4.dp)) { Text(other.label) }
    }
}

/** An [EmptyPage] in a list: in the middle of the page when it is all there is ([alone]), else under what is there. */
fun LazyListScope.emptyPage(alone: Boolean = true, page: @Composable () -> Unit) {
    item(key = "empty") {
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            Spacer(Modifier.fillParentMaxHeight(if (alone) 0.8f else 0.6f))
            page()
        }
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
