// BO3D 플러그인 화면: 3D 서재 HTML을 RPC로 받아 iframe(srcdoc, 같은 출처)에 띄운다.
// (pluginId, container는 BookOasis가 넘겨 준다)
(function () {
  var host = container.querySelector('.bo3d-host') || container;
  var msg = host.querySelector('.bo3d-loading');
  // 독서도우미 마스코트도 함께 (홈 위젯을 안 쓰는 사람도 3D 서재 탭을 열면 뜬다, 이미 떠 있으면 그대로)
  if (!document.getElementById('ym_reading-mate-mascot') && !window.__bo3dDoumiMounting) {
    window.__bo3dDoumiMounting = fetch('/api/media/context-menu/book/plugins/action', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'general', plugin_id: pluginId, action_id: 'doumi_js', context: {} })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.success && d.js && !document.getElementById('ym_reading-mate-mascot')) new Function('pluginId', 'container', d.js)(pluginId, null);
    }).catch(function (e) { console.warn('[BO3D] 독서도우미를 띄우지 못했어요:', e); })
      .finally(function () { window.__bo3dDoumiMounting = null; });
  }
  function fail(text) { if (msg) { msg.textContent = text; msg.classList.add('error'); } }
  fetch('/api/media/context-menu/book/plugins/action', {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type: 'general', plugin_id: pluginId, action_id: 'page', context: {} })
  }).then(function (r) { return r.json(); }).then(function (d) {
    if (!d || !d.success || !d.html) { fail('3D 서재를 열지 못했습니다: ' + ((d && d.error) || '응답 없음')); return; }
    var f = document.createElement('iframe');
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
    f.addEventListener('load', function () { try { f.contentWindow.focus(); } catch (e) { /* 무시 */ } });
  }).catch(function (e) { fail('3D 서재를 열지 못했습니다: ' + e.message); });
})();
