package io.github.terebentina.spor.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assume.assumeTrue
import java.io.File
import java.util.Base64

/** The real spor.phone.Phone with a fake session behind it: tests/phone_app_server.py, told what to do over its stdin. */
class Computer private constructor(private val process: Process) : AutoCloseable {
    private val replies = process.inputStream.bufferedReader()
    private var info = JsonObject(emptyMap())

    val address get() = "https://127.0.0.1:${info["port"]!!.jsonPrimitive.int}"
    val key get() = info["key"]!!.jsonPrimitive.content
    val fingerprint get() = info["fingerprint"]!!.jsonPrimitive.content
    val link get() = "$address/#k=$key"

    /** What the computer's QR code says, and its picture. */
    val linkInCode get() = info["link"]!!.jsonPrimitive.content
    val code get() = Base64.getDecoder().decode(tell("code")["png"]!!.jsonPrimitive.content)

    fun tell(what: String, vararg with: Pair<String, Any?>): JsonObject {
        val line = buildJsonObject {
            put("do", JsonPrimitive(what))
            with.forEach { (name, value) -> put(name, json(value)) }
        }
        process.outputStream.apply { write("$line\n".toByteArray()); flush() }
        val reply = Json.decodeFromString<JsonObject>(replies.readLine() ?: error("the test server ended"))
        check(reply["ok"]!!.jsonPrimitive.boolean) { "$what: $reply" }
        if ("port" in reply) info = reply
        return reply
    }

    private fun json(value: Any?): JsonElement = when (value) {
        is Map<*, *> -> JsonObject(value.entries.associate { "${it.key}" to json(it.value) })
        is List<*> -> JsonArray(value.map { json(it) })
        is Number -> JsonPrimitive(value)
        is Boolean -> JsonPrimitive(value)
        else -> JsonPrimitive(value as String?)
    }

    /** What the session got, in its order: "start" is /api/talking, "final" is words (or none: a paused task goes on). */
    val got get() = tell("seen")["got"]!!.jsonArray.map { it.jsonArray[0].jsonPrimitive.content to it.jsonArray[1].jsonPrimitive.contentOrNull }

    /** The keys of all requests since it was started, one for each request. */
    val keys get() = tell("seen")["keys"]!!.jsonArray.map { it.jsonPrimitive.contentOrNull }

    /** How long the recordings were for the speech model, in seconds. */
    val heard get() = tell("seen")["heard"]!!.jsonArray.map { it.jsonPrimitive.content.toDouble() }

    val shots get() = tell("seen")["shots"]!!.jsonPrimitive.int

    /** What the session was told about its question: true, false or nothing. */
    val result get() = tell("seen")["result"]!!.jsonPrimitive.contentOrNull

    override fun close() {
        process.outputStream.close()
        process.waitFor()
    }

    companion object {
        fun start(): Computer {
            val repo = generateSequence(File("").absoluteFile) { it.parentFile }.first { File(it, "spor/phone.py").exists() }
            val python = System.getenv("SPOR_PYTHON")?.ifEmpty { null } ?: "$repo/.venv/bin/python"
            assumeTrue("SKIPPED: no Python at $python. Set SPOR_PYTHON to one that can run Spor.", File(python).canExecute())
            return Computer(
                ProcessBuilder(python, "-B", "$repo/tests/phone_app_server.py").directory(repo).redirectError(ProcessBuilder.Redirect.INHERIT).start(),
            ).also { it.tell("info") }
        }
    }
}
