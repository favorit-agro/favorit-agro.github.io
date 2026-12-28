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
            if k not in items:
                REV.setdefault(k, []).append(key)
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


def contact_buttons(wa_text, big=True):
    return ('%s<a class="btn call" href="tel:%s">Позвонить</a><a class="btn wa" href="%s" target="_blank" rel="noopener">%s</a>%s'
            % ('<div class="btns">' if big else '', PHONE, E(wa_link(wa_text)), 'Написать в WhatsApp' if big else 'WhatsApp', '</div>' if big else ''))


def photo_of(key):
    """Фото детали: assets/det/АРТИКУЛ.webp. Класть ТОЛЬКО снимки, где номер детали виден и точно совпадает (требование владельца)."""
    fn = key + '.webp'
    return '/assets/det/' + fn if os.path.isfile(os.path.join(ROOT, 'assets', 'det', fn)) else None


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
<meta property="og:image" content="{E(full('/assets/og.jpg'))}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="theme-color" content="#141414">
<link rel="icon" type="image/png" href="{u('/assets/favicon.png')}">
<link rel="apple-touch-icon" href="{u('/assets/apple-touch-icon.png')}">
<link rel="preload" as="font" type="font/woff2" crossorigin href="{u('/assets/fonts/sofia-x-cyrillic2.woff2')}">
<link rel="stylesheet" href="{u('/assets/style.css')}?v={VER}">
<script defer src="{u('/assets/cfg.js')}?v={VER}"></script><script defer src="{u('/assets/site.js')}?v={VER}"></script><script defer src="{u('/assets/cart.js')}?v={VER}"></script>
{verify}{ld}{extra_head}
</head>
<body class="{body_cls}">
<header class="top"><div class="wrap top-in">
<a class="brand" href="{u('/')}"><img src="{u('/assets/logo-top.webp')}" width="82" height="82" alt=""><span>{E(CO)}</span></a>
<a class="pnum top-phone" data-num href="tel:{PHONE}">{PHONE_VIEW}</a>
</div></header>
<main>
{'' if body_cls == 'home' else f'''<div class="band sm"><div class="wrap"><form class="find" action="{u('/')}" method="get" role="search"><input id="q" name="q" type="search" aria-label="Номер или название детали" placeholder="Номер или название" autocomplete="off"><button>Найти</button></form></div></div>'''}
{body}
</main>
<footer class="foot"><div class="wrap foot-in">
<div><a class="pnum" data-num href="tel:{PHONE}">{PHONE_VIEW}</a><p>Кокшетау, ул. Букпа, 34. <span style="white-space:nowrap">Пн–Пт 9–18,</span> <span style="white-space:nowrap">Сб 9–15</span></p>
<p><a href="{u('/v-nalichii/')}">Все детали в наличии</a> <a href="{u('/katalog/')}">Каталог по номерам</a></p></div>
{contact_buttons(wa_text)}
<p class="tm">Независимый магазин запчастей. John Deere — товарный знак компании Deere &amp; Company, указан для подбора деталей по технике. Информация на сайте не является публичной офертой.</p>
</div></footer>
<nav class="dock">{contact_buttons(wa_text, False)}</nav>
<div id="ask" hidden role="dialog" aria-label="Как связаться">{contact_buttons(wa_text).replace('<div class="btns">', '').replace('</div>', '')}</div>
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
    status = '<p class="status">В наличии на складе в Кокшетау</p>' if it['s'] else '<p class="status order">Под заказ, срок уточняйте</p>'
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
        rows += '<tr><th>Замены</th><td class="links">%s</td></tr>' % ', '.join(link(k) for k in repl[:20])
    rows += '<tr><th>Наличие</th><td>%s</td></tr>' % ('Есть на складе в Кокшетау' if it['s'] else 'Под заказ')
    rows += '<tr><th>Цена</th><td>Уточняйте по телефону или в WhatsApp</td></tr>'
    rows += '<tr><th>Отправка</th><td>По всему Казахстану: Астана, Алматы, Шымкент, Караганда, Актобе, Костанай, Павлодар и другие города</td></tr>'
    sim = ''
    if similar:
        sim = '<section class="wrap block"><h2>Похожие детали</h2><ul class="rows">%s</ul></section>' % ''.join(card(x) for x in similar)
    lead = ('Деталь <b>%s</b> (%s) есть в наличии на нашем складе в Кокшетау.' % (E(art), E(name.lower() if name != 'Запчасть' else 'запчасть'))) if it['s'] else \
           ('Деталь <b>%s</b> (%s) поставляем под заказ.' % (E(art), E(name.lower() if name != 'Запчасть' else 'запчасть')))
    swap = ''
    if not it['s']:
        have = [x for x in chain_repl(it['key'], items) if x['s']][:3]
        swap = ''.join('<a class="swap" href="%s">Есть замена в наличии<b>%s</b>%s</a>' % (u('/zapchast/%s/' % x['slug']), E(x['art']), E(x['name'])) for x in have)
    ph = photo_of(it['key'])
    photo = ('<img class="photo" src="%s" alt="%s">' % (u(ph), E('%s %s' % (art, name)))) if ph else ''
    ask_ph = '' if ph else '<a class="ask-ph" href="%s" target="_blank" rel="noopener">Попросить фото этой детали</a>' % E(wa_link('Здравствуйте! Пришлите, пожалуйста, фото детали %s (%s)' % (art, name)))
    body = f'''
<nav class="wrap crumbs" aria-label="Навигация"><a href="{u('/')}">Главная</a><span>›</span><a href="{u('/katalog/')}">Каталог</a><span>›</span><span>{E(art)}</span></nav>
<section class="wrap item">
<div>
<h1><span class="art">{E(art)}</span> {E(name)}</h1>
{status}
<p class="lead">{lead} Цену уточняйте по телефону или в WhatsApp.</p>
{swap}
<div class="buy"><div class="qty"><button type="button" data-step="-1" aria-label="Меньше">−</button><input type="number" min="1" max="9999" value="1" inputmode="numeric" aria-label="Количество"><button type="button" data-step="1" aria-label="Больше">+</button></div>
<button type="button" class="add big" {cart_data(it)}>Добавить в список</button></div>
{contact_buttons(wa_text)}
{ask_ph}
</div>
<div>{photo}
<a class="jd" href="{E(jd_url)}" target="_blank" rel="nofollow noopener"><span><b>Посмотреть схему</b>Откроется каталог John Deere с этим номером</span><em aria-hidden="true">→</em></a>
<table class="specs">{rows}</table>
</div>
</section>
{sim}
'''
    ld = [{
        '@context': 'https://schema.org', '@type': 'Product', 'name': '%s %s' % (art, name), 'sku': art, 'mpn': art,
        'description': item_desc(it), 'url': full(path), 'image': full(ph or '/assets/logo.png'),
        'additionalProperty': [{'@type': 'PropertyValue', 'name': 'Наличие', 'value': 'В наличии в Кокшетау' if it['s'] else 'Под заказ'}],
    }, {
        '@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Главная', 'item': full('/')},
            {'@type': 'ListItem', 'position': 2, 'name': 'Каталог', 'item': full('/katalog/')},
            {'@type': 'ListItem', 'position': 3, 'name': art, 'item': full(path)}]}]
    return path, page(path, title, item_desc(it), body, wa_text, ld)


def chain_repl(key, items, depth=3):
    """Замены в обе стороны, цепочка до 3 шагов (как в assets/search.js)."""
    seen, out, level = {key}, [], [key]
    for _ in range(depth):
        nxt = []
        for a in level:
            for k in (items[a]['repl'] + items[a].get('rev', []) if a in items else REV.get(a, [])):
                if k not in seen:
                    seen.add(k); nxt.append(k)
                    if k in items:
                        out.append(items[k])
        level = nxt
    return out


REV = {}  # номер, которого нет в прайсе, -> детали, у которых он указан заменой


def cart_data(x):
    """Данные детали для кнопки списка (читает assets/cart.js)."""
    return 'data-add data-a="%s" data-n="%s" data-s="%d"' % (E(x['art']), E(x['name']), 1 if x['s'] else 0)


def card(x):
    return ('<li><a href="%s"><b>%s</b></a><span class="nm">%s</span><span class="st%s">%s</span><div class="act"><button type="button" class="add" %s>Добавить в список</button></div></li>'
            % (u('/zapchast/%s/' % x['slug']), E(x['art']), E(x['name']), '' if x['s'] else ' no',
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
<p class="muted">Номера {E(rng)}</p>
<ul class="list">{''.join('<li><a href="%s"><b>%s</b> %s</a>%s</li>' % (u('/zapchast/%s/' % x['slug']), E(x['art']), E(x['name']), '<i class="ok">в наличии</i>' if x['s'] else '') for x in ch)}</ul>
<nav class="pager" aria-label="Страницы">{nav}</nav></section>'''
        out.append((pth(i), page(pth(i), t, desc, body, 'Здравствуйте! Пишу с сайта. Интересует запчасть: ')))
    return out


def home(items, in_stock_list):
    total, nst = len(items), len(in_stock_list)
    wa_text = 'Здравствуйте! Пишу с сайта. Интересует запчасть: '
    title = 'Запчасти на технику John Deere в Казахстане — склад в Кокшетау | %s' % CO
    desc = ('Запчасти для техники John Deere со склада в Кокшетау: %d позиций в каталоге, %s наименований в наличии. Поиск по номеру детали. '
            'Отправка по всему Казахстану — Астана, Алматы, Шымкент, Караганда, Костанай, Павлодар. Звоните или пишите в WhatsApp.' % (total, STOCK_CLAIM))
    body = body_home(wa_text)
    ld = [{
        '@context': 'https://schema.org', '@type': 'AutoPartsStore', 'name': CO_FULL, 'url': full('/'),
        'logo': full('/assets/logo.png'), 'image': full('/assets/og.jpg'), 'telephone': PHONE,
        'description': 'Независимый склад запчастей на технику John Deere. Склад в Кокшетау, отправка по всему Казахстану.',
        'address': {'@type': 'PostalAddress', 'streetAddress': 'ул. Букпа, 34', 'addressLocality': CITY, 'addressRegion': CFG.get('region', ''), 'addressCountry': 'KZ'},
        'areaServed': {'@type': 'Country', 'name': 'Казахстан'}, 'openingHours': ['Mo-Fr 09:00-18:00', 'Sa 09:00-15:00'],
        'contactPoint': {'@type': 'ContactPoint', 'telephone': PHONE, 'contactType': 'sales', 'areaServed': 'KZ', 'availableLanguage': ['ru', 'kk']},
    }, {
        '@context': 'https://schema.org', '@type': 'WebSite', 'name': CO_FULL, 'url': full('/'),
        'potentialAction': {'@type': 'SearchAction', 'target': full('/') + '?q={search_term_string}', 'query-input': 'required name=search_term_string'},
    }]
    extra = '<script defer src="%s?v=%s"></script>' % (u('/assets/search.js'), VER)
    extra += '<link rel="preload" as="image" type="image/webp" href="%s" imagesrcset="%s" imagesizes="%s">' % (u('/assets/img/hero-bg.webp'), srcset('hero-bg', 2200, 1200), HERO_SIZES)
    return page('/', title, desc, body, wa_text, ld, extra, body_cls='home')


HERO_SIZES = '(max-width:700px) 160vw, 100vw'
KAT = [('filters', 'Фильтры'), ('bearings', 'Подшипники'), ('belts', 'Ремни и шкивы'), ('chains', 'Цепи и звёздочки'),
       ('hydro', 'Гидравлика'), ('sensors', 'Датчики и электроника'), ('cardans', 'Карданы и крестовины'), ('gears', 'Редукторы')]
MACH = [('combine', 'Комбайны', 801), ('tractor', 'Тракторы', 800), ('sprayer', 'Опрыскиватели', 795), ('seeder2', 'Сеялки', 675)]


def srcset(name, big, small):
    return '%s %dw, %s %dw' % (u('/assets/img/%s-s.webp' % name), small, u('/assets/img/%s.webp' % name), big)


def body_home(wa_text):
    img = lambda n: u('/assets/img/%s.webp' % n)
    cats = ''.join('<a href="%s?razdel=%s" data-cat="%s"><img src="%s" width="92" height="76" alt="" loading="lazy"><span>%s</span><em aria-hidden="true">→</em></a>'
                   % (u('/'), k, k, img('t-' + k), n) for k, n in KAT)
    stage = ''.join('<img src="%s" width="900" height="1080" alt="" loading="lazy">' % img('big-' + k) for k, _ in KAT)
    mach = ''.join('<figure><img src="%s" srcset="%s" sizes="50vw" width="1200" height="%d" alt="%s John Deere" loading="lazy"><figcaption>%s</figcaption></figure>'
                   % (img('m-%s-l' % k), srcset('m-%s-l' % k, 1200, 760), h, n, n) for k, n, h in MACH)
    return f'''
<section class="hero"><div class="scene"><img class="bgi" src="{img('hero-bg')}" srcset="{srcset('hero-bg', 2200, 1200)}" sizes="{HERO_SIZES}" width="2200" height="1572" alt="Комбайны John Deere убирают пшеницу">
<h1><span class="s">Запчасти на технику</span> <span class="l">John Deere</span></h1>
<img class="fgi" src="{img('hero-fg')}" srcset="{srcset('hero-fg', 2200, 1200)}" sizes="{HERO_SIZES}" width="2200" height="580" alt=""></div></section>
<div class="band"><div class="wrap"><p>Склад в Кокшетау. Отправка по всему Казахстану.</p>
<form class="find" action="{u('/')}" method="get" role="search" id="sform"><input id="q" name="q" type="search" aria-label="Номер или название детали" placeholder="Номер или название" autocomplete="off"><button>Найти</button></form></div></div>
<section class="wrap results" id="results" hidden aria-live="polite"></section>
<section class="wrap kat"><h2>{E(STOCK_CLAIM[0].upper() + STOCK_CLAIM[1:])} наименований в наличии</h2><div class="g">{cats}</div><div class="stage" aria-hidden="true">{stage}</div></section>
<section class="tech"><div class="wrap"><h2>На какую технику есть запчасти</h2></div><div class="mach">{mach}</div></section>
<section class="help"><div class="wrap"><h2>Не знаете номер? Напишите нам, подберём</h2><a class="btn wa xl" href="{E(wa_link('Здравствуйте! Помогите подобрать запчасть на технику John Deere.'))}" target="_blank" rel="noopener">Написать в WhatsApp</a></div></section>
'''


def page404():
    body = f'''<section class="wrap block"><h1>Страница не найдена</h1>
<p>Возможно, деталь убрали из каталога. Найдите её по номеру в строке выше или напишите нам: подберём или привезём под заказ.</p>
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
VER = hashlib.md5(b''.join(open(os.path.join(d, f), 'rb').read() for d, _, fs in sorted(os.walk(os.path.join(ROOT, 'assets'))) for f in sorted(fs))).hexdigest()[:8]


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
    if os.path.isdir(OUT):  # чистим содержимое, а не саму папку: её может держать открытой просмотр
        for fn in os.listdir(OUT):
            fp = os.path.join(OUT, fn)
            shutil.rmtree(fp) if os.path.isdir(fp) else os.remove(fp)
    os.makedirs(OUT, exist_ok=True)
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

    for path, text in list_pages('/katalog/', ordered, 'Каталог запчастей на технику John Deere',
                                 'Все детали по номерам. Склад в Кокшетау, отправка по всему Казахстану. Цену уточняйте по телефону %s или в WhatsApp.' % PHONE_VIEW,
                                 'Каталог запчастей на технику John Deere', 'Каталог запчастей на технику John Deere по номерам деталей: %d позиций. Склад в Кокшетау, отправка по всему Казахстану.' % len(ordered)):
        write(path, text)
        if path != '/katalog/':
            urls.append((path, '0.4'))
    for path, text in list_pages('/v-nalichii/', in_stock, 'Запчасти на технику John Deere в наличии',
                                 'Детали, которые есть на складе в Кокшетау прямо сейчас. Отправка по всему Казахстану. Цену уточняйте по телефону %s или в WhatsApp.' % PHONE_VIEW,
                                 'Запчасти на технику John Deere в наличии в Кокшетау', 'Запчасти на технику John Deere в наличии на складе в Кокшетау: %s наименований. Отправка по всему Казахстану.' % STOCK_CLAIM):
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
