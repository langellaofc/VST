"""Offline-Demo: baut ein künstliches "Stream"-Video und rendert daraus Test-Clips in allen Layouts."""
from __future__ import annotations

import json
from pathlib import Path

from . import media, transcribe
from .render import render

SCRIPT = ("bro what is he doing right now no way he just stole the police car "
          "and drove it into the ocean LETS GO that is actually insane chat").split()


def demo(cfg: dict) -> int:
    work = Path(cfg["data_dir"]) / "work"
    work.mkdir(parents=True, exist_ok=True)
    src = work / "demo_stream.mp4"
    if not src.exists():
        # 16:9-"Gameplay" mit einer Fake-Facecam unten rechts und einem lauten Moment bei 8 s
        media.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=16",
            "-f", "lavfi", "-i", "color=c=0x8844aa:s=480x270:r=30:d=16",
            "-f", "lavfi", "-i", "sine=f=220:d=16",
            "-filter_complex",
            "[1:v]drawbox=x=0:y=0:w=iw:h=ih:color=white:t=6,drawtext=text='FACECAM':fontcolor=white:"
            "fontsize=48:x=(w-tw)/2:y=(h-th)/2[cam];[0:v][cam]overlay=W-w-30:H-h-30[v];"
            "[2:a]volume='if(between(t,8,9.5),1.0,0.08)':eval=frame[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
            str(src)])
    words = [{"w": w, "s": round(1.0 + i * 0.42, 2), "e": round(1.0 + i * 0.42 + 0.36, 2)}
             for i, w in enumerate(SCRIPT)]
    info = media.probe(src)
    cam = {"x": (1920 - 480 - 30) / 1920, "y": (1080 - 270 - 30) / 1080, "w": 480 / 1920, "h": 270 / 1080}
    peaks = media.loud_peaks(media.loudness_curve(src), top=1)
    peak = peaks[0]["t"] if peaks else 8.0
    out_dir = Path(cfg["output_dir"]) / "demo"
    out_dir.mkdir(parents=True, exist_ok=True)
    for layout in ("split", "blur", "fill"):
        out = out_dir / f"demo-{layout}.mp4"
        render(src=src, start=0.5, end=15.5, words=transcribe.slice_words(words, 0.5, 15.5),
               hook="He did NOT expect this", peak=peak, layout=layout, cam=cam,
               credit="twitch.tv/demo_streamer", style=cfg["style"], out=out, workdir=work,
               src_w=info["width"], src_h=info["height"], has_audio=True)
        print(f"✔ {out}")
    (out_dir / "demo.json").write_text(json.dumps({"peak": peak}, indent=2))
    return 0
