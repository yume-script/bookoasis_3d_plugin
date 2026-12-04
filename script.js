// 만든 파일 - 고치지 말고 script.src.js·doumi_mount.js를 고친 뒤 python3 tools/build_bundles.py
// 독서도우미 마스코트 띄우기·내리기 (홈 위젯 dashboard.js와 3D 서재 탭 script.js가 함께 쓴다)
// 코어는 번들 파일 하나씩만 실행하므로 tools/build_bundles.py가 이 파일을 script.js·dashboard.js 앞에 붙인다
var BO3D_DOUMI = (function () {
  var RPC = '/api/media/context-menu/book/plugins/action', MASCOT_ID = 'ym_reading-mate-mascot';
  function call(pid, action, context) {
    return fetch(RPC, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'general', plugin_id: pid, action_id: action, context: context || {} }) })
      .then(function (r) { return r.json(); });
  }
  function shown() { return !!document.getElementById(MASCOT_ID); }
  function mount(pid) {
    if (shown()) return Promise.resolve();
    if (window.__bo3dDoumiMounting) return window.__bo3dDoumiMounting;
    window.__bo3dDoumiMounting = call(pid, 'doumi_js').then(function (d) {
      if (!d || !d.success || !d.js) throw new Error((d && d.error) || '마스코트를 받지 못했어요');
      if (!shown()) new Function('pluginId', 'container', d.js)(pid, null);
    }).finally(function () { window.__bo3dDoumiMounting = null; });
    return window.__bo3dDoumiMounting;
  }
  function unmount() { var m = document.getElementById(MASCOT_ID); if (m) m.remove(); }
  function open() {
    if (typeof window.ymReadingDoumiOpen === 'function') { window.ymReadingDoumiOpen(); return; }
    var a = document.getElementById('ym_rm-avatar-btn'); if (a) a.click();
  }
  // 상태 {enabled: 관리자가 켰는지, on: 이 사람이 켰는지}, on을 주면 바꾼다
  function state(pid, on) { return call(pid, 'doumi', on === undefined ? {} : { on: !!on }); }
  // 홈 화면에서는 마스코트를 숨긴다: 홈 위젯 카드가 화면에 보이는 동안 숨기고, 다른 메뉴로 가면 다시 보인다
  var homeCards = [], homeTimer = null;
  function onHome() {
    homeCards = homeCards.filter(function (c) { return c.isConnected; });
    return homeCards.some(function (c) { var r = c.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
  }
  function guard() {
    var m = document.getElementById(MASCOT_ID);
    if (m) {
      var hide = onHome();
      if (hide && m.style.display !== 'none') { m.dataset.bo3dHome = '1'; m.style.display = 'none'; }
      else if (!hide && m.dataset.bo3dHome) { delete m.dataset.bo3dHome; m.style.display = ''; }
    }
    if (!homeCards.length && !(m && m.dataset.bo3dHome)) { clearInterval(homeTimer); homeTimer = null; }
  }
  function hideOnHome(card) {
    if (homeCards.indexOf(card) < 0) homeCards.push(card);
    guard();
    if (!homeTimer) homeTimer = setInterval(guard, 500);
  }
  return { mount: mount, unmount: unmount, open: open, state: state, shown: shown, hideOnHome: hideOnHome };
})();

// (번들: tools/build_bundles.py가 doumi_mount.js + script.src.js → script.js)
// BO3D 플러그인 화면: 3D 서재 HTML을 RPC로 받아 iframe(srcdoc, 같은 출처)에 띄운다.
// (pluginId, container는 BookOasis가 넘겨 준다)
(function () {
  var host = container.querySelector('.bo3d-host') || container;
  var msg = host.querySelector('.bo3d-loading');
  // 독서도우미: 관리자가 켜 두었고 이 사람이 끄지 않았으면 마스코트도 띄운다 (이미 떠 있으면 그대로).
  // 서재 위 오른쪽 위의 단추로 사람마다 켜고 끈다.
  var tog = document.createElement('button');
  tog.type = 'button'; tog.className = 'bo3d-doumi-toggle'; tog.hidden = true;
  host.appendChild(tog);
  var doumiOn = false, doumiEnabled = false, frame = null;
  function tellFrame() {   // 3D 서재 안 독서도우미 인물: 관리자가 켰고 이 사람도 켰을 때만
    try { if (frame && frame.contentWindow) frame.contentWindow.postMessage({ bo3d: 'doumi', on: doumiEnabled && doumiOn }, '*'); } catch (e) { /* 무시 */ }
  }
  function drawTog(enabled, on) {
    doumiOn = on; doumiEnabled = enabled; tog.hidden = !enabled; tog.textContent = on ? '독서도우미 끄기' : '독서도우미 켜기';
    tellFrame();
  }
  // 서재 안 독서도우미에게 말을 걸면: 마스코트를 띄우고 대화창을 연다
  window.addEventListener('message', function (e) {
    if (!frame || e.source !== frame.contentWindow || !e.data || e.data.bo3d !== 'doumi-open') return;
    if (!(doumiEnabled && doumiOn)) return;
    BO3D_DOUMI.mount(pluginId).then(function () { BO3D_DOUMI.open(); }).catch(function (err) { console.warn('[BO3D] 독서도우미:', err); });
  });
  BO3D_DOUMI.state(pluginId).then(function (d) {
    drawTog(!!d.enabled, !!d.on);
    if (d.enabled && d.on) BO3D_DOUMI.mount(pluginId).then(function () {
      if (window.__bo3dOpenDoumi) { window.__bo3dOpenDoumi = false; BO3D_DOUMI.open(); }   // 홈 위젯 [대화 열기]로 왔으면
    }).catch(function (e) { console.warn('[BO3D] 독서도우미를 띄우지 못했어요:', e); });
  }).catch(function () {});
  tog.addEventListener('click', function () {
    tog.disabled = true;
    BO3D_DOUMI.state(pluginId, !doumiOn).then(function (d) {
      drawTog(!!d.enabled, !!d.on);
      if (d.enabled && d.on) return BO3D_DOUMI.mount(pluginId);
      BO3D_DOUMI.unmount();
    }).catch(function (e) { console.warn(e); }).finally(function () { tog.disabled = false; });
  });
  fetch('/api/media/context-menu/book/plugins/action', {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type: 'general', plugin_id: pluginId, action_id: 'page', context: {} })
  }).then(function (r) { return r.json(); }).then(function (d) {
    if (!d || !d.success || !d.html) { fail('3D 서재를 열지 못했습니다: ' + ((d && d.error) || '응답 없음')); return; }
    var f = frame = document.createElement('iframe');
    f.title = '3D 서재';
    f.setAttribute('allow', 'fullscreen; autoplay; clipboard-write');
    f.setAttribute('allowfullscreen', '');
    f.srcdoc = d.html;
    function fit() {
      if (!f.isConnected) { window.removeEventListener('resize', fit); return; }
      var top = f.getBoundingClientRect().top + (window.scrollY || 0);
      f.style.height = Math.max(420, window.innerHeight - Math.max(0, top - (window.scrollY || 0)) - 12) + 'px';
    }
    if (msg) msg.remove();
    host.appendChild(f);
    fit();
    window.addEventListener('resize', fit);
    setTimeout(fit, 300);
    f.addEventListener('load', function () { tellFrame(); try { f.contentWindow.focus(); } catch (e) { /* 무시 */ } });
  }).catch(function (e) { fail('3D 서재를 열지 못했습니다: ' + e.message); });
})();
