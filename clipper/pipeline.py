"""Ablauf: Quellen -> Highlights -> Schnitt -> Prüfung -> Ablage."""
from __future__ import annotations

import datetime as dt
import re
import shutil
from pathlib import Path

from . import media, sources, transcribe
from .ai import AI
from .deliver import deliver
from .render import render
from .state import State


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


class Pipeline:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.state = State(cfg["data_dir"])
        self.ai = AI(cfg, log)
        self.work = Path(cfg["data_dir"]) / "work"
        self.work.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ public
    def run(self) -> int:
        lim = self.cfg["limits"]
        budget = min(lim["clips_per_run"], lim["clips_per_day"] - self.state.clips_today())
        if budget <= 0:
            log("Tageslimit erreicht – nichts zu tun.")
            return 0
        items: list[sources.Item] = []
        for src in self.cfg["sources"]:
            found = [i for i in sources.collect(src, log) if not self.state.is_seen(i.id)]
            log(f"Quelle {src.get('name') or src.get('type')}: {len(found)} neue Einträge")
            items.extend(found)
        # Kurze Top-Clips zuerst (schon von der Community als lustig "gewählt"), dann VODs
        items.sort(key=lambda i: (i.is_long, -i.views))
        made, vods = 0, 0
        for item in items:
            if made >= budget:
                break
            if item.is_long:
                if vods >= lim["vods_per_run"]:
                    continue
                vods += 1
            made += self.process(item, max_clips=budget - made)
        log(f"Fertig: {made} neue Clips.")
        self._cleanup()
        return made

    def process(self, item: sources.Item, max_clips: int = 3) -> int:
        log(f"▶ {item.creator}: {item.title[:70]}")
        try:
            sources.resolve_duration(item)
            made = self._process_long(item, max_clips) if item.is_long else self._process_short(item)
        except Exception as exc:
            log(f"  Fehler: {exc}")
            made = 0
        self.state.mark_seen(item.id)
        return made

    # ----------------------------------------------------------------- helpers
    def _process_short(self, item: sources.Item) -> int:
        video = sources.download(item, self.work)
        words = transcribe.transcribe(video, self.cfg, log)
        info = media.probe(video)
        peaks = media.loud_peaks(media.loudness_curve(video), top=8, min_gap=3)
        picks = self.ai.pick_highlights(title=item.title, creator=item.creator, duration=info["duration"],
                                        timed_text=transcribe.as_timed_text(words, 2.0), peaks=peaks,
                                        max_clips=1)
        if not picks:
            log("  Kein starker Moment gefunden.")
            return 0
        return self._make(item, video, info, words, picks[0])

    def _process_long(self, item: sources.Item, max_clips: int) -> int:
        # 1) nur Ton laden -> transkribieren -> Momente wählen (spart viel Download)
        audio = sources.download(item, self.work, audio_only=True, tag="audio")
        words = transcribe.transcribe(audio, self.cfg, log)
        peaks = media.loud_peaks(media.loudness_curve(audio), top=30, min_gap=30)
        picks = self.ai.pick_highlights(title=item.title, creator=item.creator, duration=item.duration,
                                        timed_text=transcribe.as_timed_text(words, 6.0), peaks=peaks,
                                        max_clips=max_clips)
        made = 0
        for i, pick in enumerate(picks):
            # 2) nur den gewählten Abschnitt in Video-Qualität laden
            pad = 2.0
            a, b = max(0.0, pick["start"] - pad), pick["end"] + pad
            video = sources.download(item, self.work, section=(a, b), tag=f"sec{i}") if item.url else item.path
            info = media.probe(video)
            offset = a if item.url else 0.0
            local = {**pick, "start": pick["start"] - offset, "end": pick["end"] - offset,
                     "peak": pick.get("peak", pick["start"]) - offset}
            shifted = [{"w": w["w"], "s": w["s"] - offset, "e": w["e"] - offset} for w in words
                       if a <= w["s"] <= b] if item.url else words
            made += self._make(item, video, info, shifted, local, suffix=f"-{i + 1}")
        return made

    def _layout(self, item: sources.Item, video: Path, info: dict):
        layout = item.source.get("layout") or self.cfg["style"]["layout"]
        cam = item.source.get("facecam")  # manuell: {x,y,w,h} als Anteile
        if layout in ("auto", "split") and not cam:
            cam = self.state.get_facecam(item.creator)
            if cam == "unknown":
                frame = media.extract_frame(video, min(5.0, info["duration"] / 2), self.work / "cam.jpg")
                cam = self.ai.find_facecam(frame) if self.ai.enabled else None
                if self.ai.enabled:
                    self.state.set_facecam(item.creator, cam)
                log(f"  Facecam {'gefunden' if cam else 'nicht gefunden'}")
        if layout == "auto":
            layout = "split" if cam else "blur"
        if layout == "split" and not cam:
            layout = "blur"
        return layout, cam

    def _make(self, item, video: Path, info: dict, words: list[dict], pick: dict, suffix: str = "") -> int:
        start, end = max(0.0, pick["start"]), min(info["duration"], pick["end"])
        if end - start < 5:
            return 0
        clip_words = transcribe.slice_words(words, start, end)
        layout, cam = self._layout(item, video, info)

        # Kontrollbilder für die KI-Prüfung
        frames = [media.extract_frame(video, start + (end - start) * f, self.work / f"f{k}.jpg", 768)
                  for k, f in enumerate((0.2, 0.5, 0.8))]
        review = self.ai.review(frames=frames, transcript=" ".join(w["w"] for w in clip_words),
                                title=item.title, creator=item.creator, hook=pick.get("hook", ""))
        if review["safety"] == "reject" or (item.source.get("require_gta6", True) and not review["is_gta6"]):
            log(f"  Verworfen ({review.get('safety_reason') or 'kein GTA 6'}).")
            return 0

        day = dt.date.today().isoformat()
        folder = Path(self.cfg["output_dir"]) / ("ready" if review["safety"] == "ok" else "review") / day
        folder.mkdir(parents=True, exist_ok=True)
        name = _slug(f"{item.creator}-{review['hook'] or item.title}")[:60] + suffix
        out = folder / f"{name}.mp4"
        credit = item.source.get("credit") or (f"twitch.tv/{item.source['channel']}"
                                               if item.source.get("channel") else None)
        log(f"  Rendere {layout}-Layout: {end - start:.0f}s – „{review['hook']}“")
        render(src=video, start=start, end=end, words=clip_words, hook=review["hook"], peak=pick.get("peak"),
               layout=layout, cam=cam, credit=credit, style=self.cfg["style"], out=out, workdir=self.work,
               src_w=info["width"], src_h=info["height"], has_audio=info["has_audio"])
        status = "ready" if review["safety"] == "ok" else "review"
        self.state.add_clip(out, item.id, item.creator, status)
        if status == "ready":
            deliver(out, review, self.cfg, log)
        else:
            out.with_suffix(".txt").write_text(
                f"BITTE PRÜFEN: {review.get('safety_reason')}\n\n{review.get('caption')}\n", encoding="utf-8")
        log(f"  ✔ {out}")
        return 1

    def _cleanup(self) -> None:
        """Downloads älter als 2 Tage löschen, damit die Platte nicht vollläuft."""
        cutoff = dt.datetime.now().timestamp() - 2 * 86400
        for p in self.work.glob("*"):
            if p.is_file() and p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)
            elif p.is_dir() and p.stat().st_mtime < cutoff:
                shutil.rmtree(p, ignore_errors=True)


def _slug(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_]+", "-", text) or "clip"
