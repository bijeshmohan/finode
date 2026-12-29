package app.finode.ui.app

import androidx.compose.animation.ContentTransform
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.navigation3.runtime.NavEntry
import androidx.navigation3.runtime.rememberDecoratedNavEntries
import androidx.navigation3.runtime.rememberSaveableStateHolderNavEntryDecorator
import androidx.navigation3.ui.NavDisplay
import app.finode.ui.components.LocalBarsGrown
import app.finode.ui.components.LocalTokens

/** How far a page slides as it comes and goes: Material's shared axis. */
private val SLIDE = 30.dp

/** A place in the app is the tab and the pages opened over it, joined by "|" ("ACCOUNTS|account/1|entry/2"): the same page
 * further up is another place. These are the places from [tab] up to the page on screen. */
internal fun placesOf(tab: String, pages: List<String>): List<String> =
    pages.runningFold(tab) { under, page -> "$under|$page" }

/**
 * The page on screen, over the ones it was opened from (2026-12-24): Google's own Navigation 3, so a back swipe shows the
 * page under this one as the finger moves, and lets go of it when the swipe is taken back. Back from the last page of a
 * tab goes to the first tab.
 *
 * Every tab, and every page under the one on screen, keeps its place in its list, its month and its filter for when Back
 * returns to it (the owner's rule, 2026-12-24); a page that closed is forgotten, and opens at its top again.
 */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun PageStack(
    tabs: List<String>,
    tab: String,
    pages: List<String>,
    onBack: () -> Unit,
    content: @Composable (place: String) -> Unit,
) {
    val draw by rememberUpdatedState(content)
    val slides = MaterialTheme.motionScheme.defaultSpatialSpec<IntOffset>()
    val fades = MaterialTheme.motionScheme.defaultEffectsSpec<Float>()
    val far = with(LocalDensity.current) { SLIDE.roundToPx() }
    val fade = { fadeIn(fades) togetherWith fadeOut(fades) }
    // A page comes in from the right and leaves the same way.
    fun slide(way: Int): ContentTransform =
        (slideInHorizontally(slides) { far * way } + fadeIn(fades)) togetherWith (slideOutHorizontally(slides) { -far * way } + fadeOut(fades))

    val paper = LocalTokens.current.bg
    val entry: (String) -> NavEntry<String> = remember(fades, paper) {
        { place ->
            // The tabs stand side by side: one fades into the other.
            val motion = if (place in tabs) NavDisplay.transitionSpec { fade() } + NavDisplay.popTransitionSpec { fade() } else emptyMap()
            // Each page on its own paper, so that the one under it does not show through.
            NavEntry(place, contentKey = place, metadata = motion) {
                CompositionLocalProvider(LocalBarsGrown provides rememberSaveable { mutableStateOf(false) }) {
                    Box(Modifier.fillMaxSize().background(paper)) { draw(it) }
                }
            }
        }
    }
    val stacks = tabs.associateWith { each ->
        key(each) {
            rememberDecoratedNavEntries(
                backStack = if (each == tab) placesOf(tab, pages) else listOf(each),
                entryDecorators = listOf(rememberSaveableStateHolderNavEntryDecorator()),
                entryProvider = entry,
            )
        }
    }
    val first = tabs.first()
    NavDisplay(
        entries = if (tab == first) stacks.getValue(first) else stacks.getValue(first) + stacks.getValue(tab),
        onBack = onBack,
        transitionSpec = { slide(1) },
        popTransitionSpec = { slide(-1) },
    )
}
