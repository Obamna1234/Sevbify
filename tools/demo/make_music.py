"""The demo songs: short made-up tunes (generated tones, no one else's music) tagged with the made-up artists,
albums and covers in songs.json / covers/. python tools/demo/make_music.py <out folder>"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GENRES = ["Synth-pop", "Indie", "Electronic", "Pop", "Dream pop", "Chiptune", "Folk", "Synthwave", "Ambient", "Folk"]


def main(out):
    os.makedirs(out, exist_ok=True)
    songs = json.load(open(os.path.join(HERE, "songs.json"), encoding="utf-8"))
    for k, (title, artist, album, i) in enumerate(songs):
        secs = 150 + (k * 37) % 110
        dest = os.path.join(out, f"{artist} - {title}.mp3")
        f1, f2 = 180 + k * 11, (180 + k * 11) * 1.5          # a soft fifth, gently pulsing
        tone = (f"sine=frequency={f1}:duration={secs}[a];sine=frequency={f2:.1f}:duration={secs}[b];"
                f"[a][b]amix=inputs=2,volume=0.6,tremolo=f=2:d=0.4[out]")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex", tone, "-i", os.path.join(HERE, "covers", f"album{i}.jpg"),
                        "-map", "[out]", "-map", "0:v", "-c:a", "libmp3lame", "-b:a", "48k", "-ac", "1", "-c:v", "mjpeg",
                        "-disposition:v", "attached_pic", "-id3v2_version", "3",
                        "-metadata", f"title={title}", "-metadata", f"artist={artist}", "-metadata", f"album={album}",
                        "-metadata", f"track={1 if title == album else 2}", "-metadata", "date=2026",
                        "-metadata", f"genre={GENRES[i]}", dest], check=True)
    print(len(songs), "demo songs in", out)


if __name__ == "__main__":
    main(sys.argv[1])
