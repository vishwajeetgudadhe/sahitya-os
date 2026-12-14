"""Daily picks for Sahitya OS (“रोजचे दुवे”): links only, nothing is copied or kept in the inbox.
Writes picks.json. Called by feeds.py every few hours; each pick changes once a day (Metrograph once a month).
  vishwakosh  5 links a day from the Marathi Vishwakosh
  nitch       1 note a day (its pictures are shown from nitch.com) + every name seen on Nitch notes, kept
  poetry      Poetry Foundation's poem of the day (link, title, poet)
  metrograph  1 Metrograph Journal piece a month"""
import json, re, random, datetime, html, os

def load(p, d):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def run(fetch, fetch1, parse, text, report):
    P = load('picks.json', {})
    today = datetime.date.today().isoformat(); month = today[:7]
    rnd = random.Random(today)
    def page(u):
        return fetch(u).decode('utf-8', 'replace')
    def links(h, base, pat):
        out = {}
        for m in re.finditer(r'<a[^>]+href=["\'](' + pat + r')["\'][^>]*>(.*?)</a>', h, re.S):
            k = m.group(1) if m.group(1).startswith('http') else base + m.group(1)
            t = text(m.group(2))
            if len(t) > 2 and k not in out: out[k] = t[:200]
        return out

    # ---- Marathi Vishwakosh: 5 a day ----
    if P.get('vishwakosh', {}).get('date') != today:
        got = []
        for host in ('https://marathivishwakosh.maharashtra.gov.in', 'https://vishwakosh.marathi.gov.in'):
            try:
                # WordPress: how many entries, then 5 random ones
                raw = fetch1(host + '/wp-json/wp/v2/posts?per_page=1&_fields=id')
                tot = 0
                try:
                    import urllib.request
                    rq = urllib.request.Request(host + '/wp-json/wp/v2/posts?per_page=1&_fields=id', headers={'User-Agent': 'Mozilla/5.0'})
                    tot = int(urllib.request.urlopen(rq, timeout=60).headers.get('X-WP-Total') or 0)
                except Exception: pass
                for _ in range(5 if tot else 0):
                    j = json.loads(fetch1(host + '/wp-json/wp/v2/posts?per_page=1&page=%d&_fields=link,title' % rnd.randint(1, tot)))
                    if j: got.append({'url': j[0]['link'], 'title': text(j[0]['title']['rendered'])})
            except Exception as e: report.append('vishwakosh wp: %s %s' % (host, str(e)[:60]))
            if not got:
                try:   # the sitemap
                    sm = page(host + '/wp-sitemap.xml') if True else ''
                    subs = re.findall(r'<loc>([^<]+posts-post-\d+\.xml)</loc>', sm) or re.findall(r'<loc>([^<]+\.xml)</loc>', sm)
                    urls = []
                    for s_ in rnd.sample(subs, min(3, len(subs))): urls += re.findall(r'<loc>([^<]+)</loc>', page(s_))
                    urls = [u for u in urls if not u.endswith('.xml')]
                    for u in rnd.sample(urls, min(5, len(urls))):
                        slug = html.unescape(u.rstrip('/').rsplit('/', 1)[-1])
                        try: from urllib.parse import unquote; slug = unquote(slug)
                        except Exception: pass
                        got.append({'url': u, 'title': slug.replace('-', ' ')})
                except Exception as e: report.append('vishwakosh sitemap: %s %s' % (host, str(e)[:60]))
            if not got:
                try:
                    h = page(host + '/'); L = links(h, host, re.escape(host) + r'/[^"\'\s<>#?]{6,}')
                    for k in rnd.sample(list(L), min(5, len(L))): got.append({'url': k, 'title': L[k]})
                except Exception as e: report.append('vishwakosh page: %s %s' % (host, str(e)[:60]))
            if got: break
        if got: P['vishwakosh'] = {'date': today, 'links': got[:5]}
        report.append('vishwakosh: %d links' % len(got))

    # ---- Nitch: collect names (each note is one person), one note a day ----
    N = P.setdefault('nitch', {'date': '', 'notes': {}})
    try:
        before, pages = None, 0
        # newest first; a few pages each run, further back each time until the start is reached
        cur = N.get('cursor') if N.get('back') else None
        for i in range(12):
            u = 'https://www.nitch.com/notes' + ('/?before=%s' % cur if cur else '')
            h = page(u); pages += 1
            found = re.findall(r'href=["\'](?:https://www\.nitch\.com)?/notes/(\d{6,})/?["\'][^>]*>(.*?)</a>', h, re.S)
            new = 0
            for nid, t in found:
                t = text(t)
                if t and nid not in N['notes']: N['notes'][nid] = t[:120]; new += 1
            nx = re.search(r'notes/\?before=(\d+)', h)
            if not nx: N['back'] = 'done'; break
            cur = nx.group(1)
            if not N.get('back') and new == 0 and i > 0: break
        if N.get('back') != 'done': N['back'] = 'going'; N['cursor'] = cur
        report.append('nitch: %d notes known (%d pages read)' % (len(N['notes']), pages))
    except Exception as e: report.append('nitch: ' + str(e)[:80])
    if N.get('date') != today and N['notes']:
        nid = rnd.choice(sorted(N['notes']))
        N['date'] = today; N['today'] = {'id': nid, 'name': N['notes'][nid], 'url': 'https://www.nitch.com/notes/' + nid,
                                         'imgs': ['https://www.nitch.com/content/notes/%s-%d.jpg' % (nid, k) for k in range(10)]}

    # ---- Poetry Foundation: poem of the day ----
    if P.get('poetry', {}).get('date') != today:
        try:
            h = page('https://www.poetryfoundation.org/poems/poem-of-the-day')
            m = re.search(r'href=["\']((?:https://www\.poetryfoundation\.org)?/poems/\d+/[a-z0-9-]+)["\'][^>]*>(.*?)</a>', h, re.S)
            if m:
                u = m.group(1) if m.group(1).startswith('http') else 'https://www.poetryfoundation.org' + m.group(1)
                poet = re.search(r'/poets/[a-z0-9-]+["\'][^>]*>(.*?)</a>', h[m.end():m.end() + 4000], re.S)
                P['poetry'] = {'date': today, 'url': u, 'title': text(m.group(2))[:200], 'poet': text(poet.group(1))[:120] if poet else ''}
            report.append('poetry foundation: ' + (P.get('poetry', {}).get('title') or 'not found'))
        except Exception as e: report.append('poetry foundation: ' + str(e)[:80])

    # ---- Metrograph Journal: one a month ----
    if P.get('metrograph', {}).get('month') != month:
        try:
            h = page('https://metrograph.com/journal/')
            L = links(h, 'https://metrograph.com', r'https://metrograph\.com/(?!journal|film|calendar|at-home|shop|membership|about|contact|tag|category|wp-)[a-z0-9-]{4,}/')
            seen = set(P.get('metrograph', {}).get('seen', []))
            pick = next((k for k in L if k not in seen), None)
            if pick: P['metrograph'] = {'month': month, 'url': pick, 'title': L[pick], 'seen': sorted(seen | {pick})[-60:]}
            report.append('metrograph: ' + (L.get(pick, 'nothing new') if pick else 'nothing new'))
        except Exception as e: report.append('metrograph: ' + str(e)[:80])

    P['made'] = today
    json.dump(P, open('picks.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
