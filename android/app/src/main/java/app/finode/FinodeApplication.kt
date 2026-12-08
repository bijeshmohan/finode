package app.finode

import android.app.Application
import app.finode.api.Api
import app.finode.auth.TokenStore
import app.finode.remind.BillReminders

/** One API client for the whole app, so a renewed sign-in is shared by every screen. */
class FinodeApplication : Application() {
    val api: Api by lazy { Api(BuildConfig.API_URL, TokenStore(this)) }

    override fun onCreate() {
        super.onCreate()
        BillReminders.sync(this)
    }
}
