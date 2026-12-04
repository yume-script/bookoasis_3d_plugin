// 만든 파일 - 고치지 말고 dashboard.src.js·doumi_mount.js를 고친 뒤 python3 tools/build_bundles.py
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

// BO3D 홈 위젯 - core가 new Function('pluginId', 'shadowRoot', 'items', 이 파일)로 실행한다.
// 독서도우미: 홈 화면에는 마스코트를 띄우지 않는다 (이미 떠 있으면 홈을 보는 동안 숨김).
// [대화 열기]는 3D 서재 탭으로 가서 대화창을 연다. [끄기]/[켜기]로 사람마다 고른다. [3D 서재]는 3D 서재 탭으로 간다.
(function () {
  var card = shadowRoot.querySelector('.bo3d-w');
  if (!card) return;
  var $ = function (s) { return card.querySelector(s); };
  var statusEl = $('[data-bo3d-status]'), chatBtn = $('[data-bo3d-chat]'), toggleBtn = $('[data-bo3d-toggle]');
  var info = (Array.isArray(items) ? items : []).find(function (i) { return i && i.widget_type === 'reading_doumi'; }) || {};
  if (info.character_name) $('[data-bo3d-name]').textContent = String(info.character_name);

  function draw(enabled, on) {
    chatBtn.hidden = !(enabled && on);
    toggleBtn.hidden = !enabled;
    toggleBtn.textContent = on ? '독서도우미 끄기' : '독서도우미 켜기';
    $('[data-bo3d-desc]').textContent = !enabled ? '3D 서재로 바로 가기 (독서도우미는 관리자가 꺼 두었어요).'
      : on ? '책 추천·서재 검색·독서 기록. [대화 열기]를 누르면 3D 서재에서 독서도우미와 대화해요.'
      : '독서도우미를 꺼 두었어요. [독서도우미 켜기]로 언제든 다시 켤 수 있어요.';
  }
  function go3d() {
    if (typeof window.selectCategory === 'function') { window.selectCategory('plugin_' + pluginId); return true; }
    statusEl.textContent = '왼쪽 메뉴의 [3D 서재]를 눌러 주세요.';
    return false;
  }
  var enabled = info.doumi !== false, on = info.doumi_me !== false;
  draw(enabled, on);
  BO3D_DOUMI.hideOnHome(card);   // 홈에서는 마스코트를 띄우지 않고, 떠 있던 것도 숨긴다

  chatBtn.addEventListener('click', function () {   // 3D 서재 탭이 마스코트를 띄운 뒤 대화창을 연다
    window.__bo3dOpenDoumi = true;
    if (!go3d()) window.__bo3dOpenDoumi = false;
  });
  toggleBtn.addEventListener('click', function () {
    toggleBtn.disabled = true;
    BO3D_DOUMI.state(pluginId, !on).then(function (d) {
      enabled = !!d.enabled; on = !!d.on; draw(enabled, on);
      if (!(enabled && on)) BO3D_DOUMI.unmount();
      statusEl.textContent = '';
    }).catch(function (e) { statusEl.textContent = e.message; }).finally(function () { toggleBtn.disabled = false; });
  });
  $('[data-bo3d-3d]').addEventListener('click', go3d);
})();
