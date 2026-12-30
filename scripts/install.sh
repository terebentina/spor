#!/usr/bin/env bash
# Spor installer for Linux. Run it from the repo folder:   bash scripts/install.sh
# Safe to run again: it only adds what is missing.
#   --yes          take the default answer to every question (no sudo without asking: system packages are skipped)
#   --no-models    nothing for listening and speaking on this computer: a model server does it (Settings, Models)
#   --autostart    start Spor at login
#   --uninstall    remove the menu entry and the autostart entry (keeps settings, keys and the .venv)
set -u
cd "$(dirname "$0")/.." || exit 1
ROOT=$(pwd)
YES=0; MODELS=1; AUTO=0
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    --no-models) MODELS=0 ;;
    --autostart) AUTO=1 ;;
    --uninstall)
      rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/org.spor.Spor.desktop" \
            "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/org.spor.Spor.desktop"
      echo "Spor removed from the app menu and from login. Settings and keys stay in ~/.config/spor; delete that folder to remove them too."
      exit 0 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option $a"; exit 2 ;;
  esac
done

bold=$(tput bold 2>/dev/null || true); dim=$(tput dim 2>/dev/null || true); off=$(tput sgr0 2>/dev/null || true)
step() { printf '\n%s==> %s%s\n' "$bold" "$1" "$off"; }
ok()   { printf '  \342\234\223 %s\n' "$1"; }
miss() { printf '  \342\234\227 %s\n' "$1"; }
ask()  { # ask "question" default(y/n)
  if [ "$YES" = 1 ]; then [ "$2" = y ]; return; fi
  local d=$([ "$2" = y ] && echo "Y/n" || echo "y/N"); read -r -p "  $1 [$d] " r
  r=${r:-$2}; [[ "$r" =~ ^[Yy] ]]
}

# ---------- 1. system parts ----------
step "Checking this computer"
IMAGE=${SPOR_IMAGE_MARK:-/run/ostree-booted}      # there on Bazzite, Silverblue, Kinoite ...: the system is one image, and packages are not added to it
# The system's own Python first: only that one sees the system's GObject. With Homebrew's in front of it, everything seemed to be missing
choose_python() {
  local p; PY=
  for p in /usr/bin/python3 "$(command -v python3)"; do
    if [ -x "$p" ] && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then PY=$p; return; fi
  done
}
choose_python
if [ -z "$PY" ]; then miss "Python 3.12 or newer"
else ok "Python $("$PY" -c 'import platform; print(platform.python_version())') ($PY)"; fi
[ "${XDG_SESSION_TYPE:-}" = wayland ] && ok "Wayland session" || echo "  ${dim}! not a Wayland session: Spor also works on X11, with fewer tests behind it${off}"
case "${XDG_CURRENT_DESKTOP:-}" in *KDE*) ok "KDE Plasma" ;; *) echo "  ${dim}! not KDE Plasma: on Wayland only KDE Plasma 6 is supported${off}" ;; esac

missing=(); names=()
gi_has() { "$PY" - "$@" <<'EOF' 2>/dev/null
import sys, gi
ns, v = sys.argv[1], sys.argv[2]
gi.require_version(ns, v)
__import__("gi.repository", fromlist=[ns])
EOF
}
check() { # check "label" key test...
  local label=$1 key=$2; shift 2
  if "$@"; then ok "$label"; else miss "$label"; missing+=("$key"); names+=("$label"); fi
}
py_ok() { "$PY" -c "$1" >/dev/null 2>&1; }
check "Python GObject"            gobject   py_ok 'import gi' 
check "GTK 3 (the island)"        gtk3      gi_has Gtk 3.0
check "GTK 4 + libadwaita (windows)" adw    gi_has Adw 1
check "gtk-layer-shell"           layer     gi_has GtkLayerShell 0.1
gi_tray() { gi_has AyatanaAppIndicator3 0.1 || gi_has AppIndicator3 0.1; }
check "tray icon (AppIndicator)"  tray      gi_tray
check "GStreamer PipeWire"        gstpw     py_ok 'import gi, sys; gi.require_version("Gst","1.0"); from gi.repository import Gst; Gst.init(None); sys.exit(Gst.ElementFactory.find("pipewiresrc") is None)' 
check "accessibility (at-spi)"    atspi     gi_has Atspi 2.0
check "screen-share portal (KDE)" portal    test -e /usr/share/xdg-desktop-portal/portals/kde.portal
has() { command -v "$1" >/dev/null 2>&1; }
check "microphone tools (pw-record)" pw     has pw-record
check "ffmpeg"                    ffmpeg    has ffmpeg

offer() { # what brings the missing parts onto this computer
  local pkgs="" cmd="" k all
  if [ -e "$IMAGE" ]; then
    printf -v all '%s, ' "${names[@]}"
    echo; echo "  Missing: ${all%, }."
    echo "  This system comes as one image. These parts belong to the image, so this installer does not add them."
    return
  fi
  declare -A ARCH=( [gobject]=python-gobject [gtk3]=gtk3 [adw]="gtk4 libadwaita" [layer]=gtk-layer-shell [tray]=libayatana-appindicator [gstpw]=gst-plugin-pipewire
                    [atspi]=at-spi2-core [portal]=xdg-desktop-portal-kde [pw]=pipewire [ffmpeg]=ffmpeg [node]="nodejs npm" [python]=python )
  declare -A DEB=( [gobject]=python3-gi [gtk3]=gir1.2-gtk-3.0 [adw]="gir1.2-gtk-4.0 gir1.2-adw-1" [layer]=gir1.2-gtklayershell-0.1 [tray]=gir1.2-ayatanaappindicator3-0.1
                   [gstpw]=gstreamer1.0-pipewire [atspi]="at-spi2-core gir1.2-atspi-2.0" [portal]=xdg-desktop-portal-kde [pw]=pipewire-bin
                   [ffmpeg]=ffmpeg [node]="nodejs npm" [python]=python3 )
  declare -A RPM=( [gobject]=python3-gobject [gtk3]=gtk3 [adw]="gtk4 libadwaita" [layer]=gtk-layer-shell [tray]=libappindicator-gtk3 [gstpw]=pipewire-gstreamer
                   [atspi]=at-spi2-core [portal]=xdg-desktop-portal-kde [pw]=pipewire-utils [ffmpeg]=ffmpeg-free [node]="nodejs npm" [python]=python3 )
  if has pacman; then for k in "${missing[@]}"; do pkgs+=" ${ARCH[$k]}"; done; cmd="sudo pacman -S --needed$pkgs"
  elif has apt-get; then for k in "${missing[@]}"; do pkgs+=" ${DEB[$k]}"; done; cmd="sudo apt-get install -y$pkgs python3-venv"
  elif has dnf; then for k in "${missing[@]}"; do pkgs+=" ${RPM[$k]}"; done; cmd="sudo dnf install -y$pkgs"
  fi
  if [ -n "$cmd" ]; then
    echo; echo "  Missing system parts can be installed with:"; echo "    $cmd"
    if [ "$YES" = 0 ] && ask "Run that now? (asks for your password)" n; then $cmd || echo "  The install failed; Spor may still start with fewer features."
    else echo "  ${dim}Skipped. Run it yourself, then run this installer again.${off}"; fi
  else
    echo "  Install the missing parts with your package manager, then run this installer again."
  fi
}
[ -z "$PY" ] && { missing+=(python); names+=("Python 3.12 or newer"); }
[ ${#missing[@]} -gt 0 ] && offer
[ -z "$PY" ] && choose_python
[ -z "$PY" ] && { echo "Python 3.12 or newer is needed. Stopping."; exit 1; }
if [ -x .venv/bin/python ] && py_ok 'import gi' && ! .venv/bin/python -c 'import gi' >/dev/null 2>&1; then
  echo; miss "The folder .venv was made with another Python, which does not see the system's GObject, so Spor would have no windows."
  echo "  Remove it and run this installer again. Your settings and keys are not in it:"
  if [ -L .venv ]; then echo "    rm -rf '$(readlink -f .venv)' '$ROOT/.venv'"; else echo "    rm -rf '$ROOT/.venv'"; fi
  exit 1
fi

# ---------- 2. Spor itself ----------
step "Installing Spor into .venv"
FAST=$(bash scripts/fast_disk.sh --where)      # this folder is on a slow disk: the packages go into your home folder, with a link here
[ -n "$FAST" ] && echo "  ${dim}This folder is on a slow disk, so the packages go to $FAST.${off}"
if [ -n "$FAST" ] && [ ! -e .venv ]; then mkdir -p "$FAST"; "$PY" -m venv --system-site-packages "$FAST/venv" && ln -s "$FAST/venv" .venv; fi
[ -x .venv/bin/python ] || "$PY" -m venv --system-site-packages .venv || { echo "Could not make .venv$([ -e "$IMAGE" ] || echo " (on Debian/Ubuntu: sudo apt install python3-venv)")"; exit 1; }
if command -v uv >/dev/null; then INST=(uv pip install --python .venv/bin/python -q); else INST=(.venv/bin/python -m pip install -q); fi
venv_has() { .venv/bin/python -c "import $1" >/dev/null 2>&1; }
part() { # part "label" extra module "what is lost without it"
  if "${INST[@]}" -e ".[$2]" 2>/dev/null || venv_has "$3"; then ok "$1"; else miss "$1 cannot be installed here. Without it: no $4"; fi
}
if "${INST[@]}" -e '.[voice,phone,claude,live]' 2>/dev/null; then ok "Python parts"
elif "${INST[@]}" -e .; then      # one part that this Python cannot have (onnxruntime has none for 3.15) must not take the others along
  ok "Spor itself"
  part "onnxruntime" voice onnxruntime "listening on this computer, so no \"Hey Spor\", and no reading of text in pictures"
  part "the phone link" phone segno "control from the phone"
  part "Claude" claude anthropic "Claude models"
  part "live video" live google.genai "--model live"
else echo "pip could not install Spor"; exit 1; fi

# ---------- 3. listening and speaking ----------
step "Listening and speaking"
# prints for example "listening=here speaking=hosted ears=quick": where each job runs, and which listening model it needs on this computer
SPEECH=$(.venv/bin/python -m spor.remote_speech 2>/dev/null) || { SPEECH=; miss "Spor could not read its settings, so nothing is downloaded for this."; }
speech() { [[ " $SPEECH " == *" $1 "* ]]; }
ears=${SPEECH##*ears=}; ears=${ears%% *}
jobs=; size=0; elsewhere=$((1 - MODELS))      # 1: in this run nothing for listening or speaking comes onto this computer
if speech listening=here; then jobs=listening; size=$([ "$ears" = exact ] && echo 646 || echo 131); fi
if speech speaking=here; then jobs="${jobs:+$jobs and }speaking"; size=$((size + 309)); fi
if [ -n "$jobs" ]; then
  if [ "$MODELS" = 1 ] && [ "$YES" = 0 ]; then
    echo "  Where should $jobs run?"
    echo "    1  on this computer (about $size MB, downloaded once)"
    echo "    2  on a model server, for example a Mac of yours. Nothing is downloaded, and you pick the models in Settings, Models."
    speech listening=here && echo "       You then talk with Meta+Shift+Space or your phone: \"Hey Spor\" needs a model on this computer."
    more=1
    while [ "$more" = 1 ]; do
      read -r -p "  1 or 2? [1] " r || more=0
      case "$r" in
        2) elsewhere=1; more=0 ;;
        1|"") more=0 ;;
        *) echo "  Please type 1 or 2." ;;
      esac
    done
  fi
  if [ "$elsewhere" = 1 ]; then
    if SPEECH=$(.venv/bin/python -m spor.remote_speech elsewhere 2>/dev/null); then ok "$jobs: on a model server. Pick the models in Settings, Models"
    else SPEECH=; miss "That could not be saved. Nothing is downloaded; pick the models in Settings, Models."; fi
  fi
fi
speech listening=hosted && ok "listening: a model of your service"
speech speaking=hosted && ok "speaking: a model of your service"
ears=${SPEECH##*ears=}; ears=${ears%% *}
if [ -n "$ears" ] && [ "$elsewhere" = 1 ]; then
  echo "  \"Listen for the name\" is on: the small model that it needs on this computer comes with the next start of Spor."
  echo "  To do without it, switch it off in Settings, Voice."
elif [ -n "$ears" ]; then
  if ! venv_has onnxruntime; then miss "listening on this computer needs onnxruntime, so its model is not downloaded"
  else .venv/bin/python -c 'import sys; from spor.speech import fetch; fetch(sys.argv[1])' "$ears" && ok "listening (NVIDIA Parakeet)" || miss "listening model (will retry on first use)"; fi
fi
if speech speaking=here && [ "$elsewhere" = 0 ]; then
  missing=(); names=()
  check "Node.js + npm (the voice)" node has npm
  [ ${#missing[@]} -gt 0 ] && offer
  if has npm; then
    if [ -d node/node_modules/kokoro-js ]; then ok "voice (kokoro-js) already there"
    else (cd node && npm install --no-audit --no-fund --silent) && ok "voice (kokoro-js)" || miss "voice: npm install failed; Spor will only write"; fi
  fi
  if [ -d node/node_modules/kokoro-js ]; then
    (cd node && timeout 900 node -e 'import("kokoro-js").then(async ({KokoroTTS}) => { await KokoroTTS.from_pretrained("onnx-community/Kokoro-82M-v1.0-ONNX", {dtype: "fp32", device: "cpu"}); })') >/dev/null 2>&1 \
      && ok "speaking (Kokoro)" || miss "speaking model (will retry on first use)"
  fi
fi
[ -n "$FAST" ] && bash scripts/fast_disk.sh    # what was there before, and the voice, which npm puts here

# ---------- 4. the app menu ----------
step "Adding Spor to the app menu"
if [ "$AUTO" = 1 ] || { [ "$YES" = 0 ] && ask "Start Spor when you log in?" n; }; then
  .venv/bin/python -m spor.cli install-app --autostart
else
  .venv/bin/python -m spor.cli install-app
fi
mkdir -p "$HOME/.local/bin" && ln -sf "$ROOT/.venv/bin/spor" "$HOME/.local/bin/spor" 2>/dev/null && ok "command: spor (in ~/.local/bin)"

# ---------- 5. what is left ----------
step "Final check"
.venv/bin/python -m spor.cli doctor 2>/dev/null | sed 's/^/  /' | tail -n 25
echo
echo "${bold}Done.${off} Open ${bold}Spor${off} from the app menu. The first start walks you through the model, microphone and voice."
if [ "$YES" = 0 ] && [ -n "${WAYLAND_DISPLAY:-${DISPLAY:-}}" ] && ask "Open it now?" y; then
  setsid .venv/bin/python -m spor.cli app >/dev/null 2>&1 < /dev/null &
fi
