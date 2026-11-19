"""Kleine ffmpeg/ffprobe-Helfer."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Befehl fehlgeschlagen: {' '.join(cmd[:4])} …\n{proc.stderr[-2000:]}")


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    info = json.loads(out)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    return {
        "duration": float(info["format"].get("duration", 0)),
        "width": int(video["width"]) if video else 0,
        "height": int(video["height"]) if video else 0,
        "has_audio": audio is not None,
    }


def extract_frame(path: Path, t: float, out: Path, width: int = 1280) -> Path:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(t, 0):.2f}", "-i", str(path),
         "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", str(out)])
    return out


def loudness_curve(path: Path, step: float = 0.5) -> np.ndarray:
    """Lautstärke (dB) pro `step` Sekunden – Schreie/Lacher/Explosionen = Peaks."""
    sr = 8000
    proc = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
         "-f", "s16le", "-"], capture_output=True, check=True,
    )
    pcm = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    hop = int(sr * step)
    if len(pcm) < hop:
        return np.array([-90.0])
    frames = pcm[: len(pcm) // hop * hop].reshape(-1, hop)
    rms = np.sqrt((frames ** 2).mean(axis=1)) + 1e-9
    return 20 * np.log10(rms)


def loud_peaks(curve: np.ndarray, step: float = 0.5, top: int = 25, min_gap: float = 20.0) -> list[dict]:
    """Die lautesten Momente (mit Mindestabstand), relativ zum Median."""
    if curve.size == 0:
        return []
    base = float(np.median(curve))
    order = np.argsort(curve)[::-1]
    peaks: list[dict] = []
    for idx in order:
        t = idx * step
        if all(abs(t - p["t"]) >= min_gap for p in peaks):
            peaks.append({"t": round(t, 1), "db_over_median": round(float(curve[idx]) - base, 1)})
        if len(peaks) >= top:
            break
    return sorted(peaks, key=lambda p: p["t"])
