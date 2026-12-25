package app.finode.lock

import android.app.Activity
import android.content.Context
import android.os.Build
import android.os.SystemClock
import android.view.WindowManager
import androidx.annotation.VisibleForTesting
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG
import androidx.biometric.BiometricManager.Authenticators.DEVICE_CREDENTIAL
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * The app lock: when the person turns it on in Settings, finode asks for their fingerprint, face or screen lock when it
 * opens and when it comes back after a minute away, and keeps the books out of the recent apps. It only hides the
 * screens on this phone; it does not scramble what is kept on it, and signing out still needs nothing.
 */
object AppLock {
    private const val PREFS = "finode"
    private const val KEY = "app_lock"
    private const val AWAY_MS = 60_000L
    private const val AUTHENTICATORS = BIOMETRIC_STRONG or DEVICE_CREDENTIAL

    private val lockedState = MutableStateFlow(false)
    val locked: StateFlow<Boolean> = lockedState
    private var leftAt = 0L
    // Whether finode has opened since Android last started its process.
    private var running = false

    fun enabled(context: Context): Boolean = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY, false)

    fun setEnabled(context: Context, on: Boolean) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(KEY, on).apply()
        if (!on) lockedState.value = false
    }

    /** Whether this phone has a fingerprint, face or screen lock set up to ask for. */
    fun available(context: Context): Boolean =
        BiometricManager.from(context).canAuthenticate(AUTHENTICATORS) == BiometricManager.BIOMETRIC_SUCCESS

    /** The app's screen is made: locked when the lock is on, unless Android only makes it again ([again]) in a finode that
     * went on running (the phone was turned). When Android had ended finode to free memory, it brings the screen back
     * the same way, but nobody has unlocked this run of finode yet (2026-12-25). */
    fun opened(context: Context, again: Boolean) {
        if (enabled(context) && !(again && running)) lockedState.value = true
        running = true
    }

    /** While the lock is on, the recent apps show no picture of the books. Before Android 13 the only way is to refuse
     * every picture of the screen, screenshots too. */
    fun hideFromRecents(activity: Activity) {
        val hide = enabled(activity)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            activity.setRecentsScreenshotEnabled(!hide)
        } else if (hide) {
            activity.window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        } else {
            activity.window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
    }

    /** A new run of finode, for the tests. */
    @VisibleForTesting
    internal fun startAnew() {
        running = false
        leftAt = 0L
        lockedState.value = false
    }

    fun leaving() {
        leftAt = SystemClock.elapsedRealtime()
    }

    /** Back on screen. The time away is used once, so a later return without leaving again never locks by itself. */
    fun returning(context: Context) {
        val away = leftAt
        leftAt = 0L
        if (enabled(context) && away > 0 && SystemClock.elapsedRealtime() - away > AWAY_MS) lockedState.value = true
    }

    /** Asks for the fingerprint, face or screen lock; unlocks when it is given. */
    fun unlock(activity: FragmentActivity) {
        val prompt = BiometricPrompt(
            activity,
            ContextCompat.getMainExecutor(activity),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    lockedState.value = false
                }
            },
        )
        prompt.authenticate(
            BiometricPrompt.PromptInfo.Builder()
                .setTitle("Unlock finode")
                .setAllowedAuthenticators(AUTHENTICATORS)
                .build(),
        )
    }
}
