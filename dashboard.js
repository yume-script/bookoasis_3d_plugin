// BO3D 홈 위젯 - core가 new Function('pluginId', 'shadowRoot', 'items', 이 파일)로 실행한다.
// 독서도우미 마스코트를 화면 전체(body)에 띄우고(이미 떠 있으면 그대로), [3D 서재]는 3D 서재 탭으로 간다.
(function () {
  var card = shadowRoot.querySelector('.bo3d-w');
  if (!card) return;
  var statusEl = card.querySelector('[data-bo3d-status]');
  var info = (Array.isArray(items) ? items : []).find(function (i) { return i && i.widget_type === 'reading_doumi'; });
  if (info && info.character_name) card.querySelector('[data-bo3d-name]').textContent = String(info.character_name);

  var MASCOT_ID = 'ym_reading-mate-mascot';
  function mount() {
    if (document.getElementById(MASCOT_ID)) return Promise.resolve();
    if (window.__bo3dDoumiMounting) return window.__bo3dDoumiMounting;
    window.__bo3dDoumiMounting = fetch('/api/media/context-menu/book/plugins/action', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'general', plugin_id: pluginId, action_id: 'doumi_js', context: {} })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (!d || !d.success || !d.js) throw new Error((d && d.error) || '마스코트를 받지 못했어요');
      if (document.getElementById(MASCOT_ID)) return;
      new Function('pluginId', 'container', d.js)(pluginId, null);
    }).finally(function () { window.__bo3dDoumiMounting = null; });
    return window.__bo3dDoumiMounting;
  }
  function openChat() {
    if (typeof window.ymReadingDoumiOpen === 'function') { window.ymReadingDoumiOpen(); return; }
    var avatar = document.getElementById('ym_rm-avatar-btn');
    if (avatar) avatar.click();
  }

  statusEl.textContent = '마스코트 준비 중...';
  mount().then(function () { statusEl.textContent = ''; }).catch(function (e) {
    console.error('[BO3D] 독서도우미를 띄우지 못했어요:', e);
    statusEl.textContent = '마스코트를 띄우지 못했어요.';
  });
  card.querySelector('[data-bo3d-chat]').addEventListener('click', function () {
    mount().then(openChat).catch(function () { statusEl.textContent = '마스코트를 띄우지 못했어요.'; });
  });
  card.querySelector('[data-bo3d-3d]').addEventListener('click', function () {
    if (typeof window.selectCategory === 'function') window.selectCategory('plugin_' + pluginId);
    else statusEl.textContent = '왼쪽 메뉴의 [3D 서재]를 눌러 주세요.';
  });
})();
