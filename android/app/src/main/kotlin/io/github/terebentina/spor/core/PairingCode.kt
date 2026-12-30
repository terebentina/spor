package io.github.terebentina.spor.core

import com.google.zxing.BarcodeFormat
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.MultiFormatReader
import com.google.zxing.NotFoundException
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer

private val HOW = mapOf(
    DecodeHintType.POSSIBLE_FORMATS to listOf(BarcodeFormat.QR_CODE),
    DecodeHintType.TRY_HARDER to true,
    DecodeHintType.ALSO_INVERTED to true,        // light on dark, as a terminal may show it
)

/** What a QR code in the picture says, or null. [light] has one byte for each pixel, in lines that are [stride] bytes long. */
fun readCode(light: ByteArray, stride: Int, width: Int, height: Int): String? = try {
    MultiFormatReader().decode(BinaryBitmap(HybridBinarizer(PlanarYUVLuminanceSource(light, stride, height, 0, 0, width, height, false))), HOW).text
} catch (_: NotFoundException) {
    null
}
