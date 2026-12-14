"""An Android type must not share its name with a function.

Before beta.54 a helper class was named PlaylistRow, like the function that draws a playlist's row in Your Library.
Kotlin then read `PlaylistRow(pl)` in the list as "make one of those helpers": it compiled, drew nothing, and every
playlist outside a folder vanished from Your Library. Only the pictures showed it. This keeps the two apart."""
import re
from pathlib import Path

SOURCES = Path(__file__).resolve().parent.parent / "android" / "app" / "src" / "main" / "java"
TYPE = re.compile(r"^\s*(?:(?:private|internal|data|open|sealed|abstract|enum|annotation|value)\s+)*(?:class|object|interface)\s+(\w+)")
FUN = re.compile(r"^\s*(?:(?:private|internal|inline|suspend|override|operator|infix)\s+)*fun\s+(?:<[^>]+>\s*)?(?:[\w.<>?, ]+\.)?(\w+)\s*\(")


def names(text):
    types, funs = set(), set()
    for line in text.splitlines():
        t, f = TYPE.match(line), FUN.match(line)
        if t:
            types.add(t.group(1))
        if f:
            funs.add(f.group(1))
    return types, funs


def test_the_check_sees_a_clash():
    types, funs = names("class PlaylistRow(val pl: Playlist)\n@Composable\nprivate fun PlaylistRow(pl: Playlist, indent: Boolean = false) {\n")
    assert types & funs == {"PlaylistRow"}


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
