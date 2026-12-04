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
