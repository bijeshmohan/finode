package app.finode.lock

import android.content.Context
import android.os.SystemClock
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
 * opens and when it comes back after a minute away. It only hides the screens on this phone; the books stay on the
 * server, and signing out still needs nothing.
 */
object AppLock {
    private const val PREFS = "finode"
    private const val KEY = "app_lock"
    private const val AWAY_MS = 60_000L
    private const val AUTHENTICATORS = BIOMETRIC_STRONG or DEVICE_CREDENTIAL

    private val lockedState = MutableStateFlow(false)
    val locked: StateFlow<Boolean> = lockedState
    private var leftAt = 0L

    fun enabled(context: Context): Boolean = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY, false)

    fun setEnabled(context: Context, on: Boolean) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(KEY, on).apply()
        if (!on) lockedState.value = false
    }

    /** Whether this phone has a fingerprint, face or screen lock set up to ask for. */
    fun available(context: Context): Boolean =
        BiometricManager.from(context).canAuthenticate(AUTHENTICATORS) == BiometricManager.BIOMETRIC_SUCCESS

    /** The app opens: locked when the lock is on. */
    fun opened(context: Context) {
        if (enabled(context)) lockedState.value = true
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
