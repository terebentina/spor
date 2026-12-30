package io.github.terebentina.spor.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class QuestionsTest {
    private val buy = Question(1_798_145_908_174, "Buy it?", seconds = 60.0, until = 1000.0)
    private val delete = buy.copy(id = buy.id + 1, text = "Delete it?")

    private fun Questions.arrived(question: Question?, at: Long, clock: Double? = 990.0) = arrived(question, clock, askedAt = at, now = at)

    @Test
    fun `a press in the first 600 ms does not count, at every opening`() {
        fun opensGuarded(before: Questions, at: Long): Questions {
            val open = before.arrived(buy, at)
            assertNull(open.answering(buy.id, at + 599))
            assertNotNull(open.answering(buy.id, at + 600))
            return open
        }
        val first = opensGuarded(Questions(), 0)
        val afterLostConnection = opensGuarded(first.unknown(4_000), 5_000)
        opensGuarded(afterLostConnection.answering(buy.id, 6_000)!!.failed(buy.id, 7_000), 8_000)
        assertNull("the next question", first.arrived(delete, 700).answering(delete.id, 1_299))
        assertNotNull("the same question in the next state", first.arrived(buy, 500).answering(buy.id, 600))
    }

    @Test
    fun `for 600 ms after every closing of a question a press on what lies under it does not count`() {
        val open = Questions().arrived(buy, 0)
        val lingering = open.answering(buy.id, 1_000)!!
        val closings = mapOf(
            "answered" to lingering,
            "answered on the computer" to open.arrived(null, 1_000),
            "connection lost or app left" to open.unknown(1_000),
            "the computer still lists it" to lingering.arrived(buy, 1_100),
            "the computer lists it no more" to lingering.arrived(null, 1_200),
        )
        for ((how, closed) in closings) {
            assertEquals(how, 1, closed.pressWait(1_599))
            assertEquals(how, 0, closed.pressWait(1_600))
        }
        assertEquals("there was none", 0, Questions().arrived(null, 1_000).unknown(1_000).pressWait(1_000))
    }

    @Test
    fun `a press answers only the question it was made on`() {
        val open = Questions().arrived(buy, 0).arrived(delete, 1_000)
        assertNull(open.answering(buy.id, 9_000))
        assertNull(open.unknown(2_000).answering(delete.id, 9_000))
    }

    @Test
    fun `an answered question stays closed while the computer still lists it`() {
        val answered = Questions().arrived(buy, 0).answering(buy.id, 1_000)!!
        assertNull(answered.arrived(buy, 1_100).sheet)
        assertNull(answered.arrived(buy, 1_100).unknown(1_200).arrived(buy, 9_000).sheet)
        assertEquals(delete, answered.arrived(buy, 1_100).arrived(delete, 1_200).sheet?.question)
    }

    @Test
    fun `after a failed answer only a state that was asked for later opens the question again`() {
        val failed = Questions().arrived(buy, 0).answering(buy.id, 1_000)!!.failed(buy.id, 3_000)
        assertNull(failed.arrived(buy, clock = 990.0, askedAt = 2_000, now = 3_500).sheet)
        assertEquals(buy, failed.arrived(buy, clock = 990.0, askedAt = 3_000, now = 3_500).sheet?.question)
    }

    @Test
    fun `the time left comes from the computer's clock and runs on the phone's`() {
        fun left(clock: Double?, later: Long) = Questions().arrived(buy, 50_000, clock).sheet!!.remaining(50_000 + later)
        assertEquals(10_000, left(clock = 990.0, later = 0))
        assertEquals(7_000, left(clock = 990.0, later = 3_000))
        assertEquals(0, left(clock = 990.0, later = 11_000))
        assertEquals("never more than the question had", 60_000, left(clock = 100.0, later = 0))
        assertEquals("over already", 0, left(clock = 1_005.0, later = 0))
        assertEquals("no Date header", 60_000, left(clock = null, later = 0))
    }
}
