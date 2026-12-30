package io.github.terebentina.spor.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.terebentina.spor.core.Connection
import io.github.terebentina.spor.core.LinkView

/** The colours of spor/phone_page.html. */
object Look {
    val background = Color(0xFF0B0B10)
    val card = Color(0xFF15161D)
    val sheet = Color(0xFF17181F)
    val button = Color(0xFF2A2B35)
    val line = Color(0xFF24252F)
    val ink = Color(0xFFECEEF4)
    val soft = Color(0xFFC3C6D2)
    val dim = Color(0xFF8D91A0)
    val you = Color(0xFF26408A)
    val send = Color(0xFF2C4FB0)

    val listening = Color(0xFF4D8CFF)
    val thinking = Color(0xFFE0A83B)
    val acting = Color(0xFF36B36B)
    val waiting = Color(0xFFFF7A45)
    val paused = Color(0xFFC76BFF)
    val blocked = Color(0xFFE6474D)
    val idle = Color(0xFF8A8F99)
}

fun LinkView.accent(): Color = when (connection) {
    is Connection.Connected -> when (state?.state) {
        "listening", "guide" -> Look.listening
        "thinking" -> Look.thinking
        "acting", "checking", "done" -> Look.acting
        "waiting" -> Look.waiting
        "paused" -> Look.paused
        "blocked" -> Look.blocked
        else -> Look.idle
    }
    is Connection.Lost -> Look.blocked
    else -> Look.idle
}

fun LinkView.pulses(): Boolean = when (connection) {
    is Connection.Connected -> state?.state in setOf("listening", "thinking", "acting", "waiting", "checking")
    else -> connection is Connection.Connecting
}

@Composable
fun SporTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = darkColorScheme(
        primary = Look.listening,
        background = Look.background,
        onBackground = Look.ink,
        surface = Look.background,
        onSurface = Look.ink,
        onSurfaceVariant = Look.dim,
        outline = Look.dim,
        error = Color(0xFFFF8A8F),
    ),
    content = content,
)

@Composable
fun Pill(text: String, modifier: Modifier = Modifier, color: Color = Look.card, ink: Color = Look.ink, enabled: Boolean = true, onClick: () -> Unit) = Button(
    onClick = onClick,
    modifier = modifier,
    enabled = enabled,
    shape = RoundedCornerShape(20.dp),
    border = if (color == Look.card) BorderStroke(1.dp, Look.line) else null,
    colors = ButtonDefaults.buttonColors(color, ink, color.copy(alpha = .45f), ink.copy(alpha = .45f)),
    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
) { Text(text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, maxLines = 1) }
