"""Lädt config.yaml und füllt fehlende Werte mit Standardwerten."""
from __future__ import annotations

import copy
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS: dict = {
    "data_dir": "data",
    "output_dir": "output",
    # Quellen: siehe config.example.yaml
    "sources": [],
    "limits": {
        "clips_per_run": 4,
        "clips_per_day": 8,
        "min_clip_seconds": 12,
        "max_clip_seconds": 55,
        "vods_per_run": 1,
    },
    # Themen, die gerade gut laufen – die KI bevorzugt solche Momente
    "trend_keywords": [],
    "ai": {
        "enabled": True,
        "model": "claude-opus-5-5",
        "effort": "medium",
        "language": "de",  # Sprache für Beschreibung/Hashtags
    },
    "transcribe": {
        "model": "small",  # tiny / base / small / medium / large-v3
        "language": None,  # None = automatisch erkennen
    },
    "style": {
        "layout": "auto",  # auto / split / blur / fill
        "font": "Arial Black",
        "fonts_dir": None,
        "subtitle_size": 92,
        "highlight_color": "#FFE600",
        "hook_seconds": 3.0,
        "zoom_punches": True,
        "sound_effects": True,
        "progress_bar": True,
        "credit": True,
        "uppercase": True,
        "words_per_chunk": 3,
    },
    "delivery": {
        "photos_import": False,  # macOS: Clip in die Fotos-App -> iCloud -> iPhone
        "notify": True,          # macOS-Mitteilung
        "telegram": {"enabled": False, "bot_token_env": "TELEGRAM_BOT_TOKEN", "chat_id": ""},
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load(path: str | os.PathLike | None = None) -> dict:
    path = Path(path) if path else ROOT / "config.yaml"
    user = {}
    if path.exists():
        user = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cfg = _merge(DEFAULTS, user)
    for key in ("data_dir", "output_dir"):
        p = Path(os.path.expanduser(str(cfg[key])))
        cfg[key] = p if p.is_absolute() else (ROOT / p)
        cfg[key].mkdir(parents=True, exist_ok=True)
    return cfg
