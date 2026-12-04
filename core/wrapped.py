"""Your listening stats ("Wrapped"), worked out on your device from your own play history. Nothing is sent anywhere.

listens: [[artist, title, unix_time], ...] (what Sevbify records as you play; nothing during a private session and
nothing you excluded from your taste profile). durations: optional {(artist, title) key: ms} for minutes; songs
without a known length count as 3.5 minutes (the average song).
"""
import re
import time
from collections import Counter

AVERAGE_MS = 210_000
PERIODS = {"4 weeks": 28 * 86400, "6 months": 182 * 86400, "This year": None, "All time": 0}


def _key(artist, title):
    return " ".join(re.findall(r"\w+", (artist or "").casefold())) + "|" + " ".join(re.findall(r"\w+", (title or "").casefold()))


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


def _streak(days):
    """The most days in a row with something played."""
    import datetime
    ords = sorted({datetime.date(y, 1, 1).toordinal() + d - 1 for y, d in days})
    best = run = 0
    for i, o in enumerate(ords):
        run = run + 1 if i and o == ords[i - 1] + 1 else 1
        best = max(best, run)
    return best


def _since(period, now):
    span = PERIODS.get(period, 0)
    if span is None:                                   # this calendar year
        t = time.localtime(now)
        return time.mktime((t.tm_year, 1, 1, 0, 0, 0, 0, 0, -1))
    return now - span if span else 0


def stats(listens, period="This year", durations=None, now=None):
    now = now or time.time()
    since = _since(period, now)
    rows = [r for r in listens if isinstance(r, (list, tuple)) and len(r) >= 3 and isinstance(r[2], (int, float))
            and since <= r[2] <= now + 60]
    durations = durations or {}
    songs, artists, names = Counter(), Counter(), {}
    ms, days, hours, months = 0, set(), Counter(), Counter()
    for artist, title, at in ((str(r[0]), str(r[1]), r[2]) for r in rows):
        k = _key(artist, title)
        songs[k] += 1
        names.setdefault(k, (artist, title))
        if artist and artist != "Unknown Artist":
            artists[artist] += 1
        ms += int(durations.get(k) or AVERAGE_MS)
        lt = time.localtime(at)
        days.add((lt.tm_year, lt.tm_yday))
        hours[lt.tm_hour] += 1
        months[(lt.tm_year, lt.tm_mon)] += int(durations.get(k) or AVERAGE_MS)
    top_hour = hours.most_common(1)[0][0] if hours else None
    return {
        "period": period,
        "plays": len(rows),
        "minutes": ms // 60_000,
        "days": len(days),
        "songs": len(songs),
        "artists": len(artists),
        "top_artists": [{"artist": a, "plays": n} for a, n in artists.most_common(5)],
        "top_songs": [{"artist": names[k][0], "title": names[k][1], "plays": n} for k, n in songs.most_common(5)],
        "top_50": [{"artist": names[k][0], "title": names[k][1]} for k, _n in songs.most_common(50)],
        "top_share": round(100 * artists.most_common(1)[0][1] / len(rows)) if artists and rows else 0,
        "top_month": (MONTHS[months.most_common(1)[0][0][1] - 1] if len(months) > 1 else ""),
        "streak": _streak(days),
        "time_of_day": (None if top_hour is None else
                        "morning" if 5 <= top_hour < 12 else "afternoon" if top_hour < 17 else
                        "evening" if top_hour < 22 else "late night"),
    }


# --- the story: Wrapped as full-screen cards, one idea each (drawn the same way on the computer and the phones) ----
# Each card: {"kind": "intro" | "big" | "list" | "summary", "bg", "fg", "accent", "kicker", "big", "title", "lines",
# "items": [{"title", "sub"}]}. Colours are #rrggbb.
PALETTE = {
    "intro": ("#1ed760", "#000000", "#000000"),
    "minutes": ("#4b2bd6", "#ffffff", "#c4f04d"),
    "artist": ("#ff5a36", "#1a0500", "#ffffff"),
    "artists": ("#121212", "#ffffff", "#1ed760"),
    "song": ("#f5d63d", "#101010", "#4b2bd6"),
    "songs": ("#0d3b2e", "#ffffff", "#9cf0c3"),
    "time": ("#ff4fa3", "#1a0010", "#ffffff"),
    "summary": ("#121212", "#ffffff", "#1ed760"),
}
LISTENER = {"morning": "Morning listener", "afternoon": "Afternoon listener", "evening": "Evening listener",
            "late night": "Late-night listener"}


def period_label(period, now=None):
    if period == "This year":
        return str(time.localtime(now or time.time()).tm_year)
    return {"4 weeks": "Your last 4 weeks", "6 months": "Your last 6 months", "All time": "All time"}.get(period, period)


def _card(name, kind, **kw):
    bg, fg, accent = PALETTE[name]
    out = {"name": name, "kind": kind, "bg": bg, "fg": fg, "accent": accent, "kicker": "", "big": "", "title": "",
           "lines": [], "items": []}
    out.update(kw)
    return out


def story(st, now=None):
    """The cards for these stats (from stats()). Nothing played: just the opening card saying so."""
    label = period_label(st.get("period", "This year"), now)
    if not st.get("plays"):
        return [_card("intro", "intro", kicker="Your Wrapped", big=label,
                      lines=["Nothing played in this time yet.", "Play some music and come back."])]
    minutes = int(st.get("minutes") or 0)
    hours = minutes / 60
    span = (f"That's about {hours / 24:.1f} days of music." if hours >= 48 else
            f"That's about {hours:.0f} hours of music." if hours >= 2 else "A good start.")
    cards = [
        _card("intro", "intro", kicker="Your Wrapped", big=label, lines=["Let's see what you've been playing."]),
        _card("minutes", "big", kicker="You listened for", big=f"{minutes:,}", title="minutes",
              lines=[span, f"{st.get('songs', 0):,} songs and {st.get('artists', 0):,} artists, on {st.get('days', 0)} "
                           f"day{'s' if st.get('days', 0) != 1 else ''}."]),
    ]
    arts, songs = st.get("top_artists") or [], st.get("top_songs") or []
    if arts:
        a = arts[0]
        lines = [f"{a['plays']:,} play{'s' if a['plays'] != 1 else ''}"]
        if st.get("top_share"):
            lines.append(f"{st['top_share']}% of everything you played.")
        cards.append(_card("artist", "big", kicker="Your top artist", big=a["artist"], lines=lines))
    if len(arts) > 1:
        cards.append(_card("artists", "list", title="Your top artists",
                           items=[{"title": x["artist"], "sub": f"{x['plays']:,} plays"} for x in arts[:5]]))
    if songs:
        t = songs[0]
        cards.append(_card("song", "big", kicker="Your top song", big=t["title"],
                           lines=[t["artist"], f"Played {t['plays']:,} time{'s' if t['plays'] != 1 else ''}."]))
    if len(songs) > 1:
        cards.append(_card("songs", "list", title="Your top songs",
                           items=[{"title": x["title"], "sub": x["artist"]} for x in songs[:5]]))
    if st.get("time_of_day"):
        lines = []
        if st.get("top_month"):
            lines.append(f"{st['top_month']} was your biggest month.")
        if (st.get("streak") or 0) > 1:
            lines.append(f"Your longest streak: {st['streak']} days in a row.")
        cards.append(_card("time", "big", kicker="You're a", big=LISTENER.get(st["time_of_day"], st["time_of_day"]),
                           lines=lines))
    cards.append(_card("summary", "summary", kicker=f"Your Wrapped · {label}", big=f"{minutes:,}", title="minutes",
                       lines=[LISTENER.get(st.get("time_of_day") or "", "")] if st.get("time_of_day") else [],
                       items=[{"title": x["artist"], "sub": ""} for x in arts[:5]]
                       + [{"title": x["title"], "sub": x["artist"]} for x in songs[:5]],
                       artists=len(arts[:5])))
    return cards
