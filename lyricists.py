#!/usr/bin/env python3
"""Finds who wrote the words of the songs in My jukebox.

Reads data.json, looks up every song that has no lyricist, and writes lyricists.json.
Films are looked up on Wikipedia, one page for all the songs of a film.
Other songs are looked up on MusicBrainz, then on Wikipedia.
Only names are kept, never any lyrics. Needs nothing but Python.
"""
import collections, csv, datetime, difflib, html.parser, io, json, os, pathlib, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request

WIKI = os.environ.get('WIKI_API', 'https://en.wikipedia.org/w/api.php')
MB = os.environ.get('MB_API', 'https://musicbrainz.org/ws/2/')
STOP_AT = time.time() + 60 * float(os.environ.get('MINUTES', '290'))
PAUSE = float(os.environ.get('PAUSE', '1.1'))
AGAIN_AFTER = 45            # days before a song that was not found is tried again
REPO = os.environ.get('GITHUB_REPOSITORY', 'my-jukebox')
AGENT = 'MyJukeboxLyricists/1.0 (https://github.com/%s) python-urllib' % REPO

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / 'lyricists.json'
SHEET = os.environ.get('SHEET_CSV', 'https://docs.google.com/spreadsheets/d/1yiwlRPB0U9rYi7m5vUfAR3pBpYLOmob0aZS2bjIv3Qw/export?format=csv&gid=506143488')


# ---------- names and titles, spelt many ways ----------
def bare(s):
    s = re.sub(r'\s*[\(\[].*?[\)\]]', ' ', str(s or ''))
    return re.sub(r'\s+', ' ', re.sub(r'\s+-\s+(from|remix|unplugged|reprise|version|live|title track).*$', '', s, flags=re.I)).strip()


def key(s):
    """one key for the many ways an Indian name is written in English"""
    s = re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', bare(s)).lower())
    for a, b in (('ee', 'i'), ('oo', 'u'), ('aa', 'a'), ('th', 't'), ('dh', 'd'), ('sh', 's'), ('bh', 'b'), ('kh', 'k'), ('gh', 'g'), ('ph', 'f'), ('w', 'v'), ('y', 'i'), ('z', 'j'), ('q', 'k')):
        s = s.replace(a, b)
    return re.sub(r'(.)\1+', r'\1', s)


def like(a, b):
    a, b = key(a), key(b)
    if not a or not b:
        return 0
    if a == b:
        return 1
    if min(len(a), len(b)) >= 6 and (a.startswith(b) or b.startswith(a)):
        return .95
    return difflib.SequenceMatcher(None, a, b).ratio()


ALIAS = {key(a): b for a, b in {
    'Veturi Sundararama Murthy': 'Veturi', 'Veturi Sundararamamurthy': 'Veturi', 'Sirivennela': 'Sirivennela Seetharama Sastry', 'Sirivennela Sitaramasastri': 'Sirivennela Seetharama Sastry',
    'Kaithapram Damodaran Namboothiri': 'Kaithapram', 'Kaithapram Damodaran': 'Kaithapram', 'Vayalar Ramavarma': 'Vayalar', 'Vayalar Rama Varma': 'Vayalar', 'Vayalar Sarath': 'Vayalar Sarath Chandra Varma', 'Vayalar Sarath Chandra Varma': 'Vayalar Sarath Chandra Varma',
    'Chi. Udaya Shankar': 'Chi. Udayashankar', 'Sameer Anjaan': 'Sameer', 'Shabbir Ahmad': 'Shabbir Ahmed', 'Mehboob': 'Mehboob Kotwal', 'Rashmi-Virag': 'Rashmi Virag', 'Bhaskarabhatla Ravi Kumar': 'Bhaskarabhatla', 'Bhaskara Bhatla': 'Bhaskarabhatla', 'Bhaskarabhatla Ravikumar': 'Bhaskarabhatla', 'Shreemani': 'Sri Mani', 'Sreemani': 'Sri Mani', 'Shree Mani': 'Sri Mani', 'Ananth Sriram': 'Ananta Sriram', 'Anantha Sreeram': 'Ananta Sriram', 'Anantha Sriram': 'Ananta Sriram',
    'Ramajogayya Sastry': 'Ramajogayya Sastry', 'Dr. C. Narayana Reddy': 'C. Narayana Reddy', 'C. Narayana Reddy': 'C. Narayana Reddy', 'Aatreya': 'Acharya Aatreya', 'Athreya': 'Acharya Aatreya', 'Pa.Vijay': 'Pa. Vijay', 'Muthukumar': 'Na. Muthukumar', 'Subramania Bharati': 'Bharathiyar', 'Subramania Bharathi': 'Bharathiyar', 'V. V. Shirwadkar': 'Kusumagraj', 'G. D. Madgulkar': 'G. D. Madgulkar', 'Ga Di Madgulkar': 'G. D. Madgulkar', 'Turaz': 'A.M. Turaz', 'A. M. Turaz': 'A.M. Turaz', 'Manoj Muntashir Shukla': 'Manoj Muntashir', 'Irfan Siddique': 'Irfan Siddiqui', 'Rabindranath Thakur': 'Rabindranath Tagore', 'Folk': 'Traditional', 'Traditional Folk': 'Traditional', 'Trad': 'Traditional',
}.items()}
NOBODY = re.compile(r'^(n/?a|none|various|various artists|tba|unknown|instrumental|theme|—|-|–|\d+|[\d:]+|lyrics?|yes|no)$', re.I)
KNOWN = {}


def person(cell):
    """the first writer named in a cell, spelt the way the library already spells it"""
    s = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', str(cell or '')).replace('\u200b', '')
    s = re.split(r'\n|,|;|/|&|\+|\band\b|\bwith\b|\bfeat', s)[0]
    s = re.sub(r'\s+', ' ', s).strip(' .:"“”\'')
    s = re.sub(r'^(late|dr|pt|pandit|sri|shri|smt|ustad)\.? (?=\w+ \w)', '', s, flags=re.I)
    if len(s) < 2 or len(s) > 45 or NOBODY.match(s) or len(s.split()) > 6:
        return ''
    k = key(s)
    return ALIAS.get(k) or KNOWN.get(k) or s


# ---------- asking, one question at a time ----------
class Busy(Exception):
    pass


last = collections.defaultdict(float)
asked = collections.Counter()


def ask(url, params, who):
    full = url + ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
    for turn in range(5):
        gap = (PAUSE if who == 'mb' else PAUSE * .35) - (time.time() - last[who])
        if gap > 0:
            time.sleep(gap)
        last[who] = time.time()
        try:
            asked[who] += 1
            with urllib.request.urlopen(urllib.request.Request(full, headers={'User-Agent': AGENT, 'Accept': 'application/json'}), timeout=40) as r:
                j = json.load(r)
            if isinstance(j, dict) and (j.get('error') or {}) and isinstance(j['error'], dict) and j['error'].get('code') == 'maxlag':
                time.sleep(5 + 5 * turn)
                continue
            return j
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                try:
                    wait = float(e.headers.get('Retry-After') or 0)
                except ValueError:
                    wait = 0
                time.sleep(min(90, max(wait, PAUSE * (4 * (turn + 1)))))
                continue
            if e.code in (400, 404):
                return None
            raise Busy('%s answered %s' % (who, e.code))
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            time.sleep(PAUSE * 3 * (turn + 1))
    raise Busy(who + ' is not answering')


def wiki(**p):
    return ask(WIKI, dict(p, format='json', formatversion=2, maxlag=5), 'wiki')


# ---------- reading a page: its tables, and the words just before each ----------
class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack, self.text, self.skip = [], [], [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('style', 'script'):
            self.skip += 1
        elif tag == 'table':
            self.stack.append({'cls': a.get('class') or '', 'rows': [], 'before': ''.join(self.text)[-900:], 'cap': ''})
        elif self.stack and tag == 'tr':
            self.stack[-1]['rows'].append([])
        elif self.stack and tag in ('td', 'th') and self.stack[-1]['rows']:
            n = lambda x: int(x) if str(x or '').isdigit() and 0 < int(x) < 200 else 1
            self.stack[-1]['rows'][-1].append({'h': tag == 'th', 't': [], 'rs': n(a.get('rowspan')), 'cs': n(a.get('colspan'))})
        elif tag in ('br', 'li', 'p', 'div', 'h2', 'h3', 'h4'):
            self.put('\n')

    def handle_endtag(self, tag):
        if tag in ('style', 'script'):
            self.skip = max(0, self.skip - 1)
        elif tag == 'table' and self.stack:
            t = self.stack.pop()
            if not self.stack:
                self.text = []
            self.tables.append(t)

    def put(self, d):
        if self.skip:
            return
        if self.stack:
            r = self.stack[-1]['rows']
            if r and r[-1]:
                r[-1][-1]['t'].append(d)
        else:
            self.text.append(d)

    def handle_data(self, d):
        self.put(d)


def grid(t):
    """rows of plain text, with cells that span rows or columns filled in"""
    out, hang = [], {}
    for r in t['rows']:
        row, c, it = [], 0, iter(r)
        while True:
            if c in hang:
                x, left = hang[c]
                row.append(x)
                if left > 1:
                    hang[c] = (x, left - 1)
                else:
                    del hang[c]
                c += 1
                continue
            e = next(it, None)
            if e is None:
                if any(k > c for k in hang):
                    row.append((False, ''))
                    c += 1
                    continue
                break
            x = (e['h'], re.sub(r'[ \t\xa0]+', ' ', ''.join(e['t'])).strip())
            for _ in range(e['cs']):
                row.append(x)
                if e['rs'] > 1:
                    hang[c] = (x, e['rs'] - 1)
                c += 1
        out.append(row)
    return out


WORDS_COL = re.compile(r'^(lyrics?|lyrics by|lyricists?(\s*\(?s\)?)?|lyric writer|writers?(\(s\))?|written by|songwriters?(\(s\))?|words)$', re.I)
TITLE_COL = (re.compile(r'^(title|song title|track title|song name)$', re.I), re.compile(r'^(songs?|track name)$', re.I), re.compile(r'^(tracks?|name)$', re.I))
ALL_BY = re.compile(r'(?:lyrics?|songs?|words)\b[^.\n]{0,90}?\b(?:written|penned|authored|provided|done)\s+(?:entirely\s+)?by\s+([^.;\n]{2,70})', re.I)


def quoted(s):
    m = re.search(r'["“”]([^"“”]{2,90})["“”]', s)
    return (m[1] if m else re.sub(r'\[[^\]]*\]', '', s).split('\n')[0]).strip()


def one_writer(text):
    names = [m[1].strip() for m in ALL_BY.finditer(re.sub(r'\[[^\]]*\]', '', text)) if re.search(r'lyric|words|penned', m[0], re.I)]
    if not names:
        return ''
    n = names[-1]
    return '' if re.search(r',|&|\band\b|\bwhile\b', n) else person(re.sub(r'\s+(for|in|with|who|which|except)\b.*', '', n))


MUSIC_COL = re.compile(r'^(music|music by|music director(\(s\))?|music directors|composers?(\(s\))?|composed by)$', re.I)
TUNES = {}                  # the composers named on the page read last: song -> [names]


def composers(cell):
    l = [re.sub(r'\s+', ' ', x).strip() for x in re.split(r'\n|,|;|&|\band\b', re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', cell))]
    return [x for x in l if 1 < len(x) < 45 and not NOBODY.match(x)][:4]


def credits(html_text):
    """[(song, writer)] from the track lists on a page"""
    TUNES.clear()
    p = Page()
    p.feed(html_text)
    out = []
    for t in p.tables:
        g = grid(t)
        for h, row in enumerate(g[:4]):
            head = [re.sub(r'\[.*?\]', '', x[1]).replace('\n', ' ').strip() for x in row]
            ti = next((i for rx in TITLE_COL for i, x in enumerate(head) if rx.match(x)), None)
            if ti is None:
                continue
            wi = next((i for i, x in enumerate(head) if WORDS_COL.match(x) and i != ti), None)
            mi = next((i for i, x in enumerate(head) if MUSIC_COL.match(x) and i != ti), None)
            whole = one_writer(t['before'][-600:]) if wi is None else ''
            if wi is None and mi is None and not whole:
                break
            for r in g[h + 1:]:
                if len(r) <= ti or (wi is not None and len(r) <= wi):
                    continue
                name, w = quoted(r[ti][1]), whole or (person(r[wi][1]) if wi is not None else '')
                if name and mi is not None and len(r) > mi and not re.match(r'^(total|total length)', name, re.I):
                    u = composers(r[mi][1])
                    if u:
                        TUNES[key(name)] = u
                if name and w and not re.match(r'^(total|total length)', name, re.I):
                    out.append((name, w))
            break
    return out


def infobox_writer(html_text):
    p = Page()
    p.feed(html_text)
    for t in p.tables:
        if 'infobox' not in t['cls']:
            continue
        d = {}
        for r in grid(t):
            if len(r) > 1:
                d[r[0][1].replace('\n', ' ').strip().lower()] = r[1][1]
        for k in d:
            if re.match(r'^lyric', k):
                return person(d[k]), True
        for k in d:
            if re.match(r'^(songwriter|writer)', k):
                return person(d[k]), False
    return '', False


# ---------- films ----------
LANG = (('Telugu', 'Telugu'), ('Tamil', 'Tamil'), ('Malayalam', 'Malayalam'), ('Kannada', 'Kannada'), ('Bengali', 'Bengali'), ('Marathi', 'Marathi'), ('Punjabi', 'Punjabi'), ('Bollywood', 'Hindi'))


def page_html(title):
    j = wiki(action='parse', page=title, prop='text', redirects=1, disableeditsection=1, disabletoc=1)
    p = (j or {}).get('parse') or {}
    t = p.get('text')
    return (p.get('title') or title), (t if isinstance(t, str) else (t or {}).get('*', ''))


def film_pages(film, year, lang):
    f = film.strip()
    tries = [f + ' (soundtrack)', '%s (%s film)' % (f, year), '%s (%s %s film)' % (f, year, lang), '%s (%s film)' % (f, lang), f + ' (film)', f, '%s (%s soundtrack)' % (f, year), '%s: Original Motion Picture Soundtrack' % f]
    g = re.sub(r' - | (?=(?:The|Part|Chapter)\b)', ': ', f, count=1)                # Dhurandhar The Revenge is Dhurandhar: The Revenge there
    if g != f:
        tries = [g + ' (soundtrack)', g] + tries
    tries = [t for t in dict.fromkeys(tries) if year or '( ' not in t]
    j = wiki(action='query', titles='|'.join(tries), redirects=1, prop='info') or {}
    q = j.get('query') or {}
    there = {p['title'] for p in q.get('pages', []) if not p.get('missing') and not p.get('invalid')}
    move = {x['from']: x['to'] for x in q.get('normalized', []) + q.get('redirects', [])}
    for t in tries:
        for _ in range(3):
            t = move.get(t, t)
        if t in there:
            there.discard(t)
            yield t
    s = wiki(action='query', list='search', srsearch='%s %s %s film songs lyrics' % (f, year or '', lang), srlimit=4, srprop='') or {}
    for x in (s.get('query') or {}).get('search', []):
        if like(re.sub(r'\s*\(.*', '', x['title']), f) >= .82:
            yield x['title']


MU, YR = {}, {}             # composers and years, by song
HASLY, HASMU, HASYR = set(), set(), set()


def film(name, year, lang, songs, found, keys):
    """songs = [(id, title)]"""
    left, seen, need = {i: n for i, n in songs if i not in HASLY}, set(), {i: n for i, n in songs if i not in HASMU}
    n1 = len(left)
    for t in film_pages(name, year, lang):
        if t in seen:
            continue
        y = re.search(r'\((?:.*?\b)?((?:19|20)\d\d)\b', t)
        if y and year and abs(int(y[1]) - int(year)) > 2:
            continue
        seen.add(t)
        if len(seen) > 5 or not left and not [i for i in need if i not in MU]:
            break
        title, body = page_html(t)
        cr = credits(body)
        # who composed each one, for the songs that do not say
        for i, n in need.items():
            b = max(((like(n, k), u) for k, u in TUNES.items()), default=(0, []), key=lambda z: z[0])
            if b[0] >= .8 and i not in MU:
                MU[i] = b[1]
        if not cr:
            continue
        hit = {}
        for i, s in left.items():
            b = max(((like(s, n), w) for n, w in cr), default=(0, ''))
            if b[0] >= .8:
                hit[i] = b[1]
        # another film of the same name has other songs, so one match is not enough when there are many
        if not hit or (len(left) >= 4 and len(hit) == 1 and like(re.sub(r'\s*\(.*', '', title), name) < .95):
            continue
        for i, w in hit.items():
            found[i] = [w, 'Wikipedia: ' + title]
            del left[i]
        fk = key(name)
        for n, w in cr:
            keys.setdefault(key(n) + '|' + fk, w)
    return n1 - len(left)


# ---------- songs that are not from a film ----------
def lucene(s):
    return re.sub(r'([+\-!(){}\[\]^"~*?:\\/&|])', r'\\\1', s)


def musicbrainz(title, artist, english, i=None):
    j = ask(MB + 'recording', {'query': 'recording:"%s" AND artist:"%s"' % (lucene(bare(title)), lucene(artist)), 'fmt': 'json', 'limit': 6}, 'mb') or {}
    tried, best = 0, ''
    for r in j.get('recordings', []):
        who = ' '.join(c.get('name', '') for c in r.get('artist-credit', []) if isinstance(c, dict))
        if like(r.get('title', ''), title) < .86 or not (key(artist) in key(who) or like(who, artist) >= .85):
            continue
        tried += 1
        if tried > 2:
            break
        d = ask(MB + 'recording/' + r['id'], {'inc': 'work-rels+work-level-rels+artist-rels', 'fmt': 'json'}, 'mb') or {}
        rel = [x for w in d.get('relations', []) if w.get('work') for x in w['work'].get('relations', [])] + d.get('relations', [])
        if i and i not in HASMU and i not in MU:
            u = list(dict.fromkeys(x['artist'].get('name') for x in rel if x.get('type') == 'composer' and x.get('artist')))
            u = [x for x in u if x and x != '[traditional]'][:3]
            if u:
                MU[i] = u
        y = str(r.get('first-release-date') or '')[:4]
        if i and i not in HASYR and i not in YR and y.isdigit() and fits_year(int(y), artist):
            YR[i] = int(y)
        if best or i in HASLY:
            continue
        for kind in ('lyricist', 'librettist') + (('writer',) if english else ()):
            for x in rel:
                if x.get('type') == kind and x.get('artist'):
                    w = person(x['artist'].get('name'))
                    if w and w != '[traditional]' and not best:
                        best = w
    return (best, 'MusicBrainz') if best else ('', '')


YEARS = collections.defaultdict(list)


def fits_year(y, artist):
    """a recording can be listed under the year of a collection: it has to fit the other songs of the same singer"""
    l = YEARS.get(key(artist))
    return 1920 < y <= datetime.date.today().year + 1 and (not l or y <= max(l) + 3)


def wiki_song(title, artist, english):
    s = wiki(action='query', list='search', srsearch='"%s" %s song' % (bare(title), artist), srlimit=3, srprop='') or {}
    for x in (s.get('query') or {}).get('search', []):
        if like(re.sub(r'\s*\(.*', '', x['title']), title) < .9:
            continue
        name, body = page_html(x['title'])
        if key(artist) not in key(re.sub('<[^>]+>', ' ', body[:60000])):
            continue
        w, words = infobox_writer(body)
        if w and (words or english):
            return w, 'Wikipedia: ' + name
    return '', ''


# ---------- the library ----------
def with_sheet(rows):
    """the Google Sheet knows the songs added on the phone, and the ones taken out"""
    try:
        with urllib.request.urlopen(urllib.request.Request(SHEET, headers={'User-Agent': AGENT}), timeout=90) as r:
            L = [x for x in csv.DictReader(io.StringIO(r.read().decode('utf-8'))) if x.get('ID')]
    except (OSError, ValueError, UnicodeError) as x:
        print('The Google Sheet could not be read (%s), so only the files here are used.' % x, flush=True)
        return rows
    if len(L) < 5000 or 'Song' not in L[0]:
        return rows
    by, out = {x['ID']: x for x in L}, []
    for r in rows:
        x = by.pop(r[0], None)
        if x and (x.get('State') or '') == 'Removed':
            continue
        if x and (x.get('Words by') or '').strip():
            r[6] = True
        if x and (x.get('Music by') or '').strip():
            HASMU.add(r[0])
        if x and (x.get('Year') or '').strip().isdigit():
            r[4] = r[4] or int(x['Year'])
        out.append(r)
    for i, x in by.items():
        if (x.get('State') or '') != 'Removed':
            y = (x.get('Year') or '').strip()
            if (x.get('Music by') or '').strip():
                HASMU.add(i)
            out.append([i, x.get('Song') or '', x.get('Singer') or '', x.get('Film or album') or '', int(y) if y.isdigit() else 0, x.get('Folder') or '', bool((x.get('Words by') or '').strip()) or i in NOWORDS, False])
    print('The Google Sheet has %d songs, %d of them were not in the files' % (len(L), len(out) - len(rows) if len(out) > len(rows) else 0), flush=True)
    return out


NOWORDS = set()


def library():
    """[id, title, singers, film, year, folder, has a lyricist, wants a second look]"""
    f = next((p for p in [HERE / 'data.json', *sorted(HERE.rglob('data.json'))] if p.exists()), None)
    if not f:
        sys.exit('data.json is not here. Upload it next to lyricists.py.')
    d = json.load(open(f, encoding='utf-8'))
    N, cr = d['credits']['n'], {r[0]: r for r in d['credits']['s']}
    F = d['folders']

    def path(i):
        return (path(F[i][1]) + ' > ' if F[i][1] >= 0 else '') + F[i][0]
    no, chk, rows = set(d.get('nolyr', [])), set(d.get('check', [])), []
    NOWORDS.update(no)
    has = lambda i: bool(i in cr and N[cr[i][2]])
    yr = lambda i: cr[i][3] if i in cr else 0
    HASMU.update(r[0] for r in d['credits']['s'] if any(N[k] for k in r[4:]))
    HASMU.update(i for i, x in (d.get('facts') or {}).items() if x.get('u'))
    kept = {i for i, x in (d.get('facts') or {}).items() if x.get('l')}
    HASMU.update(r[0] for r in (d.get('starter') or {}).get('s', []) if len(r) > 11 and r[11])
    for x in d['library']:
        rows.append([x[0], x[1], x[2] or '', x[3] or '', yr(x[0]), path(x[4]), has(x[0]) or x[0] in no, x[0] in chk])
    for p in d['mine'].get('picks', {}).values():
        for i, x in p['items'].items():
            if x:
                rows.append([i, x['t'], x.get('a') or '', x.get('f') or '', x.get('y') or 0, x.get('p') or '', bool(x.get('l')) or has(i) or i in no or i in kept, i in chk or i in kept])
    S = d.get('starter') or {'p': [], 's': []}
    for r in S['s']:
        rows.append([r[0], r[1], r[2], r[3], r[4], S['p'][r[5]], bool(N[r[9]]) or r[0] in no, r[0] in chk])
    w = next((p for p in [HERE / 'whole.json', *sorted(HERE.rglob('whole.json'))] if p.exists()), None)
    seen = {r[0] for r in rows}
    for p, x in ((json.load(open(w, encoding='utf-8')) if w else {}).get('by') or {}).items():
        rows += [[r[0], r[1], r[2], r[3], r[4], p, False, False] for r in x.get('s') or [] if r[0] not in seen]
    count = collections.Counter(N[r[2]] for r in cr.values() if r[2])
    for n in d.get('ten', {}):
        count[n] += 50
    for p in d['poets']['p']:
        count[N[p[13]]] += 90
    for r in S['s']:
        count[N[r[9]]] += 1
    for n, _ in reversed(count.most_common()):
        if n:
            KNOWN[key(n)] = n
    return with_sheet(rows)


def main():
    rows = library()
    try:
        old = json.load(open(OUT, encoding='utf-8'))
    except (OSError, ValueError):
        old = {}
    found, keys, tried = dict(old.get('by', {})), dict(old.get('keys', {})), dict(old.get('tried', {}))
    today = datetime.date.today()
    fresh = lambda i: i in tried and (today - datetime.date.fromisoformat(tried[i])).days < AGAIN_AFTER
    MU.update(old.get('mu', {}))
    YR.update(old.get('yr', {}))
    HASLY.update(r[0] for r in rows if (r[6] and not r[7]) or r[0] in found)
    HASYR.update(r[0] for r in rows if r[4])
    for r in rows:
        if r[4]:
            YEARS[key(r[2].split(',')[0])].append(int(r[4]))
    # a song without a composer or a year is asked about too, after the ones without a lyricist
    tried2 = dict(old.get('tried2', {}))
    fresh2 = lambda i: i in tried2 and (today - datetime.date.fromisoformat(tried2[i])).days < AGAIN_AFTER
    isfilm = lambda r: bool(re.search(r'\(\d{4}\)$', r[5]))
    lack2 = lambda r: not re.match(r'Podcasts|Unsorted', r[5]) and (r[0] not in HASMU and r[0] not in MU or r[0] not in HASYR and r[0] not in YR and not isfilm(r))
    want = [r for r in rows if (not r[6] or r[7]) and r[0] not in found and not fresh(r[0])]
    also = {r[0] for r in want}
    want += [r for r in rows if r[0] not in also and lack2(r) and not fresh2(r[0]) and not fresh(r[0])]
    print('%d songs, %d to look up' % (len(rows), len(want)), flush=True)
    films, others = collections.OrderedDict(), []
    for r in want:
        leaf = r[5].split(' > ')[-1]
        m = re.match(r'(.+?) \((\d{4})\)$', leaf)
        if m and re.match(r'(Bollywood|Telugu|Tamil|Malayalam|Kannada|Bengali|Punjabi|Marathi > Movies|Movie Albums)\b', r[5]) and not re.search(r'Season|Episode', r[5]):
            lang = next((b for a, b in LANG if r[5].startswith(a)), 'Hindi')
            films.setdefault((m[1], m[2], lang), []).append((r[0], r[1]))
        else:
            others.append(r)

    def save():
        OUT.write_text(json.dumps({'v': 1, 'at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'by': found, 'keys': keys, 'tried': tried, 'mu': MU, 'yr': YR, 'tried2': tried2}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    n0, done, trouble, m0, y0 = len(found), 0, 0, len(MU), len(YR)
    try:
        for (f, y, lang), songs in films.items():
            if time.time() > STOP_AT:
                break
            try:
                k = film(f, y, lang, songs, found, keys)
                trouble = 0
            except Busy as e:
                trouble += 1
                print('  skipped %s: %s' % (f, e))
                if trouble > 5:
                    raise
                continue
            for i, _ in songs:
                tried2[i] = today.isoformat()
                if i not in found and i not in HASLY:
                    tried[i] = today.isoformat()
            done += 1
            print('%s (%s): %d of %d' % (f, y, k, len(songs)), flush=True)
            if done % 25 == 0:
                save()
        # the singles least likely to be known go last
        order = lambda r: (r[0] in HASLY, 0 if 'English' in r[5] else 1 if 'Artists' in r[5] else 2)
        trouble = 0
        for r in sorted(others, key=order):
            if time.time() > STOP_AT:
                break
            artist = r[2].split(',')[0].strip()
            if not artist:
                tried[r[0]] = today.isoformat()
                continue
            eng = 'English' in r[5]
            try:
                w, src = musicbrainz(r[1], artist, eng, r[0])
                tried2[r[0]] = today.isoformat()
                if not w and r[0] not in HASLY:
                    w, src = wiki_song(r[1], artist, eng)
                trouble = 0
            except Busy as e:
                trouble += 1
                print('  skipped %s: %s' % (r[1], e))
                if trouble > 5:
                    raise
                continue
            if w:
                found[r[0]] = [w, src]
                print('%s, %s: %s' % (r[1], artist, w), flush=True)
            elif r[0] not in HASLY:
                tried[r[0]] = today.isoformat()
            done += 1
            if done % 25 == 0:
                save()
    except Busy as e:
        print('Stopped early: %s. Run it again later and it carries on from here.' % e)
    save()
    left = sum(1 for r in rows if not r[6] and r[0] not in found)
    line = 'Found %d new lyricists (%d in all). %d songs still have none. Also found %d composers and %d years.' % (len(found) - n0, len(found), left, len(MU) - m0, len(YR) - y0)
    print(line)
    print('Asked Wikipedia %d times, MusicBrainz %d times.' % (asked['wiki'], asked['mb']))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as s:
            top = collections.Counter(x[0] for x in found.values()).most_common(15)
            s.write('## Lyricists\n\n%s\n\n| Lyricist | Songs found |\n|---|---|\n%s\n' % (line, '\n'.join('| %s | %d |' % x for x in top)))


if __name__ == '__main__':
    main()
