"""Songs on a phone are matched to songs imported from a link with the computer's own rule, so a downloaded song
shows its green ↓ in every playlist (beta.50: songs with accents or "- 2011 Remaster" didn't on phones)."""
import json

from core.online.models import local_key, match_key
from test_android_bridge import bridge, call  # noqa: F401


def test_a_file_without_an_artist_tag_is_matched_by_its_name():
    assert local_key("Unknown Artist", "07 - Beyoncé - Halo") == match_key("Beyoncé", "Halo")
    assert local_key("", "Daft Punk - One More Time") == match_key("Daft Punk", "One More Time")
    assert local_key("Queen", "Bohemian Rhapsody - Remastered 2011") == match_key("Queen", "Bohemian Rhapsody")


def test_the_phones_get_the_same_keys_from_the_bridge(bridge):  # noqa: F811
    pairs = [["Beyoncé", "Halo"], ["Unknown Artist", "Daft Punk - One More Time"], ["Queen", "Bohemian Rhapsody - 2011 Remaster"],
             "junk", [1]]
    keys = call(bridge, "match_keys", json.dumps(pairs))
    assert keys[0] == match_key("Beyonce", "Halo") == "beyonce|halo"
    assert keys[1] == match_key("Daft Punk", "One More Time")
    assert keys[2] == match_key("Queen", "Bohemian Rhapsody")
    assert keys[3:] == ["", ""]


def test_very_long_tags_are_matched_quickly():
    """A file tag thousands of characters long (an unclosed "(feat ..." over and over) mustn't stall a scan."""
    import time
    from core.online.models import local_key
    t = time.monotonic()
    local_key("(feat " * 5000, "(mix " * 5000)
    local_key("Unknown artist", "01 - " + "(feat " * 5000 + " - x")
    assert time.monotonic() - t < 0.5
