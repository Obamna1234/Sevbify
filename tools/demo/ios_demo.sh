#!/bin/bash
# Runs on a Mac in .github/workflows/demo-pictures.yml, after ios/prepare.sh: makes the iPhone demo build (made-up
# internet), adds the picture-taking UI test (tools/demo/ios) to the Xcode project, puts the made-up songs in the
# app's Files folder and runs the test on the iPhone simulator. Pictures go to ./demo-ios.
set -uo pipefail
SHA=$1
OUT=$PWD/demo-ios
mkdir -p "$OUT"
python3 tools/demo/patch_phone.py ios/app "$SHA"
python3 tools/demo/make_music.py demo-music
cat >> ios/project.yml <<'YML'
  SevbifyDemo:
    type: bundle.ui-testing
    platform: iOS
    sources:
      - path: ../tools/demo/ios
    dependencies:
      - target: Sevbify
    settings:
      base:
        GENERATE_INFOPLIST_FILE: YES
        PRODUCT_BUNDLE_IDENTIFIER: com.obamna1234.sevbify.demopictures
        TEST_TARGET_NAME: Sevbify
        SWIFT_VERSION: "5.0"
        CODE_SIGN_STYLE: Manual
        DEVELOPMENT_TEAM: ""
YML
python3 - <<'PY'
p = "ios/project.yml"
s = open(p).read()
s = s.replace("    run:\n      config: Debug\n", "    run:\n      config: Debug\n    test:\n      config: Debug\n      targets:\n        - SevbifyDemo\n", 1)
# the demo test target must come before "schemes:" (it's a target)
head, tail = s.split("\nschemes:\n", 1)
demo = tail[tail.index("  SevbifyDemo:"):]
tail = tail[:tail.index("  SevbifyDemo:")]
open(p, "w").write(head.rstrip("\n") + "\n" + demo.rstrip("\n") + "\nschemes:\n" + tail)
PY
(cd ios && xcodegen generate)
DEV=$(xcrun simctl list devices available -j | python3 -c "
import json, sys
d = json.load(sys.stdin)['devices']
phones = [x for k, v in d.items() if 'iOS' in k for x in v if x['name'].startswith('iPhone')]
pro = [x for x in phones if 'Pro' in x['name'] and 'Max' not in x['name']]
print((pro or phones)[-1]['udid'])")
echo "Simulator: $DEV"
xcrun simctl boot "$DEV" 2>/dev/null || true
xcrun simctl bootstatus "$DEV" -b >/dev/null
xcrun simctl status_bar "$DEV" override --time "9:41" --batteryState charged --batteryLevel 100 --wifiBars 3 2>/dev/null || true
xcodebuild -project ios/Sevbify.xcodeproj -scheme Sevbify -configuration Debug -sdk iphonesimulator \
  -destination "id=$DEV" -derivedDataPath ios/build CODE_SIGN_IDENTITY=- build-for-testing > "$OUT/build.log" 2>&1 \
  || { grep -E "error:" "$OUT/build.log" | sort -u | head -30; exit 1; }
APP=$(ls -d ios/build/Build/Products/Debug-iphonesimulator/Sevbify.app)
xcrun simctl install "$DEV" "$APP"
DATA=$(xcrun simctl get_app_container "$DEV" com.obamna1234.sevbify data)
mkdir -p "$DATA/Documents"
cp demo-music/*.mp3 "$DATA/Documents/"
ls "$DATA/Documents" | head -30 > "$OUT/songs.txt"
LINKS=$(python3 - <<'PY'
import json, sys
sys.path.insert(0, ".")
from core import share_playlist
songs = json.load(open("tools/demo/songs.json"))
by = {s[0]: s for s in songs}
lists = [("Road Trip", ["Golden Hour Drive", "Summer Static", "Electric Coast", "Coastline", "Afterglow", "Blue Arcade", "Neon Rain", "Level Up"]),
         ("Chill Evenings", ["Low Tide", "Slow Bloom", "Night Garden", "Soft Light", "Moon Garden", "Paper Planes"]),
         ("Focus Flow", ["Polar Signal", "Cold Air", "Paper Satellites", "Static Hearts"])]
out = [share_playlist.playlist_link(n, [{"title": t, "artist": by[t][1], "album": by[t][2]} for t in ts]) for n, ts in lists]
listens = [[s[1], s[0], 1764000000 + i * 600] for i, s in enumerate(songs) for _ in range(1 + i % 3)]
out.append(share_playlist.taste_link(listens, "Sam"))
print("\n".join(out))
PY
)
TEST_RUNNER_DEMO_OUT="$OUT" TEST_RUNNER_DEMO_LINKS="$LINKS" xcodebuild -project ios/Sevbify.xcodeproj -scheme Sevbify \
  -configuration Debug -sdk iphonesimulator -destination "id=$DEV" -derivedDataPath ios/build \
  -resultBundlePath "$OUT/results.xcresult" test-without-building > "$OUT/test.log" 2>&1 || true
tail -40 "$OUT/test.log"
# If the test couldn't write the pictures itself, take them out of the test results.
if ! ls "$OUT"/*.png >/dev/null 2>&1; then
  xcrun xcresulttool export attachments --path "$OUT/results.xcresult" --output-path "$OUT/attachments" 2>&1 | tail -3 || true
fi
rm -rf "$OUT/results.xcresult"
ls -la "$OUT"
exit 0
