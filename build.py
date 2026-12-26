# -*- coding: utf-8 -*-
"""
Сборка сайта-каталога «Фаворит Агро Плюс Кокшетау» из прайса склада.

Данные: JSON от Telegram-бота склада (Apps Script, ?site=КЛЮЧ) — {"rows": [[артикул, остаток D, ревизия E, название, примечание], ...]}
или Excel-прайс (лист «ЗАПЧАСТИ»), для проверки на компьютере.

    python build.py --json data.json            # как на GitHub
    python build.py --xlsx "Склад.xlsx"          # локально (нужен openpyxl)

Результат — папка public/ (готовый сайт). Цены и количество на сайт НЕ попадают.
"""
import argparse, datetime, html, json, os, re, shutil, sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, 'site.json'), encoding='utf-8'))
OUT = os.path.join(ROOT, 'public')
BASE_URL = os.environ.get('SITE_URL') or CFG['base_url']
BASE_URL = BASE_URL.rstrip('/')
BASE_PATH = (os.environ.get('SITE_BASE_PATH') if os.environ.get('SITE_BASE_PATH') is not None else CFG.get('base_path', '')).rstrip('/')
PHONE, PHONE_VIEW, WA = CFG['phone'], CFG['phone_view'], CFG['phone'].lstrip('+')
CO, CO_FULL, CITY = CFG['company'], CFG['company_full'], CFG['city']
PER_PAGE = 300
STOCK_CLAIM = CFG.get('stock_claim') or 'более 3 000'
TODAY = datetime.date.today().isoformat()

CITIES = ['Астана', 'Алматы', 'Шымкент', 'Караганда', 'Актобе', 'Атырау', 'Костанай', 'Павлодар',
          'Усть-Каменогорск', 'Петропавловск', 'Уральск', 'Семей', 'Тараз', 'Кызылорда', 'Талдыкорган',
          'Экибастуз', 'Актау', 'Туркестан', 'Жезказган', 'Кокшетау']

CYR_LAT = {'А': 'A', 'В': 'B', 'Е': 'E', 'Ё': 'E', 'К': 'K', 'М': 'M', 'Н': 'H', 'О': 'O', 'Р': 'P', 'С': 'C',
           'Т': 'T', 'Х': 'X', 'У': 'Y', 'І': 'I'}
TRANSLIT = dict(zip('АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ',
                    ['a', 'b', 'v', 'g', 'd', 'e', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't',
                     'u', 'f', 'h', 'c', 'ch', 'sh', 'sch', '', 'y', '', 'e', 'yu', 'ya']))


# ---------- данные ----------
def norm_art(v):
    """Как в боте (logic.gs normArt): регистр, пробелы, дефисы, кириллица-двойники → латиница."""
    if v is None:
        return ''
    s = str(v).upper().strip()
    if isinstance(v, float) and v.is_integer():
        s = str(int(v))
    out = []
    for ch in s:
        ch = CYR_LAT.get(ch, ch)
        if re.match(r'[A-Z0-9А-ЯЁ]', ch):
            out.append(ch)
    return ''.join(out)


def split_repl(v):
    if v is None or v == '':
        return []
    if re.search(r'[а-яА-ЯёЁ]{4,}', str(v)):  # в примечании текст, а не список номеров — не показываем
        return []
    res = []
    for p in re.split(r'[\s,;/\\|]+', str(v)):
        k = norm_art(p)
        if len(k) >= 4 and re.search(r'\d', k) and k not in res:
            res.append(k)
    return res


STOCK_WORDS = re.compile(r'^(есть|много|считать|посчитать|разбирать|разобрать|\d+\s*\+)$', re.I)


def present(v):
    """Есть ли товар по одной ячейке (Остаток или Ревизия). Число > 0 или слова «есть», «много», «100+»…"""
    if v is None:
        return False
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v > 0
    s = str(v).strip().lower().replace('шт.', '').replace('шт', '').strip()
    if not s:
        return False
    try:
        return float(s.replace(' ', '').replace(',', '.')) > 0
    except ValueError:
        return bool(STOCK_WORDS.match(s))


def nice_name(n):
    n = re.sub(r'\s+', ' ', str(n or '')).strip().strip('.,;')
    if not n:
        return ''
    letters = [c for c in n if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(letters) > 3:
        n = n.lower()
    return n[0].upper() + n[1:]


def slug_of(key):
    s = ''.join(TRANSLIT.get(c, c) for c in key).lower()
    return re.sub(r'[^a-z0-9]', '', s) or 'item'


def load_rows(args):
    if args.json:
        data = json.load(open(args.json, encoding='utf-8'))
        rows = data['rows'] if isinstance(data, dict) else data
        return rows
    import openpyxl
    ws = openpyxl.load_workbook(args.xlsx, read_only=True, data_only=True)['ЗАПЧАСТИ']
    return [[r[1], r[3], r[4], r[5], r[9]] for r in ws.iter_rows(min_row=2, max_col=10, values_only=True)]


def build_items(rows):
    items = {}
    for r in rows:
        r = list(r) + [None] * 5
        art, D, E, name, note = r[:5]
        key = norm_art(art)
        if not key or not re.search(r'\d', key) or len(key) < 3:
            continue
        it = items.get(key)
        if not it:
            disp = re.sub(r'\s+', '', str(int(art) if isinstance(art, float) and art.is_integer() else art).strip()).upper()
            it = items[key] = {'key': key, 'art': disp, 'name': '', 's': False, 'repl': []}
        st = present(D) or present(E)
        nm = nice_name(name)
        if nm and (not it['name'] or (st and not it['s'])):
            it['name'] = nm
        it['s'] = it['s'] or st
        for k in split_repl(note):
            if k != key and k not in it['repl']:
                it['repl'].append(k)
    # slug
    used = set()
    for key in sorted(items):
        it = items[key]
        s = base = slug_of(key)
        i = 2
        while s in used:
            s = '%s-%d' % (base, i); i += 1
        used.add(s)
        it['slug'] = s
        it['name'] = it['name'] or 'Запчасть'
    # обратные замены: кто ссылается на эту деталь
    for key, it in items.items():
        for k in it['repl']:
            if k in items and key not in items[k]['repl']:
                items[k].setdefault('rev', []).append(key)
    return items


def nat_key(k):
    return [(0, int(t), '') if t.isdigit() else (1, 0, t) for t in re.findall(r'\d+|\D+', k)]


def variants(it):
    k = it['key']
    out = [it['art']] if it['art'] != k else []
    out.append(k)
    m = re.match(r'^([A-Z]+)(\d+)([A-Z]*)$', k)
    if m:
        a, d, z = m.groups()
        out += ['%s %s%s' % (a, d, z), '%s-%s%s' % (a, d, z)]
    out.append(k.lower())
    res = []
    for v in out:
        if v not in res:
            res.append(v)
    return res


# ---------- шаблоны ----------
E = lambda s: html.escape(str(s), quote=True)


def u(path):
    """Ссылка внутри сайта."""
    return BASE_PATH + path


def full(path):
    return BASE_URL + BASE_PATH + path


def wa_link(text):
    return 'https://wa.me/%s?text=%s' % (WA, quote(text))


ICON_PHONE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1z"/></svg>'
ICON_WA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1-.7.8-.8 1-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.2 2.2 2.2 0 0 0 .2-1.3c-.1-.1-.3-.2-.5-.3z"/></svg>'
ICON_SEARCH = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 2a8 8 0 0 1 6.3 12.9l5.4 5.4-1.4 1.4-5.4-5.4A8 8 0 1 1 10 2zm0 2a6 6 0 1 0 0 12 6 6 0 0 0 0-12z"/></svg>'
ICON_PIN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a7 7 0 0 1 7 7c0 5-7 13-7 13S5 14 5 9a7 7 0 0 1 7-7zm0 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z"/></svg>'
ICON_TRUCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5h11v3h4l3 4v5h-2a2.5 2.5 0 0 1-5 0H9a2.5 2.5 0 0 1-5 0H3zm13 5v2h3.5L18 10zM6.5 16.5a1 1 0 1 0 0 2 1 1 0 0 0 0-2zm10 0a1 1 0 1 0 0 2 1 1 0 0 0 0-2z"/></svg>'
ICON_CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/></svg>'
ICON_CLOCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm1 5h-2v6l5 3 1-1.7-4-2.3z"/></svg>'


def contact_buttons(wa_text, big=True):
    cls = 'btns big' if big else 'btns'
    return ('<div class="%s"><a class="btn call" href="tel:%s">%s<span>Позвонить</span></a>'
            '<a class="btn wa" href="%s" target="_blank" rel="noopener">%s<span>%s</span></a></div>'
            % (cls, PHONE, ICON_PHONE, E(wa_link(wa_text)), ICON_WA, 'Написать в WhatsApp' if big else 'WhatsApp'))


def page(path, title, desc, body, wa_text, jsonld=None, extra_head='', robots='index,follow', body_cls=''):
    canon = full(path)
    verify = ''
    if CFG.get('verify_yandex'):
        verify += '<meta name="yandex-verification" content="%s">' % E(CFG['verify_yandex'])
    if CFG.get('verify_google'):
        verify += '<meta name="google-site-verification" content="%s">' % E(CFG['verify_google'])
    metrika = ''
    if CFG.get('metrika_id'):
        mid = E(CFG['metrika_id'])
        metrika = ('<script>(function(m,e,t,r,i,k,a){m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};m[i].l=1*new Date();'
                   'k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)})'
                   '(window,document,"script","https://mc.yandex.ru/metrika/tag.js","ym");'
                   'ym(%s,"init",{clickmap:true,trackLinks:true,accurateTrackBounce:true});</script>' % mid)
    ld = ''
    for block in (jsonld or []):
        ld += '<script type="application/ld+json">%s</script>' % json.dumps(block, ensure_ascii=False).replace('</', '<\\/')
    return f'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{E(canon)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="ru_RU">
<meta property="og:site_name" content="{E(CO_FULL)}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(canon)}">
<meta property="og:image" content="{E(full('/assets/logo.png'))}">
<meta name="theme-color" content="#123d24">
<link rel="icon" type="image/png" href="{u('/assets/favicon.png')}">
<link rel="apple-touch-icon" href="{u('/assets/apple-touch-icon.png')}">
<link rel="stylesheet" href="{u('/assets/style.css')}?v={VER}">
<script defer src="{u('/assets/cfg.js')}?v={VER}"></script><script defer src="{u('/assets/cart.js')}?v={VER}"></script>
{verify}{ld}{extra_head}
</head>
<body class="{body_cls}">
<header class="top"><div class="wrap top-in">
<a class="brand" href="{u('/')}"><img src="{u('/assets/logo.webp')}" width="44" height="42" alt="{E(CO)}"><span><b>{E(CO)}</b><small>Запчасти John Deere</small></span></a>
<form class="top-search" action="{u('/')}" method="get" role="search"><input name="q" type="search" placeholder="Номер или название детали" aria-label="Поиск детали" autocomplete="off"><button type="submit" aria-label="Найти">{ICON_SEARCH}</button></form>
<a class="top-phone" href="tel:{PHONE}">{ICON_PHONE}<span>{PHONE_VIEW}</span></a>
</div></header>
<main>
{body}
</main>
<footer class="foot"><div class="wrap foot-in">
<div><b>{E(CO_FULL)}</b><p>Склад запчастей для сельхозтехники John Deere в {E('Кокшетау')}.<br>Склад в Кокшетау, отправка по всему Казахстану.</p></div>
<div><p><a href="tel:{PHONE}">{PHONE_VIEW}</a> — звонок и WhatsApp</p><p><a href="{u('/katalog/')}">Каталог запчастей</a> · <a href="{u('/v-nalichii/')}">В наличии</a></p></div>
<p class="tm">John Deere — товарный знак Deere &amp; Company. Номера деталей указаны для подбора. Информация на сайте не является публичной офертой.</p>
</div></footer>
<div class="sticky">{contact_buttons(wa_text, False)}</div>
<a class="fab" href="{E(wa_link(wa_text))}" target="_blank" rel="noopener" aria-label="Написать в WhatsApp">{ICON_WA}</a>
{metrika}
</body>
</html>
'''


def item_desc(it):
    st = 'В наличии на складе в Кокшетау' if it['s'] else 'Под заказ'
    return ('%s — %s для техники John Deere. %s, отправка по всему Казахстану: Астана, Алматы, Шымкент, Караганда и другие города. '
            'Цену уточняйте по телефону или в WhatsApp.' % (it['art'], it['name'].lower() if it['name'] != 'Запчасть' else 'запчасть', st))


def item_page(it, items, similar):
    art, name = it['art'], it['name']
    path = '/zapchast/%s/' % it['slug']
    nm_short = name if len(name) <= 40 else name[:38].rstrip() + '…'
    title = '%s %s купить в Казахстане — %s | %s' % (art, nm_short, 'в наличии' if it['s'] else 'под заказ', CO)
    wa_text = 'Здравствуйте! Пишу с сайта. Интересует деталь %s (%s)' % (art, name)
    vars_ = variants(it)
    jd_url = 'https://partscatalog.deere.com/jdrc/search/type/parts/term/' + quote(it['key'])
    status = ('<div class="status ok">%s<span>В наличии на складе в Кокшетау</span></div>' % ICON_CHECK) if it['s'] else \
             ('<div class="status order">%s<span>Под заказ — срок уточняйте</span></div>' % ICON_CLOCK)
    def link(k):
        x = items.get(k)
        if x:
            return '<a href="%s">%s</a>' % (u('/zapchast/%s/' % x['slug']), E(x['art']))
        return '<span>%s</span>' % E(k)
    repl = it['repl'] + [k for k in it.get('rev', []) if k not in it['repl']]
    rows = '<tr><th>Номер детали</th><td><b>%s</b></td></tr>' % E(art)
    rows += '<tr><th>Название</th><td>%s</td></tr>' % E(name)
    rows += '<tr><th>Варианты написания</th><td>%s</td></tr>' % ', '.join(E(v) for v in vars_)
    if repl:
        rows += '<tr><th>Замены и аналоги</th><td class="links">%s</td></tr>' % ', '.join(link(k) for k in repl[:20])
    rows += '<tr><th>Наличие</th><td>%s</td></tr>' % ('Есть на складе в Кокшетау' if it['s'] else 'Под заказ')
    rows += '<tr><th>Цена</th><td>Уточняйте по телефону или в WhatsApp</td></tr>'
    rows += '<tr><th>Доставка</th><td>Склад в Кокшетау, отправка по всему Казахстану</td></tr>'
    sim = ''
    if similar:
        sim = '<section class="wrap block"><h2>Похожие детали</h2><div class="grid">%s</div></section>' % ''.join(card(x) for x in similar)
    lead = ('Деталь <b>%s</b> (%s) есть в наличии на нашем складе в Кокшетау.' % (E(art), E(name.lower() if name != 'Запчасть' else 'запчасть'))) if it['s'] else \
           ('Деталь <b>%s</b> (%s) поставляем под заказ.' % (E(art), E(name.lower() if name != 'Запчасть' else 'запчасть')))
    body = f'''
<nav class="wrap crumbs" aria-label="Навигация"><a href="{u('/')}">Главная</a><span>›</span><a href="{u('/katalog/')}">Каталог</a><span>›</span><span>{E(art)}</span></nav>
<section class="wrap item">
<div class="item-card">
<p class="kicker">Запчасть John Deere</p>
<h1><span class="art">{E(art)}</span> {E(name)}</h1>
<button class="copy" type="button" data-n="{E(art)}" onclick="navigator.clipboard&&navigator.clipboard.writeText(this.dataset.n);this.textContent='Номер скопирован ✓'">Скопировать номер</button>
{status}
<p class="lead">{lead} Отправляем в любой город Казахстана — Астану, Алматы, Шымкент, Караганду, Актобе, Костанай, Павлодар и другие. Цену и срок уточняйте — ответим быстро.</p>
<p class="price">Цену уточняйте</p>
<div class="buy"><div class="qty"><button type="button" data-step="-1" aria-label="Меньше">−</button><input type="number" min="1" max="9999" value="1" inputmode="numeric" aria-label="Количество"><button type="button" data-step="1" aria-label="Больше">+</button></div>
<button type="button" class="add big" {cart_data(it)}>Добавить в корзину</button></div>
<p class="hint">Нужно несколько деталей? Соберите их в корзину и отправьте одним списком.</p>
{contact_buttons(wa_text)}
<p class="hint">Или спросите только про эту деталь — номер уже будет в сообщении.</p>
<a class="jd" href="{E(jd_url)}" target="_blank" rel="nofollow noopener">{ICON_SEARCH}<span>Посмотреть, на какой технике стоит, и схему — в каталоге John Deere</span></a>
</div>
<div class="item-side">
<table class="specs">{rows}</table>
<ol class="steps mini">
<li><b>Добавьте детали в корзину</b><span>и укажите количество</span></li>
<li><b>Отправьте заявку в WhatsApp</b><span>ответим цену и наличие</span></li>
<li><b>Отправим в ваш город</b><span>со склада в Кокшетау</span></li>
</ol>
</div>
</section>
{sim}
'''
    ld = [{
        '@context': 'https://schema.org', '@type': 'Product', 'name': '%s %s' % (art, name), 'sku': art, 'mpn': art,
        'brand': {'@type': 'Brand', 'name': 'John Deere'}, 'description': item_desc(it), 'url': full(path),
        'image': full('/assets/logo.png'),
        'additionalProperty': [{'@type': 'PropertyValue', 'name': 'Наличие', 'value': 'В наличии в Кокшетау' if it['s'] else 'Под заказ'}],
    }, {
        '@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Главная', 'item': full('/')},
            {'@type': 'ListItem', 'position': 2, 'name': 'Каталог', 'item': full('/katalog/')},
            {'@type': 'ListItem', 'position': 3, 'name': art, 'item': full(path)}]}]
    return path, page(path, title, item_desc(it), body, wa_text, ld)


def cart_data(x):
    """Данные детали для кнопки корзины (читает assets/cart.js)."""
    return 'data-add data-a="%s" data-n="%s" data-s="%d"' % (E(x['art']), E(x['name']), 1 if x['s'] else 0)


def card(x):
    return ('<div class="card"><a href="%s"><b>%s</b><span>%s</span><i class="%s">%s</i></a>'
            '<button type="button" class="add" %s>В корзину</button></div>'
            % (u('/zapchast/%s/' % x['slug']), E(x['art']), E(x['name']), 'ok' if x['s'] else 'order',
               'В наличии' if x['s'] else 'Под заказ', cart_data(x)))


def list_pages(base, items_sorted, h1, intro, title_tpl, desc):
    """Каталог страницами по PER_PAGE. Возвращает [(path, html)]."""
    chunks = [items_sorted[i:i + PER_PAGE] for i in range(0, len(items_sorted), PER_PAGE)] or [[]]
    n = len(chunks)
    out = []
    def pth(i):
        return base if i == 0 else '%s%d/' % (base, i + 1)
    for i, ch in enumerate(chunks):
        nav = ''.join('<a href="%s"%s title="%s – %s">%d</a>' % (u(pth(j)), ' class="on"' if j == i else '',
                      E(chunks[j][0]['art']), E(chunks[j][-1]['art']), j + 1) for j in range(n)) if n > 1 else ''
        rng = ('%s – %s' % (ch[0]['art'], ch[-1]['art'])) if ch else ''
        t = title_tpl + (' — страница %d (%s)' % (i + 1, rng) if i else '') + ' | ' + CO
        body = f'''
<nav class="wrap crumbs" aria-label="Навигация"><a href="{u('/')}">Главная</a><span>›</span><span>{E(h1)}</span></nav>
<section class="wrap block"><h1>{E(h1)}{(' — стр. %d' % (i + 1)) if i else ''}</h1><p class="muted">{intro}</p>
<p class="muted small">Номера {E(rng)}</p>
<ul class="list">{''.join('<li><a href="%s"><b>%s</b> %s</a>%s</li>' % (u('/zapchast/%s/' % x['slug']), E(x['art']), E(x['name']), '<i class="ok">в наличии</i>' if x['s'] else '') for x in ch)}</ul>
<nav class="pager" aria-label="Страницы">{nav}</nav></section>'''
        out.append((pth(i), page(pth(i), t, desc, body, 'Здравствуйте! Пишу с сайта. Интересует запчасть: ')))
    return out


def home(items, in_stock_list):
    total, nst = len(items), len(in_stock_list)
    wa_text = 'Здравствуйте! Пишу с сайта. Интересует запчасть: '
    popular = in_stock_list[:: max(1, len(in_stock_list) // 12)][:12]
    title = 'Запчасти John Deere в Казахстане — склад в Кокшетау | %s' % CO
    desc = ('Запчасти для техники John Deere со склада в Кокшетау: %d позиций в каталоге, %s наименований в наличии. Поиск по номеру детали. '
            'Отправка по всему Казахстану — Астана, Алматы, Шымкент, Караганда, Костанай, Павлодар. Звоните или пишите в WhatsApp.' % (total, STOCK_CLAIM))
    cities = ', '.join(CITIES[:-1])
    cnt = {}
    for x in in_stock_list:
        if x.get('_g'):
            cnt[x['_g']] = cnt.get(x['_g'], 0) + 1
    top = sorted(cnt.items(), key=lambda kv: -kv[1])[:10]
    chips = ''.join('<a class="chip" href="%s?q=%s">%s<i>%d</i></a>' % (u('/'), quote(w), E(w.capitalize()), c) for w, c in top)
    body = body_home(total, nst, popular, cities, wa_text, chips)
    ld = [{
        '@context': 'https://schema.org', '@type': 'AutoPartsStore', 'name': CO_FULL, 'url': full('/'),
        'logo': full('/assets/logo.png'), 'image': full('/assets/logo.png'), 'telephone': PHONE,
        'description': 'Склад запчастей для сельхозтехники John Deere. Склад в Кокшетау, отправка по всему Казахстану.',
        'address': {'@type': 'PostalAddress', 'addressLocality': CITY, 'addressRegion': CFG.get('region', ''), 'addressCountry': 'KZ'},
        'areaServed': {'@type': 'Country', 'name': 'Казахстан'},
        'contactPoint': {'@type': 'ContactPoint', 'telephone': PHONE, 'contactType': 'sales', 'areaServed': 'KZ', 'availableLanguage': ['ru', 'kk']},
    }, {
        '@context': 'https://schema.org', '@type': 'WebSite', 'name': CO_FULL, 'url': full('/'),
        'potentialAction': {'@type': 'SearchAction', 'target': full('/') + '?q={search_term_string}', 'query-input': 'required name=search_term_string'},
    }]
    extra = '<script defer src="%s?v=%s"></script>' % (u('/assets/search.js'), VER)
    return page('/', title, desc, body, wa_text, ld, extra, body_cls='home')


def fmt(n):
    return '{:,}'.format(n).replace(',', ' ')


def body_home(total, nst, popular, cities, wa_text, chips=''):
    return f'''
<section class="hero"><div class="wrap hero-in">
<div class="hero-text">
<p class="kicker light">{ICON_PIN}<span>Склад в Кокшетау · отправка по всему Казахстану</span></p>
<h1>Запчасти John Deere<br><span>со склада в Кокшетау</span></h1>
<p class="sub">Найдите детали по номеру, добавьте в корзину и отправьте список в WhatsApp. Наличие, цену и отправку подскажем быстро.</p>
<form class="search" action="{u('/')}" method="get" role="search" id="sform">
<input id="q" name="q" type="search" placeholder="Номер или название детали" aria-label="Номер или название детали" autocomplete="off">
<button type="submit">{ICON_SEARCH}<span>Найти</span></button>
</form>
<p class="examples">Можно вводить с пробелами и дефисами: RE 504836, RE-504836 — или выберите, что ищете:</p>
<nav class="chips" aria-label="Популярное в наличии">{chips}</nav>
</div>
<div class="hero-logo"><span class="glow"></span><img src="{u('/assets/logo.webp')}" width="240" height="230" alt="{E(CO_FULL)}"></div>
</div></section>

<section class="wrap results" id="results" hidden aria-live="polite"></section>

<section class="wrap stats">
<div><b>{fmt(total)}</b><span>позиций в каталоге</span></div>
<div><b>{E(STOCK_CLAIM)}</b><span>наименований в наличии на складе</span></div>
<div><b>{ICON_TRUCK}</b><span>отправка по всему Казахстану</span></div>
</section>

<section class="wrap perks">
<div>{ICON_SEARCH}<b>Подбор по номеру</b><span>Найдём деталь по номеру John Deere или подберём замену</span></div>
<div>{ICON_CHECK}<b>Ходовые детали на складе</b><span>Не надо ждать — отгружаем со склада в Кокшетау</span></div>
<div>{ICON_TRUCK}<b>Отправка по Казахстану</b><span>Астана, Алматы, Шымкент, Караганда и любой другой город</span></div>
<div>{ICON_WA}<b>Звонок или WhatsApp</b><span>Один номер: {PHONE_VIEW}</span></div>
</section>

<section class="wrap block about">
<div>
<h2>Кто мы</h2>
<p><b>{E(CO_FULL)}</b> — склад запчастей для сельхозтехники John Deere в Кокшетау: комбайны, тракторы, сеялки, жатки. Ходовые детали держим на складе, редкие привозим под заказ.</p>
<p>Работаем с хозяйствами по всему Казахстану. Склад в Кокшетау, отправка по всему Казахстану: {E(cities)}.</p>
</div>
<ol class="steps">
<li><b>Найдите деталь</b><span>по номеру John Deere или по названию</span></li>
<li><b>Добавьте в корзину и отправьте</b><span>список с количеством придёт нам в WhatsApp</span></li>
<li><b>Получите деталь</b><span>отправим в ваш город</span></li>
</ol>
</section>

<section class="wrap block"><div class="head-row"><h2>Сейчас в наличии</h2><a href="{u('/v-nalichii/')}">Все в наличии →</a></div>
<div class="grid">{''.join(card(x) for x in popular)}</div>
<p class="center"><a class="link-btn" href="{u('/katalog/')}">Весь каталог — {fmt(total)} позиций</a></p></section>

<section class="wrap block contacts" id="contacts">
<div><h2>Контакты</h2>
<p class="big-phone"><a href="tel:{PHONE}">{PHONE_VIEW}</a></p>
<p>Звонок и WhatsApp — один номер.<br>Склад в Кокшетау, отправка по всему Казахстану.</p></div>
{contact_buttons(wa_text)}
</section>
'''


def page404():
    body = f'''<section class="wrap block center notfound"><h1>Страница не найдена</h1>
<p class="muted">Возможно, деталь убрали из каталога. Найдите её по номеру или спросите нас — привезём под заказ.</p>
<form class="search" action="{u('/')}" method="get"><input name="q" type="search" placeholder="Номер детали" aria-label="Номер детали"><button type="submit">{ICON_SEARCH}<span>Найти</span></button></form>
{contact_buttons('Здравствуйте! Пишу с сайта. Ищу запчасть: ')}</section>'''
    return page('/404.html', 'Страница не найдена | ' + CO, 'Страница не найдена', body,
                'Здравствуйте! Пишу с сайта. Ищу запчасть: ', robots='noindex')


def write(path, text):
    fp = os.path.join(OUT, path.lstrip('/'))
    if fp.endswith('/') or path.endswith('/'):
        fp = os.path.join(fp, 'index.html')
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


import hashlib
VER = hashlib.md5(b''.join(open(os.path.join(ROOT, 'assets', f), 'rb').read() for f in sorted(os.listdir(os.path.join(ROOT, 'assets'))))).hexdigest()[:8]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json')
    ap.add_argument('--xlsx')
    args = ap.parse_args()
    if not args.json and not args.xlsx:
        sys.exit('Укажите --json или --xlsx')
    rows = load_rows(args)
    items = build_items(rows)
    if len(items) < 100:
        sys.exit('Слишком мало позиций (%d) — похоже, данные не загрузились. Сайт не трогаю.' % len(items))
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(os.path.join(ROOT, 'assets'), os.path.join(OUT, 'assets'))
    static = os.path.join(ROOT, 'static')
    if os.path.isdir(static):
        for fn in os.listdir(static):
            shutil.copy(os.path.join(static, fn), os.path.join(OUT, fn))

    ordered = sorted(items.values(), key=lambda x: nat_key(x['key']))
    in_stock = [x for x in ordered if x['s']]

    # похожие: по первому слову названия
    groups = {}
    for x in ordered:
        w = re.sub(r'[^а-яёa-z]', '', x['name'].split(' ')[0].lower()) if x['name'] != 'Запчасть' else ''
        if len(w) >= 3:
            groups.setdefault(w, []).append(x)
            x['_g'] = w
    urls = [('/', '1.0'), ('/katalog/', '0.6'), ('/v-nalichii/', '0.7')]
    for x in ordered:
        sim = []
        g = groups.get(x.get('_g'), [])
        if len(g) > 1:
            st = [y for y in g if y['s'] and y is not x]
            i = g.index(x)
            near = [y for y in g[max(0, i - 4):i + 5] if y is not x]
            for y in st[:4] + near:
                if y not in sim:
                    sim.append(y)
            sim = sim[:8]
        path, text = item_page(x, items, sim)
        write(path, text)
        urls.append((path, '0.8' if x['s'] else '0.5'))

    for path, text in list_pages('/katalog/', ordered, 'Каталог запчастей John Deere',
                                 'Все детали по номерам. Склад в Кокшетау, отправка по всему Казахстану. Цену уточняйте по телефону %s или в WhatsApp.' % PHONE_VIEW,
                                 'Каталог запчастей John Deere', 'Каталог запчастей John Deere по номерам деталей: %d позиций. Склад в Кокшетау, отправка по всему Казахстану.' % len(ordered)):
        write(path, text)
        if path != '/katalog/':
            urls.append((path, '0.4'))
    for path, text in list_pages('/v-nalichii/', in_stock, 'Запчасти John Deere в наличии',
                                 'Детали, которые есть на складе в Кокшетау прямо сейчас. Отправка по всему Казахстану. Цену уточняйте по телефону %s или в WhatsApp.' % PHONE_VIEW,
                                 'Запчасти John Deere в наличии в Кокшетау', 'Запчасти John Deere в наличии на складе в Кокшетау: %s наименований. Отправка по всему Казахстану.' % STOCK_CLAIM):
        write(path, text)
        if path != '/v-nalichii/':
            urls.append((path, '0.5'))

    write('/index.html', home(items, in_stock))
    write('/404.html', page404())

    # поиск: [slug, артикул, название, в наличии, замены]
    idx = [[x['slug'], x['art'], x['name'], 1 if x['s'] else 0, ' '.join(x['repl'] + x.get('rev', []))] for x in ordered]
    os.makedirs(os.path.join(OUT, 'data'), exist_ok=True)
    with open(os.path.join(OUT, 'data', 'search.json'), 'w', encoding='utf-8') as f:
        json.dump(idx, f, ensure_ascii=False, separators=(',', ':'))
    cfg = {'base': BASE_PATH, 'wa': WA, 'phone': PHONE}
    with open(os.path.join(OUT, 'assets', 'cfg.js'), 'w', encoding='utf-8') as f:
        f.write('window.SITE=%s;' % json.dumps(cfg))

    # Карта сайта частями: одну большую (2,3 МБ) Google так и не прочитал. Первая часть — главное и то, что в наличии.
    head = '<?xml version="1.0" encoding="UTF-8"?>\n'
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    main = [p for p, pr in urls if float(pr) > 0.5 or p.startswith('/v-nalichii/')]
    seen = set(main)
    rest = [p for p, pr in urls if p not in seen]
    parts = [('/karta-glavnoe.xml', main)]
    for i in range(0, len(rest), 5000):
        parts.append(('/karta-%d.xml' % (i // 5000 + 1), rest[i:i + 5000]))
    for name, paths in parts:
        write(name, head + '<urlset %s>\n' % ns + ''.join('<url><loc>%s</loc></url>\n' % E(full(p)) for p in paths) + '</urlset>\n')
    write('/sitemap.xml', head + '<sitemapindex %s>\n' % ns + ''.join('<sitemap><loc>%s</loc></sitemap>\n' % E(full(n)) for n, _ in parts) + '</sitemapindex>\n')
    write('/robots.txt', 'User-agent: *\nAllow: /\nDisallow: /data/\n\nSitemap: %s\n' % full('/sitemap.xml'))
    write('/.nojekyll', '')
    print('Готово: %d позиций, в наличии %d, страниц в sitemap %d' % (len(ordered), len(in_stock), len(urls)))


if __name__ == '__main__':
    main()
