package io.github.terebentina.spor

import android.app.Application
import android.content.Context
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import androidx.core.content.edit
import io.github.terebentina.spor.core.PhoneLink
import io.github.terebentina.spor.core.Settings
import io.github.terebentina.spor.core.Store
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

class SporApp : Application() {
    lateinit var link: PhoneLink
        private set

    override fun onCreate() {
        super.onCreate()
        link = PhoneLink(
            scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate),
            store = Preferences(this),
            microphone = PhoneMicrophone,
            clock = SystemClock::elapsedRealtime,
            buzz = { getSystemService(Vibrator::class.java).vibrate(VibrationEffect.createWaveform(longArrayOf(0, 120, 80, 120), -1)) },
        )
    }
}

private class Preferences(context: Context) : Store {
    private val file = context.getSharedPreferences("link", Context.MODE_PRIVATE)

    override fun load() = Settings(
        address = file.getString("address", "").orEmpty(),
        key = file.getString("key", "").orEmpty(),
        certificate = file.getString("certificate", "").orEmpty(),
        screen = file.getBoolean("screen", true),
    )

    override fun save(settings: Settings) = file.edit {
        putString("address", settings.address)
        putString("key", settings.key)
        putString("certificate", settings.certificate)
        putBoolean("screen", settings.screen)
    }
}
