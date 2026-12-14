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
 ('kavitakosh', 'hi', ['https://kavitakosh.org/kk/index.php?title=%E0%A4%B5%E0%A4%BF%E0%A4%B6%E0%A5%87%E0%A4%B7:%E0%A4%A8%E0%A4%8F_%E0%A4%AA%E0%A4%A8%E0%A5%8D%E0%A4%A8%E0%A5%87&feed=rss', 'https://kavitakosh.org/kk/index.php?title=Special:NewPages&feed=rss', 'https://kavitakosh.org/kk/api.php?action=feedrecentchanges&feedformat=rss']),
 ('gadyakosh', 'hi', ['https://gadyakosh.org/gk/index.php?title=Special:NewPages&feed=rss', 'https://gadyakosh.org/gk/api.php?action=feedrecentchanges&feedformat=rss']),
]
EVERY = {'bombaylitmag': 15}   # sites read only every N days
SITES += [('bombaylitmag', 'en', ['https://bombaylitmag.com/feed/?post_type=contribution', 'https://bombaylitmag.com/feed/'])]
CAP = {'parisreview': 30}   # pages to walk back (about 10 posts each)
BIG = {'kavitakosh', 'gadyakosh', 'hindisamay'}   # huge archives: never walk back through every page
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
 ('hindisamay', 'hi', 'https://hindisamay.com/content.aspx?id=3', r'(?:https://(?:www\.)?hindisamay\.com)?/content/[0-9]+/[0-9]+/[^"\'\s<>]+'),
 ('bombaylitmag', 'en', 'https://bombaylitmag.com/', r'https://bombaylitmag\.com/contribution/[A-Za-z0-9%_-]+/?'),
]
def page_posts(u, pat):
    h = fetch(u).decode('utf-8', 'replace'); out = {}
    base = re.match(r'https://[^/]+', u).group(0)
    for m in re.finditer(r'<a[^>]+href=["\'](' + pat + r')["\'][^>]*>(.*?)</a>', h, re.S):
        k = m.group(1) if m.group(1).startswith('https://') else base + m.group(1)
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
yt_ok = yt_bad = 0
for c in YT:
    u = 'https://www.youtube.com/feeds/videos.xml?channel_id=' + c['cid']
    try: vids = parse(fetch1(u)); yt_ok += 1
    except Exception as e: yt_bad += 1; report.append(f"youtube {c['t']}: {str(e)[:60]}"); continue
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
