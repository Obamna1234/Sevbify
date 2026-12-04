"""Turn a checkout's phone app into the demo build used for pictures and how-to videos (GitHub Actions only, in the
demo-pictures workflow; nothing here is ever committed back or published).

    python tools/demo/patch_phone.py <folder holding sevbify_bridge.py> <git ref the covers are read from>

It copies tools/demo into that folder as the package `sevbify_demo` and makes the bridge give its NetClient the demo
internet (made-up artists, songs, covers and a podcast). Everything else in the app is the real thing.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
target, ref = sys.argv[1], sys.argv[2]
bridge = os.path.join(target, "sevbify_bridge.py")
pkg = os.path.join(target, "sevbify_demo")
shutil.rmtree(pkg, ignore_errors=True)
os.makedirs(pkg)
for name in ("demo_web.py", "albums.json", "songs.json", "preview.mp3"):
    shutil.copy(os.path.join(HERE, name), pkg)
shutil.copytree(os.path.join(HERE, "covers"), os.path.join(pkg, "covers"))
open(os.path.join(pkg, "__init__.py"), "w").close()

with open(bridge, "rb") as f:
    src = f.read().decode("utf-8")
line = '    _state["net"] = NetClient(cache_dir, enabled=lambda: _state["online_on"])'
assert src.count(line) == 1, "the bridge's NetClient line moved: update tools/demo/patch_phone.py"
nl = "\r\n" if "\r\n" in src else "\n"
src = src.replace(line, line + nl + f'    from sevbify_demo import demo_web; demo_web.install(_state["net"], {ref!r})  # DEMO BUILD')
with open(bridge, "wb") as f:
    f.write(src.encode("utf-8"))
print("demo build:", bridge)
