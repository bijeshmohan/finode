package app.finode.entry

/** How often a new entry repeats: never (a single entry) or a recurring rule's frequency, from the entry's own day. */
enum class Repeat(val frequency: String?, val label: String) {
    NEVER(null, "Never"),
    DAILY("daily", "Every day"),
    WEEKLY("weekly", "Every week"),
    MONTHLY("monthly", "Every month"),
    YEARLY("yearly", "Every year"),
}

/** The tags typed in one box, parted by commas: trimmed, empty ones dropped, each once (the server cleans them too). */
fun tagsOf(text: String): List<String> {
    val seen = mutableSetOf<String>()
    return text.split(",").map { it.trim() }.filter { it.isNotEmpty() && seen.add(it.lowercase()) }
}

/** The token of an invite link as sent ("https://…/invite/<token>"), or what was pasted if it is the token alone. */
fun inviteToken(pasted: String): String? {
    val text = pasted.trim()
    if (text.isEmpty()) return null
    val token = text.substringAfter("/invite/", text).substringBefore('?').substringBefore('#').trimEnd('/')
    return token.takeIf { it.isNotEmpty() && '/' !in it && ' ' !in it }
}
