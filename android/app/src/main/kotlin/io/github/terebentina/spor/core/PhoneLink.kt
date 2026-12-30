package io.github.terebentina.spor.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.IOException

private const val FIRST_WAIT_MS = 500L
private const val LONGEST_WAIT_MS = 8_000L
private const val TALKING_MS = 5_000L
const val RECORDING_MS = 80_000L        // the server lets a paused task go on 90 s after the button went down
private const val PICTURE_BUSY_MS = 700L
private const val PICTURE_MS = 2_500L
const val NOT_REACHED = "Is Spor running on the computer, and this phone on the same Wi-Fi?"
const val NO_CAMERA = "The camera is not allowed, so this app cannot scan the code."
const val NO_MICROPHONE = "The microphone is not allowed. Use your keyboard's microphone key instead."

/** [address] is `https://host:port`; [certificate] is the fingerprint the user said yes to or scanned, for this address only. */
data class Settings(val address: String = "", val key: String = "", val certificate: String = "", val screen: Boolean = true) {
    override fun toString() = "Settings($address)"      // never the key
}

interface Store {
    fun load(): Settings
    fun save(settings: Settings)
}

interface Microphone {
    /** Records from when it returns. Throws an [IOException] when it cannot. */
    suspend fun open(loudness: (Float) -> Unit): Recording
}

interface Recording {
    /** Lets the microphone go and gives what was recorded: 16-bit mono sound at 16 kHz. */
    suspend fun stop(): ByteArray
}

sealed interface Connection {
    data object Unpaired : Connection
    data object Connecting : Connection
    data object Connected : Connection
    data class Lost(val reason: String) : Connection

    /** The computer does not take the key now, for the reason it gave. Nothing more is sent. */
    data class NotLetIn(val reason: String) : Connection

    /** Is this the right computer? Nothing with the key is sent before the user has said yes. */
    data class AskTrust(val fingerprint: String, val another: Boolean) : Connection

    /** The computer shows another certificate than the trusted one. Nothing more is sent. */
    data object OtherCertificateShown : Connection
}

data class Message(val text: String, val number: Int)

data class LinkView(
    val settings: Settings,
    val connection: Connection = Connection.Unpaired,
    val state: ServerState? = null,
    val pausedByUser: Boolean = false,
    val computer: String = "",
    val questions: Questions = Questions(),
    val talk: Talk = Talk.Idle,
    val message: Message? = null,
)

/**
 * The link to one computer: what the app knows and what it does. It lives as long as the app's process, so that a recording
 * on its way outlives the screen it was made on.
 *
 * Everything here runs on the one thread of [scope], and every function must be called on it. [clock]: monotonic ms.
 */
class PhoneLink(
    private val scope: CoroutineScope,
    private val store: Store,
    private val microphone: Microphone,
    private val clock: () -> Long,
    private val buzz: () -> Unit,
    private val longestRecording: Long = RECORDING_MS,
) {
    private val shown = MutableStateFlow(LinkView(store.load()))
    private val newestPicture = MutableStateFlow<ByteArray?>(null)
    private val loudest = MutableStateFlow(0f)
    val view: StateFlow<LinkView> = shown.asStateFlow()
    val picture: StateFlow<ByteArray?> = newestPicture.asStateFlow()
    val loudness: StateFlow<Float> = loudest.asStateFlow()

    /** How wide the live screen is wanted, in pixels. */
    var width = 0

    private var inFront = false
    private var api: Api? = null
    private var asking: Job? = null
    private var watching: Job? = null
    private var recording: RunningRecording? = null
    private var tooEarly: Job? = null

    private class RunningRecording(val sound: Recording) {
        var api: Api? = null
        var talking: Job? = null
        var limit: Job? = null
    }

    // ---- the app comes and goes ----
    fun enter() {
        if (inFront) return
        inFront = true
        val asked = shown.value.connection as? Connection.AskTrust ?: return start()
        // The first time the user was at the computer, to compare. Later something else may have answered on another network.
        if (asked.another) lookAgain()
    }

    fun leave() {
        inFront = false
        stopAsking()
        talk(TalkEvent.Left)
        shown.update {
            val over = it.connection is Connection.Connected || it.connection is Connection.Lost
            it.copy(questions = it.questions.unknown(clock()), pausedByUser = false, connection = if (over) Connection.Connecting else it.connection)
        }
    }

    // ---- settings ----
    /** What is wrong with what was typed, or null when it was kept and the app connects. A fingerprint in a typed or pasted link counts for nothing. */
    fun save(address: String, key: String): String? {
        val server = when (val typed = readAddress(address)) {
            is Typed.Wrong -> return typed.reason
            is Typed.Server -> typed
        }
        val newKey = (server.key ?: key).trim()
        if (!isKey(newKey)) return "This is not a whole pairing key. $SHOW_THE_CODE."
        connect(server.address, newKey)
        return null
    }

    /**
     * False when this is not Spor's pairing code. The fingerprint in a code came from the computer's own screen, with the key
     * beside it, so it needs no yes. A computer that shows another certificate gets nothing.
     */
    fun scanned(text: String): Boolean {
        val code = readAddress(text) as? Typed.Server ?: return false
        connect(code.address, code.key ?: return false, code.certificate)
        return true
    }

    private fun connect(address: String, key: String, scannedCertificate: String? = null) {
        val before = shown.value.settings
        val same = address == before.address
        keep(before.copy(address = address, key = key, certificate = scannedCertificate ?: if (same) before.certificate else ""))
        if (!same) {
            newestPicture.value = null
            shown.update { LinkView(it.settings, talk = it.talk, message = it.message) }
        }
        shown.update { it.copy(connection = Connection.Connecting) }
        start()
    }

    fun showScreen(on: Boolean) {
        keep(shown.value.settings.copy(screen = on))
        watch()
    }

    private fun keep(settings: Settings) {
        val before = shown.value.settings
        if (settings.copy(screen = before.screen) != before) api = null
        store.save(settings)
        shown.update { it.copy(settings = settings) }
    }

    // ---- the certificate ----
    fun lookAgain() = start(look = true)

    fun trust() {
        val asked = shown.value.connection as? Connection.AskTrust ?: return
        keep(shown.value.settings.copy(certificate = asked.fingerprint))
        start()
    }

    private suspend fun look(settings: Settings) {
        var wait = FIRST_WAIT_MS
        while (true) {
            try {
                val seen = withContext(Dispatchers.IO) { lookAtCertificate(settings.address) }
                if (seen == settings.certificate) return start()       // something else had answered at this address for a while
                shown.update { it.copy(connection = Connection.AskTrust(seen, another = settings.certificate.isNotEmpty())) }
                return
            } catch (_: IOException) {
                shown.update { it.copy(connection = Connection.Lost(NOT_REACHED)) }
            }
            delay(wait)
            wait = (wait * 2).coerceAtMost(LONGEST_WAIT_MS)
        }
    }

    // ---- the state ----
    fun start(look: Boolean = false) {
        stopAsking()
        val settings = shown.value.settings
        if (settings.address.isEmpty() || !isKey(settings.key)) return shown.update { it.copy(connection = Connection.Unpaired) }
        shown.update { it.copy(connection = if (!look && it.connection is Connection.Connected) it.connection else Connection.Connecting) }
        if (!inFront) return
        asking = scope.launch {
            if (look || settings.certificate.isEmpty()) return@launch look(settings)
            val api = api ?: withContext(Dispatchers.IO) { Api(settings.address, settings.key, settings.certificate) }.also { api = it }
            follow(api)
        }
    }

    private fun stopAsking() {
        asking?.cancel()
        watching?.cancel()
    }

    private suspend fun follow(api: Api) = coroutineScope {
        var since = -1L
        var wait = FIRST_WAIT_MS
        var greeted = false
        while (true) {
            val askedAt = clock()
            val reply = try {
                api.state(since)
            } catch (e: IOException) {
                since = -1
                greeted = false
                if (!isOver(e, api)) {
                    watching?.cancel()
                    val reason = if (e is Refused && e.code == 403) e.message.orEmpty().capital() + "." else NOT_REACHED
                    shown.update { it.copy(connection = Connection.Lost(reason), questions = it.questions.unknown(clock()), pausedByUser = false) }
                }
                delay(wait)
                wait = (wait * 2).coerceAtMost(LONGEST_WAIT_MS)
                continue
            }
            since = reply.state.v
            wait = FIRST_WAIT_MS
            arrived(reply, askedAt)
            if (!greeted) {
                greeted = true
                launch {
                    try {
                        val hello = api.hello()
                        shown.update { it.copy(computer = hello.name) }
                        if (!hello.screen) newestPicture.value = null
                    } catch (e: IOException) {
                        if (!isOver(e, api)) greeted = false
                    }
                }
            }
        }
    }

    private fun arrived(reply: StateReply, askedAt: Long) {
        val before = shown.value
        val questions = before.questions.arrived(reply.state.question, reply.clock, askedAt, clock())
        shown.value = before.copy(
            connection = Connection.Connected,
            state = reply.state,
            pausedByUser = userPause(before.pausedByUser, reply.state),
            questions = questions,
        )
        if (questions.sheet != null && questions.sheet != before.questions.sheet) buzz()
        if (before.connection !is Connection.Connected || watching?.isActive != true) watch()
    }

    /** True when the error ends the link until the user does something: another certificate, or a key that is not taken. */
    private fun isOver(error: IOException, by: Api): Boolean {
        val end = when {
            otherCertificate(error) != null -> Connection.OtherCertificateShown
            error is Refused && error.code == 401 -> Connection.NotLetIn(error.message.orEmpty())
            else -> return false
        }
        if (by !== api) return true       // of a computer or a key that was replaced meanwhile, or of a link that is over already
        api = null
        stopAsking()
        newestPicture.value = null
        shown.update { it.copy(connection = end, questions = it.questions.unknown(clock()), pausedByUser = false) }
        talk(TalkEvent.Left)
        return true
    }

    // ---- the live screen ----
    private fun watch() {
        watching?.cancel()
        if (!shown.value.settings.screen) newestPicture.value = null
        val api = api ?: return
        if (!inFront || !shown.value.settings.screen || shown.value.connection !is Connection.Connected) return
        watching = scope.launch {
            while (true) {
                try {
                    if (width > 0) newestPicture.value = api.screen(width.coerceAtMost(1400))
                } catch (e: IOException) {
                    isOver(e, api)
                }
                delay(if (shown.value.state?.busy == true && newestPicture.value != null) PICTURE_BUSY_MS else PICTURE_MS)
            }
        }
    }

    // ---- what the user does ----
    fun letsPress() = shown.value.questions.pressWait(clock()) == 0L

    fun stop() = press { it.stop() }

    fun pauseOrContinue() = press { it.pause() }

    fun undo() = press { it.undo() }

    /** False when it was not sent. While a question is open it never is: a typed "yes" would answer it. */
    suspend fun task(text: String): Boolean {
        if (shown.value.questions.sheet != null || !letsPress()) return false
        return scope.async { request { it.task(text) } }.await()
    }

    fun answer(id: Long, ok: Boolean) {
        val closed = shown.value.questions.answering(id, clock()) ?: return
        shown.update { it.copy(questions = closed) }
        scope.launch {
            val sent = request { if (!it.answer(id, ok)) say("That question was already answered.") }
            if (!sent) {
                shown.update { it.copy(questions = it.questions.failed(id, clock())) }
                if (asking?.isActive == true) start()       // asks at once whether the question is still open
            }
        }
    }

    fun say(text: String) = shown.update { it.copy(message = Message(text, (it.message?.number ?: 0) + 1)) }

    fun messageSeen(number: Int) = shown.update { if (it.message?.number == number) it.copy(message = null) else it }

    private fun press(what: suspend (Api) -> Unit) {
        if (letsPress()) scope.launch { request(what) }
    }

    private suspend fun request(what: suspend (Api) -> Unit): Boolean = request(api, what)

    private suspend fun request(by: Api?, what: suspend (Api) -> Unit): Boolean {
        if (by == null) {
            say("Not connected to the computer yet.")
            return false
        }
        try {
            what(by)
            return true
        } catch (e: IOException) {
            if (!isOver(e, by)) say(if (e is Refused) reason(e) else "The computer did not answer.")
            return false
        }
    }

    private fun reason(e: Refused) = if (e.message == "too short") "Hold the button while you speak." else e.message.orEmpty().capital()

    // ---- talking ----
    fun talk(event: TalkEvent) = talk(event, clock())

    private fun talk(event: TalkEvent, at: Long) {
        if (event == TalkEvent.Down && !letsPress()) return waitWithFinger(at)
        if (event == TalkEvent.Up || event == TalkEvent.TouchCancelled || event == TalkEvent.Left) tooEarly?.cancel()
        val (next, step) = shown.value.talk.after(event, at)
        shown.update { it.copy(talk = next) }
        when (step) {
            TalkStep.Nothing -> {}
            TalkStep.OpenMicrophone -> openMicrophone()
            TalkStep.Record -> startedRecording()
            TalkStep.CloseMicrophone -> recording?.let { scope.launch { it.sound.stop() } }
            TalkStep.Send -> finish(send = true)
            TalkStep.Discard -> finish(send = false)
        }
    }

    /** "Don't", and at once "do this instead": a finger that is still down when presses count again has meant it. */
    private fun waitWithFinger(downAt: Long) {
        tooEarly = scope.launch {
            delay(shown.value.questions.pressWait(clock()))
            if (shown.value.talk is Talk.Idle && shown.value.questions.sheet == null) talk(TalkEvent.Down, downAt)
        }
    }

    private fun openMicrophone() {
        scope.launch {
            try {
                recording = RunningRecording(microphone.open { loudest.value = it })
            } catch (_: IOException) {
                say("The microphone could not be opened. Is another app using it?")
                return@launch talk(TalkEvent.NotOpened)
            }
            talk(TalkEvent.Opened)
        }
    }

    private fun startedRecording() {
        val running = recording ?: return
        running.api = api
        running.talking = scope.launch {
            withTimeoutOrNull(TALKING_MS) {
                try {
                    running.api?.talking()
                } catch (_: IOException) {
                    // The words still go: if the computer can be reached again, it understands them without this.
                }
            }
        }
        running.limit = scope.launch {
            delay(longestRecording)
            talk(TalkEvent.Full)
        }
    }

    /** Every /api/talking gets its one /api/voice here, and only after it: the other way round the task would pause for nothing. */
    private fun finish(send: Boolean) {
        val running = recording ?: return
        recording = null
        running.limit?.cancel()
        scope.launch {
            val sound = running.sound.stop()
            loudest.value = 0f
            if (!send || sound.isEmpty()) say("Nothing was sent.")
            running.talking?.join()
            if (send && sound.isNotEmpty()) {
                request(running.api) { if (it.voice(wav(sound)).isEmpty()) say("I heard nothing. Try again a little closer.") }
            } else {
                try {
                    running.api?.nothingSaid()
                } catch (_: IOException) {
                    // The computer lets the task go on by itself after 90 s.
                }
            }
            talk(TalkEvent.Delivered)
        }
    }
}
