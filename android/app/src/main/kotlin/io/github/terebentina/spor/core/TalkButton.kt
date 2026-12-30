package io.github.terebentina.spor.core

const val TAP_MS = 350L

sealed interface Talk {
    data object Idle : Talk

    /** The microphone takes a moment to open. [tap]: the finger is already up again. [off]: called off, nothing will be recorded. */
    data class Opening(val downAt: Long, val tap: Boolean = false, val off: Boolean = false) : Talk

    /** [tap]: it goes on without a finger, until the next one. */
    data class Recording(val downAt: Long, val tap: Boolean) : Talk

    /** The end of a recording is on its way to the computer. No new one until then: its reply would end the pause that the new one needs. */
    data class Closing(val sending: Boolean) : Talk
}

enum class TalkEvent { Down, Up, TouchCancelled, Opened, NotOpened, Full, Left, Delivered }

enum class TalkStep { Nothing, OpenMicrophone, Record, CloseMicrophone, Send, Discard }

fun Talk.after(event: TalkEvent, at: Long): Pair<Talk, TalkStep> = when (this) {
    Talk.Idle -> if (event == TalkEvent.Down) Talk.Opening(at) to TalkStep.OpenMicrophone else stay()

    is Talk.Opening -> when (event) {
        TalkEvent.Opened -> if (off) Talk.Idle to TalkStep.CloseMicrophone else Talk.Recording(downAt, tap) to TalkStep.Record
        TalkEvent.NotOpened -> Talk.Idle to TalkStep.Nothing
        TalkEvent.Up -> (if (tap || off) this else if (at - downAt < TAP_MS) copy(tap = true) else copy(off = true)) to TalkStep.Nothing
        TalkEvent.Down, TalkEvent.TouchCancelled, TalkEvent.Left -> copy(off = true) to TalkStep.Nothing
        else -> stay()
    }

    is Talk.Recording -> when (event) {
        TalkEvent.Down -> if (tap) SENDING else stay()
        TalkEvent.Up -> if (tap) stay() else if (at - downAt < TAP_MS) copy(tap = true) to TalkStep.Nothing else SENDING
        TalkEvent.TouchCancelled -> if (tap) stay() else DISCARDING
        TalkEvent.Left -> DISCARDING
        TalkEvent.Full -> SENDING
        else -> stay()
    }

    is Talk.Closing -> if (event == TalkEvent.Delivered) Talk.Idle to TalkStep.Nothing else stay()
}

private val SENDING = Talk.Closing(sending = true) to TalkStep.Send
private val DISCARDING = Talk.Closing(sending = false) to TalkStep.Discard

private fun Talk.stay() = this to TalkStep.Nothing

/** It records without a finger on the button. */
val Talk.untilTap get() = this is Talk.Recording && tap

fun Talk.label(): String = when (this) {
    is Talk.Recording -> if (tap) "Tap to send" else "Listening"
    is Talk.Closing -> if (sending) "Sending" else "Hold"
    else -> "Hold"
}
