#!/bin/sh
# Builds and runs the self-test for the new iPhone and iPad checks.
# It needs the Swift compiler (Xcode or the Xcode command line tools). Run it from the ios folder:
#     sh SelfTest/run.sh
# It leaves nothing behind except a small test program in the temporary folder.
set -e
cd "$(dirname "$0")/.."
OUT="${TMPDIR:-/tmp}/soundcheck-selftest"
mkdir -p "$OUT"
swiftc -swift-version 5 -O -o "$OUT/selftest" \
  SoundCheck/Models.swift SoundCheck/OSC.swift SoundCheck/Checks.swift SoundCheck/SavedSounds.swift SoundCheck/PinkMaths.swift \
  SelfTest/Expected.swift SelfTest/main.swift
"$OUT/selftest"
