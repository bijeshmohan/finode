package app.finode.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.view.View
import android.widget.RemoteViews
import app.finode.MainActivity
import app.finode.R
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.HomeView
import app.finode.money.Grouping
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.friendlyDate
import app.finode.money.monthName
import app.finode.money.signOf
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * What the home screen widgets show (2026-12-12): the app saves it, already worded and formatted, whenever it reads the
 * books (`WidgetFeed.refresh`), and the widgets only draw it, so they never call the server themselves.
 */
@Serializable
data class WidgetSnapshot(
    /** "Left to spend", "Over budget" or "Spent" (no budget yet). */
    val label: String,
    /** The figure with its currency; "No budget yet" before anything is filled or spent. */
    val figure: String,
    val over: Boolean,
    /** How far the bar runs; none without a budget. */
    val percent: Int? = null,
    val month: String,
    val coming: List<Coming> = emptyList(),
    val comingCount: Int = 0,
    /** The sentence under "No budget yet", in the place of a month and a bar. */
    val hint: String? = null,
) {
    @Serializable
    data class Coming(val day: String, val title: String, val amount: String)
}

object WidgetFeed {
    private const val PREFS = "widgets"
    private const val KEY = "snapshot"
    private val json = Json { ignoreUnknownKeys = true }

    fun load(context: Context): WidgetSnapshot? =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null)
            ?.let { runCatching { json.decodeFromString(WidgetSnapshot.serializer(), it) }.getOrNull() }

    /** Reads Home and Coming up and saves what the widgets show; then redraws them if it changed. */
    suspend fun refresh(context: Context, api: Api, today: String, currency: String?, grouping: Grouping) {
        val home = try { api.home() } catch (_: ApiError) { return }
        val days = try { api.comingUp().days } catch (_: ApiError) { emptyList() }
        val coming = days.flatMap { day ->
            day.rows.map { row ->
                WidgetSnapshot.Coming(
                    day = friendlyDate(day.date, today),
                    title = row.title,
                    amount = signedMoney(row.amount, grouping, currency, signOfKind(row.kind)),
                )
            }
        }
        val snapshot = snapshotOf(home, coming, grouping, currency)
        if (snapshot == load(context)) return
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, json.encodeToString(WidgetSnapshot.serializer(), snapshot)).apply()
        redraw(context)
    }

    internal fun snapshotOf(home: HomeView, coming: List<WidgetSnapshot.Coming>, grouping: Grouping, currency: String?): WidgetSnapshot {
        val g = home.glance
        val over = g.hasBudget && g.left.startsWith("-")
        val value = if (g.hasBudget) g.left.removePrefix("-") else home.spent
        // Before a budget and with nothing spent, a ₹0 would say nothing: the widget says what fills it.
        val nothing = !g.hasBudget && signOf(home.spent) == Sign.NONE
        return WidgetSnapshot(
            label = if (nothing) "Left to spend" else if (!g.hasBudget) "Spent" else if (over) "Over budget" else "Left to spend",
            figure = if (nothing) "No budget yet" else withCurrency(formatMoney(value, grouping), currency),
            over = over,
            percent = if (g.hasBudget) g.percent else null,
            month = monthName(home.month),
            coming = coming.take(3),
            comingCount = coming.size,
            hint = if (nothing) "Fill an envelope to see what is left." else null,
        )
    }

    fun redraw(context: Context) {
        val manager = AppWidgetManager.getInstance(context)
        for (kind in listOf(LeftToSpendWidget::class.java, ComingUpWidget::class.java)) {
            val ids = manager.getAppWidgetIds(ComponentName(context, kind))
            if (ids.isNotEmpty()) {
                context.sendBroadcast(
                    Intent(context, kind).setAction(AppWidgetManager.ACTION_APPWIDGET_UPDATE)
                        .putExtra(AppWidgetManager.EXTRA_APPWIDGET_IDS, ids),
                )
            }
        }
    }

    /** Opens finode at a place, as a long-press shortcut does (ui/app/Shortcuts.kt). */
    fun opening(context: Context, place: String, code: Int): PendingIntent =
        PendingIntent.getActivity(
            context,
            code,
            Intent(context, MainActivity::class.java)
                .putExtra("open", place)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
}

/** Left to spend: the label and month, the figure, and the month's bar. Tapping opens Envelopes. */
class LeftToSpendWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        val s = WidgetFeed.load(context)
        for (id in ids) {
            val views = RemoteViews(context.packageName, R.layout.widget_left)
            val hint = s?.hint
            views.setViewVisibility(R.id.widget_none, if (hint != null) View.VISIBLE else View.GONE)
            views.setViewVisibility(R.id.widget_figure, if (hint != null) View.GONE else View.VISIBLE)
            if (s == null) {
                views.setTextViewText(R.id.widget_label, "finode")
                views.setTextViewText(R.id.widget_month, "")
                views.setTextViewText(R.id.widget_figure, "Open finode")
                views.setViewVisibility(R.id.widget_bar, View.GONE)
                views.setViewVisibility(R.id.widget_bar_over, View.GONE)
            } else {
                views.setTextViewText(R.id.widget_label, s.label)
                views.setTextViewText(R.id.widget_month, if (hint != null) "" else s.month)
                views.setTextViewText(R.id.widget_none_title, s.figure)
                views.setTextViewText(R.id.widget_none_hint, hint.orEmpty())
                views.setTextViewText(R.id.widget_figure, s.figure)
                views.setTextColor(R.id.widget_figure, context.getColor(if (s.over) R.color.widget_negative else R.color.widget_text))
                val bar = if (s.over) R.id.widget_bar_over else R.id.widget_bar
                views.setViewVisibility(R.id.widget_bar, if (s.percent != null && !s.over) View.VISIBLE else View.GONE)
                views.setViewVisibility(R.id.widget_bar_over, if (s.percent != null && s.over) View.VISIBLE else View.GONE)
                s.percent?.let { views.setProgressBar(bar, 100, it.coerceIn(0, 100), false) }
            }
            views.setOnClickPendingIntent(R.id.widget_root, WidgetFeed.opening(context, "budgets", 1))
            manager.updateAppWidget(id, views)
        }
    }
}

/** Coming up: the next three payments before the month ends. Tapping opens Transactions. */
class ComingUpWidget : AppWidgetProvider() {
    private val rows = listOf(
        Triple(R.id.widget_row1_title, R.id.widget_row1_day, R.id.widget_row1_amount) to R.id.widget_row1,
        Triple(R.id.widget_row2_title, R.id.widget_row2_day, R.id.widget_row2_amount) to R.id.widget_row2,
        Triple(R.id.widget_row3_title, R.id.widget_row3_day, R.id.widget_row3_amount) to R.id.widget_row3,
    )

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        val s = WidgetFeed.load(context)
        for (id in ids) {
            val views = RemoteViews(context.packageName, R.layout.widget_coming)
            views.setTextViewText(R.id.widget_count, if (s != null && s.comingCount > 0) s.comingCount.toString() else "")
            val items = s?.coming.orEmpty()
            views.setTextViewText(
                R.id.widget_empty,
                when {
                    s == null -> "Open finode to fill this in."
                    items.isEmpty() -> "Nothing due before ${s.month} ends."
                    else -> ""
                },
            )
            views.setViewVisibility(R.id.widget_empty, if (items.isEmpty()) View.VISIBLE else View.GONE)
            rows.forEachIndexed { index, (cells, row) ->
                val item = items.getOrNull(index)
                views.setViewVisibility(row, if (item != null) View.VISIBLE else View.GONE)
                if (item != null) {
                    views.setTextViewText(cells.first, item.title)
                    views.setTextViewText(cells.second, item.day)
                    views.setTextViewText(cells.third, item.amount)
                }
            }
            views.setOnClickPendingIntent(R.id.widget_root, WidgetFeed.opening(context, "transactions", 2))
            manager.updateAppWidget(id, views)
        }
    }
}
