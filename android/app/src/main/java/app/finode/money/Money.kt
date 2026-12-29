package app.finode.money

import java.math.BigDecimal
import java.math.RoundingMode

// Amounts in the app's words, worked on the string so no digit is lost to floating point. The cases live in
// shared/examples/format_cases.json; the server and the web app answer them the same way.

const val MINUS = "−" // a true minus sign lines up with "+" and reads better than a hyphen

private val SYMBOLS = mapOf("INR" to "₹")

enum class Grouping { INDIAN, WESTERN }

/** Lakhs and crores for rupees; thousands for everything else. */
fun groupingFor(currency: String?): Grouping = if (currency == "INR") Grouping.INDIAN else Grouping.WESTERN

fun groupDigits(whole: String, grouping: Grouping): String {
    if (whole.length <= 3) return whole
    val last = whole.takeLast(3)
    val head = whole.dropLast(3)
    val size = if (grouping == Grouping.INDIAN) 2 else 3
    val parts = ArrayList<String>()
    var end = head.length
    while (end > 0) {
        val start = maxOf(0, end - size)
        parts.add(0, head.substring(start, end))
        end = start
    }
    return parts.joinToString(",") + "," + last
}

private val DECIMAL = Regex("""^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$""")

/** A decimal as plain digits: "1E-7" is "0.0000001", "+5" is "5". Null for anything that is not a decimal number. */
internal fun plainDecimal(text: String): String? {
    val match = DECIMAL.matchEntire(text) ?: return null
    val (sign, whole, fraction, exponent) = match.destructured
    if (whole.isEmpty() && fraction.isEmpty()) return null
    val digits = whole + fraction
    val point = whole.length + (exponent.ifEmpty { "0" }).toInt()
    val padded = if (point < 0) "0".repeat(-point) + digits else digits.padEnd(point, '0')
    val at = maxOf(point, 0)
    return (if (sign == "-") "-" else "") + padded.substring(0, at).ifEmpty { "0" } + "." + padded.substring(at)
}

/** Grouped digits and at least two decimals; padding zeros beyond two are dropped (100.00000000 is 100.00,
 * 0.01250000 is 0.0125). A value that is not a decimal number comes back as it is. */
fun formatMoney(value: String, grouping: Grouping): String {
    val plain = plainDecimal(value.trim()) ?: return value
    val negative = plain.startsWith("-")
    val body = plain.removePrefix("-")
    val whole = body.substringBefore(".")
    val fraction = body.substringAfter(".", "")
    val digits = whole.replace(Regex("^0+(?=\\d)"), "").ifEmpty { "0" }
    // Decimals only when the amount has a fraction, then at least two (the owner's choice, 2026-12-12).
    val trimmed = fraction.trimEnd('0')
    val decimals = if (trimmed.isEmpty()) "" else "." + trimmed.padEnd(2, '0')
    return (if (negative) MINUS else "") + groupDigits(digits, grouping) + decimals
}

/** The currency beside an amount: its symbol in front where it has one (₹1,200, − ₹5), else its code after (−5 USD). */
fun withCurrency(text: String, code: String?): String {
    if (code == null) return text
    val symbol = SYMBOLS[code] ?: return "$text $code"
    return if (text.startsWith(MINUS)) MINUS + SIGN_GAP + symbol + text.removePrefix(MINUS) else symbol + text
}

/** An amount in the little room over a bar (`PeriodBars`): "₹186.50", "₹7,250", and from a lakh (100,000) up its first
 * digits, "₹1.92L". A currency with no sign of its own goes unsaid. */
fun shortAmount(value: String, code: String?): String {
    val exact = value.toBigDecimalOrNull() ?: return value
    val how = groupingFor(code)
    fun rounded(number: BigDecimal, places: Int) = formatMoney(number.setScale(places, RoundingMode.HALF_UP).toPlainString(), how)
    val size = exact.abs()
    val text = when {
        size < BigDecimal(1000) -> formatMoney(size.toPlainString(), how)
        size < BigDecimal(100_000) -> rounded(size, 0)
        else -> {
            val units = if (how == Grouping.INDIAN) listOf(7 to "Cr", 5 to "L") else listOf(9 to "B", 6 to "M", 3 to "K")
            val (zeros, letter) = units.first { (zeros, _) -> size >= BigDecimal.TEN.pow(zeros) }
            val short = rounded(size.movePointLeft(zeros), 2)
            (if ('.' in short) short.removeSuffix("0") else short) + letter
        }
    }
    // The sign stands before the currency, as on an account's card.
    val symbol = SYMBOLS[code]
    return (if (exact.signum() < 0) MINUS + (if (symbol == null) "" else SIGN_GAP) else "") + (symbol ?: "") + text
}

/** What stands between a sign and the ₹: a narrow space that never breaks a line. The ₹ has two bars of its own, and a sign
 * against them reads as a third (the owner's choice, 2026-12-29). */
const val SIGN_GAP = "\u202F"

/** The sign an amount shows: "+" for money that came in, "−" below zero, none for the rest. */
enum class Sign(val text: String) { IN("+"), OUT(MINUS), NONE("") }

/** The sign of an entry by its kind: only income has one (the owner's choice, 2026-12-29: most entries are spending, so a
 * minus on each says nothing). */
fun signOfKind(kind: String): Sign = if (kind == "income") Sign.IN else Sign.NONE

/** Which side of zero a value is on: "+" above, "−" below, none at zero. What a balance shows is [balanceSign]. */
fun signOf(value: String): Sign {
    val text = formatMoney(value, Grouping.WESTERN)
    if (!text.any { it in '1'..'9' }) return Sign.NONE
    return if (text.startsWith(MINUS)) Sign.OUT else Sign.IN
}

/** The sign a balance shows: none, held or owed, since its page or heading says which; "−" once an account is below zero,
 * "+" once more was paid on a card or a loan than was [owed] (the owner's choice, 2026-12-29). */
fun balanceSign(balance: String, owed: Boolean = false): Sign = when {
    signOf(balance) != Sign.OUT -> Sign.NONE
    owed -> Sign.IN
    else -> Sign.OUT
}

/** An amount with its sign, if any, in front of the currency (+ ₹1,200, − ₹500, ₹0; +5 USD). */
fun signedMoney(value: String, grouping: Grouping, code: String?, sign: Sign): String {
    val text = formatMoney(value, grouping).removePrefix(MINUS)
    val shown = withCurrency(text, code)
    if (sign == Sign.NONE) return shown
    return sign.text + (if (shown.first().isDigit()) "" else SIGN_GAP) + shown
}

/** Only what makes an amount as it is typed: digits and one decimal point, no more decimals than [places], no zeros in
 * front. The server checks again. */
fun cleanAmount(text: String, places: Int): String {
    val out = StringBuilder()
    var dot = false
    var fraction = 0
    for (ch in text) {
        when {
            ch in '0'..'9' -> {
                if (dot) {
                    if (fraction >= places) continue
                    fraction++
                }
                out.append(ch)
            }
            ch == '.' && !dot -> {
                dot = true // with no decimals (yen), what follows the point is dropped
                if (places > 0) {
                    if (out.isEmpty()) out.append('0')
                    out.append('.')
                }
            }
        }
    }
    return out.toString().replace(Regex("^0+(?=\\d)"), "")
}
