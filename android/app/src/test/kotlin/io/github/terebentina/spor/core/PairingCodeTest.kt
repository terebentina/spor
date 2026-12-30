package io.github.terebentina.spor.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.awt.Color
import java.awt.geom.AffineTransform
import java.awt.image.BufferedImage
import java.io.ByteArrayInputStream
import javax.imageio.ImageIO

private const val WIDTH = 1280
private const val HEIGHT = 720
private const val STRIDE = 1344        // cameras fill their lines up

/** The code that the computer draws, in pictures as a camera gives them. */
class PairingCodeTest {
    private fun seen(code: BufferedImage, size: Double, turned: Double, dark: Boolean): ByteArray {
        val picture = BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB)
        picture.createGraphics().apply {
            color = Color(230, 228, 220)
            fillRect(0, 0, WIDTH, HEIGHT)
            val scale = size / code.width
            drawImage(code, AffineTransform().apply { translate(700.0, 330.0); rotate(Math.toRadians(turned)); scale(scale, scale); translate(-code.width / 2.0, -code.height / 2.0) }, null)
        }
        return ByteArray(STRIDE * (HEIGHT - 1) + WIDTH).also { light ->
            for (y in 0 until HEIGHT) for (x in 0 until WIDTH) {
                val green = picture.getRGB(x, y) shr 8 and 0xFF
                light[y * STRIDE + x] = (if (dark) 255 - green else green).toByte()
            }
        }
    }

    @Test
    fun `the computer's code is read small, turned, and light on dark`() = Computer.start().use { computer ->
        val code = ImageIO.read(ByteArrayInputStream(computer.code))
        for (size in listOf(240.0, 600.0)) for (turned in listOf(0.0, 12.0, 90.0, 180.0)) for (dark in listOf(false, true)) {
            assertEquals("size $size, turned $turned, dark $dark", computer.linkInCode, readCode(seen(code, size, turned, dark), STRIDE, WIDTH, HEIGHT))
        }
    }

    @Test
    fun `a picture without a code says nothing`() {
        assertNull(readCode(ByteArray(STRIDE * HEIGHT) { (it % 251).toByte() }, STRIDE, WIDTH, HEIGHT))
    }
}
