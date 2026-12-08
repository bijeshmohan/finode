@file:OptIn(ExperimentalMaterial3ExpressiveApi::class)

package app.finode.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.MaterialExpressiveTheme
import androidx.compose.material3.MotionScheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

// Material 3 Expressive in the ledger look (frontend/src/styles/tokens.css, the owner's choice): ink is the primary
// colour, the surfaces are tonal containers of the paper, green only for money in, red only for a real negative, and
// figures in a monospaced face so they line up. The design: /mnt/project-files/mobile-apps/design (Android canvas).

@Immutable
data class Tokens(
    val bg: Color,
    val surface: Color,
    val surface2: Color,
    val containerLow: Color,
    val container: Color,
    val containerHigh: Color,
    val outline: Color,
    val text: Color,
    val onInk: Color,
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
    containerLow = Color(0xFFEEF0EB),
    container = Color(0xFFE6E9E2),
    containerHigh = Color(0xFFDDE1D8),
    outline = Color(0xFFC2C7BE),
    text = Color(0xFF16181D),
    onInk = Color(0xFFFFFFFF),
    muted = Color(0xFF565B64),
    faint = Color(0xFF71767E),
    border = Color(0xFFE3E5E0),
    positive = Color(0xFF1B7A4B),
    negative = Color(0xFFB4372B),
    danger = Color(0xFFB4372B),
)

private val Dark = Tokens(
    bg = Color(0xFF111214),
    surface = Color(0xFF1C1E22),
    surface2 = Color(0xFF2A2D32),
    containerLow = Color(0xFF1A1C1F),
    container = Color(0xFF212428),
    containerHigh = Color(0xFF2C3035),
    outline = Color(0xFF454A51),
    text = Color(0xFFECEDEA),
    onInk = Color(0xFF111214),
    muted = Color(0xFFA4A9B0),
    faint = Color(0xFF8A8F96),
    border = Color(0xFF2A2D32),
    positive = Color(0xFF5BC48A),
    negative = Color(0xFFF08A7E),
    danger = Color(0xFFF08A7E),
)

val LocalTokens = staticCompositionLocalOf { Light }

/** Amounts that line up. */
val FigureFont = FontFamily.Monospace

// Expressive type: bigger, heavier headlines; body text as Material has it.
private val Type = Typography().let { base ->
    base.copy(
        displaySmall = base.displaySmall.copy(fontWeight = FontWeight.SemiBold),
        headlineLarge = TextStyle(fontSize = 36.sp, lineHeight = 44.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp),
        headlineSmall = base.headlineSmall.copy(fontWeight = FontWeight.SemiBold),
        titleLarge = base.titleLarge.copy(fontWeight = FontWeight.SemiBold),
        titleMedium = base.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        labelLarge = base.labelLarge.copy(fontWeight = FontWeight.SemiBold),
    )
}

@Composable
fun FinodeTheme(content: @Composable () -> Unit) {
    val dark = when (Look.appearance) {
        Appearance.AUTO -> isSystemInDarkTheme()
        Appearance.LIGHT -> false
        Appearance.DARK -> true
    }
    val t = if (dark) Dark else Light
    val scheme = (if (dark) darkColorScheme() else lightColorScheme()).copy(
        primary = t.text, onPrimary = t.onInk, primaryContainer = t.containerHigh, onPrimaryContainer = t.text,
        secondary = t.text, onSecondary = t.onInk, secondaryContainer = t.containerHigh, onSecondaryContainer = t.text,
        tertiary = t.text, onTertiary = t.onInk,
        background = t.bg, onBackground = t.text, surface = t.bg, onSurface = t.text,
        surfaceVariant = t.container, onSurfaceVariant = t.muted, outline = t.outline, outlineVariant = t.border,
        surfaceContainerLowest = t.surface, surfaceContainerLow = t.containerLow, surfaceContainer = t.container,
        surfaceContainerHigh = t.containerHigh, surfaceContainerHighest = t.containerHigh,
        error = t.danger, onError = t.onInk,
    )
    CompositionLocalProvider(LocalTokens provides t) {
        MaterialExpressiveTheme(colorScheme = scheme, motionScheme = MotionScheme.expressive(), typography = Type, content = content)
    }
}
