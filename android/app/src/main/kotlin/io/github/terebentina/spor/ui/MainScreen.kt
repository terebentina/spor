package io.github.terebentina.spor.ui

import androidx.activity.compose.LocalActivity
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerId
import androidx.compose.ui.input.pointer.PointerInputScope
import androidx.compose.ui.input.pointer.changedToDown
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import io.github.terebentina.spor.MainViewModel
import io.github.terebentina.spor.core.Connection
import io.github.terebentina.spor.core.LinkView
import io.github.terebentina.spor.core.LogLine
import io.github.terebentina.spor.core.NO_MICROPHONE
import io.github.terebentina.spor.core.Talk
import io.github.terebentina.spor.core.TalkEvent
import io.github.terebentina.spor.core.label
import io.github.terebentina.spor.core.line

@Composable
fun MainScreen(model: MainViewModel, view: LinkView, log: LazyListState, onTalk: (TalkEvent) -> Unit, onAppSettings: () -> Unit) = BoxWithConstraints {
    val beside = maxHeight < 480.dp && maxWidth > 560.dp        // a phone on its side
    val top = @Composable {
        Header(model, view)
        Island(view)
    }
    val dock = @Composable { Dock(model, view, onTalk, onAppSettings) }
    if (beside) {
        Row(Modifier.fillMaxSize()) {
            Story(model, view, log, Modifier.weight(1f).fillMaxHeight())
            Column(Modifier.width(330.dp).fillMaxHeight()) {
                top()
                Box(Modifier.weight(1f))
                dock()
            }
        }
    } else {
        Column(Modifier.fillMaxSize()) {
            top()
            Story(model, view, log, Modifier.weight(1f).fillMaxWidth())
            dock()
        }
    }
}

@Composable
private fun Header(model: MainViewModel, view: LinkView) = Row(
    Modifier.padding(start = 16.dp, end = 6.dp, top = 4.dp),
    Arrangement.spacedBy(8.dp),
    Alignment.CenterVertically,
) {
    val connected = view.connection is Connection.Connected
    Box(
        Modifier.size(8.dp).background(if (connected) Look.acting else Look.blocked, CircleShape)
            .semantics { contentDescription = if (connected) "Connected" else "Not connected" },
    )
    Text("Spor", fontSize = 17.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    Text(if (view.computer.isEmpty()) "" else "· ${view.computer}", Modifier.weight(1f), color = Look.dim, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    val screen = view.settings.screen
    HeaderButton("Screen", on = screen, Modifier.semantics { selected = screen }) { model.link.showScreen(!screen) }
    // A recording that goes on without a finger is ended on this screen.
    HeaderButton("Settings", on = false, enabled = view.talk is Talk.Idle) { model.openSettings() }
}

@Composable
private fun HeaderButton(text: String, on: Boolean, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) = TextButton(
    onClick,
    modifier,
    enabled,
    RoundedCornerShape(8.dp),
    ButtonDefaults.textButtonColors(
        containerColor = if (on) Color(0xFF1D1E27) else Color.Transparent,
        contentColor = if (on) Look.ink else Look.dim,
        disabledContentColor = Look.dim.copy(alpha = .45f),
    ),
    contentPadding = PaddingValues(horizontal = 10.dp),
) { Text(text, fontSize = 13.sp, maxLines = 1) }

@Composable
private fun Island(view: LinkView) {
    val accent by animateColorAsState(view.accent(), tween(400), label = "accent")
    val shape = RoundedCornerShape(22.dp)
    val state = view.state
    val connection = view.connection
    val connected = connection is Connection.Connected && state != null
    Row(
        Modifier
            .padding(start = 14.dp, end = 14.dp, top = 6.dp, bottom = 10.dp)
            .fillMaxWidth()
            .background(Brush.verticalGradient(listOf(Color(0xFF1B1C24), Color(0xFF121319))), shape)
            .border(1.5.dp, accent.copy(alpha = .7f), shape)
            .padding(horizontal = 14.dp, vertical = 12.dp),
        Arrangement.spacedBy(12.dp),
        Alignment.CenterVertically,
    ) {
        Dot(accent, view.pulses())
        Column(Modifier.weight(1f)) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                val label = if (connected) state.label() else if (connection is Connection.Lost) "Not connected" else "Connecting"
                Text(label, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                if (connected && state.recording) Text("● REC", color = Look.blocked, fontSize = 12.sp, fontWeight = FontWeight.Bold)
            }
            val line = if (connected) state.line() else (connection as? Connection.Lost)?.reason.orEmpty()
            if (line.isNotEmpty()) Text(line, color = Look.soft, fontSize = 14.sp, lineHeight = 19.sp, maxLines = 3, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun Dot(color: Color, pulses: Boolean) {
    val size = if (pulses) {
        rememberInfiniteTransition("dot").animateFloat(1f, .62f, infiniteRepeatable(tween(800, easing = FastOutSlowInEasing), RepeatMode.Reverse), "size")
    } else {
        null
    }
    // Read while drawing: read any earlier, it would build the row again for every frame.
    Box(Modifier.size(12.dp).drawBehind { drawCircle(color, this.size.minDimension / 2 * (size?.value ?: 1f)) })
}

/** The live screen, and under it what was said. It is laid out from its end, so that the newest line stays in sight above the keyboard. */
@Composable
private fun Story(model: MainViewModel, view: LinkView, list: LazyListState, modifier: Modifier) {
    val log = view.state?.log.orEmpty()
    val heard = view.state?.takeIf { it.state == "listening" }?.heard.orEmpty()
    // The last line, not the number of lines: the computer keeps 40 of them.
    val last = log.lastOrNull()
    LaunchedEffect(last) {
        if (last == null || last == model.scrolledTo) return@LaunchedEffect
        model.scrolledTo = last
        list.animateScrollToItem(0)
    }
    LazyColumn(
        modifier,
        list,
        PaddingValues(start = 14.dp, end = 14.dp, bottom = 12.dp),
        reverseLayout = true,
        verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.Top),
    ) {
        item("heard") {
            if (heard.isNotEmpty()) Text("“$heard”", Modifier.fillMaxWidth(), color = Look.dim, fontSize = 14.sp, fontStyle = FontStyle.Italic, textAlign = TextAlign.End)
        }
        items(log.asReversed()) { Bubble(it) }
        if (log.isEmpty()) {
            item("empty") {
                Text(
                    "Hold the blue button and say what you need, or type it below.",
                    Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 18.dp),
                    color = Look.dim,
                    fontSize = 14.sp,
                    textAlign = TextAlign.Center,
                )
            }
        }
        item("picture") { model.picture?.let { LiveScreen(it, model::enlarge) } }
    }
}

@Composable
private fun LiveScreen(picture: ImageBitmap, onEnlarge: () -> Unit) {
    val shape = RoundedCornerShape(16.dp)
    Box(Modifier.padding(bottom = 4.dp).fillMaxWidth().clip(shape).background(Look.card).border(1.dp, Look.line, shape).clickable(onClickLabel = "enlarge", onClick = onEnlarge)) {
        Image(picture, "Your computer's screen", Modifier.fillMaxWidth(), contentScale = ContentScale.FillWidth)
        Text(
            "Live screen · tap to enlarge",
            Modifier.padding(start = 10.dp, top = 8.dp).background(Color(0x99000000), RoundedCornerShape(9.dp)).padding(horizontal = 8.dp, vertical = 2.dp),
            color = Color.White,
            fontSize = 11.sp,
        )
    }
}

@Composable
private fun Bubble(line: LogLine) = Box(Modifier.fillMaxWidth(), if (line.who == "you") Alignment.CenterEnd else Alignment.CenterStart) {
    val yours = line.who == "you"
    val shape = RoundedCornerShape(16.dp, 16.dp, if (yours) 5.dp else 16.dp, if (yours) 16.dp else 5.dp)
    Text(
        line.text,
        Modifier
            .fillMaxWidth(.86f)
            .wrapContentWidth(if (yours) Alignment.End else Alignment.Start)
            .background(if (yours) Look.you else Look.card, shape)
            .then(if (yours) Modifier else Modifier.border(1.dp, Look.line, shape))
            .padding(horizontal = 12.dp, vertical = 9.dp),
        fontSize = 15.sp,
        lineHeight = 21.sp,
    )
}

@Composable
private fun Dock(model: MainViewModel, view: LinkView, onTalk: (TalkEvent) -> Unit, onAppSettings: () -> Unit) = Column(
    Modifier.padding(start = 12.dp, end = 12.dp, top = 10.dp, bottom = 12.dp),
    Arrangement.spacedBy(10.dp),
) {
    if (model.microphoneBlocked) {
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            Text(NO_MICROPHONE, Modifier.weight(1f), color = Look.soft, fontSize = 13.sp, lineHeight = 17.sp)
            Pill("Allow it", onClick = onAppSettings)
        }
    }
    val guard = Modifier.pointerInput(model) { onlyTouches(model.link::letsPress) }        // the talk button has its own rule
    TypeRow(model, guard)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        val state = view.state
        Side(guard) { if (state != null && !state.busy && state.can_undo) Pill("Undo", onClick = model.link::undo) }
        TalkButton(view.talk, model.link.loudness, onTalk)
        Side(guard) {
            if (state?.busy == true) {
                Pill(if (view.pausedByUser) "Continue" else "Pause", onClick = model.link::pauseOrContinue)
                Pill("Stop", color = Look.blocked, ink = Color.White, onClick = model.link::stop)
            }
        }
    }
}

/** Keeps a touch that began while [count] said no from everything below, until its end. The other fingers go on. */
private suspend fun PointerInputScope.onlyTouches(count: () -> Boolean) {
    awaitPointerEventScope {
        val ignored = mutableSetOf<PointerId>()
        while (true) {
            for (finger in awaitPointerEvent(PointerEventPass.Initial).changes) {
                if (finger.changedToDown() && !count()) ignored += finger.id
                if (finger.id in ignored) finger.consume()
                if (!finger.pressed) ignored -= finger.id
            }
        }
    }
}

/** Pause above Stop, never beside it: "Continue" is wider, and Stop must not move under a finger. */
@Composable
private fun RowScope.Side(modifier: Modifier, buttons: @Composable () -> Unit) =
    Column(modifier.weight(1f).heightIn(min = 96.dp), Arrangement.Center, Alignment.CenterHorizontally) { buttons() }

@Composable
private fun TypeRow(model: MainViewModel, modifier: Modifier) = Row(
    modifier.fillMaxWidth().background(Look.card, RoundedCornerShape(24.dp)).border(1.dp, Look.line, RoundedCornerShape(24.dp)).padding(start = 14.dp, end = 4.dp),
    verticalAlignment = Alignment.CenterVertically,
) {
    BasicTextField(
        model.draft,
        { model.draft = it },
        Modifier.weight(1f).padding(vertical = 12.dp).semantics { contentDescription = "Task" },
        textStyle = TextStyle(Look.ink, 16.sp),
        singleLine = true,
        cursorBrush = SolidColor(Look.listening),
        keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences, imeAction = ImeAction.Send),
        keyboardActions = KeyboardActions(onSend = { model.sendDraft() }),
        decorationBox = { field ->
            if (model.draft.isEmpty()) Text("Type a task…", color = Look.dim, fontSize = 16.sp)
            field()
        },
    )
    Pill("Send", color = Look.send, ink = Color.White, enabled = model.draft.isNotBlank(), onClick = model::sendDraft)
}

@Composable
fun EnlargedPicture(picture: ImageBitmap, sendRecording: (() -> Unit)?, onClose: () -> Unit) {
    val window = LocalActivity.current?.window
    DisposableEffect(window) {
        val bars = window?.let { WindowCompat.getInsetsController(it, it.decorView) }
        bars?.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        bars?.hide(WindowInsetsCompat.Type.systemBars())
        onDispose { bars?.show(WindowInsetsCompat.Type.systemBars()) }
    }
    Box(Modifier.fillMaxSize().background(Color.Black).clickable(interactionSource = null, indication = null, onClickLabel = "close", onClick = onClose)) {
        Image(picture, "Your computer's screen", Modifier.fillMaxSize(), contentScale = ContentScale.Fit)
        if (sendRecording != null) TapToSend(Modifier.align(Alignment.BottomCenter).safeDrawingPadding().padding(16.dp).widthIn(min = 200.dp), sendRecording)
    }
}
