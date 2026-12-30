package io.github.terebentina.spor.core

import okhttp3.HttpUrl.Companion.toHttpUrl
import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.Socket
import java.security.MessageDigest
import java.security.cert.Certificate
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager

/** SHA-256, upper-case hex with colons, as `spor phone` prints it. */
fun fingerprint(certificate: Certificate): String =
    hex(MessageDigest.getInstance("SHA-256").digest(certificate.encoded))

fun hex(bytes: ByteArray) = bytes.joinToString(":") { "%02X".format(it) }

/** In lines of 16 bytes: the windows on the computer show only the first of them. */
fun fingerprintLines(fingerprint: String): List<String> = fingerprint.split(":").chunked(16) { it.joinToString(":") }

/** The computer showed a certificate that is not the trusted one. */
class OtherCertificate(val fingerprint: String) : CertificateException("another certificate")

/**
 * Trusts one certificate and nothing else. The computer makes its certificate itself and names only its LAN address in it,
 * so neither the phone's list of authorities nor the host name can say whether it is the right computer. The fingerprint can.
 */
@Suppress("CustomX509TrustManager")
class OnlyThisCertificate(private val trusted: String) : X509TrustManager {
    override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
        val seen = fingerprint(chain.first())
        if (seen != trusted) throw OtherCertificate(seen)
    }

    override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = throw CertificateException("this is a client")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

/** Accepts nothing at all: it keeps what it was shown and ends the handshake, so that nothing can be sent through it. */
@Suppress("CustomX509TrustManager")
private class OnlyLook : X509TrustManager {
    var seen: String? = null

    override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
        seen = fingerprint(chain.first())
        throw CertificateException("only looking")
    }

    override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = throw CertificateException("this is a client")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

fun tls(trust: X509TrustManager): SSLSocketFactory = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }.socketFactory

/** The fingerprint of the certificate that this address shows. Blocks; never carries a request, a key or anything else. */
fun lookAtCertificate(address: String): String {
    val url = address.toHttpUrl()
    var failure: IOException? = null
    // A name can have an IPv6 address that nobody listens on. OkHttp tries them all for the requests, too.
    for (at in InetAddress.getAllByName(url.host)) {
        try {
            return lookAt(InetSocketAddress(at, url.port), url.host)
        } catch (e: IOException) {
            failure = e
        }
    }
    throw failure ?: IOException("${url.host} has no address")
}

private fun lookAt(at: InetSocketAddress, host: String): String {
    val look = OnlyLook()
    Socket(Proxy.NO_PROXY).use { plain ->
        plain.connect(at, CONNECT_MS)
        plain.soTimeout = ANSWER_MS
        try {
            (tls(look).createSocket(plain, host, at.port, true) as SSLSocket).startHandshake()
        } catch (e: IOException) {
            return look.seen ?: throw e
        }
    }
    throw IOException("the handshake ended without a certificate")
}
