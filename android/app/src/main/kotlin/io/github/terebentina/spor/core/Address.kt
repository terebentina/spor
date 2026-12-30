package io.github.terebentina.spor.core

import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import java.util.Base64

const val DEFAULT_PORT = 8765
const val COMMAND = "spor phone"
const val SHOW_THE_CODE = "In Spor's settings on the computer, under Phone, press “Show the pairing code”, or run $COMMAND in a terminal"
private const val KEY_LENGTH = 43        // of the keys that Spor makes: secrets.token_urlsafe(32) in spor/phone.py
private const val KEY_FORM = "[A-Za-z0-9_-]{20,}"
private val KEY = Regex(KEY_FORM)
private val KEY_IN_LINK = Regex("(?:^|&)k=($KEY_FORM)(?=&|$)")
private val CERTIFICATE_IN_LINK = Regex("(?:^|&)c=([A-Za-z0-9_-]{43})(?=&|$)")
private val SCHEME = Regex("^([A-Za-z][A-Za-z0-9+.-]*)://")

fun isKey(text: String) = KEY.matches(text)

sealed interface Typed {
    /** [address] is always `https://host:port`; [key] is set when a whole pairing link was given, and [certificate] when its fingerprint was in it. */
    data class Server(val address: String, val key: String?, val certificate: String? = null) : Typed {
        override fun toString() = "Server($address)"
    }

    data class Wrong(val reason: String) : Typed
}

fun readAddress(typed: String): Typed {
    val text = typed.trim()
    val scheme = SCHEME.find(text)?.groupValues?.get(1)?.lowercase()
    if (scheme == "http") return Typed.Wrong("http:// is not encrypted, and Spor does not answer to it. Use https://.")
    if (scheme != null && scheme != "https") return Typed.Wrong("The address must start with https://.")
    val rest = text.drop(if (scheme == null) 0 else scheme.length + 3)
    val place = rest.substringBefore('#').substringBefore('?').substringBefore('/')
    val secrets = rest.substringAfter('#', "")
    val key = KEY_IN_LINK.find(secrets)?.groupValues?.get(1)
    val certificate = CERTIFICATE_IN_LINK.find(secrets)?.groupValues?.get(1)?.let { hex(Base64.getUrlDecoder().decode(it)) }
    if (place.isEmpty()) return Typed.Wrong("Enter the address of your computer, or paste the whole pairing link.")
    if (!place.startsWith("[") && place.count { it == ':' } > 1) {
        return Typed.Wrong("An IPv6 address needs brackets, like [fd00::5]:$DEFAULT_PORT.")
    }
    val afterHost = if (place.startsWith("[")) place.substringAfter(']', "?") else place.dropWhile { it != ':' }
    // HttpUrl leaves the port out when it is 443, and 443 when it is left out: the port is always written here.
    val url = (if (afterHost.isEmpty()) "https://$place:$DEFAULT_PORT/" else "https://$place/").toHttpUrlOrNull()
    if (url == null || afterHost == ":" || place.contains('@') || "://" in rest.substringBefore('#')) {
        return Typed.Wrong("This is not an address. It looks like 192.168.1.20 or 192.168.1.20:$DEFAULT_PORT.")
    }
    val host = if (url.host.contains(':')) "[${url.host}]" else url.host
    return Typed.Server("https://$host:${url.port}", key, certificate)
}

/**
 * The pairing link that was just pasted into a field with [before] in it, wherever in it or over whatever part of it. Null when
 * there is none, or when [after] came from typing: the key in a link that is typed is not over after 20 letters.
 *
 * What was in the field may stand right behind the key, and the key could go on with its letters. So each way in which the
 * link can lie between two pieces of the old text is tried: first with all of the old text still there, then with none behind it.
 * A key as long as Spor makes them decides.
 */
fun pastedLink(before: String, after: String): Typed.Server? {
    val same = before.commonPrefixWith(after).length
    val sameEnd = before.drop(same).commonSuffixWith(after.drop(same)).length
    if (after.length - same - sameEnd <= 1) return null
    val links = (0..same).flatMap { start ->
        val old = before.drop(start)
        (listOf(old.length, 0) + (old.length - 1 downTo 1))
            .filter { behind -> after.length - behind >= start && after.endsWith(old.takeLast(behind)) }
            .mapNotNull { behind -> readAddress(after.substring(start, after.length - behind)) as? Typed.Server }
            .filter { it.key != null }
    }
    return links.firstOrNull { it.key?.length == KEY_LENGTH } ?: links.firstOrNull()
}
