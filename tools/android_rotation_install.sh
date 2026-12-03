#!/usr/bin/env bash
# On the emulator (build.yml, Android playback job): proof that a key-rotated APK really updates an app that was
# installed with the original key, the way phones get Sevbify updates. Uses the two APKs made by
# android/test-key-rotation.sh with THROWAWAY keys: rotation-old.apk (key A only) and rotation-new.apk (A -> B).
# Fails if Android refuses the update (e.g. INSTALL_FAILED_UPDATE_INCOMPATIBLE).
set -u
dir=${1:-rotation-check}
PKG=com.obamna1234.sevbify
adb wait-for-device
adb uninstall "$PKG" >/dev/null 2>&1 || true
adb install -g "$dir/rotation-old.apk" || { echo "::error title=Key rotation install::the key-A app didn't install"; exit 1; }
if out=$(adb install -r -g "$dir/rotation-new.apk" 2>&1) && echo "$out" | grep -q Success; then
  echo "Key rotation install: the rotated app updated the original-key app on Android $(adb shell getprop ro.build.version.release | tr -d '\r')."
  adb uninstall "$PKG" >/dev/null 2>&1 || true
  exit 0
fi
echo "$out"
echo "::error title=Key rotation install::Android refused the rotated update over the original-key app: $out"
adb uninstall "$PKG" >/dev/null 2>&1 || true
exit 1
