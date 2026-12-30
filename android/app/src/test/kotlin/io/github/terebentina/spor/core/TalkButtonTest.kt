package io.github.terebentina.spor.core

import io.github.terebentina.spor.core.TalkEvent.Delivered
import io.github.terebentina.spor.core.TalkEvent.Down
import io.github.terebentina.spor.core.TalkEvent.Full
import io.github.terebentina.spor.core.TalkEvent.Left
import io.github.terebentina.spor.core.TalkEvent.Opened
import io.github.terebentina.spor.core.TalkEvent.TouchCancelled
import io.github.terebentina.spor.core.TalkEvent.Up
import org.junit.Assert.assertEquals
import org.junit.Test

class TalkButtonTest {
    /** The label after the events, and what they made the app do. */
    private fun after(vararg events: Pair<TalkEvent, Long>): Pair<String, List<TalkStep>> {
        var talk: Talk = Talk.Idle
        val steps = events.map { (event, at) -> talk.after(event, at).also { talk = it.first }.second }
        return talk.label() to steps.filter { it != TalkStep.Nothing && it != TalkStep.OpenMicrophone }
    }

    @Test
    fun `holding and letting go sends`() {
        assertEquals("Listening" to listOf(TalkStep.Record), after(Down to 0, Opened to 50))
        assertEquals("Sending" to listOf(TalkStep.Record, TalkStep.Send), after(Down to 0, Opened to 50, Up to 350))
    }

    @Test
    fun `a short tap goes on until the second one, also when the microphone was slow to open`() {
        assertEquals("Tap to send" to listOf(TalkStep.Record), after(Down to 0, Opened to 50, Up to 349))
        assertEquals("Tap to send" to listOf(TalkStep.Record), after(Down to 0, Up to 100, Opened to 900))
        assertEquals("Sending" to listOf(TalkStep.Record, TalkStep.Send), after(Down to 0, Opened to 50, Up to 100, Down to 5000))
    }

    @Test
    fun `a press that ends before the microphone is open records nothing`() {
        val nothing = "Hold" to listOf(TalkStep.CloseMicrophone)
        assertEquals(nothing, after(Down to 0, Up to 400, Opened to 900))
        assertEquals(nothing, after(Down to 0, Up to 100, Down to 500, Opened to 900))
        assertEquals(nothing, after(Down to 0, TouchCancelled to 100, Opened to 900))
        assertEquals(nothing, after(Down to 0, Left to 100, Opened to 900))
    }

    @Test
    fun `half a sentence is not sent`() {
        val discarded = "Hold" to listOf(TalkStep.Record, TalkStep.Discard)
        assertEquals(discarded, after(Down to 0, Opened to 50, TouchCancelled to 5000))
        assertEquals(discarded, after(Down to 0, Opened to 50, Left to 5000))
        assertEquals(discarded, after(Down to 0, Opened to 50, Up to 100, Left to 5000))
        assertEquals("a tap has no finger to lose", "Tap to send", after(Down to 0, Opened to 50, Up to 100, TouchCancelled to 5000).first)
    }

    @Test
    fun `a full recording is sent, and the finger that comes up later starts nothing`() {
        val all = arrayOf(Down to 0L, Opened to 50L, Full to 80_050L, Up to 90_000L)
        assertEquals("Sending" to listOf(TalkStep.Record, TalkStep.Send), after(*all))
    }

    @Test
    fun `there is no new recording until the last one is delivered`() {
        val sent = arrayOf(Down to 0L, Opened to 50L, Up to 1000L)
        assertEquals("Sending" to listOf(TalkStep.Record, TalkStep.Send), after(*sent, Down to 1100, Opened to 1200))
        assertEquals("Listening" to listOf(TalkStep.Record, TalkStep.Send, TalkStep.Record), after(*sent, Delivered to 2000, Down to 2100, Opened to 2200))
    }
}
