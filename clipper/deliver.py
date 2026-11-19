"""Legt fertige Clips ab und schickt sie aufs Handy (Fotos/iCloud, Mitteilung, optional Telegram)."""
from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path

IS_MAC = platform.system() == "Darwin"


def caption_text(review: dict) -> str:
    tags = " ".join("#" + t.lstrip("#").replace(" ", "") for t in review.get("hashtags", []))
    return f"{review.get('caption', '').strip()}\n\n{tags}".strip()


def deliver(video: Path, review: dict, cfg: dict, log=print) -> None:
    text = caption_text(review)
    video.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    d = cfg["delivery"]
    if IS_MAC and d.get("photos_import"):
        _osascript(f'tell application "Photos" to import POSIX file "{video}" skip check duplicates true')
    if IS_MAC and d.get("notify"):
        _osascript(f'display notification "{_q(review.get("hook", "Neuer Clip"))}" '
                   f'with title "Neuer TikTok-Clip bereit 🎬"')
    tg = d.get("telegram", {})
    if tg.get("enabled"):
        _telegram(video, text, tg, log)


def _q(s: str) -> str:
    return s.replace("\\", "").replace('"', "'")


def _osascript(script: str) -> None:
    subprocess.run(["osascript", "-e", script], capture_output=True)


def _telegram(video: Path, text: str, tg: dict, log) -> None:
    import httpx
    token = os.environ.get(tg.get("bot_token_env", "TELEGRAM_BOT_TOKEN"), "")
    if not token or not tg.get("chat_id"):
        log("  Telegram: Token oder chat_id fehlt – übersprungen.")
        return
    try:
        with video.open("rb") as fh:
            r = httpx.post(f"https://api.telegram.org/bot{token}/sendVideo",
                           data={"chat_id": tg["chat_id"], "caption": text[:1000], "supports_streaming": "true"},
                           files={"video": (video.name, fh, "video/mp4")}, timeout=300)
        if r.status_code != 200:
            log(f"  Telegram-Fehler {r.status_code}: {r.text[:200]}")
    except Exception as exc:
        log(f"  Telegram-Fehler: {exc}")
