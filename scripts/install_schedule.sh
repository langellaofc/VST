#!/usr/bin/env bash
# Richtet einen macOS-Zeitplan (launchd) ein: alle N Stunden ein Durchlauf.
#   bash scripts/install_schedule.sh        -> alle 4 Stunden
#   bash scripts/install_schedule.sh 6      -> alle 6 Stunden
#   bash scripts/install_schedule.sh off    -> Zeitplan entfernen
set -euo pipefail
cd "$(dirname "$0")/.."
DIR="$(pwd)"
LABEL="com.gta6clipper.run"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "${1:-}" = "off" ]; then
  rm -f "$PLIST"; echo "Zeitplan entfernt."; exit 0
fi
HOURS="${1:-4}"
mkdir -p "$HOME/Library/LaunchAgents" data
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$DIR/scripts/run.sh</string><string>run</string></array>
  <key>StartInterval</key><integer>$((HOURS * 3600))</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$DIR/data/launchd.log</string>
  <key>StandardErrorPath</key><string>$DIR/data/launchd.log</string>
</dict>
</plist>
EOF
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "✅ Läuft jetzt alle $HOURS Stunden (solange der Mac an/wach ist)."
echo "   Log: $DIR/data/clipper.log"
