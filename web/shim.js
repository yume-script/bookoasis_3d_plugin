// BO3D 플러그인 shim: 3D 서재 화면(app.js)이 부르는 'api/lib3d/…'를 BookOasis 플러그인 RPC로 바꿔 보낸다.
// - fetch('api/lib3d/…') → POST /api/media/context-menu/book/plugins/action {action_id:'api', context:{method,path,query,body}}
// - img.src = 'api/lib3d/…' (표지·쪽 그림·현수막, three.js 텍스처 포함) → RPC로 받은 그림을 blob: 주소로
// - innerHTML로 들어온 <img src="api/lib3d/res…"> (epub 본문 그림)도 같은 방법으로 바꾼다
(function () {
  'use strict';
  var PID = window.__BO3D_PID || 'bookoasis_3d_plugin';
  var RPC = '/api/media/context-menu/book/plugins/action';
  var origFetch = window.fetch.bind(window);
  var MARK = 'api/lib3d/';
  // srcdoc iframe의 location은 about:srcdoc이라 BookOasis 주소(부모와 같은 출처)는 baseURI로 안다
  var HOME = (function () { try { return new URL(document.baseURI).origin; } catch (e) { return window.origin; } })();

  function apiPart(url) {
    // 'api/lib3d/data?x=1' → {path:'data', query:{x:'1'}} / 다른 주소면 null
    if (typeof url !== 'string' && !(url instanceof URL)) return null;
    var u;
    try { u = new URL(String(url), document.baseURI); } catch (e) { return null; }
    if (u.origin !== HOME) return null;
    var at = u.pathname.indexOf('/' + MARK);
    if (at < 0) return null;
    var query = {};
    u.searchParams.forEach(function (v, k) { query[k] = v; });
    return { path: u.pathname.slice(at + MARK.length + 1), query: query };
  }

  function rpc(ctx) {
    return origFetch(RPC, {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'general', plugin_id: PID, action_id: 'api', context: ctx })
    }).then(function (r) {
      return r.text().then(function (t) {
        var d = null;
        try { d = JSON.parse(t); } catch (e) { d = null; }
        if (d && d.success && d.r) return d.r;
        var msg = (d && d.error) || ('BookOasis가 응답하지 않았습니다 (' + r.status + ')');
        if (r.status === 401 || r.status === 302) msg = 'BookOasis 로그인이 필요합니다.';
        return { status: r.status >= 400 ? r.status : 502, json: { success: false, error: msg } };
      });
    });
  }

  function b64Blob(b64, ctype) {
    var bin = atob(b64), n = bin.length, arr = new Uint8Array(n);
    for (var i = 0; i < n; i++) arr[i] = bin.charCodeAt(i);
    return new Blob([arr], { type: ctype || 'application/octet-stream' });
  }

  function toResponse(r) {
    if (r.b64 != null) return new Response(b64Blob(r.b64, r.ctype), { status: r.status || 200, headers: { 'Content-Type': r.ctype || 'application/octet-stream' } });
    return new Response(JSON.stringify(r.json || {}), { status: r.status || 200, headers: { 'Content-Type': 'application/json' } });
  }

  window.fetch = function (input, init) {
    var url = typeof input === 'string' || input instanceof URL ? String(input) : (input && input.url) || '';
    if (/(^|\/)api\/auth\/logout$/.test(url.split('?')[0])) {   // 플러그인 안에서는 BookOasis 로그아웃을 하지 않는다
      return Promise.resolve(new Response('{"success":true}', { status: 200, headers: { 'Content-Type': 'application/json' } }));
    }
    var part = apiPart(url);
    if (!part) return origFetch(input, init);
    var method = ((init && init.method) || 'GET').toUpperCase();
    var body = {};
    if (init && typeof init.body === 'string' && init.body) {
      try { body = JSON.parse(init.body) || {}; } catch (e) { body = {}; }
    }
    return rpc({ method: method, path: part.path, query: part.query, body: body }).then(toResponse);
  };

  // ── 그림: RPC로 받아 blob: 주소로 (같은 주소는 다시 받지 않는다, 한 번에 여러 장까지만) ──
  var blobs = new Map(), order = [], MAX_KEEP = 400;
  var queue = [], running = 0, MAX_RUN = 6;
  function pump() {
    while (running < MAX_RUN && queue.length) {
      var job = queue.shift();
      running++;
      job().then(function () { running--; pump(); }, function () { running--; pump(); });
    }
  }
  function imageUrl(url, part) {
    if (blobs.has(url)) return blobs.get(url);
    var urgent = /^(page|res|banner)$/.test(part.path);   // 읽는 쪽 그림은 표지보다 먼저
    var p = new Promise(function (resolve, reject) {
      queue[urgent ? 'unshift' : 'push'](function () {
        return rpc({ method: 'GET', path: part.path, query: part.query, body: {} }).then(function (r) {
          if (r.b64 == null) { blobs.delete(url); reject(new Error((r.json && r.json.error) || '그림 없음')); return; }
          resolve(URL.createObjectURL(b64Blob(r.b64, r.ctype)));
        }, function (e) { blobs.delete(url); reject(e); });
      });
      pump();
    });
    blobs.set(url, p); order.push(url);
    if (order.length > MAX_KEEP) {   // 오래된 것은 잊는다 (이미 쓰고 있는 그림은 그대로 보인다)
      var old = order.shift(), op = blobs.get(old);
      blobs.delete(old);
      if (op) op.then(function (u) { setTimeout(function () { URL.revokeObjectURL(u); }, 60000); }, function () {});
    }
    return p;
  }

  var desc = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
  function setImg(img, v) {
    var part = apiPart(v);
    if (!part) { img.__bo3d = null; desc.set.call(img, v); return; }
    img.__bo3d = v;
    imageUrl(String(v), part).then(function (u) {
      if (img.__bo3d === v) desc.set.call(img, u);
    }, function () {
      if (img.__bo3d === v) desc.set.call(img, 'data:,');   // error 이벤트가 나게
    });
  }
  Object.defineProperty(HTMLImageElement.prototype, 'src', {
    configurable: true, enumerable: desc.enumerable,
    get: function () { return desc.get.call(this); },
    set: function (v) { setImg(this, v); }
  });
  var origSetAttr = Element.prototype.setAttribute;
  Element.prototype.setAttribute = function (name, value) {
    if (this instanceof HTMLImageElement && String(name).toLowerCase() === 'src' && apiPart(String(value))) { setImg(this, String(value)); return; }
    return origSetAttr.call(this, name, value);
  };
  // ── 소리·영상: <audio>/<video>.src = 'api/lib3d/…' ──
  // 서버가 {url}을 주면 그 주소로 (재즈 방송), 조각({size, o, n, b64})을 주면 끝까지 받아 blob: 주소로 (폴더 안 트랙)
  var MEDIA_MAX = 700 * 1024 * 1024;
  var mdesc = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'src');
  function mediaFail(el, msg) {
    console.warn('[BO3D]', msg);
    mdesc.set.call(el, 'data:,');   // error 이벤트가 나게
  }
  function playLater(el) {
    if (!el.__bo3dPlay) return;
    el.__bo3dPlay = false;
    var p = origPlay.call(el); if (p && p.catch) p.catch(function () {});
  }
  function setMedia(el, v) {
    var part = apiPart(v);
    if (el.__bo3dBlob) { URL.revokeObjectURL(el.__bo3dBlob); el.__bo3dBlob = null; }
    if (!part) { el.__bo3d = null; mdesc.set.call(el, v); return; }
    var token = el.__bo3d = String(v) + '#' + Date.now() + Math.random();
    origRemove.call(el, 'src'); try { el.load(); } catch (e) { /* 무시 */ }   // 앞 트랙이 계속 나오지 않게
    var parts = [], ctype = '';
    function step(o) {
      var q = Object.assign({}, part.query, { o: String(o) });
      return rpc({ method: 'GET', path: part.path, query: q, body: {} }).then(function (r) {
        if (el.__bo3d !== token) return;
        var j = r.json || {};
        if (j.url) { mdesc.set.call(el, j.url); playLater(el); return; }
        if (j.b64 == null) { mediaFail(el, j.error || '재생할 파일을 받지 못했습니다'); return; }
        if (j.size > MEDIA_MAX) { mediaFail(el, '파일이 너무 커서 서재 안에서 재생할 수 없습니다 - [BookOasis 뷰어]로 보세요'); return; }
        ctype = j.ctype || ctype;
        parts.push(b64Blob(j.b64, ctype));
        el.dispatchEvent(new CustomEvent('bo3d-progress', { detail: { got: j.o + j.n, size: j.size } }));
        if (j.n > 0 && j.o + j.n < j.size) return step(j.o + j.n);
        var u = URL.createObjectURL(new Blob(parts, { type: ctype || 'application/octet-stream' }));
        parts = [];
        el.__bo3dBlob = u;
        mdesc.set.call(el, u);
        playLater(el);
      });
    }
    step(0).catch(function (e) { if (el.__bo3d === token) mediaFail(el, e && e.message || '받기 실패'); });
  }
  Object.defineProperty(HTMLMediaElement.prototype, 'src', {
    configurable: true, enumerable: mdesc.enumerable,
    get: function () { return mdesc.get.call(this); },
    set: function (v) { setMedia(this, v); }
  });
  // 받는 동안 부른 play()는 다 받은 뒤에 (그 전에는 src가 비어 있어 실패한다)
  var origPlay = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    if (this.__bo3d && !mdesc.get.call(this)) { this.__bo3dPlay = true; return Promise.resolve(); }
    return origPlay.call(this);
  };
  var origRemove = Element.prototype.removeAttribute;
  Element.prototype.removeAttribute = function (name) {
    if (this instanceof HTMLMediaElement && String(name).toLowerCase() === 'src') {
      this.__bo3d = null; this.__bo3dPlay = false;
      if (this.__bo3dBlob) { URL.revokeObjectURL(this.__bo3dBlob); this.__bo3dBlob = null; }
    }
    return origRemove.call(this, name);
  };

  // innerHTML로 들어온 그림 (epub 본문)
  function scan(node) {
    if (!node || node.nodeType !== 1) return;
    var list = node.tagName === 'IMG' ? [node] : node.querySelectorAll ? node.querySelectorAll('img[src*="api/lib3d/"]') : [];
    for (var i = 0; i < list.length; i++) {
      var a = list[i].getAttribute('src');
      if (a && a.indexOf(MARK) >= 0 && list[i].__bo3d !== a) setImg(list[i], a);
    }
  }
  new MutationObserver(function (muts) {
    muts.forEach(function (m) {
      if (m.type === 'attributes') scan(m.target);
      else m.addedNodes.forEach(scan);
    });
  }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['src'] });
})();
