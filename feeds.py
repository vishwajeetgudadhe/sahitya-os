"""Checks each site's feed and adds new posts to radar.json (run by GitHub every few hours)."""
import json, urllib.request, xml.etree.ElementTree as ET, datetime, html, re
SITES = [  # (source id, language, feed addresses to try in order)
 ('hindwi', 'hi', ['https://www.hindwi.org/feed', 'https://www.hindwi.org/blog/feed', 'https://www.hindwi.org/rss']),
 ('rekhta', 'ur', ['https://blog.rekhta.org/feed', 'https://www.rekhta.org/feed']),
 ('samalochan', 'hi', ['https://samalochan.com/feed/']),
 ('sadaneera', 'hi', ['https://sadaneera.com/feed/']),
 ('awrhindi', 'hi', ['https://awrhindi.com/feed/']),
 ('nayapath', 'hi', ['https://nayapath.in/feed/']),
 ('vagartha', 'hi', ['https://vagartha.bharatiyabhashaparishad.org/feed/']),
 ('naandipath', 'hi', ['https://naandipath.in/feed/']),
 ('sadhana', 'mr', ['https://www.weeklysadhana.in/feed/']),
]
def fid(url):  # same id the app makes from a link
    x = 0x811c9dc5
    for ch in url: x = ((x ^ ord(ch)) * 0x01000193) & 0xffffffff
    d, o = '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while True:
        o = d[x % 36] + o; x //= 36
        if not x: return 'z' + o
def text(e): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', e or ''))).strip()
def fetch(u):
    rq = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 SahityaOS-feeds'})
    return urllib.request.urlopen(rq, timeout=25).read()
def parse(raw):
    root = ET.fromstring(raw); out = []
    for it in root.iter():
        tag = it.tag.split('}')[-1]
        if tag not in ('item', 'entry'): continue
        g = {c.tag.split('}')[-1]: c for c in it}
        link = (g['link'].text or g['link'].get('href') or '').strip() if 'link' in g else ''
        if not link.startswith('https://'): continue
        out.append({'url': link, 'title': text(g['title'].text if 'title' in g else '')[:300],
                    'desc': text((g.get('description') if g.get('description') is not None else g.get('summary')).text if (g.get('description') is not None or g.get('summary') is not None) else '')[:400],
                    'author': text(g['creator'].text if 'creator' in g else '')[:120],
                    'date': text((g.get('pubDate') or g.get('published') or g.get('updated')).text if (g.get('pubDate') is not None or g.get('published') is not None or g.get('updated') is not None) else '')})
    return out
db = json.load(open('radar.json', encoding='utf-8'))
have = {x['id'] for x in db['items']}; now = datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'); added = 0; report = []
for sid, lang, cands in SITES:
    got = None
    for u in cands:
        try: got = parse(fetch(u)); break
        except Exception: continue
    report.append(f'{sid}: ' + (f'{len(got)} posts in feed' if got is not None else 'NO FEED FOUND'))
    for p in got or []:
        i = fid(p['url'])
        if i in have or not p['title']: continue
        d = p['date']
        try: d = datetime.datetime.strptime(d[:25].strip(), '%a, %d %b %Y %H:%M:%S').strftime('%Y-%m-%d')
        except Exception: d = d[:10] if re.match(r'\d{4}-\d\d-\d\d', d) else ''
        db['items'].insert(0, {'id': i, 'url': p['url'], 'title': p['title'], 'author': p['author'], 'source': sid, 'skind': 'other', 'lang': lang, 'date': d, 'desc': p['desc'], 'people': [], 'found': now, 'by': 'claude'})
        have.add(i); added += 1
db['items'] = db['items'][:600]; db['made'] = now[:10]
json.dump(db, open('radar.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n'.join(report)); print('new:', added)
