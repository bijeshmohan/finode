@file:OptIn(ExperimentalMaterial3ExpressiveApi::class)

package app.finode.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.ListItemColors
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.ListItemShapes
import androidx.compose.material3.SegmentedListItem
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

// Every list is Material 3 Expressive's segmented list (2026-12-24, the owner's rule: Google's own part, not one of
// ours): each row a piece of its own, the list's outer corners rounder than the ones between. A row learns its place
// from the [Piece] around it, so the same row serves any list.

private data class Place(val index: Int, val count: Int)

private val LocalPlace = compositionLocalOf { Place(0, 1) }

/** The [index]th of a list's [count] rows. */
@Composable
fun Piece(index: Int, count: Int, row: @Composable () -> Unit) =
    CompositionLocalProvider(LocalPlace provides Place(index, count), content = row)

/** A [Piece] in a page's scrolling list, with the page's margins and the gap to the next one. */
@Composable
fun ListPiece(index: Int, count: Int, modifier: Modifier = Modifier, row: @Composable () -> Unit) {
    Box(modifier.padding(start = 16.dp, end = 16.dp, bottom = if (index == count - 1) 0.dp else ListItemDefaults.SegmentedGap)) {
        Piece(index, count, row)
    }
}

/** A short list drawn whole, in a sheet or a card. */
@Composable
fun <T> PieceColumn(items: List<T>, row: @Composable (T) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(ListItemDefaults.SegmentedGap)) {
        items.forEachIndexed { i, item -> Piece(i, items.size) { row(item) } }
    }
}

/** The corners of a row where it stands. */
@Composable
fun pieceShapes(): ListItemShapes = LocalPlace.current.let { ListItemDefaults.segmentedShapes(it.index, it.count) }

/** A row's colours: the card's white on the page's paper, [chosen] once it is picked. */
@Composable
fun pieceColors(chosen: Color = LocalTokens.current.containerHigh): ListItemColors {
    val t = LocalTokens.current
    return ListItemDefaults.segmentedColors(
        containerColor = t.surface,
        contentColor = t.text,
        supportingContentColor = t.muted,
        selectedContainerColor = chosen,
        selectedContentColor = t.text,
        selectedSupportingContentColor = t.muted,
    )
}

/** A row that opens something, or only says something without [onClick]. */
@Composable
fun ListCell(
    onClick: (() -> Unit)?,
    modifier: Modifier = Modifier,
    leading: (@Composable () -> Unit)? = null,
    supporting: (@Composable () -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
    /** The icon and the figure stand at the row's top, so that rows of several heights read alike. */
    top: Boolean = false,
    headline: @Composable () -> Unit,
) {
    val align = if (top) Alignment.Top else ListItemDefaults.verticalAlignment()
    if (onClick == null) {
        SegmentedListItem(
            shapes = pieceShapes(),
            modifier = modifier.fillMaxWidth(),
            leadingContent = leading,
            trailingContent = trailing,
            supportingContent = supporting,
            verticalAlignment = align,
            colors = pieceColors(),
            content = headline,
        )
    } else {
        SegmentedListItem(
            onClick = onClick,
            shapes = pieceShapes(),
            modifier = modifier.fillMaxWidth(),
            leadingContent = leading,
            trailingContent = trailing,
            supportingContent = supporting,
            verticalAlignment = align,
            colors = pieceColors(),
            content = headline,
        )
    }
}
