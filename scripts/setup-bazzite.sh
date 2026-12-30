#!/usr/bin/env bash
# Sets up Spor on Bazzite / Fedora Kinoite without root and without layering packages.
# PyPI has no onnxruntime wheel for the system Python (3.15), and the system Python is needed for GObject and
# AT-SPI, so Fedora's own signed onnxruntime packages are unpacked into .venv.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -x .venv/bin/python ] || /usr/bin/python3 -m venv --system-site-packages .venv
uv pip install --python .venv/bin/python -q -e '.[phone,claude]' flatbuffers pytest

if ! .venv/bin/python -c 'import onnxruntime' 2>/dev/null; then
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  (cd "$work" && dnf download -q --arch x86_64 python3-onnxruntime onnxruntime)
  rpm -K "$work"/*.rpm
  for package in "$work"/*.rpm; do (cd "$work" && rpm2cpio "$package" | cpio -idm --quiet); done
  site=$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("platlib"))')
  cp -r "$work"/usr/lib64/python3*/site-packages/onnxruntime* "$site"/
  cp -P "$work"/usr/lib64/libonnxruntime*.so* "$site"/onnxruntime/capi/
fi
.venv/bin/python -c 'import onnxruntime, gi, numpy, PIL; print("onnxruntime", onnxruntime.__version__, "ok")'

[ -d node/node_modules/kokoro-js ] || (cd node && npm install --no-audit --no-fund --silent)
