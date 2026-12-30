package io.github.terebentina.spor.ui

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.PointerInputScope
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.github.terebentina.spor.R
import io.github.terebentina.spor.core.Talk
import io.github.terebentina.spor.core.TalkEvent
import io.github.terebentina.spor.core.label
import kotlinx.coroutines.flow.StateFlow

private val BLUE = listOf(Color(0xFF3B6CF0), Color(0xFF2346A8))
private val RED = listOf(Color(0xFFFF5A5F), Color(0xFFC2272D))

@Composable
fun TalkButton(talk: Talk, loudness: StateFlow<Float>, onTalk: (TalkEvent) -> Unit) {
    val records = talk is Talk.Recording
    val loud by loudness.collectAsStateWithLifecycle()
    Column(
        Modifier
            .size(78.dp)
            .drawBehind {
                val radius = size.minDimension / 2
                if (records) drawCircle(RED.first().copy(alpha = .27f), radius + (4 + loud * 43).dp.toPx())
                drawCircle(Brush.radialGradient(if (records) RED else BLUE, Offset(size.width / 2, size.height * .35f), radius * 1.3f), radius)
            }
            .pointerInput(onTalk) { holds(onTalk) }
            .clearAndSetSemantics {
                contentDescription = "Hold to talk"
                stateDescription = talk.label()
                role = Role.Button
                // For a screen reader, which can press but not hold: the first press starts, the next one sends.
                onClick("talk") {
                    onTalk(TalkEvent.Down)
                    onTalk(TalkEvent.Up)
                    true
                }
            },
        Arrangement.Center,
        Alignment.CenterHorizontally,
    ) {
        Icon(painterResource(R.drawable.microphone), null, Modifier.size(26.dp), Color.White)
        Text(talk.label(), color = Color.White, fontSize = 13.sp, lineHeight = 14.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
    }
}

/** One finger, from its touch until it is lifted, wherever it slides. Compose marks an up that Android cancelled as consumed. */
private suspend fun PointerInputScope.holds(onTalk: (TalkEvent) -> Unit) = awaitEachGesture {
    val finger = awaitFirstDown().also { it.consume() }
    onTalk(TalkEvent.Down)
    var end = TalkEvent.TouchCancelled
    try {
        while (true) {
            val now = awaitPointerEvent().changes.firstOrNull { it.id == finger.id } ?: break
            if (!now.pressed) {
                if (!now.isConsumed) end = TalkEvent.Up
                break
            }
            now.consume()
        }
    } finally {
        onTalk(end)        // also when the button goes away under the finger
    }
}
