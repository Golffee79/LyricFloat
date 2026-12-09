# LyricFloat — Agent & Developer Guide

Spotify-only desktop lyrics overlay built with Python/PyQt6 and a local read-only Spicetify extension.

## Hard Guardrails
- **Scope:** Spotify-only synced lyrics. Do NOT add translations, external lyrics providers, audio recording, or Spotify credential/token export.
- **Secrets & generated files:** Never commit or share `~/.lyricfloat/bridge.key`, generated `lyricfloat.js`, `install.log`, or `*.before-*` backups.
- **UX baseline:** Preserve song title/artist display, karaoke line-progress sweep, modern Studio controls, clean color picker, arrow cursor on non-links, and QSettings persistence.

## Architecture & Key Files
- `core.py` — Pure-Python `Timeline` state machine (ms timestamps, line/end parsing, `sampledAt` drift compensation, `needs_lines` resync flag, `fresh(now, ttl)`).
- `main.py` — PyQt6 `Bridge` WebSocket server (`127.0.0.1:18765`), `Overlay` transparent window, and `Studio` settings UI.
- `bridge.template.js` — Source template for the Spicetify extension (`__BRIDGE_TOKEN__` injected by `install_bridge.py`).
- `config.py` — Port (`18765`) and local `~/.lyricfloat/bridge.key` management.
- `install_bridge.py` — Generates `lyricfloat.js`, configures Spicetify extensions, and runs `spicetify apply`.
- `tests/` — Python unit tests (`test_core.py`) and Node VM mock bridge tests (`test_bridge.js`).

## Bridge ↔ Server Sync Contract
- **Auth:** Client sends `{"type":"auth","token":...}` on `ws.onopen`, sets `full = true`, and auto-pushes initial `state` via microtask (avoids Chromium background `setInterval` throttling).
- **Delta & Resync:** Bridge sends `lines` only when `full` is true. If `core.py` sees a `track` or `version` change without `lines`, it sets `timeline.needs_lines = True`, prompting `Bridge` in `main.py` to send `{"type":"refresh"}` (rate-limited to 1s).
- **Watchdog vs Freshness:** `Bridge` watchdog runs every `500ms`, sends `{"type":"refresh"}` when `age > 1.2s`, and aborts dead sockets at `age > 10s`. `Studio.tick()` uses `t.fresh(now, ttl=4.0)` to absorb Chromium background throttling without flickering/hiding the overlay.
- **Transient Recovery:** `heartbeat` (when `Spicetify.Player.data` is briefly unavailable) has a `2.0s` grace period before clearing `timeline.received`. `fetchLyrics` retries transient failures/empty responses with stepped backoff (`3s -> 10s -> 30s`), and `refresh` can accelerate retries (5s cooldown).

## Verification
Run all automated checks after edits:
```bash
python -m unittest discover -s tests -v
node tests/test_bridge.js
python -m compileall -q .
node --check bridge.template.js
```

## Live Checklist (Required After Changing `bridge.template.js` or UI)
Automated mocks do not verify real Spotify/Qt behavior. Before declaring runtime changes complete:
1. Run `python install_bridge.py` (verify Spicetify backup/apply status first if Spotify updated).
2. Launch `python main.py` (on Linux Wayland, test `QT_QPA_PLATFORM=xcb python main.py` if click-through/positioning misbehaves).
3. Verify live: continuous playback across ≥2 songs, minimized/backgrounded Spotify window, seek/pause-resume, and restarting `main.py` mid-song for reconnect recovery.
