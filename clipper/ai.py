"""Claude als "Cutter": wählt virale Momente, schreibt Hooks/Captions, prüft Inhalte, findet die Facecam."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

SYSTEM = (
    "You are the head editor of a fast-growing TikTok clipping account about GTA 6 "
    "(Grand Theft Auto VI) and famous streamers playing it. You know what goes viral on TikTok: "
    "a strong hook in the first second, a clear payoff, loud genuine reactions, absurd or chaotic "
    "moments, funny fails, shocking twists, rage, wholesome surprises and moments people want to "
    "comment on. Clips must make sense without context and end right after the payoff. "
    "Never pick moments whose main appeal is nudity or sexual content: TikTok removes those. "
    "In adult-themed locations (e.g. strip clubs) only the streamer's funny reaction or the chaos "
    "around it is usable, never explicit visuals."
)

HIGHLIGHT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["clips"],
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["start", "end", "score", "hook", "reason", "peak"],
                "properties": {
                    "start": {"type": "number", "description": "seconds"},
                    "end": {"type": "number", "description": "seconds"},
                    "peak": {"type": "number", "description": "second of the biggest moment, for a zoom"},
                    "score": {"type": "integer", "description": "1-10 viral potential"},
                    "hook": {"type": "string", "description": "on-screen hook text, max 8 words"},
                    "reason": {"type": "string"},
                },
            },
        }
    },
}

REVIEW_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["is_gta6", "safety", "safety_reason", "hook", "caption", "hashtags"],
    "properties": {
        "is_gta6": {"type": "boolean"},
        "safety": {"type": "string", "enum": ["ok", "review", "reject"]},
        "safety_reason": {"type": "string"},
        "hook": {"type": "string", "description": "final on-screen hook, max 8 words"},
        "caption": {"type": "string", "description": "TikTok description, 1-2 short sentences, ends with a question"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
}

FACECAM_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["has_facecam", "x", "y", "w", "h"],
    "properties": {
        "has_facecam": {"type": "boolean"},
        "x": {"type": "number"}, "y": {"type": "number"},
        "w": {"type": "number"}, "h": {"type": "number"},
    },
}


class AI:
    def __init__(self, cfg: dict, log=print):
        self.cfg = cfg
        self.log = log
        self.enabled = bool(cfg["ai"]["enabled"]) and bool(
            os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
        self.client = None
        if self.enabled:
            import anthropic
            self.client = anthropic.Anthropic()
        elif cfg["ai"]["enabled"]:
            log("Hinweis: Kein ANTHROPIC_API_KEY gesetzt – nutze einfache Lautstärke-Heuristik statt KI.")

    # ---------- Low level ----------
    def _ask(self, content: list, schema: dict, max_tokens: int = 8000):
        try:
            resp = self.client.beta.messages.create(
                model=self.cfg["ai"]["model"],
                max_tokens=max_tokens,
                system=SYSTEM,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",  # springt bei einer Ablehnung automatisch auf ein passendes Modell
                output_config={"effort": self.cfg["ai"]["effort"],
                               "format": {"type": "json_schema", "schema": schema}},
                messages=[{"role": "user", "content": content}],
            )
        except Exception as exc:
            self.log(f"  KI-Anfrage fehlgeschlagen: {exc}")
            return None
        if resp.stop_reason == "refusal":
            self.log("  KI hat diese Anfrage abgelehnt – Clip wird übersprungen/geprüft.")
            return None
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            self.log("  KI-Antwort war kein gültiges JSON.")
            return None

    @staticmethod
    def _image(path: Path) -> dict:
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                            "data": base64.standard_b64encode(path.read_bytes()).decode()}}

    # ---------- High level ----------
    def pick_highlights(self, *, title: str, creator: str, duration: float, timed_text: str,
                        peaks: list[dict], max_clips: int) -> list[dict]:
        lim = self.cfg["limits"]
        if not self.enabled:
            return heuristic_highlights(peaks, duration, lim, max_clips)
        trends = ", ".join(self.cfg["trend_keywords"]) or "-"
        lang = self.cfg["ai"]["language"]
        prompt = (
            f"Source: '{title}' by {creator}, length {duration:.0f}s.\n"
            f"Topics that are trending right now (prefer them if the moment is genuinely good): {trends}\n\n"
            f"Loudest moments (seconds, dB above median - screams, laughs, explosions):\n"
            f"{json.dumps(peaks)}\n\n"
            f"Transcript with timestamps:\n{timed_text or '(no speech detected)'}\n\n"
            f"Pick up to {max_clips} clips with the highest viral potential for TikTok. Each clip "
            f"{lim['min_clip_seconds']}-{lim['max_clip_seconds']}s long, start 1-2s before the setup, "
            f"end right after the payoff/reaction, no overlap. Only include clips with score >= 6. "
            f"If the source is not GTA 6 content, return fewer or no clips. "
            f"Write the hook in language '{lang}': curiosity-driven, punchy, e.g. 'He did NOT expect this'."
        )
        data = self._ask([{"type": "text", "text": prompt}], HIGHLIGHT_SCHEMA)
        if data is None:
            return heuristic_highlights(peaks, duration, lim, max_clips)
        clips = []
        for c in sorted(data["clips"], key=lambda c: c["score"], reverse=True)[:max_clips]:
            start = max(0.0, float(c["start"]))
            end = min(duration, float(c["end"]))
            end = min(end, start + lim["max_clip_seconds"])
            if end - start >= lim["min_clip_seconds"] * 0.8:
                c.update(start=start, end=end)
                clips.append(c)
        return clips

    def review(self, *, frames: list[Path], transcript: str, title: str, creator: str, hook: str) -> dict:
        default = {"is_gta6": True, "safety": "ok", "safety_reason": "", "hook": hook,
                   "caption": f"{creator} in GTA 6 😂 Was hättest du gemacht?",
                   "hashtags": ["gta6", "gtavi", "gta", "gaming", "fyp", creator.lower().replace(" ", "")]}
        if not self.enabled:
            return default
        lang = self.cfg["ai"]["language"]
        content = [self._image(f) for f in frames]
        content.append({"type": "text", "text": (
            f"These are frames from a finished short clip from '{title}' by streamer {creator}.\n"
            f"Clip transcript: {transcript or '(none)'}\nProposed hook: {hook}\n\n"
            "1) is_gta6: is this GTA 6 gameplay (or a streamer reacting to it)?\n"
            "2) safety: 'reject' if it shows nudity/explicit sexual content or would clearly violate "
            "TikTok guidelines; 'review' if borderline (suggestive scenes, strong slurs, real violence); "
            "else 'ok'.\n"
            f"3) Improve the hook if you can (language '{lang}', max 8 words).\n"
            f"4) caption in '{lang}': short, curiosity + a question that triggers comments; credit the "
            "streamer by name.\n5) 5-8 hashtags without '#', mix of broad (gta6, fyp) and specific."
        )})
        data = self._ask(content, REVIEW_SCHEMA, max_tokens=4000)
        return data or {**default, "safety": "review", "safety_reason": "KI-Prüfung nicht möglich"}

    def find_facecam(self, frame: Path):
        """Box (Anteile 0-1) der Facecam im Bild oder None."""
        if not self.enabled:
            return None
        data = self._ask([self._image(frame), {"type": "text", "text": (
            "This is a frame from a gaming livestream. Is there a webcam/facecam overlay showing the "
            "streamer's face? If yes, return its bounding box as fractions of the image width/height "
            "(x,y = top-left corner). Return a tight box around the camera only. If no, has_facecam=false "
            "and zeros.")}], FACECAM_SCHEMA, max_tokens=2000)
        if not data or not data["has_facecam"] or data["w"] < 0.05 or data["h"] < 0.05:
            return None
        return {k: float(data[k]) for k in ("x", "y", "w", "h")}


def heuristic_highlights(peaks: list[dict], duration: float, lim: dict, max_clips: int) -> list[dict]:
    """Ohne KI: Fenster um die lautesten Momente."""
    clips = []
    target = min(lim["max_clip_seconds"], max(lim["min_clip_seconds"], 25))
    if duration <= lim["max_clip_seconds"] + 5:
        return [{"start": 0.0, "end": duration, "peak": duration / 2, "score": 6,
                 "hook": "Wait for it… 😳", "reason": "kurzer Clip"}]
    for p in sorted(peaks, key=lambda p: p["db_over_median"], reverse=True):
        start = max(0.0, p["t"] - target * 0.7)
        end = min(duration, start + target)
        if any(not (end <= c["start"] or start >= c["end"]) for c in clips):
            continue
        clips.append({"start": start, "end": end, "peak": p["t"], "score": 6,
                      "hook": "Wait for it… 😳", "reason": "lauter Moment"})
        if len(clips) >= max_clips:
            break
    return clips
