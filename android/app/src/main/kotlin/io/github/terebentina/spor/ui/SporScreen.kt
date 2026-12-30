package io.github.terebentina.spor.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import io.github.terebentina.spor.MainViewModel
import io.github.terebentina.spor.core.Connection
import io.github.terebentina.spor.core.Message
import io.github.terebentina.spor.core.TalkEvent
import io.github.terebentina.spor.core.untilTap
import kotlinx.coroutines.delay

private const val MESSAGE_MS = 3_200L

@Composable
fun SporScreen(model: MainViewModel, onTalk: (TalkEvent) -> Unit, onScan: () -> Unit, onAppSettings: () -> Unit) = SporTheme {
    val link = model.link
    val view by link.view.collectAsStateWithLifecycle()
    val picture = model.picture
    val log = rememberLazyListState()
    val width = LocalWindowInfo.current.containerSize.width
    SideEffect { link.width = width }

    val sendRecording = { onTalk(TalkEvent.Down) }.takeIf { view.talk.untilTap }
    CompositionLocalProvider(LocalContentColor provides Look.ink, LocalTextStyle provides TextStyle.Default) {
        Box(Modifier.fillMaxSize().background(Look.background)) {
            // Instead of the page and not over it: what is covered could still be reached by a keyboard or a screen reader.
            if (model.enlarged && picture != null) {
                BackHandler { model.shrink() }
                EnlargedPicture(picture, sendRecording, model::shrink)
            } else Box(Modifier.fillMaxSize().safeDrawingPadding()) {
                val connection = view.connection
                when {
                    model.scanning -> ScanScreen(model.otherCode, model::scanned, model::closeScan)
                    model.settingsOpen || connection is Connection.Unpaired -> SettingsScreen(model, connection, onScan, onAppSettings)
                    connection is Connection.AskTrust -> TrustScreen(connection, view.settings.address, model::openSettings, link::lookAgain, link::trust)
                    connection is Connection.OtherCertificateShown -> OtherCertificateScreen(model::openSettings, link::lookAgain, onScan)
                    connection is Connection.NotLetIn -> NotLetInScreen(connection, model::openSettings, { link.start() }, onScan)
                    else -> MainScreen(model, view, log, onTalk, onAppSettings)
                }
            }
            Notice(view.message, Modifier.align(Alignment.TopCenter), link::messageSeen)
        }
        view.questions.sheet?.let { QuestionSheet(it, sendRecording) { ok -> link.answer(it.question.id, ok) } }
    }
}

@Composable
private fun Notice(message: Message?, modifier: Modifier, onSeen: (Int) -> Unit) {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var last by remember { mutableStateOf("") }
    LaunchedEffect(message?.number) {
        if (message == null) return@LaunchedEffect
        last = message.text
        // Only while someone can see it: "Nothing was sent." is for the user who comes back.
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            delay(MESSAGE_MS)
            onSeen(message.number)
        }
    }
    AnimatedVisibility(message != null, modifier.safeDrawingPadding(), enter = slideInVertically { -2 * it }, exit = slideOutVertically { -2 * it }) {
        Text(
            message?.text ?: last,
            Modifier
                .padding(horizontal = 16.dp, vertical = 14.dp)
                .background(Look.button, RoundedCornerShape(12.dp))
                .padding(horizontal = 14.dp, vertical = 9.dp)
                .semantics { liveRegion = LiveRegionMode.Polite },
            fontSize = 14.sp,
        )
    }
}
