package io.github.terebentina.spor.ui

import android.util.Size
import androidx.activity.compose.BackHandler
import androidx.camera.compose.CameraXViewfinder
import androidx.camera.core.CameraSelector
import androidx.camera.core.CameraState
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.InitializationException
import androidx.camera.core.Preview
import androidx.camera.core.SurfaceRequest
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.lifecycle.awaitInstance
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.LiveData
import androidx.lifecycle.Observer
import androidx.lifecycle.compose.LocalLifecycleOwner
import io.github.terebentina.spor.core.SHOW_THE_CODE
import io.github.terebentina.spor.core.readCode
import kotlinx.coroutines.channels.Channel
import java.util.concurrent.Executors

/** Fine enough for the small squares of a code in a terminal, seen from an arm's length. */
private val FINE = ResolutionSelector.Builder()
    .setResolutionStrategy(ResolutionStrategy(Size(1280, 720), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER))
    .build()

@Composable
fun ScanScreen(otherCode: Boolean, onCode: (String) -> Unit, onClose: () -> Unit) {
    BackHandler(onBack = onClose)
    var broken by remember { mutableStateOf(false) }
    Page("Scan the code") {
        Words("$SHOW_THE_CODE. Then point the camera at it.")
        // Never so high that the buttons are pushed off a phone that lies on its side.
        val half = with(LocalDensity.current) { LocalWindowInfo.current.containerSize.height.toDp() / 2 }
        Camera(
            Modifier.align(Alignment.CenterHorizontally).heightIn(max = half).aspectRatio(1f).clip(RoundedCornerShape(16.dp)).background(Look.card),
            onCode,
        ) { broken = it }
        val wrong = when {
            broken -> "The camera cannot be used now. Close other apps that use it, or enter the address and the key in Settings."
            otherCode -> "This is not Spor's pairing code."
            else -> null
        }
        Box(Modifier.semantics { liveRegion = LiveRegionMode.Polite }) { if (wrong != null) Words(wrong) }
        Buttons { Pill("Cancel", onClick = onClose) }
    }
}

@Composable
private fun Camera(modifier: Modifier, onCode: (String) -> Unit, onBroken: (Boolean) -> Unit) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val found by rememberUpdatedState(onCode)
    var surface by remember { mutableStateOf<SurfaceRequest?>(null) }
    LaunchedEffect(owner) {
        val codes = Channel<String>(Channel.CONFLATED)
        val thread = Executors.newSingleThreadExecutor()
        val preview = Preview.Builder().build().apply { setSurfaceProvider { surface = it } }
        val reading = ImageAnalysis.Builder().setResolutionSelector(FINE).build().apply {
            setAnalyzer(thread) { picture -> picture.use(::codeIn)?.let(codes::trySend) }
        }
        val watcher = Observer<CameraState> { onBroken(it.error != null) }        // another app has the camera, or it is switched off
        var cameras: ProcessCameraProvider? = null
        var state: LiveData<CameraState>? = null
        try {
            cameras = ProcessCameraProvider.awaitInstance(context)
            val back = CameraSelector.DEFAULT_BACK_CAMERA
            val which = if (cameras.hasCamera(back)) back else CameraSelector.DEFAULT_FRONT_CAMERA
            state = cameras.bindToLifecycle(owner, which, preview, reading).cameraInfo.cameraState.also { it.observe(owner, watcher) }
            for (code in codes) found(code)
        } catch (_: InitializationException) {
            onBroken(true)
        } catch (_: IllegalArgumentException) {        // no camera that can do this
            onBroken(true)
        } finally {
            state?.removeObserver(watcher)
            cameras?.unbind(preview, reading)
            thread.shutdown()
        }
    }
    Box(modifier.semantics { contentDescription = "What the camera sees" }) {
        surface?.let { CameraXViewfinder(it, Modifier.fillMaxSize()) }
    }
}

private fun codeIn(picture: ImageProxy): String? {
    val light = picture.planes[0]
    val bytes = ByteArray(light.buffer.remaining()).also(light.buffer::get)
    return readCode(bytes, light.rowStride, picture.width, picture.height)
}
