#!/usr/bin/env bash
# Einmaliges Setup auf dem Mac:  bash scripts/setup_mac.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Prüfe Homebrew …"
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew fehlt. Installiere es mit:"
  echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  exit 1
fi

echo "==> Installiere ffmpeg (mit libass) und Python …"
brew install ffmpeg python@3.12

echo "==> Python-Umgebung …"
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt -q

if [ ! -f config.yaml ]; then
  cp config.example.yaml config.yaml
  echo "==> config.yaml angelegt – bitte Streamer/Quellen darin anpassen."
fi
mkdir -p ~/Movies/GTA6-Aufnahmen

if [ ! -f .env ]; then
  read -r -p "Anthropic API-Key (sk-ant-…), leer lassen zum Überspringen: " KEY
  {
    echo "ANTHROPIC_API_KEY=${KEY}"
    echo "# TELEGRAM_BOT_TOKEN="
  } > .env
  chmod 600 .env
fi

echo "==> Check:"
set -a; source .env; set +a
.venv/bin/python -m clipper doctor || true
echo
echo "Fertig! Test:      bash scripts/run.sh"
echo "Automatisch alle 4 Stunden:  bash scripts/install_schedule.sh"
