package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.HomeView
import app.finode.api.TransactionsView
import app.finode.money.formatMoney
import app.finode.money.withCurrency

/** Home: the month's budget at a glance, a new person's first steps, and the month's latest entries. */
@Composable
fun HomeScreen(api: Api, books: Books, changes: Int, modifier: Modifier, onSignOut: () -> Unit) {
    var view by remember { mutableStateOf<HomeView?>(null) }
    var recent by remember { mutableStateOf<TransactionsView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(changes, attempt) {
        error = null
        try {
            view = api.home()
            recent = api.transactions()
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val v = view
    if (v == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
        }
        return
    }
    val t = LocalTokens.current
    LazyColumn(modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        item {
            Row(Modifier.fillMaxWidth().padding(top = 16.dp, bottom = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(v.greeting, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, color = t.text, modifier = Modifier.weight(1f))
                TextButton(onClick = onSignOut) { Text("Sign out", color = t.muted) }
            }
        }
        item { Glance(v, books) }
        v.steps?.let { steps ->
            item {
                Text(
                    "Get started · ${v.stepsDone} of ${v.stepsTotal}",
                    color = t.muted,
                    fontSize = 13.sp,
                    modifier = Modifier.padding(top = 20.dp, bottom = 4.dp),
                )
            }
            items(steps, key = { it.key }) { step ->
                Text(
                    (if (step.done) "✓  " else "○  ") + step.title,
                    color = if (step.done) t.muted else t.text,
                    modifier = Modifier.padding(vertical = 8.dp),
                )
            }
        }
        val rows = recent?.rows.orEmpty()
        if (rows.isNotEmpty()) {
            item {
                Text("Latest", color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(top = 20.dp, bottom = 4.dp))
            }
            items(rows.take(8), key = { it.id }) { EntryRowView(it, books) }
        }
        item { Spacer(Modifier.height(24.dp)) }
    }
}

@Composable
private fun Glance(view: HomeView, books: Books) {
    val t = LocalTokens.current
    val g = view.glance
    val over = g.left.startsWith("-")
    HeroCard {
        if (g.hasBudget) {
            Text(if (over) "Over budget" else "Left to spend", color = t.muted, fontSize = 14.sp)
            Text(
                withCurrency(formatMoney(g.left, books.grouping), books.currency),
                color = if (over) t.negative else t.text,
                fontFamily = FigureFont,
                fontSize = 32.sp,
                modifier = Modifier.padding(vertical = 8.dp),
            )
            Box(Modifier.fillMaxWidth().height(3.dp).background(t.surface2)) {
                Box(Modifier.fillMaxWidth(g.percent.coerceIn(0, 100) / 100f).fillMaxHeight().background(t.text))
                g.pace?.let { pace ->
                    Row(Modifier.fillMaxWidth()) {
                        if (pace > 0) Spacer(Modifier.weight(pace.coerceIn(1, 100).toFloat()))
                        Box(Modifier.width(2.dp).height(3.dp).background(t.muted))
                        if (pace < 100) Spacer(Modifier.weight((100 - pace).coerceIn(1, 100).toFloat()))
                    }
                }
            }
            Text(
                "${if (view.isCurrent) "Spent so far" else "Spent"} ${formatMoney(g.spent, books.grouping)} of ${formatMoney(g.of, books.grouping)}",
                color = t.muted,
                fontSize = 13.sp,
                modifier = Modifier.padding(top = 8.dp),
            )
        } else {
            Text("Spent", color = t.muted, fontSize = 14.sp)
            Text(
                withCurrency(formatMoney(view.spent, books.grouping), books.currency),
                color = t.text,
                fontFamily = FigureFont,
                fontSize = 32.sp,
                modifier = Modifier.padding(vertical = 8.dp),
            )
            Text("Set up your budget in finode to see what is left to spend", color = t.muted, fontSize = 13.sp)
        }
    }
}
