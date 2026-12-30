package io.github.terebentina.spor

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import io.github.terebentina.spor.core.Microphone
import io.github.terebentina.spor.core.Recording
import io.github.terebentina.spor.core.SAMPLE_RATE
import io.github.terebentina.spor.core.loudness
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.IOException
import kotlin.concurrent.thread

private const val BLOCK_BYTES = SAMPLE_RATE * 2 / 1000 * 40       // 40 ms, so that the ring follows the voice

object PhoneMicrophone : Microphone {
    override suspend fun open(loudness: (Float) -> Unit): Recording = withContext(Dispatchers.IO) { RunningMicrophone(start(), loudness) }

    @SuppressLint("MissingPermission")      // the talk button asks for it first; without it the state below is not INITIALIZED
    private fun start(): AudioRecord {
        val mono = AudioFormat.CHANNEL_IN_MONO
        val pcm = AudioFormat.ENCODING_PCM_16BIT
        val buffer = maxOf(AudioRecord.getMinBufferSize(SAMPLE_RATE, mono, pcm), BLOCK_BYTES * 10)
        // This source comes with the echo and noise suppression that the page asks its browser for.
        val record = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, SAMPLE_RATE, mono, pcm, buffer)
        if (record.state == AudioRecord.STATE_INITIALIZED) record.startRecording()
        if (record.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
            record.release()
            throw IOException("the microphone did not start")
        }
        return record
    }
}

private class RunningMicrophone(private val record: AudioRecord, private val loudness: (Float) -> Unit) : Recording {
    private val sound = ByteArrayOutputStream()

    @Volatile private var going = true
    private val reader = thread(name = "microphone") {
        val block = ByteArray(BLOCK_BYTES)
        while (going && keep(block, record.read(block, 0, block.size))) loudness(loudness(block, block.size))
        do {
            val more = keep(block, record.read(block, 0, block.size, AudioRecord.READ_NON_BLOCKING))      // the end of the last word
        } while (more)
    }

    private fun keep(block: ByteArray, length: Int): Boolean {
        if (length > 0) sound.write(block, 0, length)
        return length > 0
    }

    override suspend fun stop(): ByteArray = withContext(Dispatchers.IO) {
        going = false
        reader.join()
        record.stop()
        record.release()
        sound.toByteArray()
    }
}
