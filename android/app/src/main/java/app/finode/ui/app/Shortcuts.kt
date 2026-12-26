package app.finode.ui.app

import android.content.Intent
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * Where a long-press shortcut on finode's icon asked to go (res/xml/shortcuts.xml, 2026-12-12): "add", "transactions" or
 * "budgets". MainActivity hands each intent here; the tabs take it once they show, after sign-in and the lock.
 */
object Shortcuts {
    private val wanted = MutableStateFlow<String?>(null)
    val pending: StateFlow<String?> = wanted

    fun from(intent: Intent?) {
        intent?.getStringExtra("open")?.let { wanted.value = it }
        intent?.removeExtra("open")
    }

    fun taken() {
        wanted.value = null
    }
}
