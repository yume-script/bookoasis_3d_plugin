// BO3D 홈 위젯 - core가 new Function('pluginId', 'shadowRoot', 'items', 이 파일)로 실행한다.
// 독서도우미: 관리자가 켜 두었고 이 사람이 끄지 않았으면 마스코트를 화면 전체(body)에 띄운다. [끄기]/[켜기]로 사람마다 고른다.
// [3D 서재]는 3D 서재 탭으로 간다.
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
      : on ? '책 추천·서재 검색·독서 기록. 오른쪽 아래 캐릭터는 다른 메뉴로 옮겨가도 따라다녀요.'
      : '독서도우미를 꺼 두었어요. [독서도우미 켜기]로 언제든 다시 켤 수 있어요.';
  }
  function show() {
    statusEl.textContent = '마스코트 준비 중...';
    return BO3D_DOUMI.mount(pluginId).then(function () { statusEl.textContent = ''; }).catch(function (e) {
      console.error('[BO3D] 독서도우미를 띄우지 못했어요:', e);
      statusEl.textContent = '마스코트를 띄우지 못했어요.';
      throw e;
    });
  }
  var enabled = info.doumi !== false, on = info.doumi_me !== false;
  draw(enabled, on);
  if (enabled && on) show().catch(function () {});

  chatBtn.addEventListener('click', function () { show().then(BO3D_DOUMI.open).catch(function () {}); });
  toggleBtn.addEventListener('click', function () {
    toggleBtn.disabled = true;
    BO3D_DOUMI.state(pluginId, !on).then(function (d) {
      enabled = !!d.enabled; on = !!d.on; draw(enabled, on);
      if (enabled && on) return show();
      BO3D_DOUMI.unmount(); statusEl.textContent = '';
    }).catch(function (e) { statusEl.textContent = e.message; }).finally(function () { toggleBtn.disabled = false; });
  });
  $('[data-bo3d-3d]').addEventListener('click', function () {
    if (typeof window.selectCategory === 'function') window.selectCategory('plugin_' + pluginId);
    else statusEl.textContent = '왼쪽 메뉴의 [3D 서재]를 눌러 주세요.';
  });
})();
