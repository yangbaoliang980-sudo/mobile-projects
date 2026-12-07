#!/bin/bash
# Source-only dependency experiment. This does not produce an installable app.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
mkdir -p reports
if [ "$(uname -s)" != Darwin ]; then
  echo 'BLOCKED: macOS/Xcode required' >&2
  exit 2
fi
xcodebuild -version > reports/xcode.txt
xcrun --sdk iphoneos --show-sdk-version > reports/iphoneos-sdk.txt
xcrun --sdk iphonesimulator --show-sdk-version > reports/simulator-sdk.txt
command -v cargo > reports/cargo-path.txt
command -v rustup > reports/rustup-path.txt
python3 -m venv .venv
.venv/bin/python -m pip install 'anki==26.9.3'
.venv/bin/python engine_probe.py reports/macos-host-engine.json
if [ ! -d anki ]; then
  git clone --filter=blob:none --no-checkout https://github.com/ankitects/anki.git anki
fi
git -C anki checkout --detach 29bb700b951e3f0c0cb69b77c0180fc1fe33e6ba
git -C anki submodule update --init --recursive
git -C anki rev-parse HEAD > reports/anki-commit.txt
cd anki
./ninja pylib 2>&1 | tee ../reports/host-pylib-build.log
DESCRIPTORS_BIN="$(find "$PWD/out" -name anki_descriptors.bin -print -quit)"
test -f "$DESCRIPTORS_BIN"
export DESCRIPTORS_BIN
rustup target add aarch64-apple-ios aarch64-apple-ios-sim
# Probe ABI3 cross compilation independently from embedding Python.framework.
# Errors are retained as evidence; this route is NOT pre-declared supported.
for target in aarch64-apple-ios aarch64-apple-ios-sim; do
  PYO3_NO_PYTHON=1 cargo build -p rsbridge --locked --release --features rustls --target "$target" 2>&1 | tee "../reports/$target-build.log"
  file "target/$target/release/librsbridge.dylib" > "../reports/$target-file.txt"
  shasum -a 256 "target/$target/release/librsbridge.dylib" > "../reports/$target-sha256.txt"
done
printf '%s\n' 'Cross-build only. Python.framework embedding, framework signing, simulator execution and device validation remain required.' > ../reports/NOT-DEVICE-ACCEPTANCE.txt
