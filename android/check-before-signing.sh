#!/usr/bin/env bash
# Run by the "Android signing" job BEFORE any key is unlocked, and by every build as a test (no key involved).
# The folder must hold exactly the two apps the build made, and each must be Sevbify at this version:
#   check-before-signing.sh <folder> <version>
# Anything else (another file, another app's package name, another version, a debuggable build) stops the job, so
# the real keys are never put on something that isn't the app that was just built from this commit.
set -euo pipefail
dir=${1:?usage: check-before-signing.sh <folder> <version>}
version=${2:?usage: check-before-signing.sh <folder> <version>}
bt=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
fail() { echo "::error title=Android signing::$1"; exit 1; }
names=$(cd "$dir" && ls -A | sort | tr '\n' ' ')
[ "$names" = "Sevbify-Android.apk Sevbify-CarStereo-32bit.apk " ] || fail "expected exactly the two Sevbify APKs, found: $names"
for apk in "$dir/Sevbify-Android.apk" "$dir/Sevbify-CarStereo-32bit.apk"; do
  [ -f "$apk" ] && [ ! -L "$apk" ] || fail "$apk is not a plain file"
  size=$(stat -c %s "$apk")
  [ "$size" -gt 5000000 ] && [ "$size" -lt 400000000 ] || fail "$apk has an unexpected size ($size bytes)"
  badging=$("$bt/aapt2" dump badging "$apk")
  line=$(printf '%s\n' "$badging" | sed -n 1p)
  case "$line" in
    "package: name='com.obamna1234.sevbify' "*"versionName='$version'"*) ;;
    *) fail "$apk is not Sevbify $version: $line" ;;
  esac
  if printf '%s\n' "$badging" | grep -q "^application-debuggable"; then fail "$apk is a debuggable build"; fi
  echo "$(basename "$apk"): Sevbify $version, $size bytes, sha256 $(sha256sum "$apk" | cut -d' ' -f1)"
done
