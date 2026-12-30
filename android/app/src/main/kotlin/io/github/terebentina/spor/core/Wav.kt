package io.github.terebentina.spor.core

import java.nio.ByteBuffer
import java.nio.ByteOrder

const val SAMPLE_RATE = 16_000

/** 16-bit mono sound at 16 kHz with the header in front that makes it a WAV file. */
fun wav(sound: ByteArray): ByteArray {
    val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        .put("RIFF".toByteArray()).putInt(36 + sound.size).put("WAVE".toByteArray())
        .put("fmt ".toByteArray()).putInt(16).putShort(1).putShort(1).putInt(SAMPLE_RATE).putInt(SAMPLE_RATE * 2).putShort(2).putShort(16)
        .put("data".toByteArray()).putInt(sound.size)
    return header.array() + sound
}

/** How loud the loudest moment is, 0 to 1. */
fun loudness(sound: ByteArray, length: Int): Float =
    (0 until length - 1 step 2).maxOfOrNull { kotlin.math.abs(((sound[it + 1].toInt() shl 8) or (sound[it].toInt() and 0xFF))) }?.let { it / 32768f } ?: 0f
