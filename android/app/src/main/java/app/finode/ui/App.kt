package app.finode.ui

import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.money.groupingFor
import kotlinx.coroutines.launch

private enum class Tab(val label: String, val glyph: String) {
    HOME("Home", "⌂"),
    ADD("Add", "+"),
    TRANSACTIONS("Transactions", "≡"),
}

/** Sign-in until there is a session; then the tabs, with "+" always in the bar. */
@Composable
fun App(api: Api) {
    val signedIn by api.signedIn.collectAsState()
    if (!signedIn) {
        SignInScreen(api)
        return
    }
    var books by remember { mutableStateOf<Books?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        error = null
        try {
            val session = api.session()
            val currency = api.profile().currency
            books = Books(session.today, currency, groupingFor(currency))
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val ready = books
    if (ready == null) {
        Centered {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
        }
        return
    }
    Tabs(api, ready)
}

@Composable
private fun Tabs(api: Api, books: Books) {
    var tab by rememberSaveable { mutableStateOf(Tab.HOME) }
    // Bumped after a save, so the lists read the books again.
    var changes by rememberSaveable { mutableIntStateOf(0) }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        bottomBar = {
            NavigationBar {
                Tab.entries.forEach { t ->
                    NavigationBarItem(
                        selected = tab == t,
                        onClick = { tab = t },
                        icon = { Text(t.glyph, fontSize = 20.sp) },
                        label = { Text(t.label) },
                    )
                }
            }
        },
    ) { padding ->
        val modifier = Modifier.padding(padding)
        when (tab) {
            Tab.HOME -> HomeScreen(api, books, changes, modifier, onSignOut = { api.signOut() })
            Tab.TRANSACTIONS -> TransactionsScreen(api, books, changes, modifier)
            Tab.ADD -> AddScreen(api, books, modifier) {
                changes++
                tab = Tab.TRANSACTIONS
                scope.launch { snackbar.showSnackbar("Saved") }
            }
        }
    }
}
