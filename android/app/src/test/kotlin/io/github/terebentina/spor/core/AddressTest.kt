package io.github.terebentina.spor.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AddressTest {
    private val key = "FXWT2DDArec8BkTq5p-ttoBFULDa3MV_62dPw9ra3qI"

    private fun address(typed: String) = (readAddress(typed) as Typed.Server).address

    @Test
    fun `a pairing link gives the address and the key, whatever else is in it`() {
        assertEquals(Typed.Server("https://192.168.1.20:8765", key), readAddress(" https://192.168.1.20:8765/#k=$key\n"))
        assertEquals(Typed.Server("https://192.168.1.20:9000", key), readAddress("192.168.1.20:9000/some/page#v=2&k=$key&x=1"))
        assertEquals(null, (readAddress("https://192.168.1.20:8765/#k=tooshort") as Typed.Server).key)
        assertEquals(null, (readAddress("https://192.168.1.20:8765/#ak=$key") as Typed.Server).key)
    }

    @Test
    fun `a link says the certificate only with a whole fingerprint in it`() {
        val whole = "_".repeat(42) + "8"
        fun certificate(end: String) = (readAddress("https://192.168.1.20:8765/#k=$key$end") as Typed.Server).also { assertEquals(key, it.key) }.certificate
        assertEquals(List(32) { "FF" }.joinToString(":"), certificate("&c=$whole"))
        for (broken in listOf("", "&c=", "&c=${whole.drop(1)}", "&c=${whole}8", "&c=${whole.dropLast(1)}!", "&ac=$whole")) assertNull(broken, certificate(broken))
    }

    @Test
    fun `a link pasted into a field with an old address in it is taken whole, wherever it lands`() {
        val new = "https://192.168.1.77:8765"
        val olds = listOf("", "https://192.168.1.20:8765", new, "https://desk:9000/", "https://desk/some/page", "desk/?", "192.168.1.20", "https://", "https://desk${key.takeLast(2)}")
        for (link in listOf("$new/#k=$key", "$new/#k=$key&c=${"_".repeat(42)}8")) for (old in olds) {
            for (from in 0..old.length) {
                for (to in from..old.length) {
                    val pasted = pastedLink(old, old.replaceRange(from, to, link))
                    assertEquals("$link over $from..$to of $old", new to key, pasted?.address to pasted?.key)
                }
            }
        }
        val link = "$new/#k=$key"
        val endsIn2 = key.dropLast(1) + "2"
        assertEquals(Typed.Server(new, endsIn2), pastedLink("https://192.168.1.20:8765", "$new/#k=${endsIn2}0:8765"))
        assertEquals(Typed.Server(new, key), pastedLink("https://desk:9000 ", "https://desk:9000 $link\n"))
    }

    @Test
    fun `a pasted key of another length is taken whole too, over, before, behind and in an old address`() {
        val new = "https://192.168.1.77:8765"
        for (other in listOf("a-short-key-of-25-letters", key + "and-more-letters")) {
            for (old in listOf("https://192.168.1.20:8765", "https://desk:9000/", "https://desk/some/page")) {
                assertEquals(Typed.Server(new, other), pastedLink(old, "$new/#k=$other"))
                for (at in 0..old.length) {
                    assertEquals("at $at of $old", Typed.Server(new, other), pastedLink(old, old.replaceRange(at, at, "$new/#k=$other")))
                }
            }
        }
    }

    @Test
    fun `a link that is typed is left alone, and so is an address`() {
        val link = "https://192.168.1.77:8765/#k=$key"
        for (typed in 1..link.length) assertNull(pastedLink(link.take(typed - 1), link.take(typed)))
        assertNull("a letter taken away", pastedLink(link, link.dropLast(1)))
        assertNull(pastedLink("", "192.168.1.77:8765"))
    }

    @Test
    fun `an address may leave out what goes without saying`() {
        assertEquals("https://192.168.1.20:8765", address("192.168.1.20"))
        assertEquals("https://desk.local:9000", address("Desk.local:9000"))
        assertEquals("https://desk:443", address("https://desk:443/"))
        assertEquals("https://desk:8765", address("HTTPS://desk/page?x=1"))
        assertEquals("https://[fd00::5]:8765", address("[fd00::5]"))
        assertEquals("https://[fd00::5]:9000", address("https://[fd00:0:0::5]:9000/"))
    }

    @Test
    fun `what is no address of the computer is refused with a reason`() {
        assertTrue((readAddress("http://192.168.1.20:8765") as Typed.Wrong).reason.contains("not encrypted"))
        assertTrue((readAddress("fd00::5") as Typed.Wrong).reason.contains("brackets"))
        for (typed in listOf("", "  ", "ftp://desk", "https://", "desk:", "desk:0", "desk:99999", "desk:abc", "[fd00::5", "[fd00::5]x", "my desk", "me@desk", "#k=$key", "https://desk/https://other:8765/#k=$key")) {
            assertTrue(typed, readAddress(typed) is Typed.Wrong)
        }
    }
}
