"""Spracherkennung mit Wort-Zeitstempeln (faster-whisper, läuft lokal auf dem Mac)."""
from __future__ import annotations

import json
from pathlib import Path

_MODEL = None


def _model(name: str):
    global _MODEL
    if _MODEL is None:
        from faster_whisper import WhisperModel
        _MODEL = WhisperModel(name, device="auto", compute_type="int8")
    return _MODEL


def transcribe(path: Path, cfg: dict, log=print) -> list[dict]:
    """Liefert [{w, s, e}, …]. Ergebnis wird neben der Datei zwischengespeichert."""
    import hashlib
    key = hashlib.sha1(str(path.resolve()).encode()).hexdigest()[:16]
    cache = Path(cfg["data_dir"]) / "work" / f"{key}.words.json"
    cache.parent.mkdir(parents=True, exist_ok=True)
    if cache.exists():
        return json.loads(cache.read_text())
    log(f"  Transkribiere {path.name} (Modell {cfg['transcribe']['model']}) …")
    segments, _info = _model(cfg["transcribe"]["model"]).transcribe(
        str(path), word_timestamps=True, vad_filter=True, language=cfg["transcribe"]["language"],
    )
    words = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append({"w": text, "s": round(w.start, 2), "e": round(w.end, 2)})
    cache.write_text(json.dumps(words))
    return words


def as_timed_text(words: list[dict], every: float = 5.0) -> str:
    """Kompakter Text mit Zeitmarken für die KI: "[12.0] text text … [17.0] …"."""
    lines, cur, mark = [], [], None
    for w in words:
        if mark is None or w["s"] - mark >= every:
            if cur:
                lines.append(f"[{mark:.1f}] " + " ".join(cur))
            cur, mark = [], w["s"]
        cur.append(w["w"])
    if cur:
        lines.append(f"[{mark:.1f}] " + " ".join(cur))
    return "\n".join(lines)


def slice_words(words: list[dict], start: float, end: float) -> list[dict]:
    """Wörter im Bereich, Zeitstempel relativ zu `start`."""
    out = []
    for w in words:
        if w["e"] > start and w["s"] < end:
            out.append({"w": w["w"], "s": max(0.0, w["s"] - start), "e": min(end, w["e"]) - start})
    return out
