package app.finode.ui.app

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalWideNavigationRail
import androidx.compose.material3.Text
import androidx.compose.material3.WideNavigationRailItem
import androidx.compose.material3.WideNavigationRailItemDefaults
import androidx.compose.material3.WideNavigationRailState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.finode.R
import app.finode.ui.components.FinIcon
import app.finode.ui.components.LocalTokens
import kotlinx.coroutines.launch

/** The main pages in the owner's order (2026-12-27): the four in the bar, then the two that only the panel lists. Home is put
 * off for the first release. */
internal enum class Tab(val label: String, val icon: String?, val inBar: Boolean = true) {
    // Envelopes (2026-12-17, classic envelopes) in Budgets' place; the name stays for the "budgets" shortcut.
    BUDGETS("Envelopes", null),
    ACCOUNTS("Accounts", null),
    TRANSACTIONS("Transactions", "list"),
    CATEGORIES("Categories", "tag"),
    CONTACTS("Contacts", "user", inBar = false),
    TAGS("Tags", null, inBar = false),
}

/** A tab's icon: finode's own, but Envelopes, Accounts and Tags take Material Symbols' own: the envelope ("mail"), the
 * layers ("stacks", for every kind of account; the owner's choice, 2026-12-28) and the # ("tag"). [says] names it to
 * TalkBack where no word stands beside it. */
@Composable
internal fun TabIcon(tab: Tab, tint: Color, says: String? = null) {
    if (tab.icon == null) {
        val symbol = when (tab) {
            Tab.BUDGETS -> R.drawable.ic_tab_envelopes
            Tab.ACCOUNTS -> R.drawable.ic_tab_accounts
            else -> R.drawable.ic_tab_tags
        }
        Icon(painterResource(symbol), contentDescription = says, tint = tint, modifier = Modifier.size(24.dp))
    } else {
        FinIcon(tab.icon, tint = tint, label = says)
    }
}

/**
 * The panel of places that the ≡ at the top left opens (the owner's choice, 2026-12-27): Google's expanded navigation rail
 * over the page. The tabs, then what has none, and Settings at the foot. [current] is null on a page that is none of them.
 */
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
internal fun PlacesRail(state: WideNavigationRailState, current: Tab?, go: (Tab) -> Unit, settings: () -> Unit) {
    val t = LocalTokens.current
    val scope = rememberCoroutineScope()
    fun close() {
        scope.launch { state.collapse() }
    }

    @Composable
    fun Item(label: String, selected: Boolean, icon: @Composable (Color) -> Unit, onClick: () -> Unit) {
        val tint = if (selected) t.onInk else t.muted
        WideNavigationRailItem(
            railExpanded = true,
            selected = selected,
            onClick = {
                onClick()
                close()
            },
            icon = { icon(tint) },
            label = { Text(label, color = tint) },
            colors = WideNavigationRailItemDefaults.colors().copy(selectedIndicatorColor = t.text),
        )
    }

    @Composable
    fun Places(title: String, tabs: List<Tab>) {
        Text(
            title,
            color = t.muted,
            style = MaterialTheme.typography.titleSmall,
            modifier = Modifier.padding(start = 36.dp, top = 12.dp, bottom = 8.dp).semantics { heading() },
        )
        tabs.forEach { tab -> Item(tab.label, tab == current, { TabIcon(tab, it) }) { go(tab) } }
    }

    ModalWideNavigationRail(state = state, hideOnCollapse = true) {
        // One column of ours in the rail, so that the places scroll on a short screen and Settings stays at the foot.
        Column(Modifier.fillMaxHeight().padding(bottom = 12.dp)) {
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
                IconButton(onClick = ::close, modifier = Modifier.padding(start = 24.dp)) {
                    Icon(painterResource(R.drawable.ic_menu_open), contentDescription = "Close menu")
                }
                Places("Tabs", Tab.entries.filter { it.inBar })
                HorizontalDivider(Modifier.width(220.dp).padding(start = 36.dp, top = 12.dp))
                Places("More", Tab.entries.filterNot { it.inBar })
            }
            // The gear alone (the owner's choice, 2026-12-27), under the places' icons.
            IconButton(
                onClick = {
                    settings()
                    close()
                },
                modifier = Modifier.padding(start = 24.dp),
            ) {
                Icon(painterResource(R.drawable.ic_settings), contentDescription = "Settings", tint = t.muted)
            }
        }
    }
}
