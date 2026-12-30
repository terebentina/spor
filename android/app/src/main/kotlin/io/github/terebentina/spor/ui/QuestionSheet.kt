package io.github.terebentina.spor.ui

import android.os.SystemClock
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import io.github.terebentina.spor.core.Sheet
import io.github.terebentina.spor.core.capital
import kotlinx.coroutines.delay

private val MOVES = setOf(Key.Tab, Key.DirectionLeft, Key.DirectionRight, Key.DirectionUp, Key.DirectionDown)
private val PRESSES = setOf(Key.Enter, Key.NumPadEnter, Key.Spacebar, Key.DirectionCenter)

/**
 * A window of its own, so that nothing under it can be touched or typed into, by keyboard or screen reader either: a typed
 * "yes" would answer the question. Only the two buttons answer it.
 */
@Composable
fun QuestionSheet(sheet: Sheet, sendRecording: (() -> Unit)?, onAnswer: (Boolean) -> Unit) = Dialog(
    onDismissRequest = {},
    DialogProperties(dismissOnBackPress = false, dismissOnClickOutside = false, usePlatformDefaultWidth = false, decorFitsSystemWindows = false),
) {
    var now by remember(sheet.openedAt) { mutableLongStateOf(SystemClock.elapsedRealtime()) }
    LaunchedEffect(sheet.openedAt) {
        while (true) {
            delay(100)
            now = SystemClock.elapsedRealtime()
        }
    }
    // Android puts the focus on the first button. The Enter of someone who was typing on a keyboard must not press it.
    var chosenByKey by remember(sheet.openedAt) { mutableStateOf(false) }
    val ready = sheet.takesAnswers(now)
    val question = sheet.question
    Box(Modifier.fillMaxSize().statusBarsPadding(), Alignment.BottomCenter) {
        val shape = RoundedCornerShape(topStart = 22.dp, topEnd = 22.dp)
        Column(
            Modifier
                .onPreviewKeyEvent {
                    if (it.key in MOVES) chosenByKey = true
                    it.key in PRESSES && !chosenByKey
                }
                .widthIn(max = 640.dp)
                .fillMaxWidth()
                .background(Look.waiting, shape)
                .padding(top = 2.dp)
                .background(Look.sheet, shape)
                .navigationBarsPadding()
                .padding(start = 16.dp, end = 16.dp, top = 18.dp, bottom = 18.dp),
        ) {
            Text("SPOR ASKS", Modifier.clearAndSetSemantics { contentDescription = "Spor asks"; heading() }, color = Look.waiting, fontSize = 13.sp, letterSpacing = .8.sp, fontWeight = FontWeight.Bold)
            val scroll = key(sheet.openedAt) { rememberScrollState() }       // every question opens at its first line
            Column(Modifier.weight(1f, fill = false).fillMaxWidth().heightIn(max = 340.dp).padding(top = 6.dp).verticalScroll(scroll)) {
                val lines = question.text.split("\n")
                Text(lines.first().capital(), color = Look.ink, fontSize = 18.sp, lineHeight = 25.sp, fontWeight = FontWeight.Bold)
                if (lines.size > 1) Text(lines.drop(1).joinToString("\n"), color = Look.ink, fontSize = 16.sp, lineHeight = 22.sp)
            }
            // Nobody should say yes to a part of a question without knowing that there is more of it.
            Text(if (scroll.canScrollForward) "There is more: scroll the text." else "", color = Look.waiting, fontSize = 12.sp)
            Box(Modifier.padding(bottom = 14.dp).fillMaxWidth().height(4.dp).clip(RoundedCornerShape(2.dp)).background(Look.button)) {
                Box(Modifier.fillMaxWidth((sheet.remaining(now) / 1000f / question.seconds.toFloat()).coerceIn(0f, 1f)).height(4.dp).background(Look.waiting))
            }
            if (sendRecording != null) TapToSend(Modifier.fillMaxWidth().padding(bottom = 10.dp), sendRecording)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Choice(question.no ?: "Don't", Look.button, Look.ink, ready, Modifier.weight(1f)) { onAnswer(false) }
                Choice(question.yes ?: "Do it", Look.acting, Color.White, ready, Modifier.weight(1f)) { onAnswer(true) }
            }
        }
    }
}

@Composable
private fun Choice(text: String, color: Color, ink: Color, enabled: Boolean, modifier: Modifier, onClick: () -> Unit) = Button(
    onClick,
    modifier.heightIn(min = 54.dp),
    enabled,
    RoundedCornerShape(14.dp),
    ButtonDefaults.buttonColors(color, ink, color.copy(alpha = .45f), ink.copy(alpha = .45f)),
) { Text(text, fontSize = 17.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center) }

/** Ends a recording that goes on without a finger, where the talk button is covered. */
@Composable
fun TapToSend(modifier: Modifier, onClick: () -> Unit) =
    Choice("Tap to send", Color(0xFFC2272D), Color.White, enabled = true, modifier, onClick)
