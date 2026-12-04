#!/bin/bash
# Runs on the emulator in .github/workflows/demo-pictures.yml: the made-up demo songs in the phone's Music folder,
# the demo build installed fresh, then tools/demo/android_demo.py photographs each step.
set -x
APK=Sevbify-Demo.apk; PKG=com.obamna1234.sevbify; OUT=demo-android
mkdir -p $OUT
adb wait-for-device
for k in $(seq 1 30); do
  adb shell "mkdir -p '/sdcard/Music/Sevbify demo' && touch '/sdcard/Music/Sevbify demo/.probe'" 2>/dev/null && break
  echo "storage not writable yet ($k)"; sleep 4
done
adb shell rm -f "'/sdcard/Music/Sevbify demo/.probe'"
for f in demo-music/*.mp3; do
  for k in 1 2 3 4 5; do adb push "$f" "/sdcard/Music/Sevbify demo/" && break; sleep 5; done
done
adb shell content call --uri content://media/ --method scan_volume --arg external_primary 2>&1 | head -3
for k in $(seq 1 30); do
  N=$(adb shell content query --uri content://media/external/audio/media --projection _display_name 2>/dev/null | grep -c "\.mp3")
  echo "indexed demo songs: $N"; [ "$N" -ge 20 ] && break; sleep 3
done
sleep 20   # let the freshly booted emulator settle
adb install -r -g $APK
adb shell pm grant $PKG android.permission.READ_MEDIA_AUDIO || true
adb shell pm grant $PKG android.permission.POST_NOTIFICATIONS || true
adb shell settings put global window_animation_scale 1
adb shell settings put system screen_off_timeout 1800000
adb logcat -G 16M || true
adb logcat -c
python3 tools/demo/android_demo.py $OUT
adb logcat -d > $OUT/logcat.txt 2>/dev/null || true
grep -E -A25 "FATAL EXCEPTION|python.stderr" $OUT/logcat.txt | head -400 > $OUT/crashes.txt || true
gzip -f $OUT/logcat.txt || true
ls -la $OUT
exit 0
