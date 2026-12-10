package app.finode.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import app.finode.FinodeApplication
import java.util.concurrent.TimeUnit

/** Sends the entries saved offline once the phone has a network, even when the app is closed by then. */
class OutboxWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val api = (applicationContext as FinodeApplication).api
        val outbox = api.outbox ?: return Result.success()
        if (!api.signedIn.value) return Result.success()
        outbox.sync(api)
        // Something still waiting that the server has not refused (the network dropped again, the server was busy).
        return if (outbox.items.value.any { it.problem == null }) Result.retry() else Result.success()
    }

    companion object {
        private const val WORK = "send-offline-entries"

        /** Asks to send what is waiting as soon as there is a network (one job at a time). */
        fun schedule(context: Context) {
            val request = OneTimeWorkRequestBuilder<OutboxWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(WORK, ExistingWorkPolicy.KEEP, request)
        }
    }
}
