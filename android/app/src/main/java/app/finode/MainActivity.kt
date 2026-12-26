package app.finode

import android.content.Intent
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.fragment.app.FragmentActivity
import app.finode.lock.AppLock
import app.finode.ui.app.App
import app.finode.ui.app.Shortcuts
import app.finode.ui.components.FinodeTheme
import app.finode.ui.components.Look

// A FragmentActivity, because the fingerprint and face prompt (androidx.biometric) needs one.
class MainActivity : FragmentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        AppLock.opened(this, again = savedInstanceState != null)
        AppLock.hideFromRecents(this)
        if (savedInstanceState == null) Shortcuts.from(intent)
        Look.load(this)
        val api = (application as FinodeApplication).api
        setContent {
            FinodeTheme { App(api) }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        Shortcuts.from(intent)
    }

    override fun onStart() {
        super.onStart()
        AppLock.returning(this)
    }

    override fun onStop() {
        super.onStop()
        AppLock.leaving()
    }
}
