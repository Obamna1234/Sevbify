"""When Python itself crashes during the tests on a Mac (a "Segmentation fault"), say where: the crashed thread's
last steps from macOS's own crash report (library and function names only). Python's own trace only shows the
Python line; this shows what inside Qt, VLC or the system gave way. Run by build.yml after failed tests."""
import glob
import json
import os
import sys
import time


def frames(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    head, _, body = text.partition("\n")
    data = json.loads(body)                                   # .ips: one line of summary, then the report
    images = data.get("usedImages") or []
    thread = next((t for t in data.get("threads") or [] if t.get("triggered")), None)
    if thread is None:
        n = data.get("faultingThread")
        thread = (data.get("threads") or [None])[n] if isinstance(n, int) else None
    out = [f"{os.path.basename(path)}: {(data.get('exception') or {}).get('type', '?')} "
           f"{(data.get('exception') or {}).get('signal', '')} in {data.get('procName', '?')}"]
    for f in ((thread or {}).get("frames") or [])[:28]:
        image = images[f["imageIndex"]] if isinstance(f.get("imageIndex"), int) and f["imageIndex"] < len(images) else {}
        out.append(f"  {image.get('name', '?')}: {f.get('symbol', '?')}")
    return out


def main():
    folder = os.path.expanduser("~/Library/Logs/DiagnosticReports")
    newest = []
    for _ in range(10):                                       # macOS writes the report a few seconds after the crash
        newest = [p for p in glob.glob(os.path.join(folder, "*.ips")) + glob.glob(os.path.join(folder, "*.crash"))
                  if "ython" in os.path.basename(p) and time.time() - os.path.getmtime(p) < 3600]
        if newest:
            break
        time.sleep(3)
    if not newest:
        print("No crash report from Python in the last hour (the tests failed without Python itself crashing).")
        return 0
    for path in sorted(newest, key=os.path.getmtime)[-2:]:
        try:
            lines = frames(path)
        except Exception as e:                                # an old-style or unreadable report: show its start
            lines = [f"{os.path.basename(path)}: couldn't be read as a report ({type(e).__name__})"]
            lines += open(path, encoding="utf-8", errors="replace").read().splitlines()[:40]
        for i in range(0, len(lines), 10):
            print("::warning title=Mac crash report::" + "%0A".join(x.replace("%", "%25")[:300] for x in lines[i:i + 10]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
