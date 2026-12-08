package app.finode

import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.fragment.app.FragmentActivity
import app.finode.lock.AppLock
import app.finode.ui.App
import app.finode.ui.FinodeTheme
import app.finode.ui.Look

// A FragmentActivity, because the fingerprint and face prompt (androidx.biometric) needs one.
class MainActivity : FragmentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) AppLock.opened(this)
        Look.load(this)
        val api = (application as FinodeApplication).api
        setContent {
            FinodeTheme { App(api) }
        }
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
