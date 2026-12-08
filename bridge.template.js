/* LyricFloat: local, read-only Spicetify bridge. No Spotify credentials exported. */
(() => {
  'use strict';
  const TOKEN = '__BRIDGE_TOKEN__';
  const URL = 'ws://127.0.0.1:18765';
  if (window.__lyricFloatStop) window.__lyricFloatStop();
  let stopped = false, socket, timer, track = '', version = 0, lines = [], status = '', full = true;
  let loading = false, retryAt = 0, retryCount = 0, generation = 0, lastConnect = 0;
  let connectedAt = 0, closingAt = 0, lastSend = 0, lastHeartbeat = 0, lastRetryRefresh = 0;
  let loadingSince = 0, boundPlayer;
  const RETRY_DELAYS = [3000, 10000, 30000];
  const immediateEvents = ['songchange', 'onplaypause'];
  function onImmediateEvent() { tick(true); }
  function onProgressEvent() {
    if (Date.now() - lastSend >= 80) tick();
  }
  function bindPlayer() {
    try {
      const p = window.Spicetify?.Player;
      if (!p || p === boundPlayer || typeof p.addEventListener !== 'function') return;
      unbindPlayer();
      boundPlayer = p;
      for (const name of immediateEvents) p.addEventListener(name, onImmediateEvent);
      p.addEventListener('onprogress', onProgressEvent);
    } catch (e) {
      boundPlayer = undefined;
      console.warn('[LyricFloat] player listener unavailable', e?.message);
    }
  }
  function unbindPlayer() {
    try {
      if (boundPlayer && typeof boundPlayer.removeEventListener === 'function') {
        for (const name of immediateEvents) boundPlayer.removeEventListener(name, onImmediateEvent);
        boundPlayer.removeEventListener('onprogress', onProgressEvent);
      }
    } catch (_) {}
    boundPlayer = undefined;
  }
  function nextRetryDelay() {
    const delay = RETRY_DELAYS[Math.min(retryCount, RETRY_DELAYS.length - 1)];
    retryCount++;
    return delay;
  }
  const snapshot = () => {
    const p = Spicetify.Player;
    const item = p.data?.item;
    const meta = item?.metadata || {};
    const names = Array.isArray(item?.artists) ? item.artists.map(a => a?.name).filter(Boolean) : [];
    if (!names.length) {
      for (const key of Object.keys(meta).filter(k => /^artist_name(?::\d+)?$/.test(k)).sort((a,b) => Number(a.split(':')[1] || 0) - Number(b.split(':')[1] || 0))) {
        if (meta[key]) names.push(meta[key]);
      }
    }
    const position = Number(p.getProgress()) || 0;
    const sampledAt = Date.now();
    return {track: item?.uri || '', title: item?.name || meta.title || '',
      artist: [...new Set(names)].join(', '), sampledAt,
      duration: Number(p.getDuration()) || 0, position,
      playing: Boolean(p.isPlaying()) && !p.data?.isBuffering};
  };
  async function fetchLyrics(uri, gen) {
    loading = true; loadingSince = Date.now();
    status = 'Loading Spotify lyrics'; version++; full = true;
    try {
      const id = /^spotify:track:([a-zA-Z0-9]+)$/.exec(uri)?.[1];
      if (!id) { retryCount = 0; status = 'No Spotify track'; return; }
      const res = await Spicetify.CosmosAsync.get(`https://spclient.wg.spotify.com/color-lyrics/v2/track/${id}?format=json&vocalRemoval=false&market=from_token`);
      if (stopped || gen !== generation) return;
      if (!res || typeof res !== 'object' || (typeof res.status === 'number' && res.status >= 400) || !('lyrics' in res)) {
        status = 'Spotify lyrics unavailable (will retry)';
        retryAt = Date.now() + nextRetryDelay();
        return;
      }
      const data = res.lyrics;
      if (data?.syncType !== 'LINE_SYNCED' && data?.syncType !== 'SYLLABLE_SYNCED') {
        retryCount = 0;
        status = data?.lines?.length ? 'Spotify lyrics have no supported timing' : 'No synced lyrics on Spotify';
        return;
      }
      lines = (data.lines || []).filter(l => l.startTimeMs !== undefined && typeof l.words === 'string')
        .map(l => ({start: Number(l.startTimeMs), end: Number(l.endTimeMs) || 0, text: l.words})).filter(l => Number.isFinite(l.start) && l.start >= 0);
      retryCount = 0;
      status = lines.length ? 'Spotify lyrics • line synced' : 'No synced lyrics on Spotify';
    } catch (e) {
      if (gen !== generation || stopped) return;
      status = 'Spotify lyrics unavailable (will retry)'; retryAt = Date.now() + nextRetryDelay();
      console.warn('[LyricFloat] lyrics request failed', e?.status || e?.message || 'unknown error');
    } finally {
      if (gen === generation && !stopped) { loading = false; version++; full = true; }
    }
  }
  function connect() {
    if (socket?.readyState === 1) return;
    if (socket?.readyState === 0) {
      if (Date.now() - connectedAt < 5000) return;
      try { socket.close(); } catch (_) {}
      socket = undefined;
    } else if (socket?.readyState === 2) {
      if (!closingAt) closingAt = Date.now();
      if (Date.now() - closingAt < 2000) return;
      socket = undefined; closingAt = 0;
    }
    if (Date.now() - lastConnect < 2000) return;
    lastConnect = Date.now();
    try {
      const ws = new WebSocket(URL);
      socket = ws; connectedAt = Date.now(); closingAt = 0;
      ws.onopen = () => {
        if (socket !== ws || stopped) return;
        ws.send(JSON.stringify({type:'auth', token:TOKEN})); full = true;
        Promise.resolve().then(() => {
          if (!stopped && full && socket === ws && ws.readyState === 1) tick(true);
        });
      };
      ws.onmessage = event => {
        if (socket !== ws || stopped) return;
        try {
          if (JSON.parse(event.data).type === 'refresh') {
            full = true;
            if (track && !loading && !lines.length && retryAt && Date.now() - lastRetryRefresh >= 5000) {
              lastRetryRefresh = Date.now();
              retryAt = Date.now();
            }
            tick(true);
          }
        } catch (_) {}
      };
      ws.onclose = () => { if (socket === ws) { socket = undefined; closingAt = 0; full = true; } };
      ws.onerror = () => {
        if (socket === ws) {
          closingAt = Date.now();
          try { ws.close(); } catch (_) {}
        }
      };
    } catch (_) {}
  }
  function tick(force = false) {
    if (stopped) return;
    try {
      connect();
      bindPlayer();
      if (loading && Date.now() - loadingSince > 15000) {
        generation++; loading = false; retryAt = Date.now() + nextRetryDelay();
        status = 'Spotify lyrics request timed out (will retry)'; version++; full = true;
      }
      if (socket?.readyState !== 1) return;
      let s;
      try {
        if (!window.Spicetify?.Player?.data || !window.Spicetify?.CosmosAsync) throw Error('Player not ready');
        s = snapshot();
      } catch (_) {
        const now = Date.now();
        if (force || now - lastHeartbeat >= 1000) {
          socket.send(JSON.stringify({type:'heartbeat',status:'Spotify player temporarily unavailable'}));
          lastHeartbeat = now; lastSend = now;
        }
        return;
      }
      if (s.track !== track) {
        track = s.track; lines = []; version++; generation++; retryAt = 0; retryCount = 0; loading = false; full = true;
        status = track ? 'Waiting for track' : 'No Spotify track';
        if (track) fetchLyrics(track, generation);
      } else if (retryAt && Date.now() >= retryAt && !loading) {
        retryAt = 0; fetchLyrics(track, generation);
      }
      if (socket?.readyState !== 1) return;
      const payload = {type:'state', ...s, version, status};
      if (full) payload.lines = lines;
      socket.send(JSON.stringify(payload)); full = false; lastSend = Date.now();
    } catch (e) { console.warn('[LyricFloat] playback unavailable', e?.message); }
  }
  timer = setInterval(tick, 100);
  window.__lyricFloatStop = () => { stopped = true; clearInterval(timer); unbindPlayer(); socket?.close(); };
})();
