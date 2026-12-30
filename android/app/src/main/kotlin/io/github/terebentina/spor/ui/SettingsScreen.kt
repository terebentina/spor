package io.github.terebentina.spor.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.terebentina.spor.MainViewModel
import io.github.terebentina.spor.core.COMMAND
import io.github.terebentina.spor.core.Connection
import io.github.terebentina.spor.core.NO_CAMERA
import io.github.terebentina.spor.core.SHOW_THE_CODE
import io.github.terebentina.spor.core.fingerprintLines

@Composable
internal fun Page(title: String, content: @Composable ColumnScope.() -> Unit) = Column(
    Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp, vertical = 16.dp),
    Arrangement.spacedBy(14.dp),
    Alignment.CenterHorizontally,
) {
    Column(Modifier.widthIn(max = 560.dp).fillMaxWidth(), Arrangement.spacedBy(14.dp)) {
        Text(title, Modifier.semantics { heading() }, fontSize = 22.sp, fontWeight = FontWeight.Bold)
        content()
    }
}

/** The command stands out, so that it is not read as a part of the sentence. */
@Composable
internal fun Words(text: String) = Text(
    buildAnnotatedString {
        append(text)
        val at = text.indexOf(COMMAND)
        if (at >= 0) addStyle(SpanStyle(Look.ink, fontWeight = FontWeight.Bold), at, at + COMMAND.length)
    },
    color = Look.soft,
    fontSize = 15.sp,
    lineHeight = 21.sp,
)

@Composable
internal fun Buttons(content: @Composable () -> Unit) = FlowRow(Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp, Alignment.End)) { content() }

@Composable
fun SettingsScreen(model: MainViewModel, connection: Connection, onScan: () -> Unit, onAppSettings: () -> Unit) {
    val paired = connection !is Connection.Unpaired
    BackHandler(paired) { model.closeSettings() }
    Page("Settings") {
        Words("$SHOW_THE_CODE. Then scan it.")
        Pill("Scan the code", Modifier.fillMaxWidth(), color = Look.send, onClick = onScan)
        if (model.cameraBlocked) {
            Words(NO_CAMERA)
            Buttons { Pill("Allow it", onClick = onAppSettings) }
        }
        Words("Or paste the link that $COMMAND prints under the code into the first field: it fills both.")
        OutlinedTextField(
            model.address,
            model::typeAddress,
            Modifier.fillMaxWidth(),
            label = { Text("Server address") },
            placeholder = { Text("192.168.1.20:8765") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
        )
        OutlinedTextField(
            model.key,
            { model.key = it },
            Modifier.fillMaxWidth(),
            label = { Text("Pairing key") },
            singleLine = true,
            visualTransformation = if (model.keyShown) VisualTransformation.None else PasswordVisualTransformation(),
            trailingIcon = {
                TextButton({ model.keyShown = !model.keyShown }, Modifier.semantics { contentDescription = if (model.keyShown) "Hide the key" else "Show the key" }) {
                    Text(if (model.keyShown) "Hide" else "Show")
                }
            },
            keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { model.save() }),
        )
        val wrong = model.problem ?: if (model.saved) whatIsWrong(connection) else null
        if (wrong != null) {
            Text(wrong, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, color = MaterialTheme.colorScheme.error, fontSize = 15.sp, lineHeight = 21.sp)
        } else if (model.saved) {
            Words("Connecting…")
        }
        Buttons {
            if (paired) Pill("Close", onClick = model::closeSettings)
            Pill("Save and connect", onClick = model::save)
        }
    }
}

private fun whatIsWrong(connection: Connection): String? = when (connection) {
    is Connection.Lost -> "Not connected. ${connection.reason}"
    is Connection.NotLetIn -> notLetIn(connection)
    else -> null
}

private fun notLetIn(connection: Connection.NotLetIn) = "The computer says: “${connection.reason}”."

@Composable
fun NotLetInScreen(connection: Connection.NotLetIn, onSettings: () -> Unit, onTryAgain: () -> Unit, onScan: () -> Unit) = Page("Not connected") {
    Words(notLetIn(connection))
    Words("If it has a new code, scan that. $SHOW_THE_CODE.")
    Buttons {
        Pill("Try again", onClick = onTryAgain)
        Pill("Settings", onClick = onSettings)
        Pill("Scan the code", color = Look.send, onClick = onScan)
    }
}

@Composable
fun TrustScreen(asked: Connection.AskTrust, address: String, onSettings: () -> Unit, onLookAgain: () -> Unit, onTrust: () -> Unit) = Page("Is this your computer?") {
    Words("${address.removePrefix("https://")} shows this ${if (asked.another) "new " else ""}certificate. Its fingerprint:")
    Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(4.dp)) {
        fingerprintLines(asked.fingerprint).forEach {
            BasicText(
                it,
                style = TextStyle(Look.ink, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold),
                maxLines = 1,
                autoSize = TextAutoSize.StepBased(minFontSize = 6.sp, maxFontSize = 15.sp, stepSize = .25.sp),
            )
        }
    }
    Words("Compare it with the one that $COMMAND prints in a terminal on the computer. The pairing window there shows only the first line.")
    Words("If they differ, do not trust it: restart Spor on the computer, then look again. Nothing has been sent yet, and the pairing key is sent only after you trust it.")
    Buttons {
        Pill("Settings", onClick = onSettings)
        Pill("Look again", onClick = onLookAgain)
        Pill("Trust it", color = Look.acting, ink = Color.White, onClick = onTrust)
    }
}

@Composable
fun OtherCertificateScreen(onSettings: () -> Unit, onLook: () -> Unit, onScan: () -> Unit) = Page("Another certificate") {
    Words("The computer does not show the certificate that this app trusts. Nothing was sent to it.")
    Words("Spor makes a new certificate when the computer's address changes or the old one runs out. Scan its code again, or look at the new fingerprint and compare it before you trust it.")
    Words("If you have just scanned the code, restart Spor on the computer first: until then it still shows its old certificate.")
    Buttons {
        Pill("Settings", onClick = onSettings)
        Pill("Look at it", onClick = onLook)
        Pill("Scan the code", color = Look.send, onClick = onScan)
    }
}
