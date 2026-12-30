package io.github.terebentina.spor.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.junit.After
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.BeforeClass
import org.junit.Test
import java.net.Inet6Address
import java.net.InetAddress
import java.util.concurrent.Executors

/** The app's side of the link against the server's real side (Computer), over real HTTPS on this computer. */
class PhoneLinkTest {
    private val one = Executors.newSingleThreadExecutor().asCoroutineDispatcher()
    private val scope = CoroutineScope(one + SupervisorJob())
    private val kept = object : Store {
        var settings = Settings()
        override fun load() = settings
        override fun save(settings: Settings) { this.settings = settings }
    }
    private var sound = ByteArray(2 * SAMPLE_RATE)
    private var microphoneOpen = false
    private val microphone = object : Microphone {
        override suspend fun open(loudness: (Float) -> Unit): Recording {
            microphoneOpen = true
            return object : Recording {
                override suspend fun stop() = sound.also { microphoneOpen = false }
            }
        }
    }
    private val link by lazy { newLink() }

    private fun newLink(longest: Long = RECORDING_MS) = PhoneLink(scope, kept, microphone, { System.nanoTime() / 1_000_000 }, {}, longest)

    @Before
    fun fresh() {
        computer.tell("fresh")
    }

    @After
    fun end() {
        scope.cancel()
        one.close()
    }

    private fun test(what: suspend () -> Unit) = runBlocking { withTimeout(30_000) { withContext(one) { what() } } }

    private suspend inline fun <reified T : Connection> reaches(): T = link.view.first { it.connection is T }.connection as T

    private suspend fun until(what: () -> Boolean) {
        while (!what()) delay(20)
    }

    private suspend fun connect(trusted: Settings = Settings(computer.address, computer.key, computer.fingerprint)) {
        kept.settings = trusted
        link.enter()
        reaches<Connection.Connected>()
    }

    private suspend fun openQuestion(text: String = "Buy it?"): Sheet {
        computer.tell("ask", "text" to text)
        return link.view.first { it.questions.sheet?.question?.text == text }.questions.sheet!!
    }

    private suspend fun hold(how: Long = TAP_MS) {
        link.talk(TalkEvent.Down)
        link.view.first { it.talk is Talk.Recording }
        delay(how)
    }

    private suspend fun delivered() = link.view.first { it.talk is Talk.Idle }

    // ---- who gets the key ----
    @Test
    fun `the key goes nowhere before the user has trusted the certificate`() = test {
        link.enter()
        assertNull(link.save(computer.link, ""))
        val asked = reaches<Connection.AskTrust>()
        assertEquals(computer.fingerprint, asked.fingerprint)
        delay(300)
        assertEquals(emptyList<String>(), computer.keys)
        link.trust()
        reaches<Connection.Connected>()
        assertEquals(setOf(computer.key), computer.keys.toSet())
        assertEquals(Settings(computer.address, computer.key, computer.fingerprint), kept.settings)
    }

    @Test
    fun `a scanned code connects without a question, also over an older pairing`() = test {
        kept.settings = Settings(computer.address, "an-old-key-an-old-key-an-old-key", "AA:BB")
        link.enter()
        reaches<Connection.OtherCertificateShown>()
        assertTrue(link.scanned(computer.linkInCode))
        reaches<Connection.Connected>()
        assertEquals(setOf(computer.key), computer.keys.toSet())
        assertEquals(Settings(computer.address, computer.key, computer.fingerprint), kept.settings)
    }

    @Test
    fun `a certificate in a link that was not scanned is asked about, with the old key as with its own`() = test {
        link.enter()
        for (typed in listOf(computer.linkInCode, computer.linkInCode.replace(Regex("k=[^&]*&"), ""))) {
            assertNull(link.save("https://192.168.1.77:8765", computer.key))
            assertNull(link.save(typed, computer.key))
            assertEquals(Connection.AskTrust(computer.fingerprint, another = false), reaches<Connection.AskTrust>())
        }
        assertEquals(emptyList<String>(), computer.keys)
    }

    @Test
    fun `a code that is not Spor's changes nothing`() = test {
        connect()
        val before = kept.settings
        for (other in listOf("https://example.com/menu", "WIFI:S:home;P:secret;;", computer.linkInCode.replace("k=", "x="))) assertFalse(other, link.scanned(other))
        assertEquals(before, kept.settings)
    }

    @Test
    fun `a computer that does not show the certificate of the scanned code gets nothing`() = test {
        val scanned = computer.linkInCode
        val inCode = computer.fingerprint
        computer.tell("down")
        computer.tell("up", "certificate" to "new")
        link.enter()
        assertTrue(link.scanned(scanned))
        reaches<Connection.OtherCertificateShown>()
        delay(300)
        assertEquals(emptyList<String>(), computer.keys)
        assertEquals(inCode, kept.settings.certificate)
    }

    @Test
    fun `a computer with another certificate gets nothing until the user trusts the new one`() = test {
        connect()
        val old = computer.fingerprint
        computer.tell("down")
        computer.tell("up", "certificate" to "new")
        link.leave()
        link.enter()
        reaches<Connection.OtherCertificateShown>()
        link.stop()
        assertFalse(link.task("open the mail"))
        assertEquals(emptyList<String>(), computer.keys)
        assertEquals(old, kept.settings.certificate)
        link.lookAgain()
        assertNotEquals(old, computer.fingerprint)
        assertEquals(Connection.AskTrust(computer.fingerprint, another = true), reaches<Connection.AskTrust>())
        assertEquals(emptyList<String>(), computer.keys)
        link.trust()
        reaches<Connection.Connected>()
    }

    @Test
    fun `when the trusted computer is back at its address the app connects without asking`() = test {
        connect()
        val trusted = kept.settings
        for (comesBack in listOf({ link.leave(); link.enter() }, { link.lookAgain() })) {
            computer.tell("down")
            computer.tell("up", "certificate" to "new")
            reaches<Connection.OtherCertificateShown>()
            computer.tell("down")
            computer.tell("up", "certificate" to "old")
            comesBack()
            assertEquals(Connection.Connected, link.view.first { it.connection is Connection.Connected || it.connection is Connection.AskTrust }.connection)
            assertEquals(trusted, kept.settings)
        }
    }

    @Test
    fun `coming back to the question about a new certificate looks again, but not to the very first question`() = test {
        connect()
        val trusted = kept.settings
        computer.tell("down")
        computer.tell("up", "certificate" to "new")
        reaches<Connection.OtherCertificateShown>()
        link.lookAgain()
        reaches<Connection.AskTrust>()
        link.leave()
        link.enter()
        assertEquals(Connection.AskTrust(computer.fingerprint, another = true), reaches<Connection.AskTrust>())
        link.leave()
        computer.tell("down")
        computer.tell("up", "certificate" to "old")
        link.enter()
        assertEquals(Connection.Connected, link.view.first { it.connection is Connection.Connected || it.connection is Connection.AskTrust }.connection)
        assertEquals(trusted, kept.settings)

        link.save(computer.link.replace("127.0.0.1", "localhost"), "")
        val first = reaches<Connection.AskTrust>()
        link.leave()
        link.enter()
        assertEquals(first, link.view.value.connection)
    }

    @Test
    fun `requests from before a look do not end it when they fail late`() = test {
        connect()
        computer.tell("down")
        computer.tell("up", "certificate" to "new")
        repeat(25) { link.stop() }
        reaches<Connection.OtherCertificateShown>()
        link.lookAgain()
        val asked = reaches<Connection.AskTrust>()
        delay(1_000)
        assertEquals(asked, link.view.value.connection)
    }

    @Test
    fun `a name leads to the computer also when nobody listens on its first address`() = test {
        assumeTrue("SKIPPED: localhost has no IPv6 address here", InetAddress.getAllByName("localhost").let { it.first() is Inet6Address && it.size > 1 })
        link.enter()
        link.save(computer.link.replace("127.0.0.1", "localhost"), "")
        assertEquals(computer.fingerprint, reaches<Connection.AskTrust>().fingerprint)
        link.trust()
        reaches<Connection.Connected>()
    }

    @Test
    fun `the trusted certificate belongs to the address, not to the key`() = test {
        connect()
        assertNull(link.save(computer.address, "another-key-another-key-another"))
        assertEquals(computer.fingerprint, kept.settings.certificate)
        val sameComputer = computer.address.replace("127.0.0.1", "localhost")
        assertNull(link.save(sameComputer, computer.key))
        assertEquals("", kept.settings.certificate)
        reaches<Connection.AskTrust>()
    }

    @Test
    fun `a key that is not taken is kept, and nothing more is asked with it`() = test {
        val wrong = Settings(computer.address, "wrong-wrong-wrong-wrong-wrong", computer.fingerprint)
        kept.settings = wrong
        link.enter()
        assertTrue(reaches<Connection.NotLetIn>().reason.startsWith("not paired"))
        val asked = computer.keys.size
        delay(1_200)
        assertEquals(asked, computer.keys.size)
        assertEquals(wrong, kept.settings)
        link.save(computer.address, computer.key)
        reaches<Connection.Connected>()
    }

    @Test
    fun `a lockout says its reason and does not forget the right key`() = test {
        repeat(8) {
            try {
                Api(computer.address, "wrong-wrong-wrong-wrong-$it", computer.fingerprint).hello()
            } catch (e: Refused) {
                assertEquals(401, e.code)
            }
        }
        kept.settings = Settings(computer.address, computer.key, computer.fingerprint)
        link.enter()
        assertEquals("too many wrong keys; wait ten minutes", reaches<Connection.NotLetIn>().reason)
        assertEquals(computer.key, kept.settings.key)
    }

    @Test
    fun `the wrong network is said, and the app goes on trying`() = test {
        computer.tell("set", "stranger" to true)
        kept.settings = Settings(computer.address, computer.key, computer.fingerprint)
        link.enter()
        assertEquals("Only devices on your own network.", reaches<Connection.Lost>().reason)
        computer.tell("set", "stranger" to false)
        reaches<Connection.Connected>()
    }

    // ---- the state ----
    @Test
    fun `after a restart of Spor the app shows the new state by itself`() = test {
        connect()
        computer.tell("send", "state" to "acting", "text" to "typing", "busy" to true)
        link.view.first { it.state?.line() == "Typing" }
        computer.tell("down")
        computer.tell("send", "state" to "acting", "text" to "the last words of the old one")
        reaches<Connection.Lost>()
        computer.tell("up")
        link.view.first { it.connection is Connection.Connected && it.state?.busy == false }
    }

    @Test
    fun `after a short loss the app is connected again at once, though nothing is new on the computer`() = test {
        connect()
        delay(500)      // by now the app waits for something newer: the next message ends that, and the question after it is refused
        computer.tell("set", "stranger" to true)
        computer.tell("you", "text" to "the last thing before the loss")
        reaches<Connection.Lost>()
        computer.tell("set", "stranger" to false)
        // The computer keeps a question for something newer open for 25 s.
        withTimeout(10_000) { reaches<Connection.Connected>() }
    }

    @Test
    fun `after leaving the app nothing more is asked of the computer`() = test {
        connect()
        link.width = 400
        link.picture.first { it != null }
        link.leave()
        computer.tell("you", "text" to "something new")        // ends a question for something newer, if one was still open
        delay(300)
        val asked = computer.keys.size
        computer.tell("you", "text" to "and more")
        delay(3_000)
        assertEquals(asked, computer.keys.size)
    }

    @Test
    fun `the picture comes back after a time without one, and none is asked for when it is switched off`() = test {
        connect()
        link.width = 400
        link.picture.first { it != null }
        computer.tell("set", "frame" to false)
        link.picture.first { it == null }
        computer.tell("set", "frame" to true)
        link.picture.first { it != null }
        link.showScreen(false)
        assertNull(link.picture.value)
        val shots = computer.shots
        delay(3_000)
        assertEquals(shots, computer.shots)
        assertFalse(kept.settings.screen)
    }

    // ---- questions ----
    @Test
    fun `yes reaches the session, but not from a press that was too early`() = test {
        connect()
        val sheet = openQuestion()
        link.answer(sheet.question.id, true)
        assertEquals(sheet, link.view.value.questions.sheet)
        delay(GUARD_MS)
        link.answer(sheet.question.id, true)
        assertNull(link.view.value.questions.sheet)
        until { computer.result == "true" }
    }

    @Test
    fun `the second tap of a double tap on an answer does nothing to the task`() = test {
        connect()
        computer.tell("send", "state" to "acting", "text" to "typing", "busy" to true)
        val sheet = openQuestion()
        delay(GUARD_MS)
        link.answer(sheet.question.id, true)
        link.stop()
        link.pauseOrContinue()
        link.undo()
        link.talk(TalkEvent.Down)
        assertFalse(link.task("yes"))
        link.talk(TalkEvent.Up)
        until { computer.result == "true" }
        delay(GUARD_MS)
        assertEquals(emptyList<Any>(), computer.got)
        link.stop()
        until { computer.got == listOf("stop" to "phone") }
    }

    @Test
    fun `a finger that goes down too early after an answer and stays starts the recording when presses count again`() = test {
        connect()
        val sheet = openQuestion()
        delay(GUARD_MS)
        link.answer(sheet.question.id, false)
        val answeredAt = System.nanoTime()
        delay(200)
        link.talk(TalkEvent.Down)
        link.view.first { it.talk is Talk.Recording }
        assertTrue(System.nanoTime() - answeredAt >= (GUARD_MS - 5) * 1_000_000)
        link.talk(TalkEvent.Up)        // held longer than a tap: it is sent, and does not wait for a second tap
        delivered()
        assertEquals(1, computer.heard.size)
    }

    @Test
    fun `a finger that went down too early starts nothing under the next question, and does not end a recording`() = test {
        connect()
        val first = openQuestion()
        delay(GUARD_MS)
        link.answer(first.question.id, false)
        link.talk(TalkEvent.Down)
        val second = openQuestion("And this?")
        delay(GUARD_MS)
        assertEquals(Talk.Idle, link.view.value.talk)
        link.talk(TalkEvent.Up)
        link.talk(TalkEvent.Down)
        link.talk(TalkEvent.Up)
        val goesOn = link.view.first { it.talk.untilTap }.talk
        link.answer(second.question.id, false)
        link.talk(TalkEvent.Down)
        delay(GUARD_MS + 100)
        assertEquals(goesOn, link.view.value.talk)
    }

    @Test
    fun `a finger that held the button while a question closed still sends its recording`() = test {
        connect()
        openQuestion()
        hold()
        computer.tell("answer_here", "ok" to true)
        link.view.first { it.questions.sheet == null }
        link.talk(TalkEvent.Up)
        delivered()
        assertEquals(1, computer.heard.size)
    }

    @Test
    fun `an answered question does not open again while the session is still busy with it`() = test {
        connect()
        computer.tell("set", "linger" to true)
        val sheet = openQuestion()
        delay(GUARD_MS)
        link.answer(sheet.question.id, false)
        computer.tell("send", "state" to "thinking", "text" to "one moment", "busy" to true)
        val next = link.view.first { it.state?.text == "one moment" }
        assertNotNull(next.state?.question)
        assertNull(next.questions.sheet)
        computer.tell("set", "linger" to false)
        until { computer.result == "false" }
    }

    @Test
    fun `an answer that came after the computer's own is said to be too late`() = test {
        connect()
        computer.tell("set", "slow" to mapOf("answer" to 1))
        val sheet = openQuestion()
        delay(GUARD_MS)
        link.answer(sheet.question.id, true)
        computer.tell("answer_here", "ok" to false)
        assertEquals("That question was already answered.", link.view.first { it.message != null }.message?.text)
        assertEquals("false", computer.result)
        assertNull(link.view.value.questions.sheet)
    }

    @Test
    fun `when an answer could not be sent the open question comes back`() = test {
        connect()
        computer.tell("set", "fail" to listOf("answer"))
        val first = openQuestion()
        delay(GUARD_MS)
        link.answer(first.question.id, true)
        val again = link.view.first { it.questions.sheet != null && it.questions.sheet != first }.questions.sheet!!
        assertEquals("Answer went wrong", link.view.value.message?.text)
        computer.tell("set", "fail" to emptyList<String>())
        link.answer(again.question.id, true)
        assertNull("too early", computer.result)
        delay(GUARD_MS)
        link.answer(again.question.id, true)
        until { computer.result == "true" }
    }

    @Test
    fun `leaving the app closes the question without an answer, and coming back opens it`() = test {
        connect()
        val first = openQuestion()
        link.leave()
        assertNull(link.view.value.questions.sheet)
        delay(200)
        link.enter()
        val again = link.view.first { it.questions.sheet != null }.questions.sheet!!
        assertEquals(first.question, again.question)
        assertTrue(again.openedAt > first.openedAt)
        assertNull(computer.result)
    }

    @Test
    fun `nothing typed is sent while a question is open`() = test {
        connect()
        openQuestion()
        assertFalse(link.task("yes"))
        assertEquals(emptyList<Any>(), computer.got)
    }

    // ---- talking ----
    @Test
    fun `the words arrive whole, after the pause that the button makes`() = test {
        connect()
        sound = ByteArray(80 * 2 * SAMPLE_RATE) { (it % 251 - 125).toByte() }
        computer.tell("set", "slow" to mapOf("talking" to 1))
        hold()
        link.talk(TalkEvent.Up)
        assertEquals("Sending", link.view.value.talk.label())
        delivered()
        assertEquals(listOf(80.0), computer.heard)
        assertEquals(listOf("start" to "", "final" to "Hey Spor, Open the browser."), computer.got)
        assertFalse(microphoneOpen)
    }

    @Test
    fun `a cancelled recording is not sent, and lets the paused task go on`() = test {
        connect()
        hold()
        link.talk(TalkEvent.TouchCancelled)
        assertEquals("Nothing was sent.", delivered().message?.text)
        assertEquals(listOf("start" to "", "final" to ""), computer.got)
        assertEquals(emptyList<Double>(), computer.heard)
    }

    @Test
    fun `leaving the app while recording lets the paused task go on too`() = test {
        connect()
        hold()
        link.leave()
        delivered()
        assertEquals(listOf("start" to "", "final" to ""), computer.got)
    }

    @Test
    fun `the words do not wait longer than 5 s for the answer about the pause`() = test {
        connect()
        computer.tell("set", "slow" to mapOf("talking" to 9))
        hold()
        link.talk(TalkEvent.Up)
        delivered()
        assertEquals(listOf("final" to "Hey Spor, Open the browser."), computer.got)
    }

    @Test
    fun `a recording that is never ended is sent before the computer gives up on it`() = test {
        assertTrue(RECORDING_MS < 90_000)
        kept.settings = Settings(computer.address, computer.key, computer.fingerprint)
        val link = newLink(longest = 500)
        link.enter()
        link.view.first { it.connection is Connection.Connected }
        link.talk(TalkEvent.Down)
        link.view.first { it.talk is Talk.Recording }
        link.view.first { it.talk is Talk.Idle }
        assertEquals(1, computer.heard.size)
    }

    @Test
    fun `too little sound and no words are explained`() = test {
        connect()
        sound = ByteArray(SAMPLE_RATE / 5)
        hold()
        link.talk(TalkEvent.Up)
        assertEquals("Hold the button while you speak.", delivered().message?.text)
        sound = ByteArray(2 * SAMPLE_RATE)
        computer.tell("set", "words" to "")
        hold()
        link.talk(TalkEvent.Up)
        assertEquals("I heard nothing. Try again a little closer.", delivered().message?.text)
    }

    // ---- the buttons ----
    @Test
    fun `a task, Pause, Continue, Stop and Undo reach the session`() = test {
        connect()
        assertTrue(link.task("open the mail"))
        computer.tell("send", "state" to "acting", "text" to "typing", "busy" to true)
        link.view.first { it.state?.busy == true }
        link.pauseOrContinue()
        link.view.first { it.pausedByUser }
        link.pauseOrContinue()
        link.view.first { !it.pausedByUser }
        link.stop()
        link.view.first { it.state?.busy == false }
        link.undo()
        until { computer.got.size == 5 }
        assertEquals(
            listOf("final" to "Hey Spor, open the mail", "pause" to "phone", "continue" to "phone", "stop" to "phone", "final" to "Hey Spor, undo that"),
            computer.got,
        )
    }

    @Test
    fun `a pause is forgotten when the app could not see how it went on`() = test {
        connect()
        for ((goesAway, comesBack) in listOf<Pair<suspend () -> Unit, suspend () -> Unit>>(
            Pair({ link.leave() }, { link.enter() }),
            Pair({ computer.tell("set", "stranger" to true); computer.tell("you", "text" to "one"); reaches<Connection.Lost>() }, { computer.tell("set", "stranger" to false) }),
        )) {
            computer.tell("send", "state" to "acting", "text" to "typing", "busy" to true)
            link.view.first { it.state?.state == "acting" }
            link.pauseOrContinue()
            link.view.first { it.pausedByUser }
            delay(300)
            goesAway()
            computer.tell("send", "state" to "listening", "text" to "", "busy" to true)
            comesBack()
            assertFalse(link.view.first { it.state?.state == "listening" && it.connection is Connection.Connected }.pausedByUser)
            link.pauseOrContinue()        // for the fake session the pause still holds
            link.view.first { it.state?.state == "thinking" }
        }
    }

    @Test
    fun `a task that did not arrive is reported as not sent`() = test {
        connect()
        computer.tell("down")
        assertFalse(link.task("open the mail"))
        assertEquals("The computer did not answer.", link.view.value.message?.text)
    }

    companion object {
        private lateinit var computer: Computer

        @BeforeClass
        @JvmStatic
        fun startComputer() {
            computer = Computer.start()
        }

        @AfterClass
        @JvmStatic
        fun stopComputer() {
            if (::computer.isInitialized) computer.close()
        }
    }
}
