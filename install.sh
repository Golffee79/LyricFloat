#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python install_desktop.py

echo ""
echo "LyricFloat desktop app installed!"
echo "Next step (restarts Spotify once):"
echo "  .venv/bin/python install_bridge.py"
echo "Then launch LyricFloat from your App Menu or run:"
echo "  .venv/bin/python main.py"
