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
