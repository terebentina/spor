package io.github.terebentina.spor.core

import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.Call
import okhttp3.Callback
import okhttp3.Dispatcher
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.net.Proxy
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

const val CONNECT_MS = 5_000
const val ANSWER_MS = 15_000
private const val STATE_MS = 40_000L        // the server keeps a question about the state open for up to 25 s
private const val VOICE_MS = 180_000L       // the computer may first have to load its speech model

@Serializable
data class LogLine(val who: String, val text: String, val t: Double = 0.0)

@Serializable
data class Question(val id: Long, val text: String, val seconds: Double, val until: Double, val yes: String? = null, val no: String? = null)

@Serializable
data class ServerState(
    val v: Long,
    val state: String = "idle",
    val text: String = "",
    val busy: Boolean = false,
    val heard: String = "",
    val question: Question? = null,
    val log: List<LogLine> = emptyList(),
    val recording: Boolean = false,
    val can_undo: Boolean = false,
)

@Serializable
data class Hello(val name: String = "", val screen: Boolean = true)

/** [clock]: the computer's time in seconds when it answered, from the Date header. */
class StateReply(val state: ServerState, val clock: Double?)

/** The server answered, but not with a yes. [message] is its own reason. */
class Refused(val code: Int, message: String) : IOException(message)

private val json = Json { ignoreUnknownKeys = true }
private val JSON = "application/json".toMediaType()
private val WAV = "audio/wav".toMediaType()

/** The phone API of one computer: one address, one key, one certificate. Another of any of them needs another Api. */
class Api(private val address: String, private val key: String, certificate: String) {
    init {
        // OkHttp quotes a header value it cannot send in its error, and the key must not get into one.
        require(isKey(key)) { "not a pairing key" }
    }

    private val trust = OnlyThisCertificate(certificate)
    private val client = OkHttpClient.Builder()
        .sslSocketFactory(tls(trust), trust)
        .hostnameVerifier { _, session -> fingerprint(session.peerCertificates.first()) == certificate }
        .proxy(Proxy.NO_PROXY)
        .protocols(listOf(Protocol.HTTP_1_1))
        .followRedirects(false)
        .followSslRedirects(false)
        .retryOnConnectionFailure(false)        // a task that is sent twice runs twice
        .connectTimeout(CONNECT_MS.toLong(), TimeUnit.MILLISECONDS)
        .readTimeout(ANSWER_MS.toLong(), TimeUnit.MILLISECONDS)
        // The usual five at once would let Stop wait behind the state, the picture, an upload and an answer.
        .dispatcher(Dispatcher().apply { maxRequestsPerHost = 32 })
        .build()
    private val stateClient = client.newBuilder().readTimeout(STATE_MS, TimeUnit.MILLISECONDS).build()
    private val voiceClient = client.newBuilder().readTimeout(VOICE_MS, TimeUnit.MILLISECONDS).build()

    suspend fun hello(): Hello = ask(client, get("/api/hello")) { json.decodeFromString(it.body.string()) }

    suspend fun state(since: Long): StateReply = ask(stateClient, get("/api/state?since=$since")) {
        StateReply(json.decodeFromString(it.body.string()), it.headers.getDate("Date")?.let { at -> at.time / 1000.0 })
    }

    /** A JPEG, or null while there is none to see. */
    suspend fun screen(width: Int): ByteArray? = try {
        ask(client, get("/api/screen?w=$width")) { it.body.bytes() }
    } catch (e: Refused) {
        if (e.code == 404) null else throw e
    }

    suspend fun task(text: String) = post("/api/task", buildJsonObject { put("text", text) }).let {}

    suspend fun talking() = post("/api/talking").let {}

    suspend fun stop() = post("/api/stop").let {}

    suspend fun pause() = post("/api/pause").let {}

    suspend fun undo() = post("/api/undo").let {}

    /** false: the question was already answered, or its time was up. */
    suspend fun answer(id: Long, ok: Boolean): Boolean =
        post("/api/answer", buildJsonObject { put("id", id); put("ok", ok) })["ok"] == JsonPrimitive(true)

    /** What the computer understood; "" when it heard nothing. */
    suspend fun voice(wav: ByteArray): String =
        ask(voiceClient, request("/api/voice").post(wav.toRequestBody(WAV)).build()) { json.decodeFromString<Said>(it.body.string()).text }

    /** Says that no words will come after [talking]: a task that it paused goes on. The server calls that an error. */
    suspend fun nothingSaid() {
        try {
            ask(client, request("/api/voice").post(ByteArray(0).toRequestBody(WAV)).build()) {}
        } catch (e: Refused) {
            if (e.code != 400) throw e
        }
    }

    @Serializable
    private class Said(val text: String = "")

    @Serializable
    private class Problem(val error: String = "")

    /**
     * The server ends the connection after every reply, but as HTTP/1.0 without saying so. OkHttp would keep it for the next
     * request, which then fails, and nothing is ever repeated here.
     */
    private fun request(path: String) = Request.Builder().url(address + path).header("X-Spor-Key", key).header("Connection", "close")

    private fun get(path: String) = request(path).build()

    private suspend fun post(path: String, body: JsonObject = JsonObject(emptyMap())): JsonObject =
        ask(client, request(path).post(body.toString().toRequestBody(JSON)).build()) { json.decodeFromString(it.body.string()) }

    /** The body is read on OkHttp's thread. Cancelling the coroutine ends the connection. */
    private suspend fun <T> ask(by: OkHttpClient, request: Request, read: (Response) -> T): T = suspendCancellableCoroutine { waiting ->
        val call = by.newCall(request)
        waiting.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) = waiting.resumeWithException(e)

            override fun onResponse(call: Call, response: Response) {
                val result = runCatching {
                    response.use {
                        if (!it.isSuccessful) throw Refused(it.code, reason(it))
                        read(it)
                    }
                }
                result.fold({ waiting.resume(it) }, { waiting.resumeWithException(if (it is IOException) it else IOException("not an answer of Spor")) })
            }
        })
    }

    private fun reason(response: Response): String =
        runCatching { json.decodeFromString<Problem>(response.body.string()).error }.getOrDefault("").ifEmpty { "error ${response.code}" }
}

/** The certificate the computer showed instead of the trusted one, if that is why a request failed. */
fun otherCertificate(error: Throwable): String? =
    generateSequence(error) { it.cause }.take(10).firstNotNullOfOrNull { (it as? OtherCertificate)?.fingerprint }
