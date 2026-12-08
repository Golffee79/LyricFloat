# LyricFloat 0.1.0 — experimental MVP

Spotify-only desktop lyrics overlay. No translation, external lyrics services, audio recording or Spotify token export. Python/PyQt6 + a small Spicetify extension. This is not an official Spotify application.

## Quick start (Linux / LMDE)

Use a regular desktop Spotify client compatible with Spicetify. Python 3.10+ is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --demo
```

If venv is missing, install your distribution's `python3-venv` package. On Linux use an X11 session for reliable overlay positioning and click-through. If XWayland is available you can try `QT_QPA_PLATFORM=xcb python main.py --demo`.

## Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
```

## Connect to Spotify

1. Install Spicetify using its official installation instructions: https://spicetify.app/docs/getting-started (desktop Spotify must be compatible; no web player). Open Spotify at least once and complete the Spicetify first-time setup, including `spicetify backup apply` when required. Do not run Spicetify as root/admin.
2. Exit the demo. From the project directory run `python install_bridge.py` using the same Python environment. On Windows use `.\.venv\Scripts\python.exe install_bridge.py`. This installs only `lyricfloat.js`, appends it to existing extensions, and calls `spicetify apply` (which may restart Spotify). If your configuration is nonstandard, pass `--extensions-dir PATH`.
3. Launch `python main.py` (Windows: `.\.venv\Scripts\python.exe main.py`). Open Spotify and play a song with synced lyrics available in the native client.
4. Studio shows connection and lyrics status. Check Show overlay. Disable Click-through to drag the overlay, then enable it again. Use sync offset if needed (positive = earlier display). Close Studio to minimize to tray on systems that support it; Quit exits.

## Features
- Transparent, frameless, always-on-top overlay with optional click-through.
- Minimal subtitle, line-progress karaoke sweep, and three-line modes.
- Font, size, text/highlight colors, outline, opacity, width, screen, position and +/-5s sync offset.
- Automatic settings persistence with QSettings. Demo uses original example phrases, not actual songs.
- Local WebSocket bound to 127.0.0.1:18765, authenticated with a random per-installation bridge key in `~/.lyricfloat/bridge.key`. The extension sends only current playback metadata/timing and lyrics to the local app. Lyrics are not written to disk by this app. No remote server or external lyrics provider. Don't share the generated extension or bridge key.

## Known limitations / troubleshooting
- Spotify's color-lyrics endpoint is internal and unsupported for third-party integration. Access can change, depend on the account/region, or fail; this app does not bypass access controls. Spotify developer policy restricts synchronization of sound recordings with lyrics; check permission and licensing before use or distribution. https://developer.spotify.com/policy and https://developer.spotify.com/compliance-tips
- The karaoke sweep estimates progress across a line, NOT word/syllable-accurate timing. Unsynced or unavailable lyrics are not guessed or replaced. Long lines shrink and may be ellipsized. No translation.
- Desktop GUI, genuine Spotify integration, CPU/RAM use, and window-manager behavior have not been tested in a real session. Native Wayland and exclusive-fullscreen games may prevent position/always-on-top/click-through. Use windowed/borderless mode where supported. Spotify's CSP may block localhost WebSockets in some versions.
- Waiting for extension: check Spotify is running and `spicetify config extensions` lists `lyricfloat.js`; reinstall the extension if the bridge key was changed; after Spotify updates, reapply Spicetify per its docs. Check the app status and Spotify developer console for `[LyricFloat]` warnings. Don't disable browser security to work around blocked WebSockets.
- Port unavailable: close duplicate LyricFloat instances or the other process occupying port 18765. No firewall port needs opening.
- Remove extension: `python install_bridge.py --uninstall`. This removes only the LyricFloat entry and reapplies Spicetify, leaving other extensions intact. Remove `~/.lyricfloat/bridge.key` manually if desired. `spicetify restore` removes all Spicetify modifications, not just ours.

## Tests

```bash
python -m unittest discover -s tests -v
node tests/test_bridge.js
python -m compileall -q .
node --check bridge.template.js
```

Verified: 13 Python unit tests and JavaScript mock bridge test (auth, track changes, late response, heartbeat, reconnect), Python/JS syntax. Not tested: actual Qt runtime (PyQt6 unavailable in build environment), Spotify service, real WebSocket handshake, live desktop. Before calling this production-ready, run the demo and test real songs, skip/seek/pause, reconnect, multi-screen and click-through on the target OS.
