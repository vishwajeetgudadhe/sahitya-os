"""Checks each site's feed and adds new posts to radar.json (run by GitHub every few hours)."""
import json, time, urllib.request, xml.etree.ElementTree as ET, datetime, html, re
SITES = [  # (source id, language, feed addresses to try in order)
 ('rekhta', 'ur', ['https://blog.rekhta.org/feed', 'https://www.rekhta.org/feed']),
 ('samalochan', 'hi', ['https://samalochan.com/feed/']),
 ('sadaneera', 'hi', ['https://sadaneera.com/feed/']),
 ('awrhindi', 'hi', ['https://awrhindi.com/feed/']),
 ('nayapath', 'hi', ['https://nayapath.in/feed/']),
 ('vagartha', 'hi', ['https://vagartha.bharatiyabhashaparishad.org/feed/']),
 ('naandipath', 'hi', ['https://naandipath.in/feed/']),
 ('sammukh', 'hi', ['https://sammukh.com/feed/', 'https://www.sammukh.com/feed/', 'https://sammukh.com/rss']),
 ('sadhana', 'mr', ['https://www.weeklysadhana.in/feed/', 'http://www.weeklysadhana.in/feed/']),
 # added 14 Dec 2026
 ('pahleebar', 'hi', ['https://pahleebar.blogspot.com/feeds/posts/default?alt=rss', 'https://pahleebar.blogspot.com/feeds/posts/default']),
 ('ekregh', 'mr', ['https://ekregh.blogspot.com/feeds/posts/default?alt=rss', 'https://ekregh.blogspot.com/feeds/posts/default']),
 ('aabohawa', 'hi', ['https://theaabohawa.blogspot.com/feeds/posts/default?alt=rss', 'https://theaabohawa.blogspot.com/feeds/posts/default']),
 ('kaushiki', 'hi', ['https://kaushikinew.blogspot.com/feeds/posts/default?alt=rss', 'https://kaushikinew.blogspot.com/feeds/posts/default']),
 ('kinkarlok', 'hi', ['https://kinkarlok.blogspot.com/feeds/posts/default?alt=rss', 'https://kinkarlok.blogspot.com/feeds/posts/default']),
 ('meraranng', 'hi', ['https://meraranng.com/feed/', 'https://meraranng.com/?feed=rss2']),
 ('indrdhanush', 'hi', ['https://indrdhanush.in/feed/', 'https://indrdhanush.in/?feed=rss2']),
 ('anunad', 'hi', ['https://anunad.com/feed/', 'https://anunad.com/?feed=rss2']),
 ('hakara', 'mr', ['https://hakara.in/feed/', 'https://hakara.in/?feed=rss2']),
 ('nayidhara', 'hi', ['https://nayidhara.in/feed/', 'https://nayidhara.in/?feed=rss2']),
 ('parisreview', 'en', ['https://www.theparisreview.org/blog/feed/', 'https://www.theparisreview.org/feed/']),
 ('lithub', 'en', ['https://lithub.com/feed/']),
 ('nyrb', 'en', ['https://www.nybooks.com/feed/', 'https://www.nybooks.com/daily/feed/']),
 ('granta', 'en', ['https://granta.com/feed/']),
 ('wwb', 'en', ['https://wordswithoutborders.org/feed/', 'https://wordswithoutborders.org/rss', 'https://wordswithoutborders.org/feed.xml']),
 ('guardianbooks', 'en', ['https://www.theguardian.com/books/rss']),
 ('lrb', 'en', ['https://www.lrb.co.uk/blog/feed', 'https://www.lrb.co.uk/feeds/rss', 'https://www.lrb.co.uk/blog/rss']),
 ('poetrymag', 'en', ['https://www.poetryfoundation.org/rss/poetrymagazine', 'https://www.poetryfoundation.org/poetrymagazine/rss']),
 ('asymptote', 'en', ['https://www.asymptotejournal.com/blog/feed/', 'https://www.asymptotejournal.com/feed/']),
 ('marginalian', 'en', ['https://www.themarginalian.org/feed/', 'https://www.themarginalian.org/feed', 'https://www.brainpickings.org/feed/']),
 ('aeon', 'en', ['https://aeon.co/feed.rss', 'https://aeon.co/feed']),
 ('psyche', 'en', ['https://psyche.co/feed.rss', 'https://psyche.co/feed']),
 ('pdreview', 'en', ['https://publicdomainreview.org/rss.xml', 'https://publicdomainreview.org/feed/']),
]
EVERY = {'bombaylitmag': 15}   # sites read only every N days
SITES += [('bombaylitmag', 'en', ['https://bombaylitmag.com/feed/?post_type=contribution', 'https://bombaylitmag.com/feed/'])]
CAP = {'parisreview': 30}   # pages to walk back (about 10 posts each)
BIG = {'kavitakosh', 'gadyakosh', 'hindisamay', 'lithub', 'nyrb', 'granta', 'wwb', 'guardianbooks', 'lrb', 'poetrymag', 'asymptote', 'marginalian', 'aeon', 'psyche', 'pdreview'}   # huge archives: never walk back through every page
import socket
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [x for x in _gai(*a, **k) if x[0] == socket.AF_INET] or _gai(*a, **k)
def fid(url):  # same id the app makes from a link
    x = 0x811c9dc5
    for ch in url: x = ((x ^ ord(ch)) * 0x01000193) & 0xffffffff
    d, o = '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while True:
        o = d[x % 36] + o; x //= 36
        if not x: return 'z' + o
def text(e): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', e or ''))).strip()
def fetch(u):
    for n in range(3):
        try: return fetch1(u)
        except Exception as e:
            if n == 2 or '404' in str(e) or 'CERTIFICATE' in str(e): raise
            time.sleep(10)
def fetch1(u):
    rq = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml, */*'})
    return urllib.request.urlopen(rq, timeout=60).read()
def parse(raw):
    raw = raw.lstrip(b'\xef\xbb\xbf \r\n\t'); root = ET.fromstring(raw); out = []
    for it in root.iter():
        tag = it.tag.split('}')[-1]
        if tag not in ('item', 'entry'): continue
        g = {c.tag.split('}')[-1]: c for c in it}
        link = (g['link'].text or g['link'].get('href') or '').strip() if 'link' in g else ''
        if link.startswith('http://'): link = 'https://' + link[7:]
        if not link.startswith('https://'): continue
        out.append({'url': link, 'title': text(g['title'].text if 'title' in g else '')[:300],
                    'desc': text((g.get('description') if g.get('description') is not None else g.get('summary')).text if (g.get('description') is not None or g.get('summary') is not None) else '')[:400],
                    'author': text(g['creator'].text if 'creator' in g else '')[:120],
                    'date': text(next((g[k].text for k in ('pubDate', 'published', 'updated', 'date') if k in g), ''))})
    return out
PAGES = [  # sites without a feed: read the listing page itself (source id, language, page, link pattern)
 ('hindwi', 'hi', 'https://www.hindwi.org/bela', r'(?:https://www\.hindwi\.org)?/bela/[A-Za-z0-9%-]+'),
 ('hindisamay', 'hi', 'https://hindisamay.com/content.aspx?id=3', r'(?:(?:https:)?//(?:www\.)?hindisamay\.com)?/(?:content/[0-9]+/[0-9]+/[^"\'\s<>]+|contentdetail\.aspx\?id=[0-9]+[^"\'\s<>]*)'),
 ('bombaylitmag', 'en', 'https://bombaylitmag.com/', r'https://bombaylitmag\.com/contribution/[A-Za-z0-9%_-]+/?'),
]
def page_posts(u, pat):
    h = fetch(u).decode('utf-8', 'replace'); out = {}
    base = re.match(r'https://[^/]+', u).group(0)
    for m in re.finditer(r'<a[^>]+href=["\'](' + pat + r')["\'][^>]*>(.*?)</a>', h, re.S):
        k = m.group(1) if m.group(1).startswith('https://') else 'https:' + m.group(1) if m.group(1).startswith('//') else base + m.group(1)
        k = html.unescape(k)
        t = text(m.group(2))
        if len(t) > 3 and not out.get(k): out[k] = t
    if not out: print(u, 'page sample:', len(h), 'chars;', re.findall(r'href=["\'][^"\']{8,90}', h)[:8])
    return [{'url': k, 'title': v, 'desc': '', 'author': '', 'date': ''} for k, v in out.items() if v]
db = json.load(open('radar.json', encoding='utf-8'))
N0 = len(db['items']); have = {x['id'] for x in db['items']}; now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); added = 0; report = []
JOBS = [(sid, lang, cands, None) for sid, lang, cands in SITES] + [(sid, lang, [u], pat) for sid, lang, u, pat in PAGES]
YT = json.load(open('yt.json', encoding='utf-8'))  # your literature channels on YouTube
YL = {'marathi': 'mr', 'hindi': 'hi', 'urdu': 'ur', 'perform': 'hi', 'fest': 'und', 'world': 'en'}
seen = set(db.get('seenChannels', []))
def add(sid, lang, posts, kind, author, old=False):
    global added
    for p in posts:
        i = fid(p['url'])
        if i in have or not p['title']: continue
        d = p['date']
        try: d = datetime.datetime.strptime(d[:25].strip(), '%a, %d %b %Y %H:%M:%S').strftime('%Y-%m-%d')
        except Exception: d = d[:10] if re.match(r'\d{4}-\d\d-\d\d', d) else ''
        db['items'].insert(0, {'id': i, 'url': p['url'], 'title': p['title'], 'author': p['author'] or author, 'source': sid, 'skind': kind, 'lang': lang, 'date': d, 'desc': p['desc'], 'people': [], 'found': now, 'by': 'claude', **({'old': 1} if old else {})})
        have.add(i); added += 1
last = db.setdefault('lastRun', {}); today = now[:10]
def due(sid):
    n = EVERY.get(sid)
    if not n or sid not in last: return True
    try: return (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(last[sid])).days >= n
    except Exception: return True
done_sid = set()
for sid, lang, cands, pat in JOBS:
    if sid in done_sid or not due(sid): continue
    got = None; why = []
    for u in cands:
        try: raw = fetch(u)
        except Exception as e: why.append(f'{u} -> {str(e)[:80]}'); continue
        try: got = page_posts(u, pat) if pat else parse(raw); break
        except Exception as e: why.append(f'{u} -> not a feed: {raw[:60]!r}')
    report.append(f'{sid}: ' + (f'{len(got)} posts in feed' if got is not None else 'NO FEED FOUND | ' + ' ; '.join(why)))
    if got: done_sid.add(sid); last[sid] = today
    add(sid, lang, got or [], 'other', '')
    # first time a site works: walk back through its feed pages to the very first post (WordPress ?paged=N)
    if got and not pat and sid in BIG: db.setdefault('backfilled', []).append(sid) if sid not in db.get('backfilled', []) else None
    if got and not pat and sid not in db.setdefault('backfilled', []):
        base = next((u for u in cands if not why or all(not w.startswith(u + ' ') for w in why)), cands[0]); n_old = 0
        for pg in range(2, 2 if 'blogspot' in base else CAP.get(sid, 1500)):
            try: more = parse(fetch1(base + ('&' if '?' in base else '?') + 'paged=%d' % pg))
            except Exception: break
            if not more: break
            before = added; add(sid, lang, more, 'other', '', old=True); n_old += added - before
            if added == before and pg > 3: break
        if 'blogspot.com/feeds' in base:
            for st in range(26, 5001, 25):
                try: more = parse(fetch1(base.split('?')[0] + '?alt=rss&max-results=25&start-index=%d' % st))
                except Exception: break
                if not more: break
                before = added; add(sid, lang, more, 'other', '', old=True); n_old += added - before
        db['backfilled'].append(sid); report.append(f'{sid}: back to the first post, {n_old} older posts kept')
# ---------- Kavita Kosh and Gadya Kosh (MediaWiki): newly made poem pages, and a few poems of a few poets each run,
#            walking the sorted list of poets (रचनाकारों की सूची) from where the last run stopped ----------
from urllib.parse import quote, unquote
WIKIS = [('kavitakosh', 'https://kavitakosh.org/kk/'), ('gadyakosh', 'https://gadyakosh.org/gk/')]
POETS_PER_RUN, POEMS_PER_POET = 4, 3
def wiki_url(base, title): return base + quote(title.replace(' ', '_'), safe='/:_(),\'!-.')
def wiki_title(base, href):
    h = html.unescape(href)
    if h.startswith(base): h = h[len(base):]
    elif h.startswith('/' + base.split('/')[-2] + '/'): h = h[len('/' + base.split('/')[-2] + '/'):]
    else: return ''
    if h.startswith('index.php'): m = re.search(r'title=([^&]+)', h); h = m.group(1) if m and 'redlink' not in href and 'action=' not in href else ''
    return unquote(h).replace('_', ' ').split('#')[0].strip()
def wiki_poem(base, title, date=''):
    t, a = (title.rsplit(' / ', 1) + [''])[:2]
    return {'url': wiki_url(base, title), 'title': t.strip(), 'desc': '', 'author': a.strip(), 'date': date}
wk = db.setdefault('wikiPoets', {})
for sid, base in WIKIS:
    got_new, got_old, why = 0, 0, []
    # 1. pages made recently (the wiki's own list of new pages)
    try:
        j = json.loads(fetch(base + 'api.php?action=query&list=recentchanges&rctype=new&rcnamespace=0&rclimit=100&rcprop=title|timestamp&format=json'))
        posts = [wiki_poem(base, x['title'], x.get('timestamp', '')[:10]) for x in j['query']['recentchanges'] if ' / ' in x['title']]
        before = added; add(sid, 'hi', posts, 'poem' if sid == 'kavitakosh' else 'other', ''); got_new = added - before
    except Exception as e:
        why.append('new pages (api): ' + str(e)[:60])
        try:
            h = fetch(base + quote('विशेष:नए_पृष्ठ')).decode('utf-8', 'replace')
            posts = [wiki_poem(base, t) for t in dict.fromkeys(html.unescape(t) for t in re.findall(r'<a[^>]+title="([^"]+ / [^"]+)"', h))]
            before = added; add(sid, 'hi', posts, 'poem' if sid == 'kavitakosh' else 'other', ''); got_new = added - before
        except Exception as e2: why.append('new pages: ' + str(e2)[:60])
    # 2. the next few poets in the sorted list, a few poems each
    st = wk.setdefault(sid, {'i': 0})
    try:
        h = fetch(base + quote('रचनाकारों_की_सूची')).decode('utf-8', 'replace')
        h = h[h.find('mw-content-text'):] if 'mw-content-text' in h else h
        h = h[:h.find('printfooter')] if 'printfooter' in h else h
        poets = []
        for href in re.findall(r'<a[^>]+href="([^"]+)"', h):
            t = wiki_title(base, href)
            if t and ':' not in t and ' / ' not in t and t not in poets and t not in ('रचनाकारों की सूची', 'कविता कोश मुखपृष्ठ', 'गद्य कोश मुखपृष्ठ'): poets.append(t)
        st['n'] = len(poets)
        for k in range(POETS_PER_RUN):
            if not poets: break
            poet = poets[st['i'] % len(poets)]; st['i'] = (st['i'] + 1) % len(poets)
            try: ph = fetch(wiki_url(base, poet)).decode('utf-8', 'replace')
            except Exception as e: why.append(poet + ': ' + str(e)[:40]); continue
            ph = ph[ph.find('mw-content-text'):] if 'mw-content-text' in ph else ph
            ts = []
            for href, ttl in re.findall(r'<a[^>]+href="([^"]+)"[^>]*title="([^"]+)"', ph):
                ttl = html.unescape(ttl)
                if ' / ' in ttl and 'redlink' not in href and ttl not in ts: ts.append(ttl)
            posts = [wiki_poem(base, t) for t in ts if not fid(wiki_url(base, t)) in have][:POEMS_PER_POET]
            before = added; add(sid, 'hi', posts, 'poem' if sid == 'kavitakosh' else 'other', poet); got_old += added - before
        st['last'] = poets[(st['i'] - 1) % len(poets)] if poets else ''
    except Exception as e: why.append('poet list: ' + str(e)[:60])
    report.append(f'{sid}: {got_new} new pages, {got_old} poems from the poet list (now at {st.get("i", 0)} of {st.get("n", "?")} poets, last: {st.get("last", "")})' + (' | ' + ' ; '.join(why) if why else ''))
yt_ok = yt_bad = 0
LITRX = re.compile(r'(?i)literat|poet|poem|poetry|novel|writer|author|book|fiction|essay|critic|translat|story|stories|ghalib|iqbal|faiz|tagore|premchand|sahitya|kavi|kavita|kahani|upanyas|lekhak|shayar|ghazal|mushair|urdu|marathi|hindi|lecture on|साहित्य|कवि|कविता|कहानी|लेखक|उपन्यास|शायर|ग़ज़ल|गझल|पुस्तक|किताब|कादंबरी|लेखिका|ادب|شاعر|شعر')
YR = db.setdefault('ytResolved', {})   # channels added by name: found once by a YouTube search, then remembered
def yt_find(name):
    if name in YR: return YR[name]
    try:
        pg = fetch1('https://www.youtube.com/results?search_query=' + quote(name) + '&sp=EgIQAg%3D%3D').decode('utf-8', 'replace')
        m = re.search(r'"channelId":"(UC[\w-]{22})"', pg)
        t = re.search(r'"channelRenderer":\{"channelId":"UC[\w-]{22}","title":\{"simpleText":"([^"]+)"', pg)
        if m: YR[name] = {'cid': m.group(1), 't': t.group(1) if t else name}; return YR[name]
    except Exception as e: report.append(f'youtube search {name}: {str(e)[:60]}')
    return None
for c in YT:
    if not c.get('cid'):
        f = yt_find(c.get('q') or c.get('t') or '')
        if not f: yt_bad += 1; report.append(f"youtube {c.get('q')}: channel not found"); continue
        c = dict(c, cid=f['cid'], t=c.get('t') or f['t'])
    # long videos only: the channel's "UULF" list leaves out Shorts; if that fails, the ordinary feed minus /shorts/ links
    vids = None
    for u in ('https://www.youtube.com/feeds/videos.xml?playlist_id=UULF' + c['cid'][2:], 'https://www.youtube.com/feeds/videos.xml?channel_id=' + c['cid']):
        try: vids = parse(fetch1(u)); break
        except Exception as e: err = e
    if vids is None: yt_bad += 1; report.append(f"youtube {c['t']}: {str(err)[:60]}"); continue
    yt_ok += 1
    vids = [v for v in vids if '/shorts/' not in v['url'] and '#shorts' not in v['title'].lower()]
    if c.get('lit'):   # broad channels (parliament TV, universities, newspapers): only their literature videos
        vids = [v for v in vids if LITRX.search(v['title'] + ' ' + v['desc'])]
    first = c['cid'] not in seen
    add('yt-' + c['g'], YL.get(c['g'], 'und'), vids[:3] if first else vids, 'video', c['t'])
    seen.add(c['cid'])
report.append(f'youtube: {yt_ok} channels read, {yt_bad} failed')
db['seenChannels'] = sorted(seen)
assert len(db['items']) >= N0, 'radar.json would shrink; not writing'
db['made'] = now[:10]
json.dump(db, open('radar.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n'.join(report)); print('new:', added)

# ---------- daily picks: shown in the app's “रोजचे दुवे”, never added to the inbox ----------
import random
n_rep = len(report)
try:
    import picks; picks.run(fetch, fetch1, parse, text, report)
except Exception as e: report.append('picks: ' + str(e)[:200])
print('\n'.join(report[n_rep:]))
