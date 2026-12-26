package app.finode.ui.components

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

/** The look chosen in Settings, kept on this phone (as the web keeps it per browser): auto follows the phone. */
enum class Appearance(val label: String) { AUTO("Automatic"), LIGHT("Light"), DARK("Dark") }

object Look {
    private const val PREFS = "finode"
    private const val KEY = "appearance"

    var appearance by mutableStateOf(Appearance.AUTO)
        private set

    fun load(context: Context) {
        val saved = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null)
        appearance = Appearance.entries.firstOrNull { it.name == saved } ?: Appearance.AUTO
    }

    fun set(context: Context, choice: Appearance) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, choice.name).apply()
        appearance = choice
    }
}
