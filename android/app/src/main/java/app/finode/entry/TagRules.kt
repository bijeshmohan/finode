package app.finode.entry

/** A tag's name as the server keeps it (backend/finode/tags.py, the owner's rules of 2026-12-14): 1 to 30 lower-case
 * letters, digits and hyphens, starting with a letter, never ending with a hyphen or holding two together. A space
 * typed in one becomes a hyphen. The server checks every tag again. */
object TagRules {
    const val MAX_LENGTH = 30
    const val MAX_PER_ENTRY = 10

    /** What was typed, in a tag's one form: no #, lower case, spaces made hyphens. */
    fun clean(text: String): String =
        text.trim().trimStart('#').trim().lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString("-")

    /** Why the typed text cannot be a tag yet, in one line, or null when it can (or nothing was typed). */
    fun problem(text: String): String? {
        val name = clean(text)
        if (name.isEmpty()) return null
        return when {
            name.first() !in 'a'..'z' -> "A tag starts with a letter"
            name.any { it !in 'a'..'z' && it !in '0'..'9' && it != '-' } -> "Only letters, digits and hyphens"
            "--" in name -> "No two hyphens together"
            name.endsWith("-") -> "A tag can't end with a hyphen"
            name.length > MAX_LENGTH -> "Up to $MAX_LENGTH letters"
            else -> null
        }
    }

    fun isTag(text: String): Boolean = clean(text).isNotEmpty() && problem(text) == null
}
