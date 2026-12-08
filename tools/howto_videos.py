"""Publish the "How to use Sevbify" videos for download-on-first-use (ui/feature_tour.py).

    python3 tools/howto_videos.py <folder with howto_windows.mp4, howto_macos.mp4, howto_linux.mp4> <commit>

Writes ui/tour/howto.json: for each system the video's address on the `howto-videos` branch (at that exact commit,
so the address never changes underneath an installed app), its size and SHA-256. The app only plays a downloaded
video whose size and SHA-256 match. Push the videos to `howto-videos` first, then run this with that commit."""
import hashlib
import json
import os
import sys

REPO = "https://raw.githubusercontent.com/Obamna1234/Sevbify/"


def main(folder, commit):
    out = {}
    for system in ("windows", "macos", "linux"):
        path = os.path.join(folder, f"howto_{system}.mp4")
        data = open(path, "rb").read()
        out[system] = {"url": f"{REPO}{commit}/howto_{system}.mp4", "bytes": len(data),
                       "sha256": hashlib.sha256(data).hexdigest()}
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "tour", "howto.json")
    with open(here, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    print("wrote", here)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
