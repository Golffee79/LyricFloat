"""Playback timeline, independent of Qt. All times are milliseconds."""
from bisect import bisect_right
from dataclasses import dataclass, field
import math
import time


def number(value, default=0, maximum=86_400_000):
    if isinstance(value, bool):
        return default
    try:
        n = float(value)
        if not math.isfinite(n) or n < 0:
            return default
        return min(maximum, int(n))
    except (TypeError, ValueError, OverflowError):
        return default


def text_field(value, limit):
    if value is None:
        return ''
    return str(value)[:limit]


def _parse_lines(raw):
    if not isinstance(raw, list):
        return [], {}
    result = {}
    ends = {}
    for row in raw[:2000]:
        if not isinstance(row, dict):
            continue
        try:
            raw_start = row['start']
            if isinstance(raw_start, bool):
                continue
            start = float(raw_start)
            if not math.isfinite(start) or not 0 <= start <= 86_400_000:
                continue
            words = row['text']
            if not isinstance(words, str):
                continue
            start_ms = int(start)
            result[start_ms] = words.strip()[:1000]
            end_ms = number(row.get('end'), -1)
            if end_ms > start_ms:
                ends[start_ms] = end_ms
            else:
                ends.pop(start_ms, None)
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    return sorted(result.items()), ends


def clean_lines(raw):
    return _parse_lines(raw)[0]


@dataclass
class Timeline:
    track: str = ''
    title: str = ''
    artist: str = ''
    ends: dict = field(default_factory=dict)
    status: str = 'Waiting for Spotify'
    version: int = -1
    lines: list = field(default_factory=list)
    starts: list = field(default_factory=list)
    duration: int = 0
    position: int = 0
    playing: bool = False
    received: float = 0.0
    needs_lines: bool = False

    def ingest(self, msg, now=None, wall_now=None):
        if not isinstance(msg, dict) or msg.get('type') != 'state':
            return False
        track = text_field(msg.get('track'), 300)
        version = number(msg.get('version'), -1, 2**53)
        if 'lines' in msg:
            self.lines, self.ends = _parse_lines(msg.get('lines'))
            self.starts = [x[0] for x in self.lines]
            self.needs_lines = False
        elif track != self.track:
            self.lines = []
            self.starts = []
            self.ends = {}
            self.needs_lines = bool(track)
        elif version != self.version:
            # Version bumped without a lines payload (e.g. missed full frame).
            # Keep current lines until refresh arrives and flag resync.
            self.needs_lines = True
        self.track, self.version = track, version
        self.title = text_field(msg.get('title'), 300)
        self.artist = text_field(msg.get('artist'), 300)
        self.status = text_field(msg.get('status'), 200)
        self.duration = number(msg.get('duration'))
        self.position = number(msg.get('position'))
        self.playing = msg.get('playing') is True
        # Both processes share the local machine's wall clock. Bound compensation
        # to avoid large jumps if the OS clock changes or a message is delayed.
        sampled = msg.get('sampledAt')
        if (self.playing and isinstance(sampled, (int, float))
                and not isinstance(sampled, bool) and math.isfinite(sampled)):
            wall_ms = (time.time() if wall_now is None else wall_now) * 1000
            delay = wall_ms - sampled
            if 0 <= delay <= 500:
                self.position += int(delay)
        self.received = time.monotonic() if now is None else now
        return True

    def current_position(self, now=None):
        now = time.monotonic() if now is None else now
        elapsed = max(0, now - self.received) if self.playing else 0
        pos = self.position + int(elapsed * 1000)
        return min(pos, self.duration) if self.duration else pos

    def frame(self, offset=0, now=None):
        pos = self.current_position(now) + offset
        i = bisect_right(self.starts, pos) - 1
        if i < 0:
            return '', '', self.lines[0][1] if self.lines else '', 0.0
        start, text = self.lines[i]
        next_end = self.starts[i+1] if i+1 < len(self.starts) else max(start+1, self.duration or start+4000)
        if start in self.ends:
            end = min(next_end, self.ends[start])
        else:
            est_dur = max(2500, min(8000, 1200 + len(text) * 110))
            end = min(next_end, start + est_dur)
        progress = min(1., max(0., (pos-start)/max(1, end-start)))
        return self.lines[i-1][1] if i else '', text, self.lines[i+1][1] if i+1 < len(self.lines) else '', progress

    def fresh(self, now=None, ttl=2.5):
        if self.received <= 0:
            return False
        return (time.monotonic() if now is None else now) - self.received < ttl
