"""Playlist ••• → Change source link… on the PC: the playlist takes the new link and is refreshed from it without ever
dropping a song; a link another playlist uses or the playlist's own link is refused; Undo puts the old link back."""
from core.online.models import OnlineTrack

OLD = "https://www.deezer.com/playlist/101"
NEW = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"


def _head(link, titles, origin="deezer", kind="playlist", name="Mix"):
    return {"name": name, "cover_url": "", "owner": "", "truncated": False, "kind": kind, "origin": origin,
            "source_link": link, "tracks": [OnlineTrack(title=t, artist="Someone") for t in titles]}


def _menu_texts(window, pl):
    menu = window.build_playlist_menu(pl) if hasattr(window, "build_playlist_menu") else None
    return [a.text() for a in menu.actions()] if menu else None


def test_the_playlist_takes_the_new_link_keeps_everything_and_gets_the_new_songs(window):
    pl = window._add_imported(_head(OLD, ["A", "B", "C"]), show=False)
    mine = pl.songs[1]
    window._apply_new_source(pl, _head(NEW, ["A", "C", "D", "E"], origin="spotify"))
    assert pl.source_link == NEW and pl.origin == "spotify"
    assert sum(p.source_link == NEW for p in window.playlists) == 1            # still one playlist, no "Mix (2)"
    titles = [s.title for s in pl.songs]
    assert titles == ["A", "C", "D", "E", "B"]                                 # B (not on the new link) is kept, at the end
    assert mine in pl.songs                                                    # the entry you had is the same entry
    window._apply_new_source(pl, _head(NEW, ["A", "C", "D", "E"], origin="spotify"))   # again: nothing changes
    assert [s.title for s in pl.songs] == titles


def test_a_link_another_playlist_uses_or_the_playlists_own_link_changes_nothing(window):
    pl = window._add_imported(_head(OLD, ["A"], name="One"), show=False)
    other = window._add_imported(_head(NEW, ["Z"], origin="spotify", name="Two"), show=False)
    window._apply_new_source(pl, _head(NEW, ["A", "Q"], origin="spotify"))
    assert pl.source_link == OLD and [s.title for s in pl.songs] == ["A"]
    assert other.source_link == NEW and [s.title for s in other.songs] == ["Z"]    # the other one was not touched
    window._apply_new_source(pl, _head(OLD, ["A", "Q"]))
    assert pl.source_link == OLD and [s.title for s in pl.songs] == ["A"]


def test_a_link_that_cannot_be_kept_changes_nothing(window):
    pl = window._add_imported(_head(OLD, ["A"]), show=False)
    for bad in ("", "http://open.spotify.com/playlist/x", "https://open.spotify.com/" + "p" * 600):
        window._apply_new_source(pl, _head(bad, ["A", "Q"]))
        assert pl.source_link == OLD and [s.title for s in pl.songs] == ["A"]


def test_undo_puts_the_old_link_back_and_keeps_the_new_songs(window):
    pl = window._add_imported(_head(OLD, ["A"]), show=False)
    window._apply_new_source(pl, _head(NEW, ["A", "N"], origin="spotify"))
    window.undo_source_link()
    assert pl.source_link == OLD and [s.title for s in pl.songs] == ["A", "N"]
    window.undo_source_link()                                                   # a second Undo does nothing
    assert pl.source_link == OLD


def test_undo_does_not_hand_the_old_link_to_two_playlists(window):
    pl = window._add_imported(_head(OLD, ["A"], name="One"), show=False)
    window._apply_new_source(pl, _head(NEW, ["A"], origin="spotify"))
    taken = window._add_imported(_head(OLD, ["Y"], name="Three"), show=False)   # someone imports the old link meanwhile
    window.undo_source_link()
    assert pl.source_link == NEW and taken.source_link == OLD


def test_the_menu_offers_the_change_only_for_imported_playlists_and_undo_only_right_after(window):
    imported = window._add_imported(_head(OLD, ["A"]), show=False)
    made = window._add_imported(_head(NEW.replace(NEW[-3:], "zzz"), ["A"], name="Made"), show=False)
    assert made is not imported
    made.source_link = ""
    texts = _menu_texts(window, imported)
    if texts is None:
        return
    assert any("Change source link" in t for t in texts) and not any("Undo source link" in t for t in texts)
    assert not any("Change source link" in t for t in _menu_texts(window, made))
    window._apply_new_source(imported, _head(NEW, ["A"], origin="spotify"))
    assert any("Undo source link" in t for t in _menu_texts(window, imported))


def test_undo_puts_the_old_service_badge_back_and_a_failed_change_leaves_everything(window, monkeypatch):
    pl = window._add_imported(_head(OLD, ["A"]), show=False)
    origin = pl.origin
    window._apply_new_source(pl, _head(NEW, ["A", "B"], origin="spotify"))
    assert pl.origin == "spotify"
    window.undo_source_link()
    assert pl.source_link == OLD and pl.origin == origin
    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(window, "_add_imported", boom)
    window._apply_new_source(pl, _head(NEW, ["A", "B"], origin="spotify"))
    assert pl.source_link == OLD and pl.origin == origin and getattr(window, "_source_undo", None) is None


def test_the_same_playlist_written_another_way_is_not_a_new_source(window):
    a = "https://soundcloud.com/some-dj/sets/summer-mix"
    one = window._add_imported(_head(a, ["A"], origin="soundcloud", name="One"), show=False)
    two = window._add_imported(_head(OLD, ["B"], name="Two"), show=False)
    window._apply_new_source(two, _head("https://soundcloud.com/Some-DJ/sets/Summer-Mix", ["B", "C"], origin="soundcloud"))
    assert two.source_link == OLD and one.source_link == a
