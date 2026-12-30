package io.github.terebentina.spor.core

/**
 * A tap that was on its way to something else must not answer the question that has just opened, and the second tap of a double
 * tap on an answer must not press what appears under it.
 */
const val GUARD_MS = 600L

/** The open question. Times are on the phone's monotonic clock. [left]: how many ms it still had when it opened. */
data class Sheet(val question: Question, val openedAt: Long, val left: Long) {
    fun takesAnswers(now: Long) = now - openedAt >= GUARD_MS

    fun remaining(now: Long) = (left - (now - openedAt)).coerceAtLeast(0)
}

/**
 * [answered]: ids that stay closed although the computer may still list them. The value is when sending the answer failed, if it did.
 * [closedAt]: when the last question went away.
 */
data class Questions(val sheet: Sheet? = null, val answered: Map<Long, Long?> = emptyMap(), val closedAt: Long? = null) {

    /** How long it still takes until a press on what lies under the question counts. */
    fun pressWait(now: Long) = if (closedAt == null) 0 else (closedAt + GUARD_MS - now).coerceAtLeast(0)

    private fun closed(now: Long) = copy(sheet = null, closedAt = if (sheet == null) closedAt else now)

    /** A state that was asked for at [askedAt] has come, with this question in it. [clock]: the computer's time in it. */
    fun arrived(question: Question?, clock: Double?, askedAt: Long, now: Long): Questions {
        if (question == null) return closed(now).copy(answered = emptyMap())
        if (question.id == sheet?.question?.id) return this
        if (question.id in answered) {
            val failedAt = answered[question.id]
            if (failedAt == null || askedAt < failedAt) return closed(now)
        }
        val left = if (clock == null) question.seconds else (question.until - clock).coerceIn(0.0, question.seconds)
        return Questions(Sheet(question, now, (left * 1000).toLong()), answered - question.id)
    }

    /** Whether it is still open can no longer be known. It comes back with the next state. */
    fun unknown(now: Long) = closed(now)

    /** null: this press does not count. */
    fun answering(id: Long, now: Long): Questions? =
        if (sheet?.question?.id == id && sheet.takesAnswers(now)) closed(now).copy(answered = answered + (id to null)) else null

    fun failed(id: Long, now: Long) = copy(answered = answered + (id to now))
}
