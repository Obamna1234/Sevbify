"""Playback regression tests. Run: python -m pytest tests -v"""
import os
import time
from pathlib import Path

from conftest import VLC_TEST_ARGS, make_wav, wait_until


def test_library_scanned(window):
    assert [s.title for s in window.songs] == ["01 - first", "02 - second", "03 - third"]
    assert all(s.duration > 900 for s in window.songs)


def test_play_song_does_not_block(window, qapp):
    start = time.perf_counter()
    window.play_song(window.songs[0])
    elapsed = time.perf_counter() - start
    assert elapsed < 0.5, f"play_song blocked the UI for {elapsed:.2f}s"
    # The song played and the button showed Pause while it did. The two are noted separately: the silent test
    # song is about a second long and plays faster than real time, so on a slow machine (seen on Mac test
    # machines, where the player's very first start can also take over 8 s) it can start and finish between two
    # looks, and "playing" and "Pause" are then never both true at the same look.
    seen = {"pause": False, "played": False}

    def look():
        seen["pause"] = seen["pause"] or window.play_btn.property("state") == "pause"
        seen["played"] = seen["played"] or window._reached_playing
        return seen["pause"] and seen["played"]
    assert wait_until(qapp, look, timeout=30), seen


def test_track_end_advances_exactly_once(window, qapp):
    window.play_song(window.songs[0], queue=window.songs)
    assert wait_until(qapp, lambda: window.songs[1] in window.pq.recent)
    # Played in order with nothing skipped: first, then second (the silent test
    # audio plays faster than real time, so the third may already have started).
    played = list(reversed(window.pq.recent))
    assert played[:2] == [window.songs[0], window.songs[1]]
    assert "Skipped" not in window.status_label.text()


def test_pause_and_resume(open_window, qapp, tmp_path, data_dir):
    import vlc

    audio = tmp_path / "long"
    audio.mkdir()
    make_wav(audio / "long.wav", 6.0)
    w = open_window(audio_folder=str(audio), data_dir=str(data_dir))
    w.play_song(w.songs[0])
    assert wait_until(qapp, lambda: w.player.get_state() == vlc.State.Playing)
    w.play_pause_song()
    assert wait_until(qapp, lambda: w.player.get_state() == vlc.State.Paused)
    assert w.play_btn.property("state") == "play"
    w.play_pause_song()
    assert wait_until(qapp, lambda: w.player.get_state() == vlc.State.Playing)
    assert w.play_btn.property("state") == "pause"


def test_missing_file_is_skipped_with_message(window, qapp):
    os.remove(window.songs[1].file_path)
    window.play_song(window.songs[1])
    assert wait_until(qapp, lambda: window.current_song is window.songs[2] and window._reached_playing)
    # The message must still be visible after the next song has started.
    assert "Skipped" in window.status_label.text()


def test_corrupt_file_is_skipped_with_message(window, qapp):
    Path(window.songs[0].file_path).write_bytes(b"this is not audio")
    window.play_song(window.songs[0])
    assert wait_until(qapp, lambda: "Skipped" in window.status_label.text())
    # The next song starts and plays. (With the silent test output VLC plays faster than real time, so a
    # 1-second song can finish between two checks; it is then in Recently played and the queue moved on.)
    assert wait_until(qapp, lambda: window.songs[1] in window.pq.recent and window._reached_playing
                      and window.current_song is not window.songs[0])


def test_all_bad_files_stop_instead_of_looping(window, qapp):
    for s in window.songs:
        os.remove(s.file_path)
    start = time.perf_counter()
    window.play_song(window.songs[0])
    assert wait_until(qapp, lambda: "No playable songs" in window.status_label.text(), timeout=5)
    assert time.perf_counter() - start < 5
    assert window.play_btn.property("state") == "play"


def test_playlist_queue_stays_in_playlist(window, qapp):
    from ui.main_window import Playlist

    pl = Playlist("Test")
    pl.add_song(window.songs[2])
    pl.add_song(window.songs[0])
    window.play_playlist(pl)
    assert [s.title for s in window.queue] == ["03 - third", "01 - first"]
    window.next_song()
    assert window.current_song is window.songs[0]
    window.next_song()
    assert window.current_song is window.songs[2]  # wraps within the playlist


def test_finds_music_when_launched_from_another_folder(open_window, tmp_path, data_dir, monkeypatch):
    from core import paths
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    # Paths must not depend on the current working directory.
    assert os.path.isfile(paths.PLACEHOLDER_IMAGE)
    assert os.path.isabs(paths.AUDIO_FOLDER)
    # No audio_folder given: uses the default music folder.
    w = open_window(data_dir=str(data_dir))
    if os.path.isdir(os.path.join(paths.PROJECT_ROOT, "audio")):
        assert len(w.songs) > 0, "bundled audio/ folder not found from another working directory"
    assert not (elsewhere / "album_covers").exists()


def test_volume_and_mute(window):
    window.volume_slider.setValue(30)
    assert window.user_data.volume == 30
    assert window.mute_btn.property("level") == "low"
    window.toggle_mute()
    assert window.user_data.muted and window.mute_btn.property("level") == "muted"
    window.volume_slider.setValue(60)  # moving the slider unmutes
    assert not window.user_data.muted and window.mute_btn.property("level") == "high"


def test_now_playing_highlight_in_library(window, qapp):
    from ui.track_table import GREEN
    window.play_song(window.songs[1])
    row = [s.key for s in window.library_table.songs_in_view()].index(window.songs[1].key)
    assert window.library_table.item(row, 1).foreground().color() == GREEN


def test_a_leftover_end_from_the_previous_song_is_not_a_failed_link(window, qapp, monkeypatch):
    """Windows report: right after a streamed link was handed to VLC, the player still said "Ended" (how the last
    song finished), so the new link was called broken, looked up 3 times and saved to a file first (20+ s)."""
    import vlc
    window.play_song(window.songs[0])
    assert wait_until(qapp, lambda: window._reached_playing)

    class Media:                       # the new song's own state: still opening
        state = vlc.State.Opening
        def get_state(self): return self.state
    media = Media()
    window._opened_media, window._opened_at = media, time.monotonic()
    window._reached_playing, window._track_handled = False, False
    monkeypatch.setattr(window.player, "get_state", lambda: vlc.State.Ended)
    monkeypatch.setattr(window, "_known_length", lambda: 0)       # the new link hasn't said how long it is
    failed = []
    monkeypatch.setattr(window, "_handle_failed_track", lambda why: failed.append(why))
    monkeypatch.setattr(window, "_retry_stream", lambda: failed.append("retry") or True)
    window.update_progress()
    assert failed == [] and not window._track_handled
    media.state = vlc.State.Error      # now the new song itself failed: that is handled
    window.update_progress()
    assert failed == ["retry"]
