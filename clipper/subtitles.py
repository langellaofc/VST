"""Erzeugt ASS-Untertitel im TikTok-Stil: wenige Wörter, aktives Wort farbig + "Pop"-Animation."""
from __future__ import annotations

import re

W, H = 1080, 1920
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _clean(text: str) -> str:
    return _EMOJI.sub("", text).replace("{", "(").replace("}", ")").replace("\\", "").strip()


def chunk_words(words: list[dict], max_words: int = 3, max_chars: int = 18) -> list[list[dict]]:
    chunks, cur = [], []
    for w in words:
        gap = cur and (w["s"] - cur[-1]["e"] > 0.45)
        too_long = cur and len(" ".join(x["w"] for x in cur + [w])) > max_chars
        if cur and (len(cur) >= max_words or gap or too_long):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["w"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def build_ass(*, words: list[dict], duration: float, style: dict, layout_pos: dict,
              hook: str, credit: str | None) -> str:
    font = style["font"]
    size = int(style["subtitle_size"])
    hi = ass_color(style["highlight_color"])
    white = ass_color("#FFFFFF")
    black = ass_color("#000000")
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},{size},{white},{white},{black},{ass_color('#000000', 0x60)},-1,0,0,0,100,100,1,0,1,7,4,5,60,60,0,1
Style: Hook,{font},{int(size * 0.95)},{black},{black},{white},{white},-1,0,0,0,100,100,0,0,3,18,0,5,80,80,0,1
Style: Credit,{font},34,{ass_color('#FFFFFF', 0x40)},{white},{black},{black},-1,0,0,0,100,100,1,0,1,3,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    upper = style.get("uppercase", True)
    sx, sy = layout_pos["sub"]
    hook_end = float(style["hook_seconds"])

    # Hook (erste Sekunden) mit kleinem Pop-in
    hook = _clean(hook)
    if hook:
        hx, hy = layout_pos["hook"]
        txt = hook.upper() if upper else hook
        events.append(
            f"Dialogue: 2,{_ts(0)},{_ts(min(hook_end, duration))},Hook,,0,0,0,,"
            f"{{\\pos({hx},{hy})\\fscx80\\fscy80\\t(0,120,\\fscx105\\fscy105)\\t(120,200,\\fscx100\\fscy100)}}{txt}"
        )

    # Wort-für-Wort-Untertitel
    chunks = chunk_words(words, int(style.get("words_per_chunk", 3)))
    for ci, chunk in enumerate(chunks):
        nxt = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else None
        texts = [_clean(w["w"]) for w in chunk]
        if upper:
            texts = [t.upper() for t in texts]
        for i, w in enumerate(chunk):
            start = w["s"]
            if i + 1 < len(chunk):
                end = chunk[i + 1]["s"]
            else:  # letzte Wortgruppe stehen lassen, bis die nächste kommt (kein Flackern)
                end = max(w["e"] + 0.3, w["s"] + 0.3)
                if nxt is not None:
                    end = nxt if nxt - w["e"] < 0.8 else min(end, nxt)
            if end <= start:
                continue
            parts = []
            for j, t in enumerate(texts):
                if not t:
                    continue
                if j == i:
                    parts.append(f"{{\\c{hi}\\fscx88\\fscy88\\t(0,90,\\fscx112\\fscy112)"
                                 f"\\t(90,170,\\fscx100\\fscy100)}}{t}{{\\c{white}\\fscx100\\fscy100}}")
                else:
                    parts.append(t)
            if parts:
                events.append(f"Dialogue: 1,{_ts(start)},{_ts(min(end, duration))},Sub,,0,0,0,,"
                              f"{{\\pos({sx},{sy})}}" + " ".join(parts))

    if credit:
        cx, cy = layout_pos["credit"]
        events.append(f"Dialogue: 0,{_ts(0)},{_ts(duration)},Credit,,0,0,0,,{{\\pos({cx},{cy})}}{_clean(credit)}")
    return header + "\n".join(events) + "\n"
