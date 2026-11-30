/* Поиск по каталогу на главной. Данные: data/search.json = [[slug, артикул, название, в наличии, замены]] */
(function () {
  var S = window.SITE || { base: '', wa: '77776527100' };
  var form = document.getElementById('sform'), inp = document.getElementById('q'), box = document.getElementById('results');
  if (!form || !inp || !box) return;
  var data = null, loading = null, timer = null;
  var CYR = { 'А': 'A', 'В': 'B', 'Е': 'E', 'Ё': 'E', 'К': 'K', 'М': 'M', 'Н': 'H', 'О': 'O', 'Р': 'P', 'С': 'C', 'Т': 'T', 'Х': 'X', 'У': 'Y', 'І': 'I' };
  function norm(s) {
    s = String(s || '').toUpperCase(); var o = '';
    for (var i = 0; i < s.length; i++) { var c = CYR[s[i]] || s[i]; if (/[A-Z0-9А-ЯЁ]/.test(c)) o += c; }
    return o;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function load() {
    if (loading) return loading;
    loading = fetch(S.base + '/data/search.json').then(function (r) { return r.json(); }).then(function (d) {
      data = d.map(function (x) { return { slug: x[0], art: x[1], name: x[2], s: x[3], key: norm(x[1]), nl: x[2].toLowerCase(), repl: x[4] || '' }; });
      return data;
    });
    return loading;
  }
  function find(q) {
    var k = norm(q), words = q.toLowerCase().split(/\s+/).filter(function (w) { return w.length >= 2; });
    var res = [];
    for (var i = 0; i < data.length; i++) {
      var x = data[i], sc = 0;
      if (k.length >= 3 && /\d/.test(k)) {
        if (x.key === k) sc = 100;
        else if (x.key.indexOf(k) === 0) sc = 80;
        else if (x.key.indexOf(k) > 0) sc = 60;
        else if (x.repl.indexOf(k) >= 0) sc = 70;
      }
      if (!sc && words.length) {
        var all = true;
        for (var j = 0; j < words.length; j++) if (x.nl.indexOf(words[j]) < 0 && x.key.indexOf(norm(words[j]) || '#') < 0) { all = false; break; }
        if (all) sc = x.nl.indexOf(words[0]) === 0 ? 40 : 30;
      }
      if (sc) res.push([sc + (x.s ? 5 : 0), x]);
    }
    res.sort(function (a, b) { return b[0] - a[0] || (a[1].key < b[1].key ? -1 : 1); });
    return res.map(function (r) { return r[1]; });
  }
  function wa(t) { return 'https://wa.me/' + S.wa + '?text=' + encodeURIComponent(t); }
  function addBtn(art, name, stock) {
    return '<button type="button" class="add" data-add data-a="' + esc(art) + '" data-n="' + esc(name) + '" data-s="' + stock + '">В корзину</button>';
  }
  /* прокрутка так, чтобы найденное оказалось чуть выше середины экрана */
  function reveal() {
    if (box.hidden) return;
    var top = document.querySelector('.top'), min = (top ? top.offsetHeight : 0) + 12;
    var y = box.getBoundingClientRect().top + window.pageYOffset - Math.max(min, window.innerHeight * 0.3);
    window.scrollTo({ top: Math.max(0, y), behavior: 'smooth' });
  }
  function show(q, done) {
    q = q.trim();
    if (!q) { box.hidden = true; box.innerHTML = ''; return; }
    box.hidden = false;
    if (!data) { box.innerHTML = '<div class="box"><p class="none">Ищу…</p></div>'; load().then(function () { show(inp.value, done); }); return; }
    var r = find(q), top = r.slice(0, 40), h = '<div class="box">';
    if (!r.length) {
      h += '<h2>Не нашли «' + esc(q) + '» в каталоге</h2><p class="none muted">Напишите нам — подберём замену или привезём под заказ.</p>' +
        (/\d/.test(q) && q.length >= 3 ? '<p class="none">' + addBtn(q.toUpperCase(), 'нет в каталоге, подобрать', 0) + '</p>' : '') +
        '<div class="btns"><a class="btn call" href="tel:' + S.phone + '">Позвонить</a><a class="btn wa" target="_blank" rel="noopener" href="' + esc(wa('Здравствуйте! Пишу с сайта. Ищу деталь ' + q)) + '">Написать в WhatsApp</a></div>';
    } else {
      h += '<h2>Найдено: ' + r.length + (r.length > top.length ? ' (показаны первые ' + top.length + ')' : '') + '</h2><ul class="res">';
      top.forEach(function (x) {
        h += '<li><a href="' + S.base + '/zapchast/' + x.slug + '/"><b>' + esc(x.art) + '</b><span>' + esc(x.name) + '</span>' +
          (x.s ? '<i class="ok">В наличии</i>' : '<i class="order">Под заказ</i>') + '</a>' + addBtn(x.art, x.name, x.s ? 1 : 0) + '</li>';
      });
      h += '</ul>';
    }
    box.innerHTML = h + '</div>';
    if (window.faCart) window.faCart.refresh();
    if (done) done();
  }
  function remember() { try { history.replaceState(null, '', '?q=' + encodeURIComponent(inp.value.trim())); } catch (x) { } }
  inp.addEventListener('focus', load, { once: true });
  inp.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { show(inp.value); }, 150); });
  form.addEventListener('submit', function (e) {
    e.preventDefault(); remember();
    var touch = window.matchMedia && window.matchMedia('(pointer:coarse)').matches;
    if (touch) inp.blur(); /* убрать клавиатуру телефона, чтобы было видно найденное */
    show(inp.value, function () { setTimeout(reveal, touch ? 300 : 0); });
  });
  /* ушли на страницу детали - запоминаем место, чтобы «Назад» вернуло туда же */
  box.addEventListener('click', function (e) {
    if (!e.target.closest || !e.target.closest('.res a')) return;
    remember();
    try { sessionStorage.setItem('fa_y', String(window.pageYOffset)); } catch (x) { }
  });
  var q0 = new URLSearchParams(location.search).get('q');
  if (q0) {
    inp.value = q0;
    var nav = window.performance && performance.getEntriesByType ? performance.getEntriesByType('navigation')[0] : null;
    show(q0, function () {
      var y = null;
      try { if (nav && nav.type === 'back_forward') y = sessionStorage.getItem('fa_y'); } catch (x) { }
      setTimeout(function () { if (y !== null) window.scrollTo(0, +y); else reveal(); }, 80);
    });
  }
})();
