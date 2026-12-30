# Spor for Android

An app for the phone link: hold to talk, answer questions, watch the live screen, type, stop, pause and undo. It talks to the same server
as the phone page (`spor/phone.py`).

How to install and pair it, and what was tested: "The Android app" in [the guide](../docs/GUIDE.md#the-android-app).

## Build

You need JDK 21 and the Android SDK (platform `android-36.1`, build-tools 36.1.0, platform-tools). Gradle comes with the wrapper.

```bash
export JAVA_HOME=/path/to/jdk-21 ANDROID_HOME=~/Android/Sdk
cd android
./gradlew assembleRelease        # app/build/outputs/apk/release/app-release.apk
```

## Test

```bash
./gradlew testDebugUnitTest lintRelease        # uses ../.venv/bin/python, or SPOR_PYTHON (a full path); without one the tests of the link are skipped
./emulator-test.sh                             # needs a running emulator; ANDROID_SERIAL if it is not emulator-5580
```

Both use `tests/phone_app_server.py`: the real phone server on 127.0.0.1 with a fake session, so nothing on your desktop moves.
`emulator-test.sh` starts and stops it, and removes the app from the emulator.

## Where things are

- `core/`: plain Kotlin without Android. `PhoneLink.kt` is the heart: the state loop, questions, talking. `Certificate.kt` decides whom the
  key is sent to, `TalkButton.kt` and `Questions.kt` hold the rules of the button and of a question.
- `ui/`: the screens, in Compose.
- `PhoneMicrophone.kt`, `SporApp.kt`, `MainActivity.kt`: microphone, storage, and when the app is in front.
