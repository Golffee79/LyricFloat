# LyricFloat

**Lightweight, local-only Spotify desktop lyrics overlay.**  
Built with Python/PyQt6 and a minimal read-only Spicetify extension. No translations, no external lyrics scrapers, no audio recording, and no Spotify token export.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue?style=flat-square)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-41cd52?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-lightgrey?style=flat-square)
![Local Only](https://img.shields.io/badge/Privacy-Local%20Only-72e6a8?style=flat-square)

![LyricFloat Demo](assets/demo.gif)

---

## Features

- **4 Overlay Styles:** `Three lines highlight` (default), `Three lines`, `Line highlight`, and `Minimal subtitle`.
- **True Click-Through & Drag Positioning:** Lock the overlay to click right through it while working; unlock anytime to drag and save your custom position.
- **Sync Offset (±5s):** Fine-tune timing in `50 ms` steps (use negative offset like `-200 ms` to compensate for Bluetooth/PipeWire audio latency).
- **Clear Status Hints:** Shows helpful status directly on the overlay when a track has no synced lyrics on Spotify (`No synced lyrics on Spotify`, `Loading Spotify lyrics`, etc.).
- **System Tray & Autostart:** Minimize to tray, toggle overlay/lock from the tray menu, and start quietly with `--minimized`.
- **Local-Only & Auto-Reconnect:** Communicates strictly over `ws://127.0.0.1:18765` with a per-installation key in `~/.lyricfloat/bridge.key`. Automatically recovers across track changes, background throttling, and app restarts.

---

## Quick Install

### Prerequisites
- Desktop Spotify client with **Spicetify** installed ([Spicetify Getting Started](https://spicetify.app/docs/getting-started)).
- Python 3.10+ (`python3-venv` on Debian/Ubuntu/LMDE).

### Linux
```bash
git clone https://github.com/Golffee79/LyricFloat.git
cd LyricFloat
chmod +x install.sh && ./install.sh
```
This sets up `.venv`, installs `PyQt6`, and adds an App Menu shortcut, Desktop shortcut, and `--minimized` autostart entry.

### Windows (PowerShell)
```powershell
git clone https://github.com/Golffee79/LyricFloat.git
cd LyricFloat
.\install.ps1
```

### Connect to Spotify (One-Time Setup)
Run the bridge installer (this appends `lyricfloat.js` to your Spicetify extensions and runs `spicetify apply`, which restarts Spotify once):
```bash
# Linux
.venv/bin/python install_bridge.py

# Windows
.\.venv\Scripts\python.exe install_bridge.py
```

Then launch **LyricFloat** from your App Menu / Desktop shortcut, or run:
```bash
.venv/bin/python main.py        # or add --demo / --minimized
```

---

## Usage & Sync Tips

- **Audio Latency (Bluetooth / PipeWire):** If lyrics appear slightly ahead of the vocals, set **Sync offset** to a negative value (e.g. `-200` to `-350 ms`). If lyrics appear late, use a positive value.
- **Repositioning:** Uncheck **Click-through (lock position)** in Studio (or via the Tray menu) to drag the overlay anywhere, then lock it again.
- **Linux Wayland:** For reliable click-through and positioning under Wayland, run with XWayland:
  ```bash
  QT_QPA_PLATFORM=xcb .venv/bin/python main.py
  ```

---

## Known Limitations & Disclaimer

- **Spotify-only:** Uses Spotify's internal `color-lyrics` endpoint via Spicetify (`LINE_SYNCED` timestamps). Tracks without synced lyrics on Spotify are not guessed or scraped from third-party sites.
- **Not an official Spotify product:** Spotify's internal endpoints may change or vary by account/region. Review [Spotify Developer Policy](https://developer.spotify.com/policy) before distributing.
- **Uninstall:** Run `.venv/bin/python install_bridge.py --uninstall` to remove the Spicetify extension, and `.venv/bin/python install_desktop.py --uninstall` to remove Linux shortcuts.

---

## Tests

```bash
python3 -m unittest discover -s tests -v
node tests/test_bridge.js
python3 -m compileall -q .
node --check bridge.template.js
```
