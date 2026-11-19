"""Holt neues Material: Twitch-Top-Clips, Twitch/YouTube-VODs, einzelne URLs, eigene Aufnahmen."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import yt_dlp

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
SHORT_MAX = 120  # Sekunden – alles darüber gilt als "langes" Video (VOD)


@dataclass
class Item:
    id: str
    title: str
    creator: str
    url: str | None = None
    path: Path | None = None
    duration: float = 0.0
    views: int = 0
    source: dict = field(default_factory=dict)

    @property
    def is_long(self) -> bool:
        return self.duration > SHORT_MAX


def _ydl(extra: dict | None = None) -> yt_dlp.YoutubeDL:
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": "in_playlist"}
    opts.update(extra or {})
    return yt_dlp.YoutubeDL(opts)


def _playlist(url: str, limit: int) -> list[dict]:
    with _ydl({"playlistend": limit}) as ydl:
        info = ydl.extract_info(url, download=False)
    return [e for e in (info.get("entries") or []) if e]


def collect(source: dict, log) -> list[Item]:
    kind = source.get("type")
    creator = source.get("name") or source.get("channel") or "gameplay"
    items: list[Item] = []
    try:
        if kind == "twitch_clips":
            rng = source.get("range", "24hr")  # 24hr / 7d / 30d / all
            url = f"https://www.twitch.tv/{source['channel']}/clips?filter=clips&range={rng}"
            for e in _playlist(url, int(source.get("limit", 20))):
                views = int(e.get("view_count") or 0)
                if views < int(source.get("min_views", 0)):
                    continue
                if not _title_ok(e.get("title", ""), source):
                    continue
                items.append(Item(id=f"twitch:{e.get('id')}", title=e.get("title", ""), creator=creator,
                                  url=e.get("url") or e.get("webpage_url"),
                                  duration=float(e.get("duration") or 30), views=views, source=source))
            items.sort(key=lambda i: i.views, reverse=True)
        elif kind == "twitch_vods":
            url = f"https://www.twitch.tv/{source['channel']}/videos?filter=archives&sort=time"
            for e in _playlist(url, int(source.get("limit", 2))):
                if not _title_ok(e.get("title", ""), source):
                    continue
                items.append(Item(id=f"twitchvod:{e.get('id')}", title=e.get("title", ""), creator=creator,
                                  url=e.get("url") or e.get("webpage_url"),
                                  duration=float(e.get("duration") or 7200), source=source))
        elif kind == "youtube":
            # Kanal-URL (…/streams oder …/videos) oder Playlist
            for e in _playlist(source["url"], int(source.get("limit", 3))):
                if not _title_ok(e.get("title", ""), source):
                    continue
                items.append(Item(id=f"yt:{e.get('id')}", title=e.get("title", ""), creator=creator,
                                  url=e.get("url") or f"https://www.youtube.com/watch?v={e.get('id')}",
                                  duration=float(e.get("duration") or 3600), source=source))
        elif kind == "urls":
            for url in source.get("urls", []):
                items.append(Item(id="url:" + hashlib.sha1(url.encode()).hexdigest()[:16], title=url,
                                  creator=creator, url=url, duration=float(source.get("duration", 0)),
                                  source=source))
        elif kind == "folder":
            folder = Path(source["path"]).expanduser()
            for f in sorted(folder.glob("*")):
                if f.suffix.lower() in VIDEO_EXT:
                    st = f.stat()
                    fid = hashlib.sha1(f"{f}:{st.st_size}:{st.st_mtime}".encode()).hexdigest()[:16]
                    items.append(Item(id=f"file:{fid}", title=f.stem, creator=creator, path=f, source=source))
        else:
            log(f"Unbekannter Quellentyp: {kind}")
    except Exception as exc:  # Netzwerk/Plattform-Fehler sollen den Lauf nicht abbrechen
        log(f"Quelle {creator} ({kind}) übersprungen: {exc}")
    return items


def _title_ok(title: str, source: dict) -> bool:
    words = [w.lower() for w in source.get("title_must_contain", [])]
    return not words or any(w in title.lower() for w in words)


def resolve_duration(item: Item) -> None:
    if item.duration:
        return
    if item.path:
        from .media import probe
        item.duration = probe(item.path)["duration"]
        return
    with _ydl({"extract_flat": False}) as ydl:
        info = ydl.extract_info(item.url, download=False)
    item.duration = float(info.get("duration") or 0)
    item.title = info.get("title") or item.title


def download(item: Item, workdir: Path, audio_only: bool = False,
             section: tuple[float, float] | None = None, tag: str = "") -> Path:
    """Lädt das Video (oder nur Ton / nur einen Abschnitt) herunter."""
    if item.path:
        return item.path
    workdir.mkdir(parents=True, exist_ok=True)
    safe = hashlib.sha1((item.id + tag).encode()).hexdigest()[:12]
    template = str(workdir / f"{safe}.%(ext)s")
    opts = {
        "quiet": True, "no_warnings": True, "outtmpl": template, "noplaylist": True,
        "format": "bestaudio/best" if audio_only else
                  "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/bv*+ba/b",
        "merge_output_format": "mp4",
    }
    if section:
        from yt_dlp.utils import download_range_func
        opts["download_ranges"] = download_range_func(None, [section])
        opts["force_keyframes_at_cuts"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(item.url, download=True)
        path = Path(ydl.prepare_filename(info))
    if not path.exists():  # nach dem Mergen kann die Endung abweichen
        cands = sorted(workdir.glob(f"{safe}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        path = cands[0]
    return path
