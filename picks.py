"""Daily picks for Sahitya OS (“रोजचे दुवे”): links only, nothing is added to the inbox.
Writes picks.json. Called by feeds.py every few hours.
The phone chooses the day's picks itself, by its own (Indian) date, from the pools kept here, so they change at
midnight even when GitHub runs the job late:
  vishwakosh  a pool of ~60 entries from marathivishwakosh.org (refreshed daily); the phone shows 5 a day
  nitch       every note (one person each) seen on nitch.com; the phone shows 1 a day
  poetry      Poetry Foundation's poem of the day, from its RSS, with the poem's text, the last 14 days
  metrograph  1 Metrograph Journal piece a month
  quiet       the newest headlines of a few quiet news sites (title and link only), at most 25 a theme"""
import json, re, random, datetime, html, urllib.request

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def load(p, d):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def get(u, accept='*/*'):
    rq = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': accept})
    r = urllib.request.urlopen(rq, timeout=60)
    return r.read(), r.headers

QUIET = [  # (theme, language, name shown, feed addresses to try in order)
    ('arctic', 'en', 'The Guardian', ['https://www.theguardian.com/world/arctic/rss']),
    ('arctic', 'en', 'ArcticToday', ['https://www.arctictoday.com/feed/']),
    ('amazon', 'en', 'The Guardian', ['https://www.theguardian.com/environment/amazon-rainforest/rss']),
    ('amazon', 'en', 'Mongabay', ['https://news.mongabay.com/list/amazon/feed/', 'https://news.mongabay.com/?s=amazon&feed=rss2']),
    ('india', 'hi', 'मोंगाबे हिन्दी', ['https://hindi.mongabay.com/feed/']),
    ('india', 'en', 'Mongabay India', ['https://india.mongabay.com/feed/']),
    ('india', 'en', 'PARI', ['https://ruralindiaonline.org/en/feed/', 'https://ruralindiaonline.org/feed/', 'https://news.google.com/rss/search?q=site:ruralindiaonline.org&hl=en-IN&gl=IN&ceid=IN:en']),
    ('earth', 'en', 'Mongabay', ['https://news.mongabay.com/feed/']),
    ('earth', 'en', 'Yale E360', ['https://e360.yale.edu/feed.xml', 'https://e360.yale.edu/feed']),
    ('world', 'en', 'Global Voices', ['https://globalvoices.org/feed/']),
    ('world', 'en', 'Atlas Obscura', ['https://www.atlasobscura.com/feeds/latest']),
]
def quiet(P, fetch1, parse, text, report, today):
    old = [x for x in (P.get('quiet') or {}).get('list', []) if x.get('url') and x.get('title')]
    have = {x['url'] for x in old}; got = []; bad = []
    for k, lang, name, cands in QUIET:
        posts = None
        for u in cands:
            try: posts = parse(fetch1(u)); break
            except Exception as e: why = str(e)[:50]
        if posts is None: bad.append(name + '/' + k + ': ' + why); continue
        for p in posts[:15]:
            if not p['title'] or p['url'] in have: continue
            d = p.get('date', '')
            try: d = datetime.datetime.strptime(d[:25].strip(), '%a, %d %b %Y %H:%M:%S').strftime('%Y-%m-%d')
            except Exception: d = d[:10] if re.match(r'\d{4}-\d\d-\d\d', d) else today
            t = re.sub(r'\s+[-|–]\s+(People.s Archive.*|PARI.*|The Guardian)$', '', p['title'])[:200]
            got.append({'url': p['url'], 'title': t, 's': name, 'k': k, 'lang': lang, 'date': d}); have.add(p['url'])
    out, n = [], {}
    for x in sorted(got + old, key=lambda x: x.get('date', ''), reverse=True):
        if n.get(x['k'], 0) < 25: n[x['k']] = n.get(x['k'], 0) + 1; out.append(x)
    if out: P['quiet'] = {'date': today, 'list': out}
    report.append('quiet: %d new, %d kept' % (len(got), len(out)) + (' | no answer: ' + ' ; '.join(bad) if bad else ''))

def run(fetch, fetch1, parse, text, report):
    P = load('picks.json', {})
    now = datetime.datetime.now(IST); today = now.date().isoformat(); month = today[:7]
    rnd = random.Random(today)
    def page(u): return fetch(u).decode('utf-8', 'replace')
    def links(h, base, pat):
        out = {}
        for m in re.finditer(r'<a[^>]+href=["\'](' + pat + r')["\'][^>]*>(.*?)</a>', h, re.S):
            k = m.group(1) if m.group(1).startswith('http') else base + m.group(1)
            t = text(m.group(2))
            if len(t) > 2 and k not in out: out[k] = t[:200]
        return out

    # ---- Marathi Vishwakosh: a pool of entries, renewed once a day ----
    V = P.get('vishwakosh') or {}
    if V.get('date') != today or len(V.get('pool') or []) < 10:
        pool, why = [], []
        for host in ('https://marathivishwakosh.org', 'https://vishwakosh.marathi.gov.in', 'https://marathivishwakosh.maharashtra.gov.in'):
            try:   # WordPress: how many entries there are, then a few random pages of 5
                body, hd = get(host + '/wp-json/wp/v2/posts?per_page=5&_fields=link,title', 'application/json')
                tot = int(hd.get('X-WP-TotalPages') or 0)
                for pg in rnd.sample(range(1, tot + 1), min(12, tot)) if tot else []:
                    try: j = json.loads(get(host + '/wp-json/wp/v2/posts?per_page=5&page=%d&_fields=link,title' % pg, 'application/json')[0])
                    except Exception: continue
                    for x in j:
                        t = text(x.get('title', {}).get('rendered', ''))
                        if x.get('link') and t: pool.append({'url': x['link'], 'title': t})
            except Exception as e: why.append('%s wp: %s' % (host, str(e)[:60]))
            if not pool:
                try:   # the sitemap
                    sm = page(host + '/wp-sitemap.xml')
                    subs = re.findall(r'<loc>([^<]+posts-post-\d+\.xml)</loc>', sm)
                    urls = []
                    for s_ in rnd.sample(subs, min(3, len(subs))): urls += [u for u in re.findall(r'<loc>([^<]+)</loc>', page(s_)) if not u.endswith('.xml')]
                    for u in rnd.sample(urls, min(60, len(urls))): pool.append({'url': u, 'title': ''})
                except Exception as e: why.append('%s sitemap: %s' % (host, str(e)[:60]))
            if pool: break
        if pool:
            seen = set(); pool = [x for x in pool if not (x['url'] in seen or seen.add(x['url']))]
            P['vishwakosh'] = {'date': today, 'pool': pool[:60], 'links': pool[:5]}
        report.append('vishwakosh: %d entries in the pool' % len(pool) + ('' if pool else ' | ' + ' ; '.join(why)))

    # ---- Nitch: collect names (each note is one person) ----
    N = P.setdefault('nitch', {'date': '', 'notes': {}})
    try:
        pages = 0; cur = N.get('cursor') if N.get('back') == 'going' else None
        for i in range(12):
            h = page('https://www.nitch.com/notes' + ('/?before=%s' % cur if cur else '')); pages += 1
            new = 0
            for nid, t in re.findall(r'href=["\'](?:https://www\.nitch\.com)?/notes/(\d{6,})/?["\'][^>]*>(.*?)</a>', h, re.S):
                t = text(t)
                if t and nid not in N['notes']: N['notes'][nid] = t[:120]; new += 1
            nx = re.search(r'notes/\?before=(\d+)', h)
            if not nx: N['back'] = 'done'; break
            cur = nx.group(1)
            if N.get('back') == 'done' and new == 0: break
        if N.get('back') != 'done': N['back'] = 'going'; N['cursor'] = cur
        report.append('nitch: %d notes known (%d pages read)' % (len(N['notes']), pages))
    except Exception as e: report.append('nitch: ' + str(e)[:80])
    if N['notes']:
        nid = rnd.choice(sorted(N['notes']))
        N['date'] = today; N['today'] = {'id': nid, 'name': N['notes'][nid], 'url': 'https://www.nitch.com/notes/' + nid,
                                         'imgs': ['https://www.nitch.com/content/notes/%s-%d.jpg' % (nid, k) for k in range(10)]}

    # ---- Poetry Foundation: poem of the day (a new one each day at 11:30 Indian time) ----
    PO = P.get('poetry') or {}; lst = PO.get('list') or []
    try:
        raw = fetch('https://www.poetryfoundation.org/rss/poemoftheday').lstrip(b'\xef\xbb\xbf \r\n\t')
        import xml.etree.ElementTree as ET
        for it in ET.fromstring(raw).iter('item'):
            g = {c.tag.split('}')[-1]: (c.text or '') for c in it}
            u = g.get('link', '').strip(); t = text(g.get('title', ''))
            if not u.startswith('https://') or not t: continue
            m = re.match(r'(.*)\s+by\s+(.+)$', t); title, poet = (m.group(1), m.group(2)) if m else (t, '')
            try: d = datetime.datetime.strptime(g.get('pubDate', '')[:25].strip(), '%a, %d %b %Y %H:%M:%S').replace(tzinfo=datetime.timezone.utc).astimezone(IST).date().isoformat()
            except Exception: d = ''
            body = g.get('encoded', '')
            if not any(x['url'] == u for x in lst): lst.append({'date': d, 'url': u, 'title': title[:200], 'poet': poet[:120], 'html': body[:20000]})
        report.append('poetry foundation rss: ok')
    except Exception as e:
        report.append('poetry foundation rss: ' + str(e)[:80])
        try:   # the page itself
            h = page('https://www.poetryfoundation.org/poems/poem-of-the-day')
            for m in re.finditer(r'href=["\']((?:https://www\.poetryfoundation\.org)?/(?:poetrymagazine/)?poems/\d+/[a-z0-9-]+)["\'][^>]*>(.*?)</a>', h, re.S):
                t = text(m.group(2))
                if not t or t.lower() in ('read more', 'poem', 'more'): continue
                u = m.group(1) if m.group(1).startswith('http') else 'https://www.poetryfoundation.org' + m.group(1)
                poet = re.search(r'By\s*(?:<[^>]+>\s*)*([^<]{3,80})', h[m.end():m.end() + 3000])
                if not any(x['url'] == u for x in lst): lst.append({'date': today, 'url': u, 'title': t[:200], 'poet': text(poet.group(1))[:120] if poet else '', 'html': ''})
                break
        except Exception as e2: report.append('poetry foundation page: ' + str(e2)[:80])
    lst = sorted([x for x in lst if x.get('url')], key=lambda x: x.get('date') or '', reverse=True)[:14]
    if lst: P['poetry'] = dict(lst[0], list=lst)
    report.append('poetry foundation: ' + (lst[0]['title'] + ' (' + lst[0]['date'] + ')' if lst else 'not found'))

    # ---- Metrograph Journal: one a month ----
    if (P.get('metrograph') or {}).get('month') != month or 'my-account' in (P.get('metrograph') or {}).get('url', ''):
        seen = set(x for x in (P.get('metrograph') or {}).get('seen', []) if 'my-account' not in x)
        pick = None
        try:   # WordPress: the newest journal pieces
            j = json.loads(get('https://metrograph.com/wp-json/wp/v2/posts?per_page=30&_fields=link,title', 'application/json')[0])
            for x in j:
                u, t = x.get('link', ''), text(x.get('title', {}).get('rendered', ''))
                if u and t and u not in seen: pick = (u, t); break
        except Exception as e: report.append('metrograph wp: ' + str(e)[:60])
        if not pick:
            try:
                h = page('https://metrograph.com/journal/')
                L = links(h, 'https://metrograph.com', r'https://metrograph\.com/(?!journal|film|films|calendar|at-home|shop|store|membership|members|about|contact|tag|category|wp-|my-account|account|cart|checkout|login|sign|privacy|terms|gift|rentals?|events?|nyc|la/)[a-z0-9-]{6,}/')
                pick = next(((k, v) for k, v in L.items() if k not in seen and len(v) > 10 and v.lower() not in ('sign in', 'log in', 'read more')), None)
            except Exception as e: report.append('metrograph: ' + str(e)[:80])
        if pick: P['metrograph'] = {'month': month, 'url': pick[0], 'title': pick[1], 'seen': sorted(seen | {pick[0]})[-60:]}
        elif 'my-account' in (P.get('metrograph') or {}).get('url', ''): P.pop('metrograph', None)
        report.append('metrograph: ' + (pick[1] if pick else 'nothing new'))

    # ---- quiet news (30 Dec 2026): under-told stories of ice, forest, land and far villages, for the page “कमी ऐकलेलं” ----
    try: quiet(P, fetch1, parse, text, report, today)
    except Exception as e: report.append('quiet: ' + str(e)[:120])

    P['made'] = today
    json.dump(P, open('picks.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
