// Mock Spotify and WebSocket. No live service access.
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const SRC = fs.readFileSync('bridge.template.js','utf8');

function createHarness(opts={}) {
  let tick, now=100000, sent=[], calls=[], pending=[], sockets=[], listeners={};
  class WS {
    constructor(url){this.url=url;this.readyState=0;sockets.push(this);}
    send(x){sent.push(JSON.parse(x));}
    close(){
      if (opts.asyncClose) { this.readyState=2; return; }
      this.readyState=3;
    }
  }
  const player={
    data:{item:{uri:'spotify:track:A',name:'A'}},
    getDuration:()=>10000,
    getProgress:()=>2000,
    isPlaying:()=>true,
    ...(opts.withEvents ? {
      addEventListener(name, fn){
        if (opts.throwOnBind) throw new Error('bind failed');
        (listeners[name] ||= []).push(fn);
      },
      removeEventListener(name, fn){
        listeners[name] = (listeners[name] || []).filter(f => f !== fn);
      }
    } : {})
  };
  const S={
    Player:player,
    CosmosAsync:{
      get:url=>{
        calls.push(url);
        return new Promise((resolve,reject)=>pending.push({resolve,reject}));
      }
    }
  };
  const ctx={
    window:{Spicetify:S}, Spicetify:S, WebSocket:WS,
    Date:{now:()=>now},
    setInterval:f=>{tick=f;return 1;},
    clearInterval:()=>{},
    console:{warn:()=>{},log:()=>{}}
  };
  vm.runInNewContext(SRC,ctx);
  return {
    tick: ()=>tick(),
    get ws(){return sockets.at(-1);},
    sockets, sent, calls, pending, player, listeners, ctx,
    advance: ms=>{now+=ms;},
    now: ()=>now
  };
}

(async()=>{
  // 1. Core flow: auth, track change, stale response, delta, reconnect
  {
    const h = createHarness();
    h.tick(); h.ws.readyState=1; h.ws.onopen(); h.tick();
    assert.equal(h.sent[0].type,'auth');
    assert.equal(h.calls.length,1);
    h.player.data.item={uri:'spotify:track:B',name:'B'}; h.tick();
    assert.equal(h.calls.length,2);
    h.pending[0].resolve({lyrics:{syncType:'LINE_SYNCED',lines:[{startTimeMs:'1',words:'Stale'}]}});
    await new Promise(setImmediate);
    h.pending[1].resolve({lyrics:{syncType:'LINE_SYNCED',lines:[{startTimeMs:'2000',words:'Original test text'}]}});
    await new Promise(setImmediate);
    h.tick();
    assert.equal(h.sent.at(-1).track,'spotify:track:B');
    assert.equal(h.sent.at(-1).lines[0].text,'Original test text');
    h.tick();
    assert(!('lines' in h.sent.at(-1)));
    h.ws.close(); h.advance(3000); h.tick(); h.ws.readyState=1; h.ws.onopen(); h.tick();
    assert.equal(h.sent.at(-1).lines.length,1);
    assert.equal(h.calls.length,2);
  }

  // 2. Auto-push after onopen (even when setInterval is background-throttled) + refresh message
  {
    const h = createHarness();
    h.tick(); h.ws.readyState=1; h.ws.onopen();
    await new Promise(setImmediate);
    assert.equal(h.sent.at(-1).type,'state');
    assert('lines' in h.sent.at(-1));
    h.pending[0].resolve({lyrics:{syncType:'LINE_SYNCED',lines:[{startTimeMs:'1000',words:'Line 1'}]}});
    await new Promise(setImmediate);
    h.tick();
    h.tick();
    assert(!('lines' in h.sent.at(-1)));
    h.ws.onmessage({data:JSON.stringify({type:'refresh'})});
    assert.equal(h.sent.at(-1).lines.length,1);
  }

  // 3. Transient null/error response retries with stepped backoff (3s -> 10s) and refresh accelerates retry
  {
    const h = createHarness();
    h.tick(); h.ws.readyState=1; h.ws.onopen(); h.tick();
    assert.equal(h.calls.length,1);
    h.pending[0].resolve(null);
    await new Promise(setImmediate);
    h.tick();
    assert.match(h.sent.at(-1).status, /will retry/i);
    h.advance(2500); h.tick();
    assert.equal(h.calls.length,1);
    h.advance(600); h.tick();
    assert.equal(h.calls.length,2);
    h.pending[1].reject({status:503});
    await new Promise(setImmediate);
    h.tick();
    h.advance(5000);
    h.ws.onmessage({data:JSON.stringify({type:'refresh'})});
    assert.equal(h.calls.length,3);
    h.pending[2].resolve({lyrics:{syncType:'LINE_SYNCED',lines:[{startTimeMs:'500',words:'Recovered'}]}});
    await new Promise(setImmediate);
    h.tick();
    assert.equal(h.sent.at(-1).lines[0].text,'Recovered');
  }

  // 4. 15s fetch timeout bumps generation and ignores late stale response
  {
    const h = createHarness();
    h.tick(); h.ws.readyState=1; h.ws.onopen(); h.tick();
    assert.equal(h.calls.length,1);
    h.advance(16000); h.tick();
    assert.match(h.sent.at(-1).status, /timed out/i);
    h.pending[0].resolve({lyrics:{syncType:'LINE_SYNCED',lines:[{startTimeMs:'100',words:'TooLate'}]}});
    await new Promise(setImmediate);
    h.tick();
    assert.equal(h.sent.at(-1).lines?.length || 0, 0);
    h.advance(3100); h.tick();
    assert.equal(h.calls.length,2);
  }

  // 5. Heartbeat throttling when Player.data disappears + recovery
  {
    const h = createHarness();
    h.tick(); h.ws.readyState=1; h.ws.onopen(); h.tick();
    const saved = h.player.data;
    h.player.data = null;
    h.tick();
    assert.equal(h.sent.at(-1).type,'heartbeat');
    const countAfterFirst = h.sent.length;
    h.advance(200); h.tick();
    assert.equal(h.sent.length, countAfterFirst);
    h.advance(900); h.tick();
    assert.equal(h.sent.length, countAfterFirst + 1);
    h.player.data = saved;
    h.tick();
    assert.equal(h.sent.at(-1).type,'state');
  }

  // 6. bindPlayer error isolation + onprogress throttling + CLOSING socket guard
  {
    const hBad = createHarness({withEvents:true, throwOnBind:true});
    hBad.tick(); hBad.ws.readyState=1; hBad.ws.onopen(); hBad.tick();
    assert.equal(hBad.sent.at(-1).type,'state');

    const hEv = createHarness({withEvents:true, asyncClose:true});
    hEv.tick(); hEv.ws.readyState=1; hEv.ws.onopen(); hEv.tick();
    const beforeProg = hEv.sent.length;
    hEv.listeners.onprogress[0]();
    assert.equal(hEv.sent.length, beforeProg);
    hEv.advance(100);
    hEv.listeners.onprogress[0]();
    assert.equal(hEv.sent.length, beforeProg + 1);
    hEv.ws.onerror();
    assert.equal(hEv.ws.readyState, 2);
    const sockCount = hEv.sockets.length;
    hEv.advance(1000); hEv.tick();
    assert.equal(hEv.sockets.length, sockCount);
    hEv.advance(1500); hEv.tick();
    assert.equal(hEv.sockets.length, sockCount + 1);
  }

  console.log('Bridge mock: PASS (auth, track change, stale response, refresh, backoff retry, timeout, heartbeat throttle, events, reconnect)');
})().catch(e=>{console.error(e);process.exitCode=1;});
