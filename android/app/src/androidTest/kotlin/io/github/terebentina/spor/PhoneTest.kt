package io.github.terebentina.spor

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.os.SystemClock
import android.view.InputDevice
import android.view.MotionEvent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasScrollAction
import androidx.compose.ui.test.hasStateDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.isEnabled
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextInputSelection
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.compose.ui.text.TextRange
import androidx.test.platform.app.InstrumentationRegistry
import io.github.terebentina.spor.core.GUARD_MS
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import java.net.Socket

private const val THIS_COMPUTER = "10.0.2.2"       // what the emulator calls the computer it runs on

/** The whole app on an emulator, against the real spor.phone.Phone with a fake session. Run it with android/emulator-test.sh. */
class PhoneTest {
    @get:Rule
    val ui = createAndroidComposeRule<MainActivity>()

    private val control = Socket(
        THIS_COMPUTER,
        checkNotNull(InstrumentationRegistry.getArguments().getString("control")) { "no test server: run android/emulator-test.sh" }.toInt(),
    )
    private val replies = control.getInputStream().bufferedReader()

    private fun tell(what: String, vararg with: Pair<String, Any?>): JSONObject {
        val line = JSONObject(mapOf("do" to what, *with))
        control.getOutputStream().write("$line\n".toByteArray())
        return JSONObject(replies.readLine()).also { check(it.getBoolean("ok")) { "$what: $it" } }
    }

    private val seen get() = tell("seen")

    private fun waitFor(text: String) = ui.waitUntil(10_000) { ui.onAllNodes(hasText(text)).fetchSemanticsNodes().isNotEmpty() }

    private fun press(text: String) {
        ui.waitUntil(10_000) { ui.onAllNodes(hasText(text) and isEnabled()).fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithText(text).performClick()
    }

    private fun middle(text: String) = ui.onNodeWithText(text).fetchSemanticsNode().boundsInRoot.center

    /** Android's own touch and not Compose's, which first waits until nothing moves: that can take longer than a double tap. */
    private fun touch(at: Offset, length: Long) {
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        val downAt = SystemClock.uptimeMillis()
        for (action in listOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
            val event = MotionEvent.obtain(downAt, SystemClock.uptimeMillis(), action, at.x, at.y, 0)
            event.source = InputDevice.SOURCE_TOUCHSCREEN
            check(automation.injectInputEvent(event, false))
            if (action == MotionEvent.ACTION_DOWN) Thread.sleep(length)
        }
    }

    /**
     * Touches [at] within 600 ms after an answer; a short touch also ends in that time, with room for a slow emulator. When there
     * was too little time left, the question is asked again.
     */
    private fun answerThenTouch(yes: Boolean, at: Offset, length: Long) {
        val room = if (length < GUARD_MS) 300 else 100
        for (attempt in 1..20) {
            tell("ask", "text" to "send it?\nTo: Sara", "yes" to "Send it", "no" to "Don't send")
            waitFor("Send it?")
            ui.onNodeWithText("Send it").assertIsNotEnabled().performClick()
            ui.waitUntil(10_000) { ui.onAllNodes(hasText("Send it") and isEnabled()).fetchSemanticsNodes().isNotEmpty() }
            touch(middle(if (yes) "Send it" else "Don't send"), 50)
            val answeredAt = SystemClock.uptimeMillis()
            ui.waitUntil(10_000) { ui.onAllNodes(isDialog()).fetchSemanticsNodes().isEmpty() }
            val inTime = SystemClock.uptimeMillis() - answeredAt < GUARD_MS - room
            if (inTime) touch(at, length)
            ui.waitUntil(10_000) { seen.opt("result") == yes }
            if (inTime) return
        }
        error("this emulator is too slow for a double tap")
    }

    @Test
    fun pairThenTalkAnswerTypeAndStop() {
        val server = tell("info")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        instrumentation.uiAutomation.grantRuntimePermission(instrumentation.targetContext.packageName, Manifest.permission.RECORD_AUDIO)

        // Pair: one pasted link fills both fields, and the key is not sent before the certificate is trusted.
        ui.onNodeWithText("Server address").performTextInput("https://$THIS_COMPUTER:${server["port"]}/#k=${server["key"]}")
        ui.onNodeWithText("https://$THIS_COMPUTER:${server["port"]}").assertExists()
        press("Save and connect")
        waitFor("Is this your computer?")
        val fingerprint = server.getString("fingerprint").split(":")
        ui.onNodeWithText(fingerprint.take(16).joinToString(":")).assertExists()
        ui.onNodeWithText(fingerprint.drop(16).joinToString(":")).assertExists()
        assertEquals(0, seen.getJSONArray("keys").length())
        press("Trust it")

        // The state and the live screen.
        waitFor("Ready for a task.")
        waitFor("· my-computer")
        ui.waitUntil(10_000) { ui.onAllNodes(hasContentDescription("Your computer's screen")).fetchSemanticsNodes().isNotEmpty() }
        ui.onAllNodesWithText("Stop").assertCountEquals(0)

        // Hold to talk. The emulator's microphone gives silence, and the fake speech model "understands" it.
        val talk = ui.onNodeWithContentDescription("Hold to talk")
        talk.performTouchInput { down(center) }
        ui.waitUntil(10_000) { ui.onAllNodes(hasStateDescription("Listening")).fetchSemanticsNodes().isNotEmpty() }
        Thread.sleep(1_500)
        talk.performTouchInput { up() }
        waitFor("Open the browser.")
        assertEquals(JSONArray("""[["start",""],["final","Hey Spor, Open the browser."]]""").toString(), seen.getJSONArray("got").toString())
        assertTrue("about 1.5 s of sound arrived", seen.getJSONArray("heard").getDouble(0) in 1.0..4.0)

        // A question: not answered by a press that comes too early, then answered. A second tap in the same place does not reach Stop.
        tell("send", "state" to "acting", "text" to "typing", "busy" to true)
        waitFor("Stop")
        val stop = middle("Stop")
        val button = ui.onNodeWithContentDescription("Hold to talk").fetchSemanticsNode().boundsInRoot
        answerThenTouch(yes = true, stop, GUARD_MS)       // down too early, up when a press would count again
        answerThenTouch(yes = true, Offset(button.right - 20, button.center.y), 50)
        Thread.sleep(GUARD_MS + 500)
        assertEquals("only what was said", 2, seen.getJSONArray("got").length())

        // "Don't", and at once "do this instead": the finger that stays on the talk button is heard.
        answerThenTouch(yes = false, button.center, 2_500)
        ui.waitUntil(10_000) { seen.getJSONArray("got").length() == 4 }
        assertTrue("about 2 s of sound arrived", seen.getJSONArray("heard").getDouble(1) in 1.0..3.0)

        // A long question scrolls also beside its short lines, and the next one opens at its first line.
        val lines = (1..40).joinToString("\n")
        tell("ask", "text" to "The first long one?\n$lines", "seconds" to 8)
        waitFor("The first long one?")
        val text = ui.onNode(hasScrollAction() and hasAnyAncestor(isDialog()))
        val area = text.fetchSemanticsNode().boundsInRoot
        val beside = ui.onNode(isDialog()).fetchSemanticsNode().boundsInRoot.right * .9f
        ui.onNode(isDialog()).performTouchInput { swipe(Offset(beside, area.bottom - 20), Offset(beside, area.top + 20)) }
        ui.onNodeWithText("The first long one?").assertIsNotDisplayed()
        tell("ask", "text" to "The second long one?\n$lines", "no" to "Not now")
        waitFor("The second long one?")
        ui.onNodeWithText("The second long one?").assertIsDisplayed()
        press("Not now")
        ui.waitUntil(10_000) { ui.onAllNodes(isDialog()).fetchSemanticsNodes().isEmpty() }
        Thread.sleep(GUARD_MS)

        // Type a task, and stop it.
        ui.onNodeWithContentDescription("Task").performTextInput("open the mail")
        press("Send")
        ui.waitUntil(10_000) { seen.getJSONArray("got").length() == 5 }
        waitFor("Working")
        press("Stop")
        waitFor("Stopped.")
        val got = seen.getJSONArray("got")
        assertEquals("""["final","Hey Spor, open the mail"]""", got.getString(4))
        assertEquals("""["stop","phone"]""", got.getString(5))

        // Spor starts again with another certificate. Android's TLS reports that in its own way, so it is checked here too.
        tell("down")
        tell("up", "certificate" to "new")
        waitFor("Another certificate")
        assertEquals(0, seen.getJSONArray("keys").length())

        // A new link pasted behind the old address.
        press("Settings")
        val newKey = "a-new-key-a-new-key-a-new-key"
        ui.runOnUiThread {
            val link = "https://192.168.1.77:9000/#k=$newKey"
            ui.activity.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("link", link))
        }
        val address = ui.onNodeWithText("Server address")
        address.performClick()
        address.performTextInputSelection(TextRange("https://$THIS_COMPUTER:${server["port"]}".length))
        address.performSemanticsAction(SemanticsActions.PasteText)
        ui.onNodeWithText("https://192.168.1.77:9000").assertExists()
        ui.onNodeWithContentDescription("Show the key").performClick()
        ui.onNodeWithText(newKey).assertExists()
    }
}
