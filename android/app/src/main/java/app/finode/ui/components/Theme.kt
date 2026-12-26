@file:OptIn(ExperimentalMaterial3ExpressiveApi::class, ExperimentalTextApi::class)

package app.finode.ui.components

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
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import app.finode.R

// Material 3 Expressive in the ledger look (frontend/src/styles/tokens.css, the owner's choice): ink is the primary
// colour, the surfaces are tonal containers of the paper, green only for money in, red only for a real negative, and
// figures with tabular digits so they line up, and category tiles in soft tints. The design: /mnt/project-files/mobile-apps/design (Android canvas).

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
    /** Category tiles: the soft tint and the icon's deep shade, by hue (category-icons.json `tints`; 2026-12-12). */
    val tints: Map<String, Pair<Color, Color>>,
)

private fun hex(v: Long) = Color(0xFF000000 or v)

// The same eight tints as the web's tokens.css: (tint, ink), light then dark. None is the green of money in or the red
// of a real negative.
private val LightTints = mapOf(
    "amber" to (hex(0xF7EBD3) to hex(0x8A5A00)),
    "orange" to (hex(0xFBE6D9) to hex(0xA84B16)),
    "rose" to (hex(0xF8E3EA) to hex(0x9E3A62)),
    "violet" to (hex(0xECE5F8) to hex(0x5E43A3)),
    "blue" to (hex(0xE1EAF7) to hex(0x2C5696)),
    "cyan" to (hex(0xDDEFF3) to hex(0x1E6A7A)),
    "olive" to (hex(0xECEEDB) to hex(0x5B6418)),
    "slate" to (hex(0xE9EBE6) to hex(0x565B64)),
)
private val DarkTints = mapOf(
    "amber" to (hex(0x3A2E17) to hex(0xF0C46A)),
    "orange" to (hex(0x3C2519) to hex(0xF5A06E)),
    "rose" to (hex(0x38212A) to hex(0xF09ABA)),
    "violet" to (hex(0x2A2338) to hex(0xB9A3F2)),
    "blue" to (hex(0x1C2738) to hex(0x8DB4F0)),
    "cyan" to (hex(0x172C31) to hex(0x7FCBDD)),
    "olive" to (hex(0x2B2D1C) to hex(0xC7CF7E)),
    "slate" to (hex(0x25282D) to hex(0x9DA2A9)),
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
    tints = LightTints,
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
    tints = DarkTints,
)

val LocalTokens = staticCompositionLocalOf { Light }

/** Google Sans Flex (OFL, bundled: res/font, cut to weight 400-700, Latin and the rupee sign), the face of Material 3
 * Expressive, for words and figures alike (the owner's choice, 2026-12-12, in place of a monospace for figures). */
private fun weight(w: Int) = Font(
    R.font.google_sans_flex,
    weight = FontWeight(w),
    variationSettings = FontVariation.Settings(FontVariation.weight(w)),
)
val AppFont = FontFamily(weight(400), weight(500), weight(600), weight(700))

/** Amounts: the same face; every style below takes tabular digits ("tnum"), so figures still line up. */
val FigureFont = AppFont

private fun TextStyle.app() = copy(fontFamily = AppFont, fontFeatureSettings = "tnum")

// Expressive type: bigger, heavier headlines; body text as Material has it; all of it in the app's face with tabular digits.
private val Type = Typography().let { base ->
    Typography(
        displayLarge = base.displayLarge.app(),
        displayMedium = base.displayMedium.app(),
        displaySmall = base.displaySmall.copy(fontWeight = FontWeight.SemiBold).app(),
        headlineLarge = TextStyle(fontSize = 36.sp, lineHeight = 44.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp).app(),
        headlineMedium = base.headlineMedium.app(),
        headlineSmall = base.headlineSmall.copy(fontWeight = FontWeight.SemiBold).app(),
        titleLarge = base.titleLarge.copy(fontWeight = FontWeight.SemiBold).app(),
        titleMedium = base.titleMedium.copy(fontWeight = FontWeight.SemiBold).app(),
        titleSmall = base.titleSmall.app(),
        bodyLarge = base.bodyLarge.app(),
        bodyMedium = base.bodyMedium.app(),
        bodySmall = base.bodySmall.app(),
        labelLarge = base.labelLarge.copy(fontWeight = FontWeight.SemiBold).app(),
        labelMedium = base.labelMedium.app(),
        labelSmall = base.labelSmall.app(),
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

/** The round mark of each kind (2026-12-25, the owner's choice): Expense red, Income green, Transfer yellow, as the web's
 * tokens.css draws them: on the record page and at the top of an entry's page (2026-12-26). It is the only place a
 * kind's colour shows: both pages keep the app's own colours. */
@Immutable
data class KindDotColors(val dot: Color, val ink: Color)

fun kindDot(kind: app.finode.entry.Kind, dark: Boolean): KindDotColors = when (kind) {
    app.finode.entry.Kind.EXPENSE -> if (dark) KindDotColors(hex(0xFF7A6B), hex(0x3A0703)) else KindDotColors(hex(0xD6342A), hex(0xFFFFFF))
    app.finode.entry.Kind.INCOME -> if (dark) KindDotColors(hex(0x47D98F), hex(0x03230F)) else KindDotColors(hex(0x0C8446), hex(0xFFFFFF))
    app.finode.entry.Kind.TRANSFER -> KindDotColors(hex(0xFFC928), hex(0x241C00))
}

/** Whether the app is drawn dark now (the person's choice in Settings, or the phone's). */
@Composable
fun isDarkLook(): Boolean = LocalTokens.current.bg.luminance() < 0.5f
