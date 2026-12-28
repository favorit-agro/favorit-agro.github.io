/* Номер телефона: нажал и выбрал, позвонить или написать. Без скрипта номер просто звонит. */
(function () {
  var k = document.getElementById('ask'), from = null;
  if (!k) return;
  document.addEventListener('click', function (e) {
    var n = e.target.closest('[data-num]');
    if (!n) { k.hidden = true; return; }
    e.preventDefault();
    if (!k.hidden && from === n) { k.hidden = true; return; }
    from = n; k.hidden = false;
    var r = n.getBoundingClientRect(), h = k.offsetHeight;
    k.style.left = Math.max(14, Math.min(r.left, innerWidth - 374)) + 'px';
    k.style.top = (r.bottom + h + 14 < innerHeight ? r.bottom + 12 : Math.max(90, r.top - h - 12)) + 'px';
    k.querySelector('a').focus({ preventScroll: true });
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !k.hidden) { k.hidden = true; if (from) from.focus(); } });
  addEventListener('scroll', function () { if (!k.hidden && innerWidth > 700) k.hidden = true; }, { passive: true });
})();
