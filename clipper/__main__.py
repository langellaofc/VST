"""Kommandozeile:  python -m clipper <befehl>

  run                 Alle Quellen aus config.yaml prüfen und neue Clips erzeugen (für den Zeitplan)
  clip <URL|Datei>    Sofort Clips aus einem bestimmten Video/Clip machen
  doctor              Prüft, ob alles installiert/eingerichtet ist
  demo                Rendert einen Test-Clip ohne Internet (zum Ausprobieren der Effekte)
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from . import config


def main() -> int:
    ap = argparse.ArgumentParser(prog="clipper", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None, help="Pfad zur config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    c = sub.add_parser("clip")
    c.add_argument("target")
    c.add_argument("--name", default=None, help="Streamer-Name (für Credit/Facecam)")
    c.add_argument("--channel", default=None, help="Twitch-Kanal für den Credit")
    c.add_argument("--max", type=int, default=3)
    sub.add_parser("doctor")
    sub.add_parser("demo")
    args = ap.parse_args()
    cfg = config.load(args.config)

    if args.cmd == "doctor":
        return doctor(cfg)
    if args.cmd == "demo":
        from .demo import demo
        return demo(cfg)

    from .pipeline import Pipeline
    from .sources import Item
    pipe = Pipeline(cfg)
    if args.cmd == "run":
        pipe.run()
        return 0
    target = args.target
    src = {"type": "manual", "name": args.name or "streamer", "require_gta6": False}
    if args.channel:
        src["channel"] = args.channel
    if Path(target).expanduser().exists():
        item = Item(id=f"manual:{target}", title=Path(target).stem, creator=src["name"],
                    path=Path(target).expanduser(), source=src)
    else:
        item = Item(id=f"manual:{target}", title=target, creator=src["name"], url=target, source=src)
    pipe.process(item, max_clips=args.max)
    return 0


def doctor(cfg: dict) -> int:
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        print(f"{'✅' if found else '❌'} {tool}: {found or 'fehlt – brew install ffmpeg'}")
        ok &= bool(found)
    key = os.environ.get("ANTHROPIC_API_KEY")
    print(f"{'✅' if key else '⚠️ '} ANTHROPIC_API_KEY {'gesetzt' if key else 'fehlt (ohne KI nur Lautstärke-Heuristik)'}")
    for mod in ("yt_dlp", "faster_whisper", "anthropic", "yaml", "numpy"):
        try:
            __import__(mod)
            print(f"✅ Python-Paket {mod}")
        except ImportError:
            print(f"❌ Python-Paket {mod} fehlt – pip install -r requirements.txt")
            ok = False
    print(f"{'✅' if cfg['sources'] else '⚠️ '} Quellen in config.yaml: {len(cfg['sources'])}")
    print(f"📁 Ausgabe: {cfg['output_dir']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
