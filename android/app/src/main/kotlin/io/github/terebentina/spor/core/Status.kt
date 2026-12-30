package io.github.terebentina.spor.core

private val LABELS = mapOf(
    "listening" to "Listening", "thinking" to "Thinking", "acting" to "Working", "checking" to "Checking", "waiting" to "Waiting for you",
    "paused" to "Paused", "blocked" to "Blocked", "guide" to "Your turn", "done" to "Done", "idle" to "Ready",
)
private val PAUSED_BY_USER = Regex("^Paused|Still paused")

fun ServerState.label() = LABELS[state] ?: state

fun ServerState.line() = text.capital().ifEmpty { if (state == "idle") "Ready for a task." else "" }

fun String.capital() = replaceFirstChar { it.uppercase() }

/** Whether the user's pause holds. The state has no field for it, so it has to be remembered from one state to the next. */
fun userPause(before: Boolean, state: ServerState): Boolean = when {
    !state.busy || state.state in setOf("thinking", "acting", "checking") -> false
    state.state == "paused" && PAUSED_BY_USER.containsMatchIn(state.text) -> true
    else -> before
}
