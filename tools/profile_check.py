"""Does a profile link give Sevbify all of its public playlists, with nobody signed in? Run by hand:
Actions → Health check → Run workflow → paste the profile link.

The link is read straight from the run's own request (never from the command line or the environment), is hidden
from the log, and only numbers are printed: how many playlists came back and how many songs each one has. No
profile name, playlist name or song name is written anywhere.
"""
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def safe(exc):
    """An error's text with nothing that could identify a person or a playlist: no links, no long ids."""
    return re.sub(r"https?://\S+|[A-Za-z0-9_-]{16,}", "…", str(exc))[:120]


def apple_page(net, importers, link):
    """What an Apple Music page (an artist's or a person's) shares with nobody signed in: only counts are printed."""
    try:
        html = net.get_text(link, ttl=0)
    except Exception as e:
        print(f"::error title=Apple page::Couldn't open the page: {type(e).__name__}: {safe(e)}")
        return 1
    kinds = {}
    for kind in ("album", "playlist", "song", "music-video", "artist", "curator", "profile"):
        kinds[kind] = len(set(re.findall(r"music\.apple\.com/[a-z]{2}/%s/[^\"\\?&<> ]+" % kind, html)))
    print(f"::notice title=Apple page::Page is {len(html)} characters. Different links on it, by kind: {kinds}. "
          f"Has the page's data block: {'serialized-server-data' in html}")
    for kind in ("album", "playlist"):
        links = sorted(set(re.findall(r"https://music\.apple\.com/[a-z]{2}/%s/[^\"\\?&<> ]+" % kind, html)))[:5]
        read = []
        for a in links:
            try:
                read.append(len(importers.fetch_from_link(net, a, "", False).get("tracks") or []))
            except Exception as e:
                read.append(f"failed: {type(e).__name__}: {safe(e)}")
        print(f"::notice title=Apple page::Songs read from the first {len(links)} {kind}s on the page: {read}")
    return 0


def main():
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            link = str((json.load(f).get("inputs") or {}).get("profile") or "").strip()
    except (KeyError, OSError, ValueError):
        link = ""
    if not link:
        print("No profile link was given: nothing to check.")
        return 0
    for part in set(re.findall(r"[A-Za-z0-9._~%-]{4,}", link)) - {"https", "open", "spotify", "user", "playlist",
                                                                   "music", "apple", "profile", "deezer", "soundcloud"}:
        print(f"::add-mask::{part}")                       # every piece of the link is hidden in this log
    from core import importers
    from core.online.net import NetClient
    net = NetClient(tempfile.mkdtemp())
    if "music.apple.com" in link:
        return apple_page(net, importers, link)
    try:
        found = importers.spotify_profile_playlists(net, link)
    except Exception as e:
        print(f"::error title=Profile::Couldn't list the profile's playlists: {type(e).__name__}: {safe(e)}")
        return 1
    listed = [int(p.get("songs") or 0) for p in found]
    print(f"::notice title=Profile::{len(found)} public playlists came back. Songs in each, as listed: {listed}")
    import time
    read, failed, why = [], 0, []
    for p in found[:40]:
        for attempt in (1, 2):
            try:
                head = importers.fetch_from_link(net, f"https://open.spotify.com/playlist/{p['id']}", "", False)
                read.append(len(head.get("tracks") or []) if attempt == 1 else f"{len(head.get('tracks') or [])} (2nd try)")
                break
            except Exception as e:
                why.append(f"#{len(read) + 1} try {attempt}: {type(e).__name__}: {safe(e)}")
                if attempt == 2:
                    failed += 1
                    read.append("failed")
                    try:                                   # what kind of rows does Spotify's page hold? (kinds only)
                        from collections import Counter
                        html = net.get_text(importers.spotify_embed_url("playlist", p["id"]), ttl=0)
                        m = importers.NEXT_DATA_RE.search(html or "")
                        entity = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
                        rows = entity.get("trackList") or []
                        kinds = Counter(str(r.get("entityType")) for r in rows if isinstance(r, dict))
                        titled = sum(1 for r in rows if isinstance(r, dict) and (r.get("title") or r.get("name")))
                        why.append(f"#{len(read)} page: type={entity.get('type')} rows={len(rows)} kinds={dict(kinds)} "
                                   f"with a title={titled} keys={sorted(rows[0].keys()) if rows else sorted(entity.keys())}")
                        why.append(f"#{len(read)} playable={entity.get('isPlayable')} reason={entity.get('playabilityReason')} "
                                   f"format={entity.get('format')} duration={entity.get('duration')}")
                        token = importers._anonymous_token(net)
                        for name, way in (("web player's way", lambda: importers.fetch_spotify_full(p["id"], token, 0)),
                                          ("public API", lambda: importers.fetch_spotify_rest(net, p["id"], token, 0))):
                            try:
                                got = way()
                                why.append(f"#{len(read)} {name}: {len(got or [])} songs")
                            except Exception as e3:
                                why.append(f"#{len(read)} {name}: {type(e3).__name__}: {safe(e3)}")
                        try:                               # what Spotify's web player is given for it (kinds only)
                            from collections import Counter as C2
                            body = json.dumps({"variables": {"uri": f"spotify:playlist:{p['id']}", "offset": 0, "limit": 100},
                                               "operationName": "fetchPlaylistContents",
                                               "extensions": {"persistedQuery": {"version": 1,
                                                                                 "sha256Hash": importers._playlist_query_id()}}}).encode()
                            data = json.loads(importers._http(importers.PATHFINDER, {
                                "Authorization": "Bearer " + token, "Content-Type": "application/json;charset=UTF-8",
                                "App-Platform": "WebPlayer", "Accept": "application/json"}, body))
                            content = (((data.get("data") or {}).get("playlistV2") or {}).get("content")) or {}
                            items = content.get("items") or []
                            kinds2 = C2(str(((i.get("itemV2") or {}).get("__typename"))) + "/" +
                                        str((((i.get("itemV2") or {}).get("data") or {}).get("__typename"))) for i in items)
                            def shape(v, depth=0):
                                if isinstance(v, dict) and depth < 5:
                                    return {k: shape(x, depth + 1) for k, x in list(v.items())[:25]}
                                if isinstance(v, list):
                                    return [shape(v[0], depth + 1)] if v else []
                                return type(v).__name__
                            if items:
                                why.append(f"#{len(read)} first item shape: {json.dumps(shape(items[0]))[:900]}")
                                uri = str((((items[0].get('itemV2') or {}).get('data') or {}).get('uri')) or '')
                                why.append(f"#{len(read)} uri starts '{uri[:14]}' and has {uri.count(':')} colons")
                            why.append(f"#{len(read)} web player: total={content.get('totalCount')} items={len(items)} "
                                       f"kinds={dict(kinds2)} playlist type={((data.get('data') or {}).get('playlistV2') or {}).get('__typename')}")
                        except Exception as e4:
                            why.append(f"#{len(read)} web player raw: {type(e4).__name__}: {safe(e4)}")
                    except Exception as e2:
                        why.append(f"#{len(read)} page: {type(e2).__name__}: {safe(e2)}")
                else:
                    time.sleep(4)
    if why:
        print("::notice title=Profile import, problems::" + " | ".join(why))
    print(f"::notice title=Profile import::Songs actually read from each playlist (first 100 of each without "
          f"\"Read whole Spotify playlists\"): {read}; {failed} couldn't be read")
    # The same again with "Read whole Spotify playlists" on: every song of every playlist, own files included.
    whole, bad = [], []
    for k, p in enumerate(found[:40], 1):
        try:
            head = importers.fetch_from_link(net, f"https://open.spotify.com/playlist/{p['id']}", "", True)
            whole.append(len(head.get("tracks") or []))
        except Exception as e:
            whole.append("failed")
            bad.append(f"#{k}: {type(e).__name__}: {safe(e)}")
        time.sleep(0.5)
    print(f"::notice title=Profile import, whole playlists::Songs read from each with \"Read whole Spotify playlists\" "
          f"on: {whole}" + (" | " + " | ".join(bad) if bad else ""))
    return 0 if found and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
