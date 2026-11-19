"""Rendert den fertigen 9:16-Clip mit ffmpeg: Layout, Zoom-Punch, Untertitel, Hook, Sounds, Fortschrittsbalken."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .subtitles import W, H, build_ass

CAM_H = 640  # Höhe der Facecam-Zone im Split-Layout
FPS = 30


def _sfx(assets: Path) -> dict[str, Path]:
    """Erzeugt lizenzfreie Soundeffekte synthetisch (einmalig)."""
    assets.mkdir(parents=True, exist_ok=True)
    recipes = {
        "boom": "sine=f=50:d=0.7,volume=6,afade=t=out:st=0.05:d=0.65",
        "whoosh": "anoisesrc=d=0.45:c=pink:a=0.6,highpass=f=700,lowpass=f=6000,"
                  "afade=t=in:d=0.3,afade=t=out:st=0.3:d=0.15",
    }
    out = {}
    for name, graph in recipes.items():
        p = assets / f"{name}.wav"
        if not p.exists():
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", graph,
                            "-ar", "48000", "-ac", "2", str(p)], check=True)
        out[name] = p
    return out


def positions(layout: str) -> dict:
    if layout == "split":
        return {"hook": (W // 2, 150), "sub": (W // 2, CAM_H + 10), "credit": (W // 2, H - 70)}
    if layout == "blur":
        return {"hook": (W // 2, 400), "sub": (W // 2, 1540), "credit": (W // 2, H - 70)}
    return {"hook": (W // 2, 330), "sub": (W // 2, 1300), "credit": (W // 2, H - 70)}  # fill


def _video_graph(layout: str, src_w: int, src_h: int, cam: dict | None) -> str:
    if layout == "split" and cam:
        cx, cy = int(cam["x"] * src_w), int(cam["y"] * src_h)
        cw, ch = max(16, int(cam["w"] * src_w)), max(16, int(cam["h"] * src_h))
        game_h = H - CAM_H
        return (
            f"[0:v]fps={FPS},split=2[c][g];"
            f"[c]crop={cw}:{ch}:{cx}:{cy},scale={W}:{CAM_H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{CAM_H},setsar=1[cam];"
            f"[g]scale=-2:{game_h},crop={W}:{game_h},setsar=1[game];"
            f"[cam][game]vstack=inputs=2[base]"
        )
    if layout == "blur":
        band_h = 900
        return (
            f"[0:v]fps={FPS},split=2[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"boxblur=24:3,eq=brightness=-0.12:saturation=1.2,setsar=1[bg];"
            f"[b]scale=-2:{band_h},crop='min(iw,{int(W * 1.0)})':{band_h},setsar=1[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[base]"
        )
    # fill: Mitte des Bildes auf 9:16 zuschneiden
    return (f"[0:v]fps={FPS},scale=-2:{H},crop={W}:{H},setsar=1[base]")


def render(*, src: Path, start: float, end: float, words: list[dict], hook: str, peak: float | None,
           layout: str, cam: dict | None, credit: str | None, style: dict, out: Path, workdir: Path,
           src_w: int, src_h: int, has_audio: bool) -> Path:
    dur = end - start
    workdir.mkdir(parents=True, exist_ok=True)
    ass_path = workdir / (out.stem + ".ass")
    ass_path.write_text(build_ass(words=words, duration=dur, style=style, layout_pos=positions(layout),
                                  hook=hook, credit=credit if style.get("credit") else None),
                        encoding="utf-8")

    graph = [_video_graph(layout, src_w, src_h, cam)]
    last = "base"

    # Leichter Dauer-Zoom + "Punch-in" auf den Höhepunkt
    if style.get("zoom_punches"):
        z = f"(1+0.05*it/{dur:.2f})"
        if peak is not None and 0 <= peak - start < dur:
            p = peak - start - 0.15
            z += (f"+if(between(it,{p:.2f},{p + 0.8:.2f}),0.16,"
                  f"if(between(it,{p + 0.8:.2f},{p + 1.1:.2f}),0.16*(1-(it-{p + 0.8:.2f})/0.3),0))")
        graph.append(f"[{last}]zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                     f"s={W}x{H}:fps={FPS}[zoomed]")
        last = "zoomed"

    if style.get("progress_bar"):
        color = style["highlight_color"].lstrip("#")
        graph.append(f"color=c=0x{color}:s={W}x14:r={FPS}:d={dur:.2f}[bar]")
        graph.append(f"[{last}][bar]overlay=x='-W+W*t/{dur:.2f}':y=H-14:shortest=1[barred]")
        last = "barred"

    fonts = f":fontsdir='{_esc(style['fonts_dir'])}'" if style.get("fonts_dir") else ""
    graph.append(f"[{last}]ass=filename='{_esc(ass_path.name)}'{fonts},format=yuv420p[vout]")

    # Audio
    inputs = ["-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", str(src)]
    if has_audio:
        graph.append("[0:a]aresample=48000,loudnorm=I=-14:TP=-1.5:LRA=11[main]")
    else:
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.2f}[main]")
    mix = ["[main]"]
    if style.get("sound_effects"):
        sfx = _sfx(workdir.parent / "assets")
        cues = [("whoosh", 0.0, 0.5)]
        if peak is not None and 0 <= peak - start < dur:
            cues.append(("boom", max(0.0, peak - start - 0.15), 0.9))
        for i, (name, at, vol) in enumerate(cues, start=1):
            inputs += ["-i", str(sfx[name])]
            ms = int(at * 1000)
            graph.append(f"[{i}:a]volume={vol},adelay={ms}|{ms}[s{i}]")
            mix.append(f"[s{i}]")
    graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,"
                 f"alimiter=limit=0.95[aout]")

    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs,
           "-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]",
           "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-profile:v", "high", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", str(out.resolve())]
    proc = subprocess.run(cmd, cwd=ass_path.parent, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg-Render fehlgeschlagen:\n" + proc.stderr[-3000:])
    return out


def _esc(path: str) -> str:
    return str(path).replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")
