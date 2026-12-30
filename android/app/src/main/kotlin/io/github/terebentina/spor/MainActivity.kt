package io.github.terebentina.spor

import android.Manifest
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import io.github.terebentina.spor.core.NO_CAMERA
import io.github.terebentina.spor.core.NO_MICROPHONE
import io.github.terebentina.spor.core.Talk
import io.github.terebentina.spor.core.TalkEvent
import io.github.terebentina.spor.ui.SporScreen
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val model: MainViewModel by viewModels()

    private val askForMicrophone = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (!allowed) {
            model.link.say(NO_MICROPHONE)
            model.microphoneBlocked = !shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO)
        }
    }

    private val askForCamera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (allowed) return@registerForActivityResult model.openScan()
        model.link.say(NO_CAMERA)
        model.cameraBlocked = !shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        setContent { SporScreen(model, onTalk = ::talk, onScan = ::scan, onAppSettings = ::openAppSettings) }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                model.link.view.map { it.talk is Talk.Opening || it.talk is Talk.Recording }.distinctUntilChanged().collect(::whileRecording)
            }
        }
    }

    override fun onStart() {
        super.onStart()
        if (mayRecord()) model.microphoneBlocked = false
        if (maySee()) model.cameraBlocked = false
        model.link.enter()
    }

    override fun onStop() {
        super.onStop()
        if (isChangingConfigurations) return        // it is only turned, and comes back at once
        model.keyShown = false
        model.link.leave()
    }

    private fun mayRecord() = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    private fun maySee() = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    private fun scan() = if (maySee()) model.openScan() else askForCamera.launch(Manifest.permission.CAMERA)

    private fun talk(event: TalkEvent) {
        if (event != TalkEvent.Down || mayRecord()) return model.link.talk(event)
        if (model.link.letsPress()) askForMicrophone.launch(Manifest.permission.RECORD_AUDIO)
    }

    /**
     * Turning the screen would take the touch away from the finger that holds the button, and a screen that goes dark would
     * leave the app: both would throw the recording away.
     */
    private fun whileRecording(on: Boolean) {
        requestedOrientation = if (on) ActivityInfo.SCREEN_ORIENTATION_LOCKED else ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun openAppSettings() =
        startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
}
