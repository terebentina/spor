package io.github.terebentina.spor

import android.app.Application
import android.graphics.BitmapFactory
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.terebentina.spor.core.Connection
import io.github.terebentina.spor.core.LogLine
import io.github.terebentina.spor.core.Talk
import io.github.terebentina.spor.core.pastedLink
import io.github.terebentina.spor.core.untilTap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** What is open and what is typed on the screen. What the app does and knows is in [link], which outlives it. */
class MainViewModel(application: Application) : AndroidViewModel(application) {
    val link = (application as SporApp).link

    var settingsOpen by mutableStateOf(false)
        private set
    var address by mutableStateOf(link.view.value.settings.address)
        private set
    var key by mutableStateOf(link.view.value.settings.key)
    var keyShown by mutableStateOf(false)
    var problem by mutableStateOf<String?>(null)
        private set

    /** Save was pressed and the settings are still open: they show how the connecting goes. */
    var saved by mutableStateOf(false)
        private set
    private var saving: Job? = null
    var scanning by mutableStateOf(false)
        private set
    /** The camera sees a code, but not one of Spor's. */
    var otherCode by mutableStateOf(false)
        private set
    var cameraBlocked by mutableStateOf(false)

    /** The newest picture of the computer's screen, and no other. */
    var picture by mutableStateOf<ImageBitmap?>(null)
        private set
    var enlarged by mutableStateOf(false)
        private set
    /** The log was scrolled to this line: again only for a newer one, not when the screen was turned or the picture closed. */
    var scrolledTo: LogLine? = null
    var draft by mutableStateOf("")
    var microphoneBlocked by mutableStateOf(false)

    init {
        viewModelScope.launch {
            link.picture.collectLatest { jpeg ->
                if (jpeg == null) enlarged = false
                picture = jpeg?.let { withContext(Dispatchers.Default) { BitmapFactory.decodeByteArray(it, 0, it.size)?.asImageBitmap() } }
            }
        }
    }

    fun enlarge() {
        // The finger that holds the talk button would lose it with the page.
        val talk = link.view.value.talk
        if (talk is Talk.Idle || talk.untilTap) enlarged = true
    }

    fun shrink() {
        enlarged = false
    }

    fun openSettings() {
        address = link.view.value.settings.address
        key = link.view.value.settings.key
        closeSettings()
        settingsOpen = true
    }

    fun closeSettings() {
        saving?.cancel()
        saved = false
        problem = null
        keyShown = false
        settingsOpen = false
    }

    fun typeAddress(text: String) {
        val pasted = pastedLink(address, text)
        address = pasted?.address ?: text
        pasted?.key?.let { key = it }
    }

    fun openScan() {
        otherCode = false
        scanning = true
    }

    fun closeScan() {
        scanning = false
    }

    fun scanned(text: String) {
        if (!scanning) return
        otherCode = !link.scanned(text)
        if (otherCode) return
        closeScan()
        address = link.view.value.settings.address
        key = link.view.value.settings.key
        problem = null
        showConnecting()
    }

    fun save() {
        problem = link.save(address, key)
        if (problem == null) showConnecting() else saved = false
    }

    private fun showConnecting() {
        saving?.cancel()
        saved = true
        settingsOpen = true
        saving = viewModelScope.launch {
            link.view.first { it.connection is Connection.Connected || it.connection is Connection.AskTrust || it.connection is Connection.OtherCertificateShown }
            closeSettings()
        }
    }

    fun sendDraft() {
        val text = draft.trim()
        if (text.isEmpty()) return
        draft = ""
        viewModelScope.launch {
            if (!link.task(text)) draft = listOf(text, draft).filter { it.isNotBlank() }.joinToString(" ")
        }
    }
}
