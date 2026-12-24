"""Playlist order rules: when each song was added, the "Sort by" orders, and the Edit playlist list with Undo and Redo.

The same rules as Android (OrderLogic.kt) and the iPhone (ios/Logic/OrderLogic.swift), with the same tests
(tests/test_playlist_order.py), so the three apps can't drift apart."""

SORTS = ("custom", "added", "title", "artist", "album")
SORT_NAMES = {"custom": "Custom order", "added": "Recently added", "title": "Title", "artist": "Artist", "album": "Album"}


def sort_or_custom(by):
    return by if by in SORTS else "custom"


def stamp(keys, added, now, tracked):
    """When each of these songs was added: known times are kept, songs that have left are dropped, and a song with no
    time gets `now` (tracked: times were already being kept) or 0 (it was there before times were kept)."""
    out = {}
    for k in keys:
        if k not in out:
            v = added.get(k)
            out[k] = max(0, int(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else (int(now) if tracked else 0)
    return out


def order(by, keys, titles, artists, albums, added):
    """The places of the songs in the order to show them. "added": newest first, the later one first on a tie; the
    others: A to Z ignoring capitals, songs that tie stay in their own order."""
    def text(seq, i):
        return (seq[i] if i < len(seq) else "").strip().lower()
    places = list(range(len(keys)))
    by = sort_or_custom(by)
    if by == "added":
        return sorted(places, key=lambda i: (-(added.get(keys[i]) or 0), -i))
    if by == "title":
        return sorted(places, key=lambda i: (text(titles, i), i))
    if by == "artist":
        return sorted(places, key=lambda i: (text(artists, i), text(albums, i), i))
    if by == "album":
        return sorted(places, key=lambda i: (text(albums, i), i))
    return places


class EditList:
    """The list on the Edit playlist screen: every change can be undone and redone; nothing touches the real playlist
    until Save. Items are the songs' places in the playlist as it was when editing began."""

    def __init__(self, count):
        self.items = list(range(max(0, count)))
        self._start = list(self.items)
        self._history, self._undone = [], []

    changed = property(lambda self: self.items != self._start)
    can_undo = property(lambda self: bool(self._history))
    can_redo = property(lambda self: bool(self._undone))

    def _set(self, nxt):
        if nxt == self.items:
            return
        self._history.append(self.items)
        del self._history[:-200]
        self._undone.clear()
        self.items = nxt

    def move(self, src, to):
        if not 0 <= src < len(self.items):
            return
        items = list(self.items)
        it = items.pop(src)
        items.insert(min(max(to, 0), len(items)), it)
        self._set(items)

    def remove(self, at):
        if 0 <= at < len(self.items):
            self._set([x for i, x in enumerate(self.items) if i != at])

    def remove_many(self, rows):
        self._set([x for i, x in enumerate(self.items) if i not in rows])

    def move_many(self, rows, to):
        picked = [x for i, x in enumerate(self.items) if i in rows]
        if not picked:
            return
        before = [x for i, x in enumerate(self.items) if i not in rows and i < to]
        after = [x for i, x in enumerate(self.items) if i not in rows and i >= to]
        self._set(before + picked + after)

    def undo(self):
        if self._history:
            self._undone.append(self.items)
            self.items = self._history.pop()

    def redo(self):
        if self._undone:
            self._history.append(self.items)
            self.items = self._undone.pop()
