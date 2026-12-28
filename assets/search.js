/* Главная: поиск, разделы, первый экран. Данные: data/search.json = [[slug, артикул, название, в наличии, замены]] */
(function () {
  var S = window.SITE || { base: '', wa: '77776527100', phone: '+77776527100' };
  var $ = function (s) { return document.querySelector(s); };
  var form = $('#sform'), inp = $('#q'), box = $('#results');
  if (!form || !inp || !box) return;
  var CYR = { 'А': 'A', 'В': 'B', 'Е': 'E', 'Ё': 'E', 'К': 'K', 'М': 'M', 'Н': 'H', 'О': 'O', 'Р': 'P', 'С': 'C', 'Т': 'T', 'Х': 'X', 'У': 'Y', 'І': 'I' };
  var CATS = {
    filters: ['Фильтры', /фильтр/], bearings: ['Подшипники', /подшип/], belts: ['Ремни и шкивы', /ремень|ремня|шкив/],
    chains: ['Цепи и звёздочки', /звездоч|цепь|цепи/], hydro: ['Гидравлика', /гидро|гидрав|цилиндр/],
    sensors: ['Датчики и электроника', /датчик|контроллер|блок управ/], cardans: ['Карданы и крестовины', /кардан|крестовин/], gears: ['Редукторы', /редуктор/]
  };
  function num(s) { return String(s || '').toUpperCase().replace(/[А-ЯЁІ]/g, function (c) { return CYR[c] || c; }).replace(/[^A-ZА-Я0-9]/g, ''); }
  function low(s) { return String(s || '').toLowerCase().replace(/ё/g, 'е'); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function wa(t) { return 'https://wa.me/' + S.wa + '?text=' + encodeURIComponent(t); }

  var D = null, loading = null, byKey = {}, links = {};
  function link(a, b) { (links[a] = links[a] || {})[b] = 1; }
  function load() {
    return loading || (loading = fetch(S.base + '/data/search.json').then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
      D = d.map(function (x) { return { slug: x[0], art: x[1], name: x[2], s: x[3], key: num(x[1]), nl: low(x[2]), repl: x[4] || '' }; });
      D.forEach(function (x) { byKey[x.key] = x; if (x.repl) x.repl.split(' ').forEach(function (r) { link(x.key, r); link(r, x.key); }); });
    }).catch(function (e) { loading = null; throw e; }));
  }
  /* замены в обе стороны, цепочка до 3 шагов; сначала те, что в наличии */
  function repls(k) {
    var seen = {}, out = [], lv = [k]; seen[k] = 1;
    for (var i = 0; i < 3 && lv.length; i++) {
      var nx = [];
      lv.forEach(function (a) { Object.keys(links[a] || {}).forEach(function (b) { if (seen[b]) return; seen[b] = 1; nx.push(b); if (byKey[b]) out.push(byKey[b]); }); });
      lv = nx;
    }
    return out.sort(function (a, b) { return b.s - a.s; });
  }
  function found(n) { return n ? 'Найдено: ' + n : 'Ничего не нашли'; }
  function find(q) {
    var n = num(q), words = low(q).split(/\s+/).filter(function (w) { return w.length > 1; }), tag = {};
    function byWords() { return words.length ? D.filter(function (x) { return words.every(function (w) { return x.nl.indexOf(w) >= 0 || (/\d/.test(w) && x.key.indexOf(num(w)) >= 0); }); }).sort(function (a, b) { return b.s - a.s; }) : []; }
    if (!/\d/.test(n)) { var w = byWords(); return { t: found(w.length), l: w, tag: tag }; }
    var ex = byKey[n], rp = n.length >= 4 ? repls(n) : [], l;
    rp.forEach(function (x) { tag[x.key] = 'Замена для ' + (ex ? ex.art : n); });
    var rest = n.length >= 3 ? D.filter(function (x) { return x !== ex && !tag[x.key] && x.key.indexOf(n) >= 0; }).sort(function (a, b) { return (b.key.indexOf(n) === 0) - (a.key.indexOf(n) === 0) || b.s - a.s; }) : [];
    var has = rp.some(function (x) { return x.s; });
    if (ex && ex.s) l = [ex].concat(rp, rest);
    else if (has) l = rp.filter(function (x) { return x.s; }).concat(ex ? [ex] : [], rp.filter(function (x) { return !x.s; }), rest);
    else l = (ex ? [ex] : []).concat(rp, rest);
    if (!l.length) l = byWords();
    return { t: has && !(ex && ex.s) ? 'Есть замена в наличии' : found(l.length), l: l, tag: tag };
  }

  var cur = { t: '', l: [], tag: {} }, shown = 0, lastq = '';
  function addBtn(art, name, stock) { return '<button type="button" class="add" data-add data-a="' + esc(art) + '" data-n="' + esc(name) + '" data-s="' + stock + '">Добавить в список</button>'; }
  function row(x) {
    return '<li><a href="' + S.base + '/zapchast/' + x.slug + '/"><b>' + esc(x.art) + '</b></a><span class="nm">' + esc(x.name) + (cur.tag[x.key] ? '<strong class="zam">' + esc(cur.tag[x.key]) + '</strong>' : '') +
      '</span><span class="st' + (x.s ? '' : ' no') + '">' + (x.s ? 'В наличии' : 'Под заказ') + '</span><div class="act">' + addBtn(x.art, x.name, x.s ? 1 : 0) + '</div></li>';
  }
  function draw() {
    var h = '<div class="rh"><h2>' + esc(cur.t) + '</h2><button type="button" class="back">Закрыть</button></div>';
    if (cur.l.length) h += '<ul class="rows">' + cur.l.slice(0, shown).map(row).join('') + '</ul>' + (cur.l.length > shown ? '<button type="button" class="more">Показать ещё</button>' : '');
    else h += '<p class="none">Такой детали в каталоге нет. Напишите нам: проверим замены и подберём.</p><div class="btns"><a class="btn call" href="tel:' + S.phone + '">Позвонить</a><a class="btn wa" target="_blank" rel="noopener" href="' + esc(wa('Здравствуйте! Пишу с сайта. Ищу деталь ' + lastq)) + '">Написать в WhatsApp</a>' +
      (/\d/.test(lastq) && lastq.length >= 3 ? addBtn(lastq.toUpperCase(), 'нет в каталоге, подобрать', 0) : '') + '</div>';
    box.innerHTML = h; box.hidden = false;
    if (window.faCart) window.faCart.refresh();
  }
  function reveal(y) {
    window.scrollTo({ top: y != null ? y : box.getBoundingClientRect().top + pageYOffset - $('.top').offsetHeight, behavior: y != null || matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
  }
  function run(make, y, n) {
    if (!D) { box.hidden = false; box.innerHTML = '<p class="none">Ищу…</p>'; }
    load().then(function () { cur = make(); shown = n || 12; draw(); setTimeout(function () { reveal(y); }, 30); },
      function () { box.innerHTML = '<p class="none">Не удалось загрузить каталог. Проверьте интернет и нажмите «Найти» ещё раз.</p>'; });
  }
  function remember(p) { try { history.replaceState(null, '', p ? '?' + p : S.base + '/'); } catch (x) { } }
  function search(q, y, n) { q = q.trim(); if (!q) { inp.focus(); return; } lastq = q; remember('q=' + encodeURIComponent(q)); run(function () { return find(q); }, y, n); }
  function openCat(k, y, n) { lastq = ''; remember('razdel=' + k); run(function () { return { t: CATS[k][0] + ' в наличии', l: D.filter(function (x) { return x.s && CATS[k][1].test(x.nl); }), tag: {} }; }, y, n); }

  inp.addEventListener('focus', function () { load().catch(function () { }); }, { once: true });
  form.addEventListener('submit', function (e) { e.preventDefault(); if (matchMedia('(pointer:coarse)').matches) inp.blur(); search(inp.value); });
  document.addEventListener('click', function (e) { var c = e.target.closest('[data-cat]'); if (c && !e.ctrlKey && !e.metaKey) { e.preventDefault(); openCat(c.getAttribute('data-cat')); } });
  box.addEventListener('click', function (e) {
    if (e.target.closest('.more')) { shown += 12; draw(); return; }
    if (e.target.closest('.back')) { box.hidden = true; box.innerHTML = ''; remember(''); window.scrollTo(0, 0); return; }
    /* ушли на страницу детали: запоминаем место, чтобы «Назад» вернуло туда же */
    if (e.target.closest('.rows a')) try { sessionStorage.setItem('fa_y', JSON.stringify([pageYOffset, shown])); } catch (x) { }
  });
  var P = new URLSearchParams(location.search), q0 = P.get('q'), k0 = P.get('razdel'), nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0], st = null;
  try { if (nav && nav.type === 'back_forward') st = JSON.parse(sessionStorage.getItem('fa_y')); } catch (x) { }
  st = Array.isArray(st) ? st : [];
  if (q0) { inp.value = q0; search(q0, st[0], st[1]); } else if (k0 && CATS.hasOwnProperty(k0)) openCat(k0, st[0], st[1]);

  /* разделы: крупное фото рядом со списком */
  var b = [].slice.call(document.querySelectorAll('.kat .g a')), im = [].slice.call(document.querySelectorAll('.stage img'));
  function on(i) { b.forEach(function (x, j) { x.classList.toggle('on', j === i); }); im.forEach(function (x, j) { x.classList.toggle('on', j === i); }); }
  b.forEach(function (x, i) { x.addEventListener('pointerenter', function () { on(i); }); x.addEventListener('focus', function () { on(i); }); });
  on(0);
  /* при прокрутке надпись уходит за поле */
  if (!matchMedia('(prefers-reduced-motion:reduce)').matches) {
    var h = $('.scene h1'), t = 0;
    addEventListener('scroll', function () { if (!t) t = requestAnimationFrame(function () { t = 0; h.style.setProperty('--sink', Math.min(pageYOffset * .34, innerWidth * .12) + 'px'); }); }, { passive: true });
  }
})();
