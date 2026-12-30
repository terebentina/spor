#!/bin/sh
# The app on a running emulator, against a test server that starts and ends with this command (tests/phone_app_server.py).
# It removes the app from the emulator, so it refuses a real phone.
set -e
cd "$(dirname "$0")"
export ANDROID_SERIAL="${ANDROID_SERIAL:-emulator-5580}"
case "$ANDROID_SERIAL" in
emulator-*) ;;
*) echo "$ANDROID_SERIAL is not an emulator." >&2; exit 1 ;;
esac
"${ANDROID_HOME:?}/platform-tools/adb" uninstall io.github.terebentina.spor >/dev/null 2>&1 || true
exec "${SPOR_PYTHON:-../.venv/bin/python}" -B ../tests/phone_app_server.py \
    ./gradlew connectedDebugAndroidTest "-Pandroid.testInstrumentationRunnerArguments.control={control}" "$@"
