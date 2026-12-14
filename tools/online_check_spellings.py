"""Temporary: what the music sites answer for a song typed in another spelling (printed in the build log)."""
import json
import sys
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Sevbify-check"}


def get(url, params):
    full = url + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(full, headers=UA), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def deezer(q, path="/search", **more):
    try:
        d = get("https://api.deezer.com" + path, dict({"q": q, "limit": 8}, **more))
        rows = [f"{(x.get('artist') or {}).get('name', x.get('name', ''))} - {x.get('title', '')} [{x.get('rank', x.get('nb_fan', ''))}]"
                for x in d.get("data", [])]
        print(f"PROBE deezer{path} {more or ''} {q!r}: total={d.get('total')} err={d.get('error')} :: " + " | ".join(rows))
    except Exception as e:
        print(f"PROBE deezer{path} {q!r}: FAILED {type(e).__name__}: {e}")


def itunes(q, country):
    try:
        d = get("https://itunes.apple.com/search", {"term": q, "entity": "song", "limit": 6, "country": country})
        rows = [f"{x.get('artistName')} - {x.get('trackName')}" for x in d.get("results", [])]
        print(f"PROBE itunes {country} {q!r}: {d.get('resultCount')} :: " + " | ".join(rows))
    except Exception as e:
        print(f"PROBE itunes {country} {q!r}: FAILED {type(e).__name__}: {e}")


def mb(q):
    try:
        d = get("https://musicbrainz.org/ws/2/recording", {"query": q, "fmt": "json", "limit": 6})
        rows = [f"{' & '.join(c.get('name', '') for c in x.get('artist-credit', []))} - {x.get('title')} ({x.get('score')})"
                for x in d.get("recordings", [])]
        print(f"PROBE musicbrainz {q!r}: {d.get('count')} :: " + " | ".join(rows))
    except Exception as e:
        print(f"PROBE musicbrainz {q!r}: FAILED {type(e).__name__}: {e}")


def ddg(q):
    try:
        d = get("https://duckduckgo.com/ac/", {"q": q, "type": "list"})
        print(f"PROBE ddg {q!r}: {json.dumps(d, ensure_ascii=False)[:400]}")
    except Exception as e:
        print(f"PROBE ddg {q!r}: FAILED {type(e).__name__}: {e}")


def yt(q, music=False):
    try:
        import yt_dlp
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True, "socket_timeout": 20}
        with yt_dlp.YoutubeDL(opts) as ydl:
            target = ("https://music.youtube.com/search?q=" + urllib.parse.quote(q) + "#songs") if music else f"ytsearch6:{q}"
            info = ydl.extract_info(target, download=False) or {}
        rows = []
        for i, x in enumerate(info.get("entries") or []):
            if i >= 6:
                break
            rows.append(f"{x.get('channel') or x.get('uploader')} :: {x.get('title')} ({x.get('duration')}) keys={sorted(k for k in x if x.get(k))[:14] if i == 0 else ''}")
        print(f"PROBE {'ytmusic' if music else 'youtube'} {q!r}: " + " | ".join(rows))
    except Exception as e:
        print(f"PROBE {'ytmusic' if music else 'youtube'} {q!r}: FAILED {type(e).__name__}: {str(e)[:200]}")


def main():
    for q in ("Lastochka", "Ласточка", "Lastochka Leningrad", "Ласточка Ленинград", "Ласточка Leningrad", "Lastochka Ленинград",
              "ласточка ленинград", 'artist:"Leningrad" track:"Ласточка"', 'artist:"Ленинград" track:"Ласточка"',
              "Soldatik NITI DILA", "Солдатик", "Gruppa krovi Kino", "Группа крови", "Yoru ni Kakeru YOASOBI", "夜に駆ける",
              "Tamally Maak Amr Diab", "تملي معاك", "Bom Yeoreum Gaeul Gyeoul", "봄여름가을겨울", "Tum Hi Ho", "Stefania Kalush",
              "Ya Soshla S Uma", "Kukushka Gagarina", "S'agapo Sakis Rouvas", "Derniere danse", "Despacito"):
        deezer(q)
    for q in ("Leningrad", "Ленинград", "Kino", "YOASOBI", "Amr Diab"):
        deezer(q, "/search/artist")
    deezer("Lastochka Leningrad", strict="on")
    for q in ("Lastochka Leningrad", "Lastochka", "Yoru ni Kakeru", "Tamally Maak", "Gruppa krovi Kino", "Kukushka Gagarina"):
        itunes(q, "us")
    for q in ("Lastochka Leningrad", "Gruppa krovi Kino"):
        itunes(q, "ru")
    for q in ('recording:lastochka AND artist:leningrad', "lastochka leningrad", "yoru ni kakeru yoasobi", "gruppa krovi kino"):
        mb(q)
    for q in ("lastochka leningrad", "lastochka", "yoru ni kakeru", "gruppa krovi kino"):
        ddg(q)
    for q in ("Lastochka Leningrad", "Yoru ni Kakeru YOASOBI", "Tamally Maak Amr Diab"):
        yt(q)
        yt(q, music=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
