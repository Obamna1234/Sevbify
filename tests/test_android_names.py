"""An Android type must not share its name with a function.

Before beta.54 a helper class was named PlaylistRow, like the function that draws a playlist's row in Your Library.
Kotlin then read `PlaylistRow(pl)` in the list as "make one of those helpers": it compiled, drew nothing, and every
playlist outside a folder vanished from Your Library. Only the pictures showed it. This keeps the two apart."""
import re
from pathlib import Path

SOURCES = Path(__file__).resolve().parent.parent / "android" / "app" / "src" / "main" / "java"
# Anywhere in the line (after cutting comments), so "@Composable fun X(", "@Immutable data class X", "inner class X",
# "fun interface X" and "typealias X" are all seen.
TYPE = re.compile(r"\b(?:class|object|interface|typealias)\s+(\w+)")
FUN = re.compile(r"\bfun\s+(?:<[^>]+>\s*)?(?:[\w.<>?, ]+\.)?(\w+)\s*\(")


def names(text):
    types, funs = set(), set()
    for line in text.splitlines():
        line = line.split("//", 1)[0]
        if line.lstrip().startswith(("*", "/*")):
            continue
        types.update(TYPE.findall(line))
        funs.update(FUN.findall(line))
    return types, funs


def test_the_check_sees_a_clash():
    types, funs = names("class PlaylistRow(val pl: Playlist)\n@Composable\nprivate fun PlaylistRow(pl: Playlist, indent: Boolean = false) {\n")
    assert types & funs == {"PlaylistRow"}
    types, funs = names("@Immutable data class Tile(val n: Int)\n    @Composable fun Tile(n: Int) {}\n// class Note\nfun Note() {}\n")
    assert types & funs == {"Tile"}
    types, funs = names("private inner class CarLibrary\nfun interface Picker\ntypealias Done = () -> Unit\n@Synchronized fun seal(x: Int) {}")
    assert types == {"CarLibrary", "Picker", "Done"} and funs == {"seal"}


def test_no_android_type_is_named_like_a_function():
    files = sorted(SOURCES.rglob("*.kt"))
    assert len(files) > 20
    types, funs = set(), set()
    for f in files:
        t, fn = names(f.read_text(encoding="utf-8", errors="replace"))
        types |= t
        funs |= fn
    assert len(types) > 40 and len(funs) > 200
    assert not (types & funs), f"a type and a function share a name: {sorted(types & funs)}"
