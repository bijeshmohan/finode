package app.finode.remind

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import app.finode.FinodeApplication
import app.finode.MainActivity
import app.finode.R
import app.finode.data.api.ApiError
import app.finode.money.formatMoney
import app.finode.money.groupingFor
import app.finode.money.withCurrency
import java.time.Duration
import java.time.LocalDateTime
import java.util.concurrent.TimeUnit

/**
 * Card-bill reminders: once a day, around 9 in the morning, finode reads the to-do list and reminds about each card
 * bill due within two days or overdue. Nothing leaves the phone but the usual signed-in call; there is no push server.
 * Off until the person turns it on in Settings.
 */
object BillReminders {
    private const val PREFS = "finode"
    private const val KEY = "billReminders"
    private const val WORK = "bill-reminders"
    const val CHANNEL = "card-bills"

    fun enabled(context: Context): Boolean = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY, false)

    fun setEnabled(context: Context, on: Boolean) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(KEY, on).apply()
        sync(context)
    }

    /** Schedules the daily check while reminders are on, and stops it when they are off. */
    fun sync(context: Context) {
        val work = WorkManager.getInstance(context)
        if (!enabled(context)) {
            work.cancelUniqueWork(WORK)
            return
        }
        val now = LocalDateTime.now()
        var next = now.toLocalDate().atTime(9, 0)
        if (!next.isAfter(now)) next = next.plusDays(1)
        val request = PeriodicWorkRequestBuilder<BillReminderWorker>(1, TimeUnit.DAYS)
            .setInitialDelay(Duration.between(now, next).toMinutes(), TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        work.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.KEEP, request)
    }

    /** Whether the phone lets finode show notifications (asked for on Android 13 and later). */
    fun allowed(context: Context): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    fun post(context: Context, notes: List<BillNote>) {
        if (notes.isEmpty() || !allowed(context)) return
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Card bills", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val shown = NotificationManagerCompat.from(context)
        notes.forEach { note ->
            val notification = NotificationCompat.Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_launcher_monochrome)
                .setContentTitle(note.title)
                .setContentText(note.text)
                .setContentIntent(open)
                .setAutoCancel(true)
                .build()
            try {
                // One per card: a new day's reminder replaces yesterday's.
                shown.notify(note.accountId.hashCode(), notification)
            } catch (_: SecurityException) {
                return
            }
        }
    }
}

/** The daily check: the to-do list's card bills, worded by [billNotes]. Signed out or switched off, it does nothing. */
class BillReminderWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val context = applicationContext
        if (!BillReminders.enabled(context)) return Result.success()
        val api = (context as FinodeApplication).api
        return try {
            val currency = api.profile().currency
            val bills = api.todo().cardBills.map { DueBill(it.accountId, it.name, it.bill, it.daysToDue) }
            val notes = billNotes(bills) { withCurrency(formatMoney(it, groupingFor(currency)), currency) }
            BillReminders.post(context, notes)
            Result.success()
        } catch (e: ApiError) {
            // Signed out, or a refusal: nothing to remind about. Anything else (no connection) is tried again.
            if (e.status in 400..499) Result.success() else Result.retry()
        }
    }
}
