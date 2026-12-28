/* Корзина-заявка: список хранится в браузере клиента и отправляется сообщением в WhatsApp. */
(function () {
  var S = window.SITE || { base: '', wa: '77776527100' };
  var KEY = 'fa_cart', NOTE = 'fa_note', MAXQ = 9999;

  function read(key, def) { try { var v = localStorage.getItem(key); return v === null ? def : JSON.parse(v); } catch (e) { return def; } }
  function write(key, v) { try { localStorage.setItem(key, JSON.stringify(v)); } catch (e) { } }
  function clean(list) { return (Array.isArray(list) ? list : []).filter(function (x) { return x && x.a && x.q > 0; }); }
  var cart = clean(read(KEY, [])), note = String(read(NOTE, '') || '');

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function qty(v) { v = parseInt(v, 10); return v > 0 ? Math.min(v, MAXQ) : 1; }
  function idx(a) { for (var i = 0; i < cart.length; i++) if (cart[i].a === a) return i; return -1; }
  function save() { write(KEY, cart); refresh(); }

  /* ---------- текст заявки ---------- */
  function message(short) {
    // без «1. » в начале: Telegram превращает нумерацию в список; формат строки читает бот склада (parseSiteLine)
    var lines = cart.map(function (x) {
      var t = x.a + ' — ' + x.q + ' шт.';
      if (!short) {
        if (x.n) t += ' — ' + x.n;
        if (x.s === 0) t += ' (под заказ)';
      }
      return t;
    });
    var m = 'Здравствуйте! Заявка с сайта:\n\n' + lines.join('\n') + '\n\nПозиций: ' + cart.length;
    if (note.trim()) m += '\nОт кого: ' + note.trim();
    return m;
  }
  function wa(text) { return 'https://wa.me/' + S.wa + '?text=' + encodeURIComponent(text); }
  /* Очень длинную ссылку WhatsApp не принимает: сначала убираем описания, потом копируем список. */
  function target() {
    var url = wa(message(false));
    if (url.length <= 6000) return { url: url };
    url = wa(message(true));
    if (url.length <= 6000) return { url: url };
    return { url: wa('Здравствуйте! Заявка с сайта (' + cart.length + ' позиций), вставляю список:'), copy: true };
  }
  function copy(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallbackCopy(text); });
    return Promise.resolve(fallbackCopy(text));
  }
  function fallbackCopy(text) {
    var t = document.createElement('textarea'); t.value = text; t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.appendChild(t); t.select(); var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { }
    document.body.removeChild(t); return ok;
  }

  /* ---------- элементы на странице ---------- */
  function el(html) { var d = document.createElement('div'); d.innerHTML = html; return d.firstChild; }
  var head = el('<button type="button" class="cart-btn" data-open aria-label="Мой список деталей"><span>Мой список</span><b>0</b></button>');
  var phone = document.querySelector('.top-phone');
  if (phone) phone.parentNode.appendChild(head);
  var panel = el('<div class="cart" hidden><div class="cart-bg" data-close></div>' +
    '<section class="cart-box" role="dialog" aria-modal="true" aria-label="Мой список">' +
    '<header><h2>Ваш список</h2><button type="button" data-close>Закрыть</button></header>' +
    '<div class="cart-scroll"><ol class="cart-list"></ol>' +
    '<div class="cart-empty"><p>Список пока пуст.<br>Найдите деталь и нажмите «Добавить в список».</p><a href="' + S.base + '/" data-find>Перейти к поиску</a></div></div>' +
    '<footer><input type="text" class="cart-note" placeholder="Имя, хозяйство, город (необязательно)" aria-label="Имя, хозяйство, город" maxlength="200">' +
    '<a class="cart-send" target="_blank" rel="noopener">Отправить список в WhatsApp</a>' +
    '<p class="cart-hint">Откроется WhatsApp с готовым списком — нажмите в нём «Отправить». Цену и срок ответим там же.</p>' +
    '<div class="cart-more"><button type="button" data-copy>Скопировать список</button><button type="button" data-clear>Очистить список</button></div></footer>' +
    '</section></div>');
  document.body.appendChild(panel);
  var listBox = panel.querySelector('.cart-list'), noteBox = panel.querySelector('.cart-note'),
    send = panel.querySelector('.cart-send'), hint = panel.querySelector('.cart-hint'), hintText = hint.textContent;
  noteBox.value = note;

  /* кнопки «+» в списках каталога */
  Array.prototype.forEach.call(document.querySelectorAll('.list li'), function (li) {
    var a = li.querySelector('a'), b = a && a.querySelector('b');
    if (!b) return;
    var btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'add mini';
    btn.setAttribute('data-add', '');
    btn.setAttribute('data-a', b.textContent);
    btn.setAttribute('data-n', a.textContent.slice(b.textContent.length).trim());
    btn.setAttribute('data-s', li.querySelector('i.ok') ? '1' : '0');
    li.appendChild(btn);
  });

  /* ---------- отрисовка ---------- */
  function drawList() {
    listBox.innerHTML = cart.map(function (x, i) {
      return '<li data-i="' + i + '"><span class="num">' + (i + 1) + '</span><div class="what"><b>' + esc(x.a) + '</b><span>' + esc(x.n || '') +
        (x.s === 0 ? ' <em>под заказ</em>' : '') + '</span></div>' +
        '<div class="qty"><button type="button" data-step="-1" aria-label="Меньше">−</button><input type="number" min="1" max="' + MAXQ + '" inputmode="numeric" value="' + x.q + '" aria-label="Количество ' + esc(x.a) + '"><button type="button" data-step="1" aria-label="Больше">+</button></div>' +
        '<button type="button" class="del" data-del>Удалить</button></li>';
    }).join('');
  }
  function refreshLink() {
    var empty = !cart.length;
    if (empty) { send.removeAttribute('href'); } else { send.href = target().url; }
    panel.classList.toggle('is-empty', empty);
  }
  function refresh() {
    var n = cart.length, badge = head.querySelector('b');
    badge.textContent = n;
    Array.prototype.forEach.call(document.querySelectorAll('[data-add]'), function (b) {
      var i = idx(b.getAttribute('data-a')), q = i < 0 ? 0 : cart[i].q;
      b.classList.toggle('in', q > 0);
      if (b.classList.contains('mini')) { b.textContent = q ? '✓ ' + q : '+'; b.title = q ? 'В списке: ' + q + ' шт. Нажмите, чтобы добавить ещё' : 'Добавить в список'; b.setAttribute('aria-label', b.title); }
      else if (b.classList.contains('big')) b.textContent = q ? 'В списке: ' + q + ' шт. Добавить ещё' : 'Добавить в список';
      else b.textContent = q ? 'В списке: ' + q + ' шт' : 'Добавить в список';
    });
    refreshLink();
  }

  var lastFocus = null;
  function open() { lastFocus = document.activeElement; drawList(); refreshLink(); hint.textContent = hintText; panel.hidden = false; document.body.classList.add('cart-open'); panel.querySelector('header button').focus(); }
  function close() { panel.hidden = true; document.body.classList.remove('cart-open'); if (lastFocus && lastFocus.focus) lastFocus.focus(); }

  /* ---------- нажатия ---------- */
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('[data-add],[data-open],[data-close],[data-step],[data-del],[data-copy],[data-clear],[data-find],.cart-send') : null;
    if (!t) return;
    if (t.hasAttribute('data-add')) {
      e.preventDefault();
      var a = t.getAttribute('data-a'), field = t.parentNode.querySelector('input[type=number]'), q = field ? qty(field.value) : 1, i = idx(a);
      if (i < 0) cart.push({ a: a, n: t.getAttribute('data-n') || '', s: t.getAttribute('data-s') === '1' ? 1 : 0, q: q });
      else cart[i].q = Math.min(cart[i].q + q, MAXQ);
      if (field) field.value = 1;
      save();
      return;
    }
    if (t.hasAttribute('data-open')) { open(); return; }
    if (t.hasAttribute('data-close')) { close(); return; }
    if (t.hasAttribute('data-step')) {
      var box = t.parentNode.querySelector('input'), li = t.closest('li[data-i]');
      var v = qty((parseInt(box.value, 10) || 1) + parseInt(t.getAttribute('data-step'), 10));
      box.value = v;
      if (li) { cart[+li.getAttribute('data-i')].q = v; save(); }
      return;
    }
    if (t.hasAttribute('data-del')) { cart.splice(+t.closest('li').getAttribute('data-i'), 1); save(); drawList(); return; }
    if (t.hasAttribute('data-clear')) { if (window.confirm('Убрать все детали из списка?')) { cart = []; save(); drawList(); } return; }
    if (t.hasAttribute('data-copy')) { copy(message(false)).then(function (ok) { t.textContent = ok ? 'Список скопирован ✓' : 'Не удалось скопировать'; setTimeout(function () { t.textContent = 'Скопировать список'; }, 2500); }); return; }
    if (t.hasAttribute('data-find')) { var q0 = document.getElementById('q'); if (q0) { e.preventDefault(); close(); q0.focus(); } return; }
    if (t === send) {
      if (!cart.length) { e.preventDefault(); return; }
      var go = target(); send.href = go.url;
      if (go.copy) { copy(message(false)); hint.textContent = 'Заявка большая: список скопирован. В WhatsApp вставьте его в сообщение и отправьте.'; }
      else hint.textContent = 'Осталось нажать «Отправить» в WhatsApp. Если всё ушло, список можно очистить.';
    }
  });
  panel.addEventListener('input', function (e) {
    if (e.target === noteBox) { note = noteBox.value; write(NOTE, note); refreshLink(); return; }
    var li = e.target.closest('li[data-i]');
    if (li && parseInt(e.target.value, 10) > 0) { cart[+li.getAttribute('data-i')].q = qty(e.target.value); save(); }
  });
  panel.addEventListener('change', function (e) {
    var li = e.target.closest('li[data-i]');
    if (li) { e.target.value = cart[+li.getAttribute('data-i')].q = qty(e.target.value); save(); }
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !panel.hidden) close(); });
  window.addEventListener('storage', function (e) { if (e.key === KEY) { cart = clean(read(KEY, [])); refresh(); if (!panel.hidden) drawList(); } });
  window.addEventListener('pageshow', function () { cart = clean(read(KEY, cart)); refresh(); });

  window.faCart = { refresh: refresh };
  refresh();
})();
