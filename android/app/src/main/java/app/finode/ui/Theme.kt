package app.finode.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily

// The ledger look (frontend/src/styles/tokens.css, the owner's choice): ink on near-white paper, whatever you can act on
// in plain ink, green only for money in, red only for a real negative, figures in a monospaced face so they line up.

@Immutable
data class Tokens(
    val bg: Color,
    val surface: Color,
    val surface2: Color,
    val text: Color,
    val muted: Color,
    val faint: Color,
    val border: Color,
    val positive: Color,
    val negative: Color,
    val danger: Color,
)

private val Light = Tokens(
    bg = Color(0xFFF4F5F2),
    surface = Color(0xFFFFFFFF),
    surface2 = Color(0xFFE9EBE6),
    text = Color(0xFF16181D),
    muted = Color(0xFF565B64),
    faint = Color(0xFF71767E),
    border = Color(0xFFE3E5E0),
    positive = Color(0xFF1B7A4B),
    negative = Color(0xFFB4372B),
    danger = Color(0xFFB4372B),
)

private val Dark = Tokens(
    bg = Color(0xFF0E0F11),
    surface = Color(0xFF17191C),
    surface2 = Color(0xFF222529),
    text = Color(0xFFECEEE9),
    muted = Color(0xFF9DA2A9),
    faint = Color(0xFF7D828A),
    border = Color(0xFF25282C),
    positive = Color(0xFF5CC28F),
    negative = Color(0xFFEF8A78),
    danger = Color(0xFFEF8A78),
)

val LocalTokens = staticCompositionLocalOf { Light }

/** Amounts that line up. */
val FigureFont = FontFamily.Monospace

@Composable
fun FinodeTheme(content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    val t = if (dark) Dark else Light
    val scheme = if (dark) {
        darkColorScheme(
            primary = t.text, onPrimary = t.bg, background = t.bg, onBackground = t.text, surface = t.bg,
            onSurface = t.text, surfaceVariant = t.surface2, onSurfaceVariant = t.muted, outline = t.border,
            surfaceContainer = t.surface, surfaceContainerLow = t.surface, surfaceContainerHigh = t.surface,
            secondaryContainer = t.surface2, onSecondaryContainer = t.text, error = t.danger,
        )
    } else {
        lightColorScheme(
            primary = t.text, onPrimary = t.surface, background = t.bg, onBackground = t.text, surface = t.bg,
            onSurface = t.text, surfaceVariant = t.surface2, onSurfaceVariant = t.muted, outline = t.border,
            surfaceContainer = t.surface, surfaceContainerLow = t.surface, surfaceContainerHigh = t.surface,
            secondaryContainer = t.surface2, onSecondaryContainer = t.text, error = t.danger,
        )
    }
    CompositionLocalProvider(LocalTokens provides t) {
        MaterialTheme(colorScheme = scheme, content = content)
    }
}
