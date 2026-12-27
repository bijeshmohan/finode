package app.finode.data.sync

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
import app.finode.data.api.ApiError
import java.util.concurrent.TimeUnit

/** Sends what was done on the phone once there is a network, even when the app is closed by then. */
class SendWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val api = (applicationContext as FinodeApplication).api
        if (!api.signedIn.value) return Result.success()
        val sent = try {
            api.sendWaiting()
        } catch (_: ApiError) {
            false
        }
        // Something still waiting that the server has not refused (the network dropped again, the server was busy).
        return if (sent) Result.success() else Result.retry()
    }

    companion object {
        private const val WORK = "send-offline-entries"

        /** Asks to send what is waiting as soon as there is a network (one job at a time). */
        fun schedule(context: Context) {
            val request = OneTimeWorkRequestBuilder<SendWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(WORK, ExistingWorkPolicy.KEEP, request)
        }
    }
}
