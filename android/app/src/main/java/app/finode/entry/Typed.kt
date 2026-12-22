package app.finode.entry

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
