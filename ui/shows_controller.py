"""Podcasts, audiobooks, video podcasts and Browse, for the main window (mixed into MainWindow).

Kept apart from main_window.py so that file doesn't keep growing. Everything here runs on the UI thread and
does its online work through MainWindow.online_call (in the background)."""
import os
import time

from PyQt6.QtCore import Qt, QLocale, QTimer
from core.activity_log import log as alog
from PyQt6.QtGui import QPixmap

from core import podcasts, audiobooks
from core.library import remove_old_marker
from core.online.models import OnlineTrack
from core.online.remote_song import RemoteSong
from core.paths import PLACEHOLDER_IMAGE
from .cards import Card
from .shows_page import ShowsHome, ShowPage, EpisodeRow, BrowseTile, TileGrid, TILE_COLOURS, GenrePage
from .video_page import VideoPage
from . import theme
from . import open_web

ITEM_SOURCES = ("podcast", "audiobook", "youtube")
RESUME_SAVE_MS = 5000


def item_key(song_or_track):
    t = getattr(song_or_track, "track", song_or_track)
    return f"{t.source}:{t.source_id}" if getattr(t, "source", "") in ITEM_SOURCES and t.source_id else ""


def country_code():
    name = QLocale().name()                       # e.g. "en_AU"
    cc = name.split("_")[-1].lower() if "_" in name else "us"
    return cc if len(cc) == 2 else "us"


class ShowsMixin:
    # defaults, so anything that runs before setup_shows() is safe
    _genres = None
    _show_ctx = None
    _pending_resume = None
    _item_queue = ()
    _item_active = None
    _covers_asked = set()
    # ==================================================================================================
    # Setup
    # ==================================================================================================
    def setup_shows(self):
        self._top_shows, self._podcast_results, self._podcast_query = None, None, ""
        self._popular_books, self._new_books, self._book_results, self._book_query = None, None, None, ""
        self._genres = None
        self._show_ctx = None            # what the show page shows: dict(kind, obj, items)
        self._item_queue, self._item_active = [], None
        self._covers_asked = set()
        self._resume_saved_at = 0.0
        self._pending_resume = None
        self.podcasts_page = ShowsHome(
            "Podcasts", "Search Apple's podcast directory, follow shows, and stream or download episodes. Episodes "
            "come straight from each show's public feed. Video podcasts: paste a YouTube channel link.",
            "What do you want to listen to?", "Paste a YouTube channel or podcast feed (RSS) link")
        self.podcasts_page.search_requested.connect(self.search_podcasts)
        self.podcasts_page.link_added.connect(self.follow_link)
        self.audiobooks_page = ShowsHome(
            "Audiobooks", "Free audiobooks of public-domain books, read by LibriVox volunteers and hosted by the "
            "Internet Archive. Stream them or download whole books.", "Search by title or author")
        self.audiobooks_page.search_requested.connect(self.search_books)
        self.show_page = ShowPage()
        self.show_page.play_clicked.connect(self._play_show)
        self.show_page.follow_clicked.connect(self._toggle_follow)
        self.show_page.download_all_clicked.connect(self._download_whole_show)
        self.show_page.sort_changed.connect(self._sort_show)
        self.show_page.filter_changed.connect(self._filter_show)
        self.show_page.search_changed.connect(self._search_show)
        self._show_search_timer = QTimer(self)
        self._show_search_timer.setSingleShot(True)
        self._show_search_timer.timeout.connect(self._render_show_keep_search)
        self.genre_page = GenrePage()
        self.show_page.video_clicked.connect(self.open_video_version)
        self.show_page.support_clicked.connect(
            lambda: self._show_ctx and self.support_show(self._show_ctx["obj"]))
        self.video_page = VideoPage()
        self.video_page.audio_only_requested.connect(self._video_to_audio)
        self.video_page.error.connect(lambda msg: self.show_status(f"⚠ Video: {msg}", 10000))
        self.video_page.show_requested.connect(self._show_video_page)
        self._video_song = None
        for page in (self.podcasts_page, self.audiobooks_page, self.show_page, self.video_page, self.genre_page):
            page.setObjectName("page")
            page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            page.setStyleSheet("#page { background: transparent; }")
            self.stack.addWidget(page)
        self.stack.currentChanged.connect(self._page_changed)

    def _page_changed(self, _index):
        # Leaving the video while it plays: it floats in a small window inside Sevbify (like the phone app and
        # YouTube) and keeps playing; back on the video page it goes full size again. Only when it can't float
        # is it stopped (its place remembered).
        if self.stack.currentWidget() is self.video_page:
            self.video_page.float_in()
            return
        if self._video_song is not None and not self.video_page.popped_out:
            if self.video_page.float_out(self.center_panel):
                return
            self._remember_position(self._video_song, self.video_page.position())
            self.video_page.stop()
            self._video_song = None

    # ==================================================================================================
    # Images
    # ==================================================================================================
    def _with_image(self, url, callback):
        """callback(QPixmap) now if the picture is cached, otherwise when it has downloaded."""
        path = self.net.cached_image(url)
        if path:
            callback(QPixmap(path))
            return
        if url and self.online_enabled:
            self.online_call(self.net.get_image, url, on_done=lambda p: p and callback(QPixmap(p)))

    def _card(self, title, subtitle, image_url, on_open, on_play=None, round_art=False):
        from .main_window import load_pixmap
        c = Card(load_pixmap(PLACEHOLDER_IMAGE), title, subtitle, round_art=round_art)
        c.clicked.connect(on_open)
        c.play_clicked.connect(on_play or on_open)
        self._with_image(image_url, lambda pm, card=c: self._set_card_art(card, pm, round_art))
        return c

    @staticmethod
    def _set_card_art(card, pm, round_art):
        from .library_panel import rounded
        try:
            card.art.setPixmap(rounded(pm, 160, 80 if round_art else 6))
        except RuntimeError:          # the card was replaced meanwhile
            pass

    # ==================================================================================================
    # Podcasts page
    # ==================================================================================================
    def followed_shows(self):
        return [podcasts.Show.from_dict(d) for d in self.user_data.shows]

    def show_podcasts(self):
        self.stack.setCurrentWidget(self.podcasts_page)
        self._set_nav("podcasts")
        self.refresh_podcasts_page()
        if self._top_shows is None and self.online_enabled:
            self._top_shows = []
            self.online_call(podcasts.top_shows, self.net, country_code(),
                             on_done=lambda shows: (setattr(self, "_top_shows", shows), self.refresh_podcasts_page()),
                             on_error=lambda e: setattr(self, "_top_shows", None))
            # Explore, like Spotify: a shelf for each category (Apple's public chart per category).
            self._category_shows = {}
            self._load_one_by_one([(gid, (podcasts.top_in_category, self.net, gid, country_code()))
                                   for gid, _n in podcasts.PODCAST_CATEGORIES],
                                  self._category_shows, self.refresh_podcasts_page)

    def _show_cards(self, shows):
        return [self._card(s.title, s.author or ("YouTube" if s.kind == "youtube" else "Podcast"), s.image_url,
                           lambda s=s: self.open_show(s)) for s in shows]

    def _load_one_by_one(self, jobs, into, refresh):
        """Explore shelves: fetch one category at a time (never a burst of requests that would hold up playing
        or searching), filling `into` and refreshing the page as each arrives."""
        if not jobs or not self.online_enabled:
            return
        key, (fn, *args) = jobs[0]

        def next_one(result=None):
            if result:
                into[key] = result
                refresh()
            self._load_one_by_one(jobs[1:], into, refresh)
        self.online_call(fn, *args, on_done=next_one, on_error=lambda e: next_one())

    def refresh_podcasts_page(self):
        sections = []
        if self._podcast_results is not None:
            sections.append((f"Results for “{self._podcast_query}”", self._show_cards(self._podcast_results), 0))
        sections.append(("Your shows", self._show_cards(self.followed_shows()), 0))
        cont = self._continue_cards(("podcast", "youtube"))
        sections.append(("Continue listening", cont, 1))
        if self._top_shows:
            sections.append(("Trending podcasts", self._show_cards(self._top_shows), 1))
        if self._podcast_results is None:
            got = getattr(self, "_category_shows", {})
            for gid, name in podcasts.PODCAST_CATEGORIES:
                if got.get(gid):
                    sections.append((f"Top in {name}", self._show_cards(got[gid]), 1))
        msg = "" if self.online_enabled else "You're offline or online features are off: downloaded episodes still play."
        if not self.user_data.shows and self._podcast_results is None:
            msg = msg or "Follow a show and its new episodes show up here and in Your Library."
        self.podcasts_page.set_sections(sections, msg)

    def search_podcasts(self, term):
        if not term:
            self._podcast_results = None
            self.refresh_podcasts_page()
            return
        self._podcast_query = term
        self.online_call(podcasts.search, self.net, term, 30, country_code(),
                         on_done=lambda shows: (setattr(self, "_podcast_results", shows), self.refresh_podcasts_page()),
                         on_error=lambda e: self.show_status(f"⚠ Podcast search failed: {e}", 8000))

    def follow_link(self, text):
        text = (text or "").strip()
        if not text:
            return
        if podcasts.is_youtube_link(text):
            show = podcasts.Show(title="YouTube channel", feed_url=text, kind="youtube")
        elif text.startswith(("http://", "https://")):
            show = podcasts.Show(title="Podcast", feed_url=text)
        else:
            self.show_status("⚠ Paste a YouTube channel link or a podcast feed (RSS) address.", 8000)
            return
        self.open_show(show, follow=True)

    # ==================================================================================================
    # A show (podcast / YouTube channel) or a book
    # ==================================================================================================
    def is_followed(self, key):
        return any(podcasts.Show.from_dict(d).key == key for d in self.user_data.shows) or \
            any(audiobooks.Book.from_dict(d).key == key for d in self.user_data.books)

    def open_show(self, show, follow=False):
        self._show_ctx = dict(kind="show", obj=show, items=[], episodes=[])
        self._render_show(loading=True)
        self.stack.setCurrentWidget(self.show_page)
        self._set_nav("show", show.key)

        def done(result):
            fresh, episodes = result
            if follow and not self.is_followed(fresh.key):
                self.user_data.shows.append(fresh.to_dict())
                self.save_now()
                self._refresh_library_panel()
                self.show_status(f"Following {fresh.title}", kind="info", timeout_ms=4000)
            elif self.is_followed(fresh.key):              # keep the saved copy up to date (title, picture)
                self.user_data.shows = [fresh.to_dict() if podcasts.Show.from_dict(d).key == fresh.key else d
                                        for d in self.user_data.shows]
            if self._show_ctx and self._show_ctx["obj"].key in (show.key, fresh.key):
                self._show_ctx.update(obj=fresh, episodes=episodes, items=[RemoteSong(e.track) for e in episodes])
                self._render_show()

        def offline_episodes(text):
            songs, episodes = self._downloaded_for(show.key)
            self._show_ctx.update(items=songs, episodes=episodes)
            self._render_show(message=text + (" Your downloaded episodes:" if songs else ""))

        def failed(err):
            if self._show_ctx and self._show_ctx["obj"] is show:
                offline_episodes(f"Couldn't load this show: {err}.")
        if self.online_enabled:
            self.online_call(podcasts.fetch_show, self.net, show, on_done=done, on_error=failed)
        else:
            offline_episodes("You're offline.")

    def open_video_version(self):
        """A podcast's video version: find the show's own YouTube channel and open it (episodes as videos)."""
        ctx = self._show_ctx
        if not ctx or ctx["kind"] != "show":
            return
        show = ctx["obj"]
        if not self.online_enabled:
            self.show_status("⚠ Finding the video version needs the internet.", 6000)
            return
        self.show_status(f"Looking for {show.title} on YouTube…", kind="info", timeout_ms=10000)

        def done(channel):
            if channel is None:
                self.show_status(f"Couldn't find {show.title}'s own YouTube channel. If it has one, paste its link "
                                 "in Podcasts.", 10000)
                return
            self.show_status(f"Opening {channel.title} on YouTube", kind="info", timeout_ms=4000)
            self.open_show(channel)
        self.online_call(podcasts.find_youtube_channel, show.title, show.author, on_done=done,
                         on_error=lambda e: self.show_status(f"⚠ YouTube search didn't work: {e}", 10000))

    def open_book(self, book):
        self._show_ctx = dict(kind="book", obj=book, items=[], episodes=[])
        self._render_show(loading=True)
        self.stack.setCurrentWidget(self.show_page)
        self._set_nav("show", book.key)

        def done(result):
            fresh, tracks = result
            if self._show_ctx and self._show_ctx["obj"].key == fresh.key:
                self._show_ctx.update(obj=fresh, items=[RemoteSong(t) for t in tracks])
                self._render_show()
        if self.online_enabled:
            self.online_call(audiobooks.chapters, self.net, book, self.user_data.audiobook_quality, on_done=done,
                             on_error=lambda e: self._render_show(message=f"Couldn't load this book: {e}"))
        else:
            self._render_show(message="You're offline or online features are off.")

    def _render_show(self, loading=False, message=""):
        ctx = self._show_ctx
        if ctx is None:
            return
        obj, kind = ctx["obj"], ctx["kind"]
        followed = self.is_followed(obj.key)
        rows = []
        playing_key = item_key(self.current_song) if self.current_song is not None else ""
        if kind == "book":
            image = obj.cover_url
            for i, song in enumerate(ctx["items"], 1):
                rows.append(self._episode_row(song, f"{i}. {song.title}", "", show_cover=False, playing_key=playing_key))
            label = "Audiobook"
            author = obj.author
            follow_text = ("Add to Your Library", "In Your Library")
            description = obj.description
        else:
            image = obj.image_url
            pairs = list(zip(ctx["items"], ctx["episodes"]))
            # Release date order like Spotify (episodes without a date go last either way).
            newest = ctx.get("sort", "newest") == "newest"
            pairs.sort(key=lambda p: (p[1].published <= 0, -p[1].published if newest else p[1].published))
            ctx["items"], ctx["episodes"] = [p[0] for p in pairs], [p[1] for p in pairs]
            mode, query = ctx.get("filter", "all"), (ctx.get("query") or "").strip().casefold()
            for song, ep in pairs:
                key = item_key(song)
                if mode == "unplayed" and (key in self.user_data.finished or key in self.user_data.resume):
                    continue
                if mode == "in_progress" and key not in self.user_data.resume:
                    continue
                if query and query not in song.title.casefold() and query not in (ep.description or "").casefold():
                    continue
                meta = ep.date_text
                rows.append(self._episode_row(song, song.title, ep.description, meta_prefix=meta,
                                              playing_key=playing_key))
            label = "YouTube channel · video podcast" if obj.kind == "youtube" else "Podcast"
            author = obj.author
            follow_text = ("Follow", "Following")
            description = (podcasts.source_note(obj) + "\n\n" + obj.description).strip() \
                if obj.kind == "youtube" else obj.description
        if loading:
            message = "Loading…"
        elif not rows and not message:
            if kind != "book" and ctx["episodes"] and (ctx.get("query") or ctx.get("filter", "all") != "all"):
                message = "No episodes match."
            else:
                message = "No episodes found." if kind != "book" else "No chapters found."
        count = ""
        if kind != "book" and ctx["episodes"]:
            n_dl = sum(1 for sng in ctx["items"] if self._is_downloaded(sng))
            count = f"{len(ctx['episodes'])} episodes" + (f"  •  {n_dl} downloaded" if n_dl else "")
        self.show_page.build(label, obj.title, author, description, followed, rows,
                             top_colour="#2d4a5a" if kind != "book" else "#5a3d2d",
                             can_download_all=kind == "book" and bool(rows), follow_text=follow_text, message=message,
                             sort=ctx.get("sort", "newest") if kind != "book" and len(ctx["episodes"]) > 1 else None,
                             count_text=count, video_button=kind != "book" and obj.kind != "youtube",
                             support_button=kind != "book" and bool(getattr(obj, "funding", "")),
                             filter_mode=ctx.get("filter", "all"), query=ctx.get("query", ""))
        self._with_image(image, self.show_page.set_cover)
        if kind == "book":
            return
        # Every row gets the show's picture at once (one download); episodes with their own picture swap it in,
        # the first 40 straight away and the rest as you scroll down (beta.6 fetched hundreds up front).
        show_pm = self.net.cached_image(image)
        if show_pm:
            pm = QPixmap(show_pm)
            for row in rows:
                row.set_cover(pm)
        else:
            self._with_image(image, lambda pm: [self._safe(r.set_cover, pm) for r in rows])
        cover_cache = {}
        own = [(row, song.track.cover_url) for row, song in zip(rows, ctx["items"])
               if song.track.cover_url and song.track.cover_url != image]
        for i, (row, url) in enumerate(own):
            cached = self.net.cached_image(url)
            if cached:
                row.set_cover(QPixmap(cached))
                continue
            if i >= 40:
                continue
            if url in cover_cache:
                continue
            cover_cache[url] = True
            self._with_image(url, lambda pm, u=url: [self._safe(r.set_cover, pm) for r, x in own if x == u])

    def _sort_show(self, order):
        if self._show_ctx is not None:
            self._show_ctx["sort"] = order
            self._render_show()

    def _filter_show(self, mode):
        if self._show_ctx is not None:
            self._show_ctx["filter"] = mode
            self._render_show()

    def _search_show(self, text):
        if self._show_ctx is not None:
            self._show_ctx["query"] = text
            self._show_search_timer.start(250)          # wait until typing pauses

    def _render_show_keep_search(self):
        self._render_show()
        box = self.show_page.search_box
        if box is not None:                             # the page was rebuilt: keep typing where you were
            box.setVisible(True)
            box.setFocus()
            box.setCursorPosition(len(box.text()))

    def _is_downloaded(self, song):
        path = self.user_data.offline.get(item_key(song))
        return bool(path and os.path.exists(path))

    def _downloaded_for(self, key):
        """(songs, episodes) downloaded from the show / book with this key, for when it can't be loaded online."""
        songs, episodes = [], []
        for k, info in self.user_data.offline_info.items():
            path = self.user_data.offline.get(k)
            if info.get("show_key") != key or not path or not os.path.exists(path):
                continue
            track = OnlineTrack.from_dict(info["track"])
            songs.append(RemoteSong(track))
            episodes.append(podcasts.Episode(track=track, published=float(info.get("published") or 0),
                                             description=info.get("description", "")))
        return songs, episodes

    @staticmethod
    def _safe(fn, *args):
        try:
            fn(*args)
        except RuntimeError:          # the row was replaced meanwhile
            pass

    def _episode_row(self, song, title, description, meta_prefix="", show_cover=True, playing_key=""):
        key = item_key(song)
        saved = self.user_data.resume.get(key)
        length = song.track.duration_ms
        bits = [meta_prefix] if meta_prefix else []
        if saved and length:
            left = max(0, length - saved["ms"])
            bits.append(f"{podcasts.format_duration(left)} left")
        elif length:
            bits.append(podcasts.format_duration(length))
        offline = self.user_data.offline.get(key)
        downloaded = bool(offline and os.path.exists(offline))
        downloading = key in self._item_keys_waiting()
        row = EpisodeRow(title, "  •  ".join(b for b in bits if b), description, playing=key == playing_key,
                         downloaded=downloaded, downloading=downloading, can_watch=song.track.source == "youtube",
                         finished=key in self.user_data.finished, show_cover=show_cover)
        row.play_clicked.connect(lambda s=song: self.play_item(s))
        row.download_clicked.connect(lambda s=song: self.download_items([s]))
        row.watch_clicked.connect(lambda s=song: self.watch_item(s))
        row.context_requested.connect(lambda pos, s=song: self._item_menu(s, pos))
        return row

    def _item_menu(self, song, pos):
        menu = self._new_menu()
        menu.addAction("▶  Play").triggered.connect(lambda: self.play_item(song))
        menu.addAction("≡  Add to queue").triggered.connect(lambda: self.add_to_queue(song))
        key = item_key(song)
        path = self.user_data.offline.get(key)
        if path and os.path.exists(path):
            menu.addAction("📂  Show in folder").triggered.connect(
                lambda: __import__("core.platform_fixes", fromlist=["x"]).reveal_in_file_manager(path))
            menu.addAction("✕  Remove download").triggered.connect(lambda: self.remove_item_download(song))
        else:
            menu.addAction("⬇  Download").triggered.connect(lambda: self.download_items([song]))
        if key in self.user_data.finished:
            menu.addAction("Mark as not played").triggered.connect(lambda: self._mark_finished(song, False))
        else:
            menu.addAction("✓  Mark as played").triggered.connect(lambda: self._mark_finished(song, True))
        if self.is_saved_episode(song):
            menu.addAction("Remove from Your Episodes").triggered.connect(lambda: self.save_episode(song, False))
        else:
            menu.addAction("⊕  Save to Your Episodes").triggered.connect(lambda: self.save_episode(song, True))
        from core.online.net import is_web_url
        if is_web_url(song.track.page_url):          # never file: or other local links from a feed
            from PyQt6.QtGui import QDesktopServices
            from PyQt6.QtCore import QUrl
            menu.addAction("↗  Open web page").triggered.connect(
                lambda: open_web(song.track.page_url))
        menu.exec(pos)

    def _toggle_follow(self):
        ctx = self._show_ctx
        if ctx is None:
            return
        obj = ctx["obj"]
        if ctx["kind"] == "book":
            if self.is_followed(obj.key):
                self.user_data.books = [d for d in self.user_data.books if audiobooks.Book.from_dict(d).key != obj.key]
            else:
                self.user_data.books.append(obj.to_dict())
        else:
            if self.is_followed(obj.key):
                self.user_data.shows = [d for d in self.user_data.shows if podcasts.Show.from_dict(d).key != obj.key]
            else:
                self.user_data.shows.append(obj.to_dict())
        self.save_now()
        self._refresh_library_panel()
        self._render_show()

    def _play_show(self):
        ctx = self._show_ctx
        if not ctx or not ctx["items"]:
            return
        items = ctx["items"]
        if ctx["kind"] == "book":
            # Carry on where you left off: the first chapter not finished.
            start = next((s for s in items if item_key(s) not in self.user_data.finished), items[0])
            self.play_item(start)
        else:
            self.play_item(items[0])                         # the newest episode

    def play_item(self, song):
        ctx = self._show_ctx
        queue = ctx["items"] if ctx and song in ctx["items"] else [song]
        if ctx and ctx["kind"] == "show" and song in ctx["items"]:
            queue = ctx["items"][ctx["items"].index(song):]   # podcasts: this episode, then older ones
        title = ctx["obj"].title if ctx else song.album
        self.play_song(song, queue=queue, source=title)

    # --- Your Episodes (episodes saved for later, like Spotify's) -------------------------------------------
    def is_saved_episode(self, song):
        key = item_key(song)
        return bool(key) and any(f"{d.get('source')}:{d.get('source_id')}" == key for d in self.user_data.saved_episodes)

    def save_episode(self, song, on=True):
        key = item_key(song)
        if not key:
            return
        eps = [d for d in self.user_data.saved_episodes if f"{d.get('source')}:{d.get('source_id')}" != key]
        if on:
            eps.insert(0, song.track.to_dict())
            self.show_status("Saved to Your Episodes", kind="info", timeout_ms=3000)
        self.user_data.saved_episodes = eps[:500]
        self.schedule_save()
        self._refresh_library_panel()
        hist = getattr(self, "_history", [])
        pos = getattr(self, "_history_pos", -1)
        if not on and 0 <= pos < len(hist) and hist[pos][0] == "yourepisodes":
            self.open_your_episodes()

    def open_your_episodes(self):
        from core.online.models import OnlineTrack
        tracks = []
        for d in self.user_data.saved_episodes:
            try:
                tracks.append(OnlineTrack.from_dict(d))
            except Exception:
                pass
        songs = self.radio_items(tracks)
        self._show_collection("Playlist", "Your Episodes", songs, PLACEHOLDER_IMAGE,
                              f"{len(songs)} episode{'s' if len(songs) != 1 else ''}  •  saved for later"
                              if songs else "Save episodes here: right-click an episode ▸ Save to Your Episodes",
                              ("yourepisodes", ""))
        self.fetch_covers(songs)

    def _mark_finished(self, song, done):
        key = item_key(song)
        if done:
            if key not in self.user_data.finished:
                self.user_data.finished.append(key)
            self.user_data.resume.pop(key, None)
        else:
            self.user_data.finished = [k for k in self.user_data.finished if k != key]
        self.schedule_save()
        if self.stack.currentWidget() is self.show_page:
            self._render_show()

    # ==================================================================================================
    # Playing episodes and chapters (called from MainWindow._start_current)
    # ==================================================================================================
    def start_item(self, song):
        """Play a podcast episode / chapter / YouTube episode: the downloaded file if there is one, else stream.
        Continues where you left off."""
        key = item_key(song)
        self._ensure_item_cover(song)
        saved = self.user_data.resume.get(key)
        self._pending_resume = (key, saved["ms"]) if saved and saved.get("ms", 0) > 5000 else None
        path = self.user_data.offline.get(key)
        kind = {"podcast": "Podcast", "audiobook": "Audiobook", "youtube": "Video podcast"}[song.track.source]
        if path and os.path.exists(path):
            from core import soundcheck
            if not soundcheck.file_is_sound(path):
                # saved by an older version from a link that didn't lead to sound (a list of other addresses, a web
                # page): a player would go and fetch what the list names, so it is never opened
                self.player.stop()
                self._track_handled = True
                self._handle_failed_track("its saved file isn't a sound file (remove the download and get it again)")
                return
            self._set_now_playing_text(song.title, song.artist, f"{kind} · downloaded")
            self._play_media(path)
            return
        if not self.online_enabled:
            self.player.stop()
            self._track_handled = True
            self._handle_failed_track("needs the internet (or download it first)")
            return
        if song.track.source == "youtube":
            self._set_now_playing_text(song.title, song.artist, "Finding the audio…")
            self.player.stop()
            self._track_handled = True

            def done(res, s=song):
                if self.current_song is s:
                    self._set_now_playing_text(s.title, s.artist, kind)
                    self._play_media(res[0], res[1], resolved=True)

            def failed(err, s=song):
                if self.current_song is s:
                    self._track_handled = True
                    self._handle_failed_track(f"YouTube didn't give the audio ({err})")
            self.online_call(podcasts.youtube_stream, song.track.page_url, on_done=done, on_error=failed)
            return
        if song.track.source == "podcast" and getattr(self.user_data, "ad_free_podcasts", True):
            # The episode's YouTube version has no ads stitched in; the feed is the fallback.
            self._set_now_playing_text(song.title, song.artist, "Finding the ad-free version…")
            self.player.stop()
            self._track_handled = True

            def free(res, s=song):
                alog("podcast", f"\"{s.title}\": ad-free YouTube version found")
                if self.current_song is s:
                    self._set_now_playing_text(s.title, s.artist, "Podcast · ad-free (YouTube version)")
                    self._play_media(res[0], res[1], resolved=True)
                    QTimer.singleShot(14000, lambda: stalled(s))

            def stalled(s):
                # YouTube's copy didn't really get going (a slow or refused connection): carry on with the podcast's
                # own recording instead of loading forever.
                if self.current_song is not s or getattr(self, "_shut_down", False) \
                        or not getattr(self, "is_playing", True):           # you paused it: leave it alone
                    return
                try:
                    at = self.player.get_time()
                except Exception:
                    at = 0
                if at is None or at < 3000:
                    alog("podcast", f"\"{s.title}\": ad-free version stalled at {at} ms, playing the feed")
                    self._set_now_playing_text(s.title, s.artist, kind)
                    self._play_media(s.track.stream_url)

            def feed(_err, s=song):
                alog("podcast", f"\"{s.title}\": no ad-free version ({_err}), playing the feed")
                if self.current_song is s:
                    self._set_now_playing_text(s.title, s.artist, kind)
                    self._play_media(s.track.stream_url)
            self.online_call(podcasts.ad_free_stream, song.track.artist, song.title, song.track.duration_ms,
                             on_done=free, on_error=feed)
            return
        self._set_now_playing_text(song.title, song.artist, kind)
        self._play_media(song.track.stream_url)

    def _ensure_item_cover(self, song):
        """The episode's (or else its show's) picture for the player bar and Now Playing, without waiting:
        a picture already downloaded is used straight away; otherwise it comes in the background."""
        if song.album_cover_path and song.album_cover_path != PLACEHOLDER_IMAGE:
            return
        urls = [song.track.cover_url]
        ctx = self._show_ctx
        if ctx and song in ctx.get("items", []):
            urls.append(getattr(ctx["obj"], "image_url", "") or getattr(ctx["obj"], "cover_url", ""))
        for url in [u for u in urls if u]:
            cached = self.net.cached_image(url)
            if cached:
                song.album_cover_path = cached
                return
        for url in [u for u in urls if u][:1]:
            if self.online_enabled:
                def done(path, s=song):
                    if path:
                        s.album_cover_path = path
                        self._schedule_view_refresh()
                self.online_call(self.net.get_image, url, on_done=done)

    def apply_pending_resume(self):
        """Called by update_progress once playback has started: jump to where you left off."""
        pr = self._pending_resume
        if pr is None or self.current_song is None or item_key(self.current_song) != pr[0]:
            return
        self._pending_resume = None
        length = self.player.get_length()
        if not length or pr[1] < length - 15000:
            self.player.set_time(int(pr[1]))
            self.show_status(f"Continuing from {pr[1] // 60000}:{(pr[1] // 1000) % 60:02d}", kind="info",
                             timeout_ms=3000)

    def track_item_progress(self, position_ms):
        """Called while an episode / chapter plays: remember the position every few seconds."""
        song = self.current_song
        if song is None or not item_key(song) or getattr(self, "private_session", False):
            return
        now = time.time()
        if (now - self._resume_saved_at) * 1000 < RESUME_SAVE_MS:
            return
        self._resume_saved_at = now
        self._remember_position(song, position_ms)

    def _remember_position(self, song, position_ms):
        key = item_key(song)
        if not key or position_ms < 5000:
            return
        self.user_data.resume[key] = {"ms": int(position_ms), "t": time.time(), "track": song.track.to_dict()}
        # keep the 200 most recent
        if len(self.user_data.resume) > 200:
            for k, _v in sorted(self.user_data.resume.items(), key=lambda kv: kv[1].get("t", 0))[:-200]:
                self.user_data.resume.pop(k, None)
        self.schedule_save(3000)

    def item_finished(self, song):
        """The episode / chapter played to the end."""
        key = item_key(song)
        if key:
            self.user_data.resume.pop(key, None)
            if key not in self.user_data.finished:
                self.user_data.finished.append(key)
            self.schedule_save()

    def _continue_cards(self, sources):
        items = sorted(((k, v) for k, v in self.user_data.resume.items() if v.get("track", {}).get("source") in sources),
                       key=lambda kv: kv[1].get("t", 0), reverse=True)[:12]
        cards = []
        for _k, v in items:
            song = RemoteSong(OnlineTrack.from_dict(v["track"]))
            left = max(0, song.track.duration_ms - v["ms"])
            sub = f"{podcasts.format_duration(left)} left" if song.track.duration_ms else song.artist
            cards.append(self._card(song.title, sub, song.track.cover_url,
                                    lambda s=song: self.play_song(s, queue=[s], source=s.album or s.artist)))
        return cards

    # ==================================================================================================
    # Watching a video podcast
    # ==================================================================================================
    def watch_item(self, song):
        if not self.online_enabled:
            self.show_status("⚠ Watching needs the internet.", 6000)
            return
        if self.player.is_playing():
            self.play_pause_song()
        self.show_status("Loading the video…", kind="info", timeout_ms=8000)
        saved = self.user_data.resume.get(item_key(song))

        def done(res):
            self._video_song = song
            self.stack.setCurrentWidget(self.video_page)
            self._set_nav("video", item_key(song))
            self.video_page.play(res[0], song.title, saved["ms"] if saved else 0, self.user_data.volume)
        from core.quality import video_height
        height = video_height(self.user_data.video_quality)
        self.online_call(lambda: podcasts.youtube_stream(song.track.page_url, True, max_height=height), on_done=done,
                         on_error=lambda e: self.show_status(f"⚠ Couldn't load the video: {e}", 10000))

    def _show_video_page(self):
        if self._video_song is None:
            return
        self.stack.setCurrentWidget(self.video_page)
        self._set_nav("video", item_key(self._video_song))
        self.raise_()
        self.activateWindow()

    def _video_to_audio(self, position_ms):
        song = self._video_song
        self._video_song = None
        if song is None:
            return
        self._remember_position(song, position_ms)
        self._resume_saved_at = 0
        self.go_back()
        self.play_item(song)

    # ==================================================================================================
    # Downloading episodes and chapters (direct files; YouTube through yt-dlp)
    # ==================================================================================================
    def not_music_folders(self):
        """Podcast and audiobook download folders: never scanned as songs (Your Songs stays music only)."""
        root = self.user_data.download_folder or self._download_folder_preview()
        # Also every place episodes were actually saved (the download location may have changed since).
        extra = {os.path.dirname(os.path.dirname(p)) for p in self.user_data.offline.values() if p}
        out = [os.path.join(root, "Podcasts"), os.path.join(root, "Audiobooks")]
        out += [f for f in extra if os.path.basename(f) in ("Podcasts", "Audiobooks") and f not in out]
        for f in out:
            remove_old_marker(f)
        return out

    def _item_keys_waiting(self):
        keys = {item_key(s) for s, _p in self._item_queue}
        if self._item_active is not None:
            keys.add(item_key(self._item_active[0]))
        return keys

    def _item_path(self, song):
        """Where an episode or chapter is saved. These folders are marked so they never show up as music."""
        root = self.download_folder()
        t = song.track
        if t.source == "audiobook":
            folder = os.path.join(root, "Audiobooks")
            book_dir = os.path.join(folder, podcasts.safe_folder(f"{t.artist} - {t.album}"))
            index = 1
            ctx = self._show_ctx
            if ctx and song in ctx["items"]:
                index = ctx["items"].index(song) + 1
            return os.path.join(book_dir, audiobooks.chapter_filename(index, t))
        folder = os.path.join(root, "Podcasts")
        ep = podcasts.Episode(track=t, published=self._episode_date(song))
        return os.path.join(folder, podcasts.safe_folder(t.album or t.artist), podcasts.episode_filename(ep))

    def _episode_date(self, song):
        ctx = self._show_ctx
        if ctx and ctx.get("episodes") and song in ctx["items"]:
            return ctx["episodes"][ctx["items"].index(song)].published
        return 0.0

    def download_items(self, songs):
        if not self.online_enabled:
            self.show_status("⚠ Downloading needs the internet.", 6000)
            return 0
        waiting = self._item_keys_waiting()
        added = 0
        for s in songs:
            key = item_key(s)
            path = self.user_data.offline.get(key)
            if not key or key in waiting or (path and os.path.exists(path)):
                continue
            self._item_queue.append((s, self._item_path(s)))
            added += 1
        if added:
            self.show_status(f"⬇ Downloading {added} {'chapter' if songs[0].track.source == 'audiobook' else 'episode'}"
                             f"{'s' if added != 1 else ''}…", kind="info", timeout_ms=4000)
            self._next_item_download()
            if self.stack.currentWidget() is self.show_page:
                self._render_show()
        return added

    def _download_whole_show(self):
        if self._show_ctx:
            self.download_items(self._show_ctx["items"])

    def _next_item_download(self):
        if self._item_active is not None or not self._item_queue:
            return
        song, path = self._item_queue.pop(0)
        self._item_active = (song, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)

        save_space = getattr(self.user_data, "save_space", True)

        def work():
            if song.track.source == "youtube":
                got = podcasts.download_youtube_audio(song.track.page_url, os.path.splitext(path)[0])
            else:
                got = self.net.download(song.track.download_url or song.track.stream_url, path)
            if save_space and isinstance(got, str):
                from core import space
                got = space.shrink_speech(got)        # small Opus copy; the original stays if anything fails
            return got

        ctx = self._show_ctx
        info = {"track": song.track.to_dict(), "t": time.time(), "show_key": "", "show": None}
        if ctx and song in ctx["items"]:
            obj = ctx["obj"]
            info["show_key"] = obj.key
            info["show"] = obj.to_dict()
            info["kind"] = ctx["kind"]
            if ctx["kind"] == "show" and ctx["episodes"]:
                ep = ctx["episodes"][ctx["items"].index(song)]
                info["published"], info["description"] = ep.published, ep.description[:600]

        def done(result):
            self._item_active = None
            self.user_data.offline[item_key(song)] = result
            self.user_data.offline_info[item_key(song)] = info
            self.schedule_save()
            if not self._item_queue:
                self.show_status("⬇ Downloads finished", kind="info", timeout_ms=5000)
            self._after_item_download()

        def failed(err):
            self._item_active = None
            self.show_status(f"⚠ Couldn't download “{song.title}”: {err}", 10000)
            self._after_item_download()
        from .async_tasks import run_async
        run_async(self, work, on_done=done, on_error=failed)

    def _after_item_download(self):
        if self.stack.currentWidget() is self.show_page:
            self._render_show()
        self._refresh_library_panel()
        self._next_item_download()

    def remove_item_download(self, song):
        key = item_key(song)
        path = self.user_data.offline.pop(key, None)
        self.user_data.offline_info.pop(key, None)
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError as e:
                self.show_status(f"⚠ Couldn't delete the file: {e}", 8000)
        self.schedule_save()
        if self.stack.currentWidget() is self.show_page:
            self._render_show()

    # ==================================================================================================
    # Audiobooks page
    # ==================================================================================================
    def saved_books(self):
        return [audiobooks.Book.from_dict(d) for d in self.user_data.books]

    def _book_cards(self, books):
        return [self._card(b.title, b.author, b.cover_url, lambda b=b: self.open_book(b)) for b in books]

    def show_audiobooks(self):
        self.stack.setCurrentWidget(self.audiobooks_page)
        self._set_nav("audiobooks")
        self.refresh_audiobooks_page()
        if self._popular_books is None and self.online_enabled:
            self._popular_books = []
            self.online_call(audiobooks.popular, self.net,
                             on_done=lambda b: (setattr(self, "_popular_books", b), self.refresh_audiobooks_page()),
                             on_error=lambda e: setattr(self, "_popular_books", None))
            self.online_call(audiobooks.newest, self.net,
                             on_done=lambda b: (setattr(self, "_new_books", b), self.refresh_audiobooks_page()))
            self._category_books = {}
            self._load_one_by_one([(name, (audiobooks.in_category, self.net, subject))
                                   for name, subject in audiobooks.BOOK_CATEGORIES],
                                  self._category_books, self.refresh_audiobooks_page)

    def refresh_audiobooks_page(self):
        sections = []
        if self._book_results is not None:
            sections.append((f"Results for “{self._book_query}”", self._book_cards(self._book_results), 0))
        sections.append(("Your audiobooks", self._book_cards(self.saved_books()), 0))
        sections.append(("Continue listening", self._continue_cards(("audiobook",)), 1))
        if self._popular_books:
            sections.append(("Popular free audiobooks", self._book_cards(self._popular_books), 0))
        if self._new_books:
            sections.append(("Newly added", self._book_cards(self._new_books), 1))
        if self._book_results is None:
            got = getattr(self, "_category_books", {})
            for name, _subject in audiobooks.BOOK_CATEGORIES:
                if got.get(name):
                    sections.append((name, self._book_cards(got[name]), 1))
        msg = "" if self.online_enabled else "You're offline or online features are off: downloaded books still play."
        self.audiobooks_page.set_sections(sections, msg)

    def search_books(self, term):
        if not term:
            self._book_results = None
            self.refresh_audiobooks_page()
            return
        self._book_query = term
        self.online_call(audiobooks.search, self.net, term,
                         on_done=lambda b: (setattr(self, "_book_results", b), self.refresh_audiobooks_page()),
                         on_error=lambda e: self.show_status(f"⚠ Audiobook search failed: {e}", 8000))

    # ==================================================================================================
    # Browse (genre tiles) and genre pages
    # ==================================================================================================
    def browse_tiles(self):
        tiles = []
        for name, colour, slot in (("Podcasts", "#006450", self.show_podcasts),
                                   ("Audiobooks", "#1e3264", self.show_audiobooks)):
            t = BrowseTile(name, colour)
            t.clicked.connect(slot)
            tiles.append(t)
        for i, g in enumerate(self._genres or []):
            t = BrowseTile(g["name"], TILE_COLOURS[(i + 2) % len(TILE_COLOURS)])
            t.clicked.connect(lambda g=g: self.show_genre(g))
            self._with_image(g["picture"], lambda pm, tile=t: self._safe(tile.set_pixmap, pm))
            tiles.append(t)
        return tiles

    def load_genres(self, then=None):
        if self._genres is not None or not self.online_enabled:
            return
        self._genres = []

        def done(genres):
            self._genres = genres
            if then:
                then()
        def failed(err):
            self._genres = None
            print(f"Browse: couldn't load genres: {err!r}")
        self.online_call(self.online.deezer.genres, on_done=done, on_error=failed)

    def show_genre(self, genre):
        """A Browse genre page like Spotify's: big coloured title, then shelves of what's popular in that genre
        right now (Deezer's daily charts: songs, playlists, albums, new releases, artists)."""
        from .shows_page import section_title, muted, CardGrid
        self.genre_page.show_loading(genre["name"], self._genre_colour(genre))
        self.stack.setCurrentWidget(self.genre_page)
        self._set_nav("genre", genre["id"])
        token = self._genre_page_token = ("genre", genre["id"], time.time())

        got = {}

        def done(data):
            # Only if this page is still the one on screen (not another genre or an artist opened meanwhile).
            if self.stack.currentWidget() is not self.genre_page or self._genre_page_token != token:
                return
            if data.get("tracks") is None:              # the charts haven't arrived yet: wait for them
                return
            sections = []
            songs = self.radio_items(data["tracks"])[:10]
            if songs:
                sections.append(("Popular songs", self._songs_block(songs, f"{genre['name']}: popular songs"), 0))
            def pl_cards(items):
                return [self._card(p["title"], f"{p.get('nb_tracks') or ''} songs".strip(),
                                   p.get("picture_xl") or p.get("picture_big") or "",
                                   lambda p=p: self.open_web_playlist(p)) for p in items]
            more = data.get("more") or {}
            g = genre["name"]
            sections.append((f"Featured {g} playlists", pl_cards(data["playlists"] + more.get("featured", [])), 1))
            if more.get("popular"):
                sections.append((f"Popular {g} playlists", pl_cards(more["popular"]), 1))
            if more.get("local"):
                sections.append((f"{g} in {data.get('country_name') or 'your country'}", pl_cards(more["local"]), 1))
            if more.get("moods"):
                sections.append((f"{g} moods and moments", pl_cards(more["moods"]), 1))
            sections.append(("New releases", [self._album_card(a) for a in data.get("releases", [])], 1))
            sections.append(("Popular albums", [self._album_card(a) for a in data["albums"]], 1))
            sections.append(("Popular artists", [self._card(a["name"], "Artist", a.get("picture_xl") or a.get("picture_big")
                                                            or "", lambda n=a["name"]: self.go_to_artist(n),
                                                            round_art=True) for a in data["artists"]], 1))
            self.genre_page.set_sections(sections, note="Popular right now, from Deezer's charts for this genre "
                                                        "(they change every day).")
        from PyQt6.QtCore import QLocale
        country = QLocale.territoryToString(QLocale().territory()) if hasattr(QLocale, "territoryToString") else ""

        # Two lookups at once: Deezer's charts for the genre (shown as soon as they arrive), and many more playlists
        # (Spotify's genre pages are long), added when they come. The country comes from this computer's region
        # setting, only to add "<genre> in <country>"; nothing else is sent.
        def charts_done(data):
            got.update(data)
            got["country_name"] = country
            got.setdefault("more", {})
            done(got)

        def more_done(more):
            got["more"] = more or {}
            if "tracks" in got:
                done(got)

        self.online_call(lambda: self.online.deezer.genre_overview(genre["id"]), on_done=charts_done,
                         on_error=lambda e: self._genre_page_token == token and
                         self.genre_page.show_message(f"Couldn't load {genre['name']}: {e}"))
        self.online_call(lambda: self.online.deezer.genre_playlists(genre["name"], country), on_done=more_done,
                         on_error=lambda _e: None)

    def _songs_block(self, songs, source, radio_seed=None, shown=None):
        """Play / Shuffle (and Artist radio) buttons above a list of songs, like Spotify's genre and artist pages.
        `shown` limits the rows on screen (Play still plays them all)."""
        from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton
        from .cards import green_play_button
        from .track_table import TrackTable
        from . import icons
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        row = QHBoxLayout()
        play = green_play_button(52)
        play.clicked.connect(lambda: self._play_list(songs, source, shuffled=False))
        row.addWidget(play)
        shuffle = QPushButton()
        shuffle.setIcon(icons.shuffle(theme.SUBDUED, 26) if hasattr(icons, "shuffle") else play.icon())
        shuffle.setIconSize(play.iconSize())
        shuffle.setFixedSize(44, 44)
        shuffle.setToolTip("Shuffle play")
        shuffle.setCursor(Qt.CursorShape.PointingHandCursor)
        shuffle.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 22px; }"
                              " QPushButton:hover { background: rgba(255,255,255,0.08); }")
        shuffle.clicked.connect(lambda: self._play_list(songs, source, shuffled=True))
        row.addWidget(shuffle)
        if radio_seed is not None:
            radio = QPushButton("Artist radio")
            radio.setObjectName("artistRadio")
            radio.setCursor(Qt.CursorShape.PointingHandCursor)
            radio.setFixedHeight(32)
            # Spotify's outlined pill (like its Follow button): grey outline, white bold text, white outline on hover.
            radio.setStyleSheet("QPushButton#artistRadio { color: #ffffff; background: transparent; "
                                "border: 1px solid #7c7c7c; border-radius: 16px; padding: 0 16px; "
                                "font-size: 14px; font-weight: 700; }"
                                " QPushButton#artistRadio:hover { border-color: #ffffff; }"
                                " QPushButton#artistRadio:pressed { border-color: #b3b3b3; color: #b3b3b3; }")
            radio.clicked.connect(lambda: self.start_radio(radio_seed))
            row.addWidget(radio)
            artist = source or getattr(radio_seed, "artist", "") or ""
            if artist:
                sup = QPushButton("Support")
                sup.setObjectName("artistRadio")
                sup.setStyleSheet(radio.styleSheet())
                sup.setCursor(Qt.CursorShape.PointingHandCursor)
                sup.setFixedHeight(32)
                sup.setToolTip("Buy their music straight from the artist")
                sup.clicked.connect(lambda: self.support_artist(artist))
                row.addWidget(sup)
        row.addStretch()
        v.addLayout(row)
        rows = songs[:shown] if shown else songs
        t = TrackTable(sortable=False)
        t.set_two_line_titles(True)
        t.mark_pending = True
        t.download_state = self.downloads.state
        t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        t.set_songs(rows)
        t.set_current(self.current_song)
        t.setFixedHeight(36 + len(rows) * t.verticalHeader().defaultSectionSize() + 4)
        t.play_requested.connect(lambda s, view: self.play_song(s, queue=songs, source=source))
        t.context_requested.connect(lambda s, r, pos: self._show_song_menu(s, pos, queue=songs, source=source))
        v.addWidget(t)
        self._live_song_tables = [x for x in getattr(self, "_live_song_tables", []) if not _gone(x)] + [t]
        self.fetch_covers(songs)
        return box

    def _play_list(self, songs, source, shuffled=False):
        if not songs:
            return
        if shuffled != self.pq.shuffle:
            self.pq.set_shuffle(shuffled)
            self._update_mode_buttons()
        import random
        first = random.choice(songs) if shuffled else songs[0]
        self.play_song(first, queue=songs, source=source)

    def show_web_artist(self, name, local=None):
        """An artist's page like Spotify's: popular songs (with Play, Shuffle and Artist radio), your own songs by
        them, the latest release, albums, singles & EPs and compilations (Deezer; nothing about you is sent)."""
        self.genre_page.show_loading(name, TILE_COLOURS[sum(map(ord, name)) % len(TILE_COLOURS)])
        self.stack.setCurrentWidget(self.genre_page)
        self._set_nav("web_artist", name)
        token = self._genre_page_token = ("artist", name, time.time())
        deezer = self.online.deezer

        def same(x, y):
            import re
            return re.findall(r"\w+", (x or "").casefold()) == re.findall(r"\w+", (y or "").casefold())

        def elsewhere():
            """Songs by this artist on SoundCloud (uploads named "Artist - Title" count): for artists the
            catalogue doesn't have (e.g. taken down), like Spotify's page would show them."""
            from core import streamer
            try:
                found = streamer.search_soundcloud(name, 20)
            except Exception:
                return []
            return [t for t in found if same(t.artist, name)]

        def fetch():
            a = deezer.find_artist(name)
            if a and not same(a.get("name"), name):
                a = None                     # a different artist with a similar name ("Abyssic" for "Abyssic Hate")
            if not a:
                from core import streamer
                try:
                    sc_albums = streamer.soundcloud_albums(name)
                except Exception:
                    sc_albums = []
                return {"tracks": elsewhere(), "releases": {"albums": [], "singles": [], "compilations": []},
                        "soundcloud_albums": sc_albums}
            releases = deezer.artist_albums(a.get("id"))
            for group in releases.values():
                for album in group:
                    album.setdefault("artist", {"name": a.get("name", name)})
            return {"tracks": deezer.top_tracks(a.get("id"), 50), "releases": releases,
                    "picture": a.get("picture_xl") or a.get("picture_big") or ""}

        def done(data):
            if self.stack.currentWidget() is not self.genre_page or self._genre_page_token != token:
                return
            if data.get("picture"):
                def photo(path):
                    if path and self._genre_page_token == token:
                        from PyQt6.QtGui import QPixmap
                        self.genre_page.set_photo(QPixmap(path))
                self.online_call(self.net.get_image, data["picture"], on_done=photo)
            sections = []
            songs = self.radio_items(data["tracks"])
            if songs:
                sections.append(("Popular", self._songs_block(songs, name, radio_seed=songs[0], shown=10), 0))
            mine = self.artist_songs(local) if local else []
            if mine:
                sections.append((f"Your songs by {name}", self._songs_block(mine, name), 0))
            sc_albums = data.get("soundcloud_albums") or []
            if sc_albums:            # an artist only on SoundCloud: its albums and EPs, each with its own cover
                sections.append(("Discography", [self._card(al["title"], " • ".join(
                    x for x in (al.get("year"), al.get("kind")) if x), al.get("cover") or "",
                    lambda al=al: self.open_soundcloud_album(al)) for al in sc_albums], 1))
            r = data["releases"]
            latest = sorted(r["albums"] + r["singles"], key=lambda a: a.get("release_date") or "", reverse=True)[:1]
            sections.append(("Latest release", [self._release_card(a) for a in latest], 1))
            sections.append(("Albums", [self._release_card(a) for a in r["albums"]], 1))
            sections.append(("Singles and EPs", [self._release_card(a) for a in r["singles"]], 1))
            sections.append(("Compilations", [self._release_card(a) for a in r["compilations"]], 1))
            if not any(s[1] for s in sections):
                self.genre_page.show_message(f"Couldn't find {name} online.")
                return
            self.genre_page.set_sections(sections)

        def failed(err):
            if self._genre_page_token != token:
                return
            if local:
                self.show_artist(local)
            else:
                self.genre_page.show_message(f"Couldn't load {name}: {err}")
        self.online_call(fetch, on_done=done, on_error=failed)

    def _release_card(self, a):
        kind = {"single": "Single", "ep": "EP", "compile": "Compilation"}.get(a.get("record_type"), "Album")
        year = (a.get("release_date") or "")[:4]
        return self._card(a.get("title", ""), f"{year} • {kind}" if year else kind,
                          a.get("cover_xl") or a.get("cover_big") or "", lambda a=a: self.open_web_album(a))

    @staticmethod
    def _genre_colour(genre):
        from .shows_page import TILE_COLOURS
        return TILE_COLOURS[(int(genre.get("id") or 0)) % len(TILE_COLOURS)]

    def _album_card(self, a):
        artist = (a.get("artist") or {}).get("name", "")
        return self._card(a.get("title", ""), artist, a.get("cover_xl") or a.get("cover_big") or "",
                          lambda a=a: self.open_web_album(a))

    def open_web_playlist(self, p):
        """A Deezer playlist from Browse: its songs (stream while online), with Save to Your Library."""
        self.show_status(f"Loading {p['title']}…", kind="info", timeout_ms=8000)

        def done(tracks):
            self._show_web_collection("Playlist", p["title"], tracks, p.get("picture_xl") or p.get("picture_big") or "")
        self.online_call(self.online.deezer.playlist_tracks, p["id"], on_done=done,
                         on_error=lambda e: self.show_status(f"⚠ Couldn't load {p['title']}: {e}", 8000))

    def open_soundcloud_album(self, album):
        """A SoundCloud album or EP, shown like any album (its songs play and download from SoundCloud)."""
        from core import streamer
        self.show_status(f"Loading {album['title']}…", kind="info", timeout_ms=8000)

        def done(tracks):
            self._show_web_collection(album.get("kind") or "Album", album["title"], tracks, album.get("cover") or "")
        self.online_call(streamer.soundcloud_album_tracks, album, on_done=done,
                         on_error=lambda e: self.show_status(f"⚠ Couldn't load {album['title']}: {e}", 8000))

    def open_web_album(self, a):
        self.show_status(f"Loading {a.get('title', '')}…", kind="info", timeout_ms=8000)

        def done(tracks):
            self._show_web_collection("Album", a.get("title", ""), tracks, a.get("cover_xl") or a.get("cover_big") or "")
        self.online_call(self.online.deezer.album_tracks, a, on_done=done,
                         on_error=lambda e: self.show_status(f"⚠ Couldn't load {a.get('title', '')}: {e}", 8000))

    def _show_web_collection(self, kind, title, tracks, cover_url):
        songs = self.radio_items(tracks)
        self.clear_status()

        def show(cover_path):
            self.collection_table.mark_pending = True
            self.collection_table.download_state = self.downloads.state
            self._show_collection(kind, title, songs, cover_path or PLACEHOLDER_IMAGE,
                                  f"{len(songs)} songs  •  stream while online  •  Save to keep it in Your Library",
                                  ("webcollection", title),
                                  extra_buttons=(("Save to Your Library",
                                                  lambda: self._save_web_collection(title, songs, cover_url), False),))
            self.fetch_covers(songs)
        cached = self.net.cached_image(cover_url) if cover_url else ""
        if cached or not cover_url:
            show(cached)
        else:
            self.online_call(self.net.get_image, cover_url, on_done=show, on_error=lambda _e: show(""))

    def _save_web_collection(self, title, songs, cover_url):
        pl = self._create_imported_playlist(title, [("track", s.track) if getattr(s, "is_remote", False)
                                                    else ("file", s.file_path) for s in songs], cover_url)
        if pl is not None:
            self.show_status(f"Saved “{pl.name}” to Your Library", kind="info", timeout_ms=5000)

    # ==================================================================================================
    # Your Library entries
    # ==================================================================================================
    def _refresh_library_when_cover_arrives(self, url):
        if url and not self.net.cached_image(url):
            self._with_image(url, lambda _pm: self._refresh_library_panel())

    def library_show_entries(self):
        """Followed shows and saved books for Your Library: dicts with kind, title, subtitle, cover path, open."""
        out = []
        if not self.online_enabled:
            pass
        else:
            for url in [s.image_url for s in self.followed_shows()] + [b.cover_url for b in self.saved_books()]:
                if url and not self.net.cached_image(url) and url not in self._covers_asked:
                    self._covers_asked.add(url)
                    self._refresh_library_when_cover_arrives(url)
        counts, extra = {}, {}
        for k, info in self.user_data.offline_info.items():
            path = self.user_data.offline.get(k)
            if not info.get("show_key") or not path or not os.path.exists(path):
                continue
            counts[info["show_key"]] = counts.get(info["show_key"], 0) + 1
            if info.get("show") and info["show_key"] not in extra:
                extra[info["show_key"]] = info
        followed = self.followed_shows()
        books = self.saved_books()
        n_eps = len(self.user_data.saved_episodes)
        if n_eps:
            out.append(dict(kind="podcast", key="your-episodes", title="Your Episodes",
                            subtitle=f"Saved episodes • {n_eps}", cover_path=PLACEHOLDER_IMAGE, obj=None,
                            downloaded=0, followed=True))
        known = {x.key for x in followed} | {x.key for x in books}
        for key, info in extra.items():                # downloaded from a show you don't follow: still listed
            if key in known:
                continue
            try:
                if info.get("kind") == "book":
                    books.append(audiobooks.Book.from_dict(info["show"]))
                else:
                    followed.append(podcasts.Show.from_dict(info["show"]))
            except Exception:
                pass

        def dl(key):
            n = counts.get(key, 0)
            return f" • {n} downloaded" if n else ""
        for s in followed:
            out.append(dict(kind="podcast", key=s.key, title=s.title,
                            subtitle=("YouTube" if s.kind == "youtube" else "Podcast") + (f" • {s.author}" if s.author else "")
                            + dl(s.key),
                            cover_path=self.net.cached_image(s.image_url) or PLACEHOLDER_IMAGE, obj=s,
                            downloaded=counts.get(s.key, 0), followed=self.is_followed(s.key)))
        for b in books:
            out.append(dict(kind="audiobook", key=b.key, title=b.title, subtitle=f"Audiobook • {b.author}" + dl(b.key),
                            cover_path=self.net.cached_image(b.cover_url) or PLACEHOLDER_IMAGE, obj=b,
                            downloaded=counts.get(b.key, 0), followed=self.is_followed(b.key)))
        return out

    def open_library_show(self, entry):
        if entry.get("key") == "your-episodes":
            self.open_your_episodes()
        elif entry["kind"] == "audiobook":
            self.open_book(entry["obj"])
        else:
            self.open_show(entry["obj"])


def _gone(widget):
    """True once Qt has deleted this widget (the page it was on was rebuilt)."""
    try:
        from PyQt6 import sip
        return sip.isdeleted(widget)
    except Exception:
        return False
