"""A song typed in another alphabet is found (core/online/translit.py).

The answers below are what Deezer really gave on 15 Dec 2026 (tools/online_check_spellings.py asks it again in every
build): "Lastochka" only finds songs spelled that way, "Lastochka Leningrad" finds nothing, "Ласточка Ленинград"
finds the song. beta.53 showed nothing for the second search where Spotify shows the song first."""
import urllib.parse

import pytest
from online_fixtures import deezer_track

from core.online import translit as T
from core.online.models import OnlineTrack
from core.online.net import NetClient
from core.online.providers import OnlineMusic


def ranked(i, title, artist, rank, artist_id=1):
    d = deezer_track(i, title, artist, artist_id)
    d["rank"] = rank
    return d


LENINGRAD = ranked(1, "Ласточка", "Ленинград", 151325, 7)
ANSWERS = {
    "lastochka": [ranked(10, "Lastochka", "Elena Vaenga", 18461), ranked(11, "Lastochka", "Pesnjary", 27078),
                  ranked(12, "Lastochki", "Mujuice", 68323), ranked(13, "Last Chance", "Ivory", 71382),
                  ranked(14, "Last Chance Train", "Bon Jovi", 92590)],
    "ласточка": [LENINGRAD, ranked(2, "Ласточка", "Борис Гребенщиков", 94039),
                 ranked(3, "Ласточка", "Наташа Королёва", 79901), ranked(4, "Ласточка", "Глум", 39350)],
    "lastochka leningrad": [],
    "ласточка ленинград": [LENINGRAD],
    "ласточка leningrad": [LENINGRAD],
    "lastochka ленинград": [],
    "soldatik niti dila": [],
    "солдатик нити дила": [],
    "солдатик niti dila": [ranked(20, "Солдатик", "NITI DILA", 17986)],
    "gruppa krovi kino": [ranked(30, "Группа крови", "Кино", 564131)],
    "группа крови кино": [ranked(30, "Группа крови", "Кино", 564131), ranked(31, "Группа крови", "Кино", 426004)],
    "hello": [ranked(40, "Hello", "Adele", 900000), ranked(41, "Hello", "Lionel Richie", 700000),
              ranked(42, "Hello Goodbye", "The Beatles", 800000)],
    "yoru ni kakeru": [ranked(50, "夜に駆ける", "YOASOBI", 626624)],
}


class Deezer:
    """Deezer's song search with the real answers above; anything else finds nothing."""

    def __init__(self, broken=()):
        self.asked, self.broken = [], set(broken)

    def __call__(self, url):
        import json
        import urllib.error
        parts = urllib.parse.urlsplit(url)
        assert parts.netloc == "api.deezer.com" and parts.path == "/search", url
        q = urllib.parse.parse_qs(parts.query)["q"][0]
        self.asked.append(q)
        if q.casefold() in self.broken:
            raise urllib.error.HTTPError(url, 500, "error", {}, None)
        data = ANSWERS.get(q.casefold(), [])
        return json.dumps({"data": data, "total": len(data)}).encode()


@pytest.fixture
def music(tmp_path):
    web = Deezer()
    m = OnlineMusic(NetClient(str(tmp_path / "cache"), opener=web))
    m.web = web
    return m


def names(tracks):
    return [f"{t.artist} - {t.title}" for t in tracks]


# --- the owner's two searches ---------------------------------------------------------------------------------------

def test_lastochka_finds_the_cyrillic_song_first_like_spotify(music):
    got = names(music.search("Lastochka", 30))
    assert got[0] == "Ленинград - Ласточка"
    # every song really called that, in either spelling, the best known first; what only looks alike comes after
    assert got[:6] == ["Ленинград - Ласточка", "Борис Гребенщиков - Ласточка", "Наташа Королёва - Ласточка",
                       "Глум - Ласточка", "Pesnjary - Lastochka", "Elena Vaenga - Lastochka"]
    assert got[6:] == ["Mujuice - Lastochki", "Ivory - Last Chance", "Bon Jovi - Last Chance Train"]
    assert music.web.asked == ["Lastochka", "ласточка"]


def test_lastochka_leningrad_finds_the_song(music):
    assert names(music.search("Lastochka Leningrad", 30)) == ["Ленинград - Ласточка"]
    assert music.web.asked == ["Lastochka Leningrad", "ласточка ленинград"]


def test_a_cyrillic_song_by_an_artist_with_a_latin_name(music):
    # "Солдатик" by NITI DILA: neither the search as typed nor all of it in Cyrillic finds it
    assert names(music.search("Soldatik NITI DILA", 30)) == ["NITI DILA - Солдатик"]
    assert music.web.asked[:3] == ["Soldatik NITI DILA", "солдатик нити дила", "солдатик NITI DILA"]
    assert len(music.web.asked) == 3                               # found: no more searches


def test_what_the_catalogue_already_knows_is_not_searched_again_in_pieces(music):
    assert names(music.search("Gruppa krovi Kino", 30)) == ["Кино - Группа крови", "Кино - Группа крови"]
    assert music.web.asked == ["Gruppa krovi Kino", "группа крови кино"]
    assert names(music.search("Yoru ni Kakeru", 30)) == ["YOASOBI - 夜に駆ける"]


def test_an_ordinary_search_is_unchanged(music):
    assert names(music.search("Hello", 30)) == ["Adele - Hello", "Lionel Richie - Hello", "The Beatles - Hello Goodbye"]
    assert names(music.search("Ласточка", 30))[0] == "Ленинград - Ласточка"
    assert music.web.asked == ["Hello", "хелло", "Ласточка"]       # a Cyrillic search has no other spelling to try


def test_nothing_found_stays_nothing_and_stops_asking(music):
    assert music.search("Qwzx Plmk Vbnh", 30) == []
    assert len(music.web.asked) <= 8                               # as typed, whole, and at most six in pieces
    music.web.asked.clear()
    assert music.search("one two three four five", 30) == []
    assert len(music.web.asked) == 2                               # long searches: only the whole one


def test_a_failing_extra_search_never_hides_the_results(tmp_path):
    web = Deezer(broken={"ласточка"})
    m = OnlineMusic(NetClient(str(tmp_path / "cache"), opener=web))
    got = names(m.search("Lastochka", 30))
    assert got[:2] == ["Elena Vaenga - Lastochka", "Pesnjary - Lastochka"] and len(got) == 5


def test_the_phones_get_the_same_search(tmp_path, monkeypatch):
    import json
    import sys
    sys.path.insert(0, "android/app/src/main/python")
    import sevbify_bridge as bridge
    m = OnlineMusic(NetClient(str(tmp_path / "cache"), opener=Deezer()))
    monkeypatch.setitem(bridge._state, "music", m)
    got = json.loads(bridge.search("Lastochka Leningrad", 30))
    assert got["ok"], got.get("trace")
    rows = got["value"]
    assert [r["title"] for r in rows] == ["Ласточка"] and rows[0]["artist"] == "Ленинград"


# --- the spelling rules ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("typed, real", [
    ("Lastochka", "Ласточка"), ("Leningrad", "Ленинград"), ("Soldatik", "Солдатик"), ("Gruppa krovi", "Группа крови"),
    ("Zvezda po imeni Solntse", "Звезда по имени Солнце"), ("Kukushka", "Кукушка"), ("Ya soshla s uma", "Я сошла с ума"),
    ("Vysotskiy", "Высоцкий"), ("krasnaya", "красная"), ("novye", "новые"), ("Rossia", "Россия"), ("Diana", "Диана"),
    ("moy", "мой"), ("ty", "ты"), ("Shchuka", "Щука"), ("Zhizn'", "Жизнь"), ("Yesenin", "Есенин"), ("Fyodor", "Фёдор"),
    ("Katyusha", "Катюша"), ("eto", "это"), ("Elena", "Елена"), ("Centr", "Центр"), ("Vremya", "Время"),
    ("Chayf", "Чайф"), ("Splin", "Сплин"), ("Kino", "Кино"),
])
def test_latin_letters_to_cyrillic(typed, real):
    assert " ".join(T.to_cyrillic(w) for w in typed.split()) == real.casefold()


def test_words_without_latin_letters_are_left_alone():
    assert T.to_cyrillic("Ласточка") == "" and T.to_cyrillic("2023") == "" and T.to_cyrillic("夜に駆ける") == ""
    assert T.variants("Ласточка") == [] and T.variants("夜に駆ける") == [] and T.variants("") == []
    assert T.variants("Kino 1989") == ["кино 1989"]


@pytest.mark.parametrize("a, b", [
    ("Ласточка", "Lastochka"), ("LÁSTOCHKA", "lastochka"), ("Lastotchka", "Ласточка"), ("Kукушка", "Kukushka"),
    ("Группа крови", "Grupa Krovi"), ("красный", "krasny"), ("красный", "krasnyj"), ("красный", "krasnyi"),
    ("Любовь", "Lyubov"), ("Любовь", "Ljubov'"), ("Цой", "Tsoi"), ("Высоцкий", "Vysotsky"), ("Виктор", "Victor"),
    ("Щука", "Schuka"), ("Жизнь", "Zhizn"), ("Хорошо", "Khorosho"), ("Хорошо", "Horosho"), ("Центр", "Centr"),
    ("Фёдор", "Fyodor"), ("Фёдор", "Fedor"), ("Есенин", "Yesenin"), ("Dernière danse", "Derniere Danse"),
    ("Σ'αγαπώ", "S'agapo"), ("Ελλάδα", "Elada"), ("Tamally Maak", "Tamaly Maak"), ("Beyoncé", "BEYONCE"),
])
def test_the_same_words_in_any_spelling(a, b):
    assert T.fold(a) == T.fold(b)


def test_different_words_stay_different():
    assert T.fold("Lastochka") != T.fold("Lastochki") and T.fold("Last Chance") != T.fold("Lastochka")
    assert T.fold("1999") == "1999" and T.fold("100") != T.fold("10")
    assert T.fold("夜に駆ける") == "夜に駆ける" and T.fold("怪物") != T.fold("夜に駆ける")
    assert T.fold("تملي معاك") == "تملي معاك" and T.fold("봄여름가을겨울") == "봄여름가을겨울"


def test_has_words_is_about_whole_words_and_what_you_are_still_typing():
    assert T.has_words("Lastochka Leningrad", "Ласточка", "Ленинград")
    assert T.has_words("leningrad lastochka", "Ласточка (Remix)", "Ленинград")
    assert not T.has_words("Lastochka Leningrad", "Ласточка", "Глум")
    assert not T.has_words("Lastochka", "Last Chance", "Ivory")
    assert T.has_words("Lastochka Len", "Ласточка", "Ленинград")          # the last word isn't finished yet
    assert not T.has_words("Len Lastochka", "Ласточка", "Ленинград")      # only the last one may be unfinished
    assert not T.has_words("", "Ласточка", "Ленинград") and not T.has_words("!!", "x", "y")
    assert T.share_of_words("Lastochka Leningrad", "Episode 201 - One More Freshitravaganza", "") == 0.0
    assert T.share_of_words("Lastochka Leningrad", "Ленинград - Ласточка", "") == 1.0
    assert T.share_of_words("one more time", "One More Time (edit)", "someone") == 1.0


def test_variants_in_pieces():
    assert T.variants("Lastochka Leningrad") == ["ласточка ленинград"]
    assert T.variants("Lastochka Leningrad", mixed=True) == ["ласточка Leningrad", "Lastochka ленинград"]
    three = T.variants("Soldatik NITI DILA", mixed=True)
    assert three[0] == "солдатик NITI DILA" and len(three) == 6 and len(set(three)) == 6
    assert T.variants("Lastochka", mixed=True) == []                       # one word: nothing to mix
    assert T.variants("a b c d", mixed=True) == []                         # four or more: only the whole search
    assert T.variants("x " * 7) == [] and T.variants("y" * 130) == []


def test_merge_keeps_an_ordinary_search_exactly_as_it_was():
    a, b, c = (OnlineTrack(title=t, artist="A", source="deezer", source_id=str(i)) for i, t in enumerate(("One", "Two", "Three")))
    base = [(a, 5), (b, 900), (c, 1)]
    assert T.merge("one", base, [], 25) == [a, b, c]
    assert T.merge("one", base, [(b, 900)], 25) == [a, b, c]                # the other spelling found the same songs
    other = OnlineTrack(title="Что-то другое", artist="Б", source="deezer", source_id="77")
    assert T.merge("one", base, [(other, 10 ** 6)], 25) == [a, b, c]        # doesn't have the words: not shown
    assert T.merge("one", base, [], 2) == [a, b]


def test_soundcloud_results_that_do_not_have_the_words_are_not_songs_for_this_search(monkeypatch):
    """beta.53 listed two podcast episodes under Songs for "Lastochka Leningrad": SoundCloud's own search also
    answers with things that only share a tag or a description."""
    from core import streamer
    entries = [
        {"webpage_url": "https://soundcloud.com/freshcast/episode-201", "title": "Episode 201 - One More Freshitravaganza",
         "uploader": "Freshcast", "duration": 3600},
        {"webpage_url": "https://soundcloud.com/starwarspod/episode-87", "title": "Episode 87 - I Can't Believe It's Not Star Wars",
         "uploader": "A Podcast", "duration": 4000},
        {"webpage_url": "https://soundcloud.com/someone/lastochka", "title": "Ленинград - Ласточка", "uploader": "someone",
         "duration": 195},
        {"webpage_url": "https://soundcloud.com/leningrad/lastochka-live", "title": "Lastochka (live)", "uploader": "Leningrad",
         "duration": 200},
    ]
    monkeypatch.setattr(streamer, "_sc_search", lambda e, q, n: {"entries": entries})
    got = streamer.search_soundcloud("Lastochka Leningrad", 10)
    assert [(t.artist, t.title) for t in got] == [("Ленинград", "Ласточка"), ("Leningrad", "Lastochka (live)")]
    assert streamer.search_soundcloud("freshitravaganza", 10)[0].title == "One More Freshitravaganza"


def test_a_song_found_in_its_own_alphabet_is_not_a_typo():
    from core.online import spelling
    found = [OnlineTrack(title="Ласточка", artist="Ленинград")]
    assert not spelling.looks_wrong("Lastochka Leningrad", found)        # no "Did you mean …?" for it
    assert not spelling.looks_wrong("Lastochka", found)
    assert spelling.looks_wrong("fin vs hustory", [OnlineTrack(title="Something", artist="Else")])
    assert spelling.looks_wrong("Lastochka", [])


def test_a_video_is_matched_to_its_song_in_any_spelling():
    """The catalogue lists some songs in a mixed or Latin spelling ("Kукушка" with a Latin K, "Gruppa krovi"); the
    video is named in Cyrillic. Before, such a song had "no video matched" and couldn't play."""
    import re

    from core import streamer

    class Eng:
        def __init__(self, title, videos):
            self.title, self.videos = title, videos

        def meta_for(self, line):
            return {"title": self.title}

        def search_youtube_candidates(self, line, n):
            return [{"id": f"vid{i:08d}", "title": v, "duration": 200} for i, v in enumerate(self.videos)]

        @staticmethod
        def rank_youtube_results(entries, line, meta):
            return [(1.0, en) for en in entries]

        @staticmethod
        def _words(text):
            return re.findall(r"\w+", (text or "").casefold())

        @staticmethod
        def _split_query(line):
            a, _, t = line.partition(" - ")
            return a, t
    pick = streamer._pick_youtube
    assert pick(Eng("Kукушка", ["Полина Гагарина - Кукушка (OST Битва за Севастополь)"]), "Полина Гагарина - Kукушка", 200)
    assert pick(Eng("Gruppa krovi", ["Кино - Группа крови"]), "Kino - Gruppa krovi", 200)
    assert pick(Eng("Ласточка", ["Leningrad — Lastochka"]), "Ленинград - Ласточка", 200)
    assert pick(Eng("夜に駆ける", ["YOASOBI「夜に駆ける」 Official Music Video"]), "YOASOBI - 夜に駆ける", 200)
    # a different song is still not this song
    assert pick(Eng("Ласточка", ["Ленинград — Рыба"]), "Ленинград - Ласточка", 200) is None
    assert pick(Eng("Hello", ["Adele - Someone Like You"]), "Adele - Hello", 200) is None


# --- found by review before beta.54 ---------------------------------------------------------------------------------

def test_a_search_with_results_never_costs_more_than_two_requests(tmp_path):
    """An album name or a typo has results but none with every word: that must not start six more searches."""
    ANSWERS["beatles abbey road"] = [ranked(60, "Come Together", "The Beatles", 900000),
                                     ranked(61, "Something", "The Beatles", 800000)]
    try:
        web = Deezer()
        m = OnlineMusic(NetClient(str(tmp_path / "cache"), opener=web))
        assert names(m.search("beatles abbey road", 30)) == ["The Beatles - Come Together", "The Beatles - Something"]
        assert len(web.asked) == 2
    finally:
        ANSWERS.pop("beatles abbey road")


def test_soundcloud_filter_is_generous_enough(monkeypatch):
    # an uploader that is a label, names written as one word, and names without spaces between words
    assert T.share_of_words("burial archangel", "Archangel", "Hyperdub") == 0.5
    assert T.share_of_words("ac/dc thunderstruck", "Thunderstruck", "ACDC") == 1.0
    assert T.share_of_words("夜に駆ける", "【ピアノ】夜に駆ける弾いてみた", "someone") == 1.0
    assert T.share_of_words("one", "Someone", "x") == 0.0                 # short words must be whole words
    from core import streamer
    entries = [{"webpage_url": "https://soundcloud.com/hyperdub/archangel", "title": "Archangel", "uploader": "Hyperdub",
                "duration": 240},
               {"webpage_url": "https://soundcloud.com/a/podcast-9", "title": "Episode 9 - Something else", "uploader": "A",
                "duration": 3000}]
    monkeypatch.setattr(streamer, "_sc_search", lambda e, q, n: {"entries": entries})
    assert [t.title for t in streamer.search_soundcloud("burial archangel", 10)] == ["Archangel"]
    # half the words is enough for a song, not for an hour-long episode that shares one of them
    entries[:] = [{"webpage_url": "https://soundcloud.com/a/leningrad-city", "title": "Ленинград: город и люди",
                   "uploader": "A Podcast", "duration": 3300},
                  {"webpage_url": "https://soundcloud.com/b/lastochka", "title": "Lastochka", "uploader": "Someone", "duration": 200},
                  {"webpage_url": "https://soundcloud.com/c/mix", "title": "Lastochka Leningrad live set", "uploader": "C",
                   "duration": 4000}]
    assert [t.title for t in streamer.search_soundcloud("Lastochka Leningrad", 10)] == ["Lastochka", "Lastochka Leningrad live set"]
    assert T.share_of_words("rain", "Brain training", "x") == 0.0         # a Latin word must be a whole word


def test_words_are_whole_in_every_alphabet():
    assert T.words("तुम ही हो") == ["तुम", "ही", "हो"]                         # Hindi vowel signs stay in their word
    assert T.words("สวัสดี ครับ") == ["สวัสดี", "ครับ"]
    assert T.fold("تَمَلِّي مَعَاك") == T.fold("تملي معاك")                      # Arabic with and without vowel marks
    assert T.fold("שָׁלוֹם") == T.fold("שלום")
    assert T.has_words("तुम ही हो", "तुम ही हो (From \"Aashiqui 2\")", "Arijit Singh")
    assert not T.has_words("तुम ही हो", "तुम से ही", "Mohit Chauhan")
