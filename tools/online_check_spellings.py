# Run by tools/online_check.py (the build's live check; reports only, never fails the build).
# Songs in many alphabets, typed the way people type them: is each one found, and is there something to play?
#
# Only names are looked up: the real catalogue is searched the way the app searches it, and YouTube's search
# results are matched the way the app matches them. Nothing is played, streamed or downloaded.
import time as _time

from core.online import translit as _T

om = globals().get("om")            # set by online_check.py, which runs this file

# (what is typed, words a result near the top must have in its artist + title, in any spelling; several = any of)
SPELLINGS = [
    # Russian, typed in Latin letters: the catalogue only has the Cyrillic names (the search does the rest)
    ("Lastochka", ["Ленинград Ласточка"]),
    ("Lastochka Leningrad", ["Ленинград Ласточка"]),
    ("Ласточка Ленинград", ["Ленинград Ласточка"]),
    ("ласточка", ["Ленинград Ласточка"]),
    ("Soldatik NITI DILA", ["NITI DILA Солдатик"]),
    ("Солдатик", ["NITI DILA Солдатик"]),
    ("Gruppa krovi Kino", ["Кино Группа крови"]),
    ("Gruppa krovi", ["Кино Группа крови"]),
    ("Zvezda po imeni Solntse", ["Кино Звезда по имени Солнце"]),
    ("Kukushka Gagarina", ["Гагарина Кукушка"]),
    ("Ya soshla s uma", ["t.A.T.u. Я сошла с ума", "tatu ya soshla s uma"]),
    ("Kino Peremen", ["Кино Перемен", "Кино Хочу перемен"]),
    ("Molchat Doma Sudno", ["Molchat Doma Судно"]),
    # Ukrainian
    ("Stefania Kalush", ["KALUSH Stefania"]),
    ("Okean Elzy Obijmy", ["Океан Ельзи Обійми", "Okean Elzy Obijmy"]),
    # Japanese, Korean, Chinese: native and the usual Latin spelling
    ("夜に駆ける", ["YOASOBI 夜に駆ける"]),
    ("Yoru ni Kakeru YOASOBI", ["YOASOBI 夜に駆ける", "YOASOBI Yoru ni Kakeru"]),
    ("Lemon Kenshi Yonezu", ["Kenshi Yonezu Lemon", "米津玄師 Lemon"]),
    ("강남스타일", ["PSY 강남스타일", "PSY Gangnam Style"]),
    ("Gangnam Style", ["PSY Gangnam Style", "PSY 강남스타일"]),
    ("告白氣球", ["周杰倫 告白氣球", "Jay Chou 告白氣球"]),
    # Arabic, Hebrew, Hindi, Thai, Greek, Turkish
    ("تملي معاك", ["Amr Diab Tamally Maak", "عمرو دياب تملي معاك"]),
    ("Tamally Maak Amr Diab", ["Amr Diab Tamally Maak"]),
    ("Tum Hi Ho", ["Arijit Singh Tum Hi Ho"]),
    ("तुम ही हो", ["Arijit Singh Tum Hi Ho", "तुम ही हो"]),
    ("S'agapo Sakis Rouvas", ["Sakis Rouvas S' Agapo"]),
    ("Şımarık Tarkan", ["Tarkan Şımarık"]),
    ("Simarik Tarkan", ["Tarkan Şımarık"]),
    # accents and other Latin alphabets
    ("Derniere danse Indila", ["Indila Dernière danse"]),
    ("Dernière danse", ["Indila Dernière danse"]),
    ("Despacito", ["Luis Fonsi Despacito"]),
    ("99 Luftballons", ["Nena 99 Luftballons"]),
    ("Bella ciao", ["Bella ciao"]),
    ("Chris Zabriskie Divider", ["Chris Zabriskie Divider"]),
]
TOP = 8                                 # "found" means within the first eight results, what fits on a phone screen
# Not a spelling problem: on 16 Dec 2026 the catalogue itself did not list the original under its native name
# (other versions come first). Reported, but not as a warning, so a warning always means something changed.
KNOWN_GAPS = {"강남스타일", "告白氣球"}


def _found(tracks, wanted):
    for i, t in enumerate(tracks[:TOP]):
        if any(_T.has_words(w, t.title, t.artist) for w in wanted):
            return i, t
    return -1, None


def _spellings():
    missing, found, places = [], [], []
    for typed, wanted in SPELLINGS:
        try:
            tracks = om.search(typed, 30)
        except Exception as e:                       # the site refusing this machine is not a spelling problem
            missing.append(f"could not ask for {typed!r}: {type(e).__name__}: {str(e)[:80]}")   # never a "known gap"
            continue
        at, track = _found(tracks, wanted)
        if track is None:
            first = f"{tracks[0].artist} - {tracks[0].title}" if tracks else "nothing"
            missing.append(f"{typed!r} (first result: {first})")
        else:
            found.append((typed, track))
            places.append(at + 1)
        _time.sleep(0.25)                            # well under Deezer's limit
    print(f"Spellings: {len(found)} of {len(SPELLINGS)} found; places {places}")
    for line in missing:
        print(f"Spellings NOT FOUND: {line}")
    known = [m for m in missing if any(m.startswith(repr(g)) for g in KNOWN_GAPS)]
    new = [m for m in missing if m not in known]
    summary = (f"{len(found)} of {len(SPELLINGS)} searches in 12 languages found their song in the first {TOP} "
               f"results ({sum(1 for p in places if p == 1)} in first place)"
               + (f"; {len(known)} known gaps in the catalogue: " + " | ".join(known) if known else ""))
    if new:
        print(f"::warning title=Other spellings: {len(new)} searches no longer find their song::"
              + (" | ".join(new) + " || " + summary)[:900])
    else:
        print(f"::notice title=Other spellings OK::{summary[:900]}")
    return found


def _playable(found):
    """For the songs found: does the app's own matching find something to play on YouTube? (Search results only.)"""
    from core import downloader, streamer
    try:
        e = downloader.engine()
        if e.yt_dlp is None:
            print("::warning title=Other spellings: playable check skipped::yt-dlp isn't installed here")
            return
    except Exception as exc:
        print(f"::warning title=Other spellings: playable check skipped::{type(exc).__name__}: {str(exc)[:200]}")
        return
    seen, ok, bad = set(), 0, []
    for typed, t in found:
        key = (t.artist, t.title)
        if key in seen:
            continue
        seen.add(key)
        if len(seen) > 16:                           # enough to cover every alphabet above without a long build
            break
        try:
            page = streamer._pick_youtube(e, downloader.song_line(t.artist, t.title), int(t.duration_ms / 1000))
        except Exception as exc:
            bad.append(f"{t.artist} - {t.title}: {type(exc).__name__}: {str(exc)[:80]}")
            continue
        if page:
            ok += 1
        else:
            bad.append(f"{t.artist} - {t.title}: no video matched")
    for line in bad:
        print(f"Playable NOT FOUND: {line}")
    total = ok + len(bad)
    if bad:
        print(f"::warning title=Other spellings: {len(bad)} of {total} songs had nothing to play (cloud servers are "
              f"often refused by YouTube)::" + " | ".join(bad)[:900])
    else:
        print(f"::notice title=Other spellings: playable OK::a video was matched for all {total} songs")


_playable(_spellings())
