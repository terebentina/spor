package io.github.terebentina.spor.core

import org.junit.Assert.assertEquals
import org.junit.Test

class StatusTest {
    /** What the button says after each state. The texts are those of pause_task, stop_task, _resume, _join and _while_running in spor/session.py. */
    private fun continues(vararg states: ServerState): List<Boolean> = states.runningFold(false, ::userPause).drop(1)

    private fun state(state: String, text: String, busy: Boolean = true) = ServerState(v = 1, state = state, text = text, busy = busy)

    private val paused = state("paused", """Paused. Say "Hey Spor, continue" to go on, or "stop" to end it.""")

    @Test
    fun `the button says Continue as long as the user's pause holds`() {
        assertEquals(
            listOf(true, true, true, true, false),
            continues(paused, state("listening", ""), state("paused", "After this I will: open the mail"), state("waiting", "Send it?"), state("thinking", "Working on it")),
        )
        assertEquals(listOf(true), continues(state("paused", """Noted. Still paused: say "Hey Spor, continue" to go on.""")))
        for (going in listOf("thinking", "acting", "checking")) assertEquals(listOf(true, false), continues(paused, state(going, "")))
    }

    @Test
    fun `other pauses and the end of the task are not the user's pause`() {
        assertEquals(listOf(false), continues(state("paused", "Stopping")))
        assertEquals(listOf(false), continues(state("paused", "After this I will: open the mail")))
        assertEquals(listOf(true, false, false), continues(paused, state("idle", "", busy = false), state("listening", "")))
    }
}
