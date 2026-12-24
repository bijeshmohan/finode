@file:OptIn(ExperimentalMaterial3ExpressiveApi::class, ExperimentalTextApi::class)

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
import androidx.compose.ui.graphics.compositeOver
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

/** The Add page's bold colour for each kind (2026-12-13, the owner's choice, after Cash App): Expense red, Income
 * green, Transfer yellow, as the web's tokens.css draws them. Light pages are the full colour; dark ones a deep shade
 * with the bright colour on Save. [dot] and [dotInk] are the round mark in the kind sheet. */
@Immutable
data class KindPaint(val page: Color, val ink: Color, val button: Color, val buttonInk: Color, val dot: Color, val dotInk: Color) {
    /** What the page's parts sit on, and the quieter inks. */
    val field: Color get() = ink.copy(alpha = 0.14f)
    val muted: Color get() = ink.copy(alpha = 0.8f)
    val faint: Color get() = ink.copy(alpha = 0.62f)
}

fun kindPaint(kind: app.finode.entry.Kind, dark: Boolean): KindPaint = when (kind) {
    app.finode.entry.Kind.EXPENSE ->
        if (dark) KindPaint(hex(0x4A1410), hex(0xFFE4E0), hex(0xFF7A6B), hex(0x3A0703), hex(0xFF7A6B), hex(0x3A0703))
        else KindPaint(hex(0xD6342A), hex(0xFFFFFF), hex(0xFFFFFF), hex(0xB3261E), hex(0xD6342A), hex(0xFFFFFF))
    app.finode.entry.Kind.INCOME ->
        if (dark) KindPaint(hex(0x0B3A23), hex(0xDAF8E7), hex(0x47D98F), hex(0x03230F), hex(0x47D98F), hex(0x03230F))
        else KindPaint(hex(0x0C8446), hex(0xFFFFFF), hex(0xFFFFFF), hex(0x0A6B39), hex(0x0C8446), hex(0xFFFFFF))
    app.finode.entry.Kind.TRANSFER ->
        if (dark) KindPaint(hex(0x3A3003), hex(0xFFF1BF), hex(0xFFC928), hex(0x241C00), hex(0xFFC928), hex(0x241C00))
        else KindPaint(hex(0xFFC928), hex(0x241C00), hex(0x241C00), hex(0xFFC928), hex(0xFFC928), hex(0x241C00))
}

/** Whether the app is drawn dark now (the person's choice in Settings, or the phone's). */
@Composable
fun isDarkLook(): Boolean = LocalTokens.current.bg.luminance() < 0.5f

/** Draws [content] in [kind]'s colour: the app's tokens and Material's colours re-pointed to the kind's ink over its
 * page, so every part on the page follows without rules of its own. */
@Composable
fun KindPage(kind: app.finode.entry.Kind, content: @Composable (KindPaint) -> Unit) {
    val base = LocalTokens.current
    val p = kindPaint(kind, isDarkLook())
    fun mix(alpha: Float) = p.ink.copy(alpha = alpha).compositeOver(p.page)
    val painted = base.copy(
        bg = p.page, surface = mix(0.12f), surface2 = mix(0.18f), containerLow = mix(0.08f), container = mix(0.14f),
        containerHigh = mix(0.22f), outline = mix(0.4f), text = p.ink, onInk = p.page, muted = mix(0.8f),
        faint = mix(0.62f), border = mix(0.2f), positive = p.ink, negative = p.ink, danger = p.ink,
    )
    val scheme = androidx.compose.material3.MaterialTheme.colorScheme.copy(
        primary = p.ink, onPrimary = p.page, primaryContainer = painted.containerHigh, onPrimaryContainer = p.ink,
        secondary = p.ink, onSecondary = p.page, secondaryContainer = painted.containerHigh, onSecondaryContainer = p.ink,
        background = p.page, onBackground = p.ink, surface = p.page, onSurface = p.ink,
        surfaceVariant = painted.container, onSurfaceVariant = painted.muted, outline = painted.outline,
        outlineVariant = painted.border, surfaceContainerLowest = painted.surface, surfaceContainerLow = painted.containerLow,
        surfaceContainer = painted.container, surfaceContainerHigh = painted.containerHigh,
        surfaceContainerHighest = painted.containerHigh, error = p.ink, onError = p.page,
    )
    CompositionLocalProvider(LocalTokens provides painted) {
        androidx.compose.material3.MaterialTheme(
            colorScheme = scheme,
            typography = androidx.compose.material3.MaterialTheme.typography,
        ) { content(p) }
    }
}
