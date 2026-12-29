#!/usr/bin/env python3
"""Looks after My jukebox, inside its GitHub repository.

  python3 jukebox.py new      newest songs from the living favourites   -> new.json, then whole
  python3 jukebox.py facts    who made and acted in each film, and missing years -> facts.json
  python3 jukebox.py faces    a photo for everybody in People             -> faces.json
  python3 jukebox.py hooks    the part of each song people replay most  -> hooks.json
  python3 jukebox.py whole    the rest of each album he has a song from -> whole.json
  python3 jukebox.py excel    the whole library as a workbook           -> My jukebox library.xlsx
  python3 jukebox.py links    YouTube videos that are gone              -> links.json
  python3 jukebox.py apple    each song's own page on Apple Music       -> apple.json
  python3 jukebox.py tube     each song's own page on YouTube Music     -> youtube.json
  python3 jukebox.py spotify  each song's own track on Spotify          -> spotify.json
  python3 jukebox.py save "message"   commits whatever changed

Only names and links are kept. Needs nothing but Python (tube also needs the free package ytmusicapi).
The Google Sheet is the base: whatever is in it is counted here too, and wins.
If a file called "My jukebox backup.json" is next to data.json, songs added on the phone are counted too.
"""
import base64, collections, concurrent.futures, csv, datetime, io, json, math, os, pathlib, re, subprocess, sys, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request, zipfile
from xml.sax.saxutils import escape

ITUNES = os.environ.get('ITUNES_API', 'https://itunes.apple.com/search')
LOOKUP = os.environ.get('ITUNES_LOOKUP', 'https://itunes.apple.com/lookup')
YTSITE = os.environ.get('YT_SITE', 'https://www.youtube.com')
DEEZER = os.environ.get('DEEZER_API', 'https://api.deezer.com')
OEMBED = os.environ.get('YT_OEMBED', 'https://www.youtube.com/oembed')
THUMB = os.environ.get('YT_THUMB', 'https://i.ytimg.com/vi/')
YTAPI = os.environ.get('YT_API', 'https://www.googleapis.com/youtube/v3/search')
SHEET = os.environ.get('SHEET_CSV', 'https://docs.google.com/spreadsheets/d/1yiwlRPB0U9rYi7m5vUfAR3pBpYLOmob0aZS2bjIv3Qw/export?format=csv&gid=506143488')
SPID, SPSECRET = os.environ.get('SPOTIFY_ID', '').strip(), os.environ.get('SPOTIFY_SECRET', '').strip()
SPAPI, SPAUTH = os.environ.get('SPOTIFY_API', 'https://api.spotify.com/v1'), os.environ.get('SPOTIFY_AUTH', 'https://accounts.spotify.com/api/token')
YTKEY = os.environ.get('YOUTUBE_KEY', '').strip()
QUICK = float(os.environ.get('QUICK', '1'))          # tests set this to 0, so nothing waits
EVENT = os.environ.get('GITHUB_EVENT_NAME', '')
AGENT = 'MyJukebox/1.0 (https://github.com/%s) python-urllib' % os.environ.get('GITHUB_REPOSITORY', 'my-jukebox')
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
HERE = pathlib.Path(__file__).resolve().parent
EXCEL = 'My jukebox library.xlsx'
MOODS = ['Calm', 'Romance', 'Heartbreak', 'Life and hope', 'Light and happy', 'Dance', 'Energy', 'Sufi and Kabir', 'Ghazal', 'Classical', 'Devotional', 'Folk and festival', 'Home and childhood', 'Patriotic', 'Instrumental', 'Poetry']


# ---------- small things the app does the same way ----------
def fold(s):
    return re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFKD', str(s or ''))).lower()


def akey(n):
    n = re.sub(r"['’]", '', re.sub(r'[.&-]', ' ', fold(n)))
    n = re.sub(r'\b(ustad|pandit|pt|shri|smt|dr|late)\b', ' ', n, flags=re.A)
    n = re.sub(r'\s+', ' ', re.sub('[^a-z0-9\u0900-\u097f ]+', ' ', n)).strip()
    n = 'kk' if n == 'k k' else n.replace('a r rahman', 'ar rahman', 1).replace('r d burman', 'rd burman', 1).replace('s d burman', 'sd burman', 1)
    n = n.replace(' ', '')
    for a, b in (('ee', 'i'), ('oo', 'u'), ('aa', 'a'), ('th', 't'), ('dh', 'd'), ('sh', 's'), ('bh', 'b'), ('kh', 'k'), ('gh', 'g'), ('ph', 'f'), ('w', 'v'), ('y', 'i'), ('z', 'j'), ('q', 'k')):
        n = n.replace(a, b)
    return re.sub(r'(.)\1+', r'\1', n)


names = lambda a: [x.strip() for x in str(a or '').split(',') if x.strip()]
lead = lambda a: (names(a) or [''])[0]
short = lambda t: re.sub(r'\s*[\(\[].*?[\)\]]', '', str(t)).strip() or str(t)
bare = lambda t: re.sub(r'\s+-\s+(EP|Single)\b.*$', '', re.sub(r'\s*[\(\[].*$', '', str(t or '')), flags=re.I).strip()
now = lambda: datetime.datetime.now(datetime.timezone.utc)


def read(name, other=None):
    try:
        return json.loads((HERE / name).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return other


def write(name, j):
    (HERE / name).write_text(json.dumps(j, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def tell(line):
    print(line, flush=True)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(line + '\n\n')


def age(j):
    """days since a file was written"""
    try:
        return (now() - datetime.datetime.fromisoformat(j['at'])).total_seconds() / 86400
    except (KeyError, TypeError, ValueError):
        return 999


# ---------- the library, the way the app puts it together ----------
def load():
    d = read('data.json')
    if not d:
        sys.exit('data.json is not here, or it is broken. Upload it next to jukebox.py.')
    return d


SHEETROWS = None


def sheet_rows():
    """the Google Sheet as it stands now, or nothing if it cannot be read"""
    global SHEETROWS
    if SHEETROWS is None:
        SHEETROWS = []
        try:
            with urllib.request.urlopen(urllib.request.Request(SHEET, headers={'User-Agent': AGENT}), timeout=90) as r:
                rows = [x for x in csv.DictReader(io.StringIO(r.read().decode('utf-8'))) if x.get('ID')]
            if len(rows) > 5000 and 'Song' in rows[0]:
                SHEETROWS = rows
                print('The Google Sheet has %d rows' % len(rows), flush=True)
        except (OSError, ValueError, UnicodeError) as x:
            print('The Google Sheet could not be read (%s), so the files here are used.' % x, flush=True)
    return SHEETROWS


def with_sheet(out, d):
    rows = sheet_rows()
    if not rows:
        return out
    by, moods = {s['id']: s for s in out}, {m: i for i, m in enumerate(MOODS)}
    for r in rows:
        g = lambda k: (r.get(k) or '').strip()
        i, s = r['ID'], by.get(r['ID'])
        if g('State') == 'Removed':
            by.pop(i, None)
            continue
        if not s:
            at = 0
            for f in ('%d %b %Y', '%d %b %Y %H:%M', '%d/%m/%Y %H:%M:%S'):
                try:
                    at = int(datetime.datetime.strptime(g('Added on'), f).replace(tzinfo=IST).timestamp() * 1000)
                    break
                except ValueError:
                    pass
            s = by[i] = dict(h=0, id=i, t=g('Song'), a='', f='', y=0, ly='', mu=[], p='Artists > Singles', m=-1, v='', sp='', at=at, x=int(g('From') == 'Well known'), s=0, n='')
        for k, c in (('t', 'Song'), ('a', 'Singer'), ('f', 'Film or album'), ('ly', 'Words by'), ('p', 'Folder'), ('n', 'Note'), ('sp', 'Spotify ID'), ('v', 'YouTube ID')):
            if g(c):
                s[k] = tidy(g(c), d) if k == 'p' else g(c)
        s['g'], s['l'] = g('Genre'), g('Language')
        for k, c in (('y', 'Year'), ('s', 'Stars'), ('h', 'Spotify plays')):
            if g(c).isdigit():
                s[k] = int(g(c))
        if g('Music by'):
            s['mu'] = names(g('Music by'))
        if g('Mood') in moods:
            s['m'] = moods[g('Mood')]
    return list(by.values())


def tidy(p, d):
    """an address from an older file, in the folder names used now"""
    t = d.get('tidy')
    if not p or not t:
        return p
    for old, new in (('Movie Albums > Bollywood Movie Albums', 'Bollywood'), ('Movie Albums > Marathi Movie Albums', 'Marathi > Movies'), ('Music Albums > Marathi Albums', 'Marathi > Albums')):
        if p == old or p.startswith(old + ' > '):
            p = new + p[len(old):]
    if p in t['e']:
        p = t['e'][p]
    else:
        q = p.split(' > ')
        for n in range(len(q), 0, -1):
            h = ' > '.join(q[:n])
            if h in t['p']:
                p = ' > '.join([t['p'][h]] + q[n:])
                break
    p = re.sub(r'(?<= > )(?:Coke Studio \((?:India|Pakistan)\)|MTV Unplugged|Nescafe Basement|The Dewarists) - (Season \d+ \(\d{4}\))', r'\1', p)
    p = re.sub(r' > [^>]* S\d\dE00$', '', p)
    p = re.sub(r'(?<= > )[^>]* S\d\dE(\d\d)$', lambda m: 'Episode %d' % int(m[1]), p)
    p = re.sub(r'^(Artists > (?:Gulzar|Javed Akhtar)) > Album Releases(?= > |$)', r'\1', p)
    m = re.match(r'^Bollywood > (?:Till 2000|Post 2000) > [^>]+ > (.+)$', p) or re.match(r'^Bollywood > \d{4}s > (.+)$', p)
    if m:
        f = t['f'].get(m[1], m[1])
        y = re.search(r'\((\d{4})\)$', f)
        if y:
            p = 'Bollywood > %d0s > %s' % (int(y[1]) // 10, f)
    return re.sub(r'^Marathi > Movies > \d{4}s Decade > ', 'Marathi > Movies > ', p)


ROOTS = re.compile(r'^(Bollywood|Tamil|Telugu|Malayalam|Kannada|Bengali|Marathi|Punjabi) > ')


def film_key(p):
    """a film the way the lists call it: Rockstar (2011), or Tamil|Roja (1992)"""
    m, leaf = ROOTS.match(p or ''), (p or '').split(' > ')[-1]
    if not m or not re.search(r'\(\d{4}\)$', leaf) or p.startswith('Marathi > Albums') or re.search(r'Season|Episode', p):
        return ''
    return leaf if m[1] == 'Bollywood' else m[1] + '|' + leaf


def film_facts(d):
    """film -> (directors, actors), from the files and from what was looked up"""
    D, out = d.get('dir') or {}, {}
    n, an = D.get('n') or [], D.get('an') or []
    for k, l in (D.get('c') or {}).items():
        out[k] = [[], [an[i] for i in l]]
    F = D.get('f') or {}

    def look(k):
        x = out.get(k) or [[], []]
        dr = [n[i] for i in F.get(k.split('|')[-1]) or []]
        q = FOUND.get(k) or {}
        return dr or q.get('d') or [], x[1] or q.get('a') or []
    FOUND = (read('facts.json') or {}).get('films') or {}
    return look


def library(d):
    N, F = d['credits']['n'], d['folders']
    cred = {r[0]: r for r in d['credits']['s']}
    path = {}

    def fpath(i):
        if i not in path:
            path[i] = (fpath(F[i][1]) + ' > ' if F[i][1] >= 0 else '') + F[i][0]
        return path[i]
    pool = {x[0]: (N[x[7]] or '', [N[i] for i in x[8] if N[i]], x[4]) for x in d['hindi']}
    world = {x[0]: x for x in d['atlas']['s']}
    spot = {x[0]: x[9] for x in d['older']}
    for p in d['paths']:
        for x in p[3]:
            spot.setdefault(x[0], x[11])
    for i, x in world.items():
        spot.setdefault(i, x[6])
    keep = read('My jukebox backup.json') or {}
    srv = keep.get('saved') or {} if keep.get('jukebox') else {}
    flat = lambda c: {i: v for k in sorted(srv.get(c) or {}) for i, v in ((srv[c][k] or {}).get('items') or {}).items()}
    picks = flat('picks') if srv else {i: v for k in sorted(d['mine']['picks']) for i, v in d['mine']['picks'][k]['items'].items()}
    picks = {i: p for i, p in picks.items() if isinstance(p, dict)}
    skips, moves, notes, words, gone = ({i: v for i, v in flat(c).items() if v} for c in ('skips', 'moves', 'notes', 'words', 'gone'))
    if srv:                                       # a backup can be older than the folder names in use now
        for x in picks.values():
            x['p'] = tidy(x.get('p') or '', d)
        moves = {i: tidy(str(p), d) for i, p in moves.items()}
    auto, check, dead = (read('lyricists.json') or {}).get('by', {}), set(d.get('check', [])), (read('links.json') or {}).get('dead', {})
    nol = set(d.get('nolyr', []))
    known = {}
    for n in N:
        known.setdefault(akey(n), n)
    out, heard, fix, found = [], d.get('heard') or {}, d.get('fix') or {}, (read('spotify.json') or {})
    fj, lyr = read('facts.json') or {}, read('lyricists.json') or {}
    films, more = fj.get('films') or {}, {i: dict(x) for i, x in (d.get('facts') or {}).items()}
    for i, x in (fj.get('by') or {}).items():
        more[i] = {**more.get(i, {}), **{k: z for k, z in x.items() if z}}
    track, tube = found.get('by', {}), {**found.get('yt', {}), **(read('youtube.json') or {}).get('by', {})}

    def put(i, t, a, f, y, where, m, v, sp, at=0, x=0, own=None):
        if own:
            ly, mu, cy = own
        elif i in cred:
            r = cred[i]
            ly, mu, cy = N[r[2]] or '', [N[k] for k in r[4:] if N[k]], r[3]
        else:
            ly, mu, cy = '', [], 0
        if (not ly or i in check) and i in auto:
            ly = known.get(akey(auto[i][0]), auto[i][0])
        ly = words.get(i) or ly or (more.get(i) or {}).get('l') or ''
        st = notes.get(i) or {}
        v = dead.get(v, v) if v else ''
        h = heard.get(i) or [0]
        sp = sp or (h[1] if len(h) > 1 else '') or (fix.get(i) or [''])[0] or (track.get(i) or [''])[0]
        v = v or tube.get(i, '')
        y = y or (track.get(i) or ['', 0])[1] or (more.get(i) or {}).get('y') or lyr.get('yr', {}).get(i) or 0
        mu = mu or lyr.get('mu', {}).get(i) or [x.strip() for x in str((more.get(i) or {}).get('u') or '').split(',') if x.strip()]
        if not mu and film_key(moves.get(i) or where) in films and len(films[film_key(moves.get(i) or where)].get('m') or []) == 1:
            mu = films[film_key(moves.get(i) or where)]['m']
        m = m if m is not None and m >= 0 else (fix.get(i) or ['', -1])[1]
        out.append(dict(h=h[0], id=i, t=t, a=a or '', f=f or '', y=y or cy or 0, ly=ly or ('Instrumental' if i in nol else ''), mu=mu, p=moves.get(i) or where, m=m, v=v, sp=sp or '', at=at, x=x, s=st.get('s') or 0, n=st.get('n') or ''))
    for x in d['library']:
        put(x[0], x[1], x[2], x[3], 0, fpath(x[4]), x[5], x[8], x[9])
    S, had = d.get('starter') or {'p': [], 's': []}, {akey(short(p.get('t', ''))) + '|' + akey(lead(p.get('a'))) for p in picks.values()}
    for r in S['s']:
        if r[0] in picks or r[0] in skips or akey(short(r[1])) + '|' + akey(lead(r[2])) in had:
            continue
        w = world.get(r[0]) or ['', '', '', 0, '', '', '']
        put(r[0], r[1], r[2], r[3], r[4] or w[3], S['p'][r[5]], r[6], r[7] or w[5], r[8] or w[6], 0, 1, (N[r[9]] or '', [N[k] for k in (r[11] if len(r) > 11 else []) if N[k]], r[4]))
    ids = {s['id'] for s in out}
    for p, w in ((read('whole.json') or {}).get('by') or {}).items():
        for r in w.get('s') or []:
            if r[0] not in ids and r[0] not in skips:
                put(r[0], r[1], r[2], r[3], r[4], p, -1, '', '', 0, 1, ('', [], r[4]))
    for i, p in picks.items():
        own = (p['l'], names(p['u']) if p.get('u') else [], p.get('y') or 0) if p.get('l') else pool.get(i)
        put(i, str(p.get('t') or ''), p.get('a'), p.get('f'), p.get('y'), p.get('p') or 'Artists > Singles', p.get('m', -1), p.get('v'), p.get('s') or spot.get(i), p.get('at') or 0, 0, own)
    return with_sheet([s for s in out if s['id'] not in gone], d)


# ---------- asking the web ----------
class Gone(Exception):
    pass


def ask(url, params=None, wait=0, tries=3, raw=False):
    if params:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENT}), timeout=30) as r:
                b = r.read()
                return r.status if raw else json.loads(b)
        except urllib.error.HTTPError as e:
            if raw and e.code not in (429, 500, 502, 503, 504):
                return e.code
            if e.code in (403, 429, 500, 502, 503, 504) and k < tries - 1:
                time.sleep(QUICK * (wait or 5) * (k + 1))
                continue
            if raw:
                return e.code
            raise Gone('%s from %s' % (e.code, urllib.parse.urlparse(url).netloc))
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            if k < tries - 1:
                time.sleep(QUICK * 3 * (k + 1))
    if raw:
        return 0
    raise Gone('no answer from ' + urllib.parse.urlparse(url).netloc)


# ---------- 1. new songs ----------
NOTNEW = re.compile(r"remix|lo-?fi|slowed|reverb|\blive\b|karaoke|instrumental|cover\b|tribute|best of|greatest|hits\b|collection|jukebox|mash-?up|unplugged|medley|sped up|8d|ringtone|dialogue|commentary|anniversary|remaster|reprise|dj |edition|\bmix\b|trending|top \d|nonstop|non-stop|evergreen|golden|classics|essential", re.I)


def loved(d, mine, many=70):
    """the living people kept most, lyricists first, with the year of the latest song kept"""
    gone = {akey(n) for n in d.get('gone', [])}
    poets = {p[0]: p for p in d['poets']['p']}
    for x in d['days']:
        if x[5]:
            gone |= {akey(n) for n in [x[1], *(x[6] or [])] if n}
            if x[0] in poets:
                gone |= {akey(poets[x[0]][1]), akey(d['credits']['n'][poets[x[0]][13]])}
    for p in d['poets']['p']:
        if re.search(r'-\d{4}$|to \d{4}', p[3] or ''):
            gone |= {akey(p[1]), akey(d['credits']['n'][p[13]])}
    for n, x in d.get('ten', {}).items():
        if re.match(r'^\d{3,4}-\d{4}$', x[0] or ''):
            gone.add(akey(n))
    o, year = {}, datetime.date.today().year
    for s in mine:
        if s['x']:
            continue
        k = 4 if s['s'] >= 4 else 1
        for n, r in [(s['ly'], 'l')] + [(n, 's') for n in names(s['a'])[:3]] + [(n, 'm') for n in s['mu'][:2]]:
            if len(n) < 3 or n in ('Traditional', 'Instrumental') or akey(n) in gone:
                continue
            e = o.setdefault((r, akey(n)), dict(n=n, r=r, c=0, w=0, y=0))
            e['c'] += 1
            e['w'] += k
            if e['y'] < s['y'] <= year:
                e['y'] = s['y']
    best = {}
    for (r, k), e in o.items():
        if not e['y'] or e['c'] < (10 if r == 'l' else 14):
            continue
        e['v'] = math.sqrt(e['w']) * (2.2 if r == 'l' else .8 if r == 'm' else 1) * (1.25 if e['y'] >= 2015 else 1)
        b = best.get(k)
        y = max(e['y'], b['y'] if b else 0)
        best[k] = e if not b or b['v'] < e['v'] else b
        best[k]['y'] = y
    return sorted(best.values(), key=lambda e: -e['v'])[:many]


def known_songs(d, mine):
    """the first year each title is known from, and who sang it"""
    m = {}

    def see(t, y, a):
        k, y = akey(short(t)), y or 0
        if k not in m or y and (y < m[k][0] or not m[k][0]):
            m[k] = (y, {akey(n) for n in names(a)})
    for s in mine:
        see(s['t'], s['y'], s['a'])
    for q in ('older', 'since', 'hindi'):
        for x in d[q]:
            see(x[1], x[4], x[2])
    for f in (read('albums.json') or {}).values():
        for z in f or []:
            for s in (z[4] if z else []):
                see(s[0], z[1], s[1])
    return m


def fits(t, a, album, date, e, K, got):
    """is this really a new song, and not an old one in a new sleeve?"""
    y, q = int(date[:4] or 0), akey(short(t))
    if not t or not a or not q or y < e['y'] or date > now().astimezone(IST).date().isoformat() or q in got or NOTNEW.search(t + ' ' + album):
        return False
    if e['r'] == 's' and akey(e['n']) not in {akey(z) for z in names(a)}:
        return False
    k = K.get(q)
    if k and k[0] and k[0] < y - 1 and (len(q) > 12 or k[1] & {akey(z) for z in names(a)}):
        return False
    got.add(q)
    return True


def from_itunes(e, K):
    j = ask(ITUNES, {'term': e['n'].replace(' - ', ' '), 'country': 'IN', 'media': 'music', 'entity': 'song', 'attribute': 'artistTerm' if e['r'] == 's' else 'composerTerm', 'limit': 200}, wait=25)
    got, l = set(), []
    for r in sorted(j.get('results', []), key=lambda r: str(r.get('releaseDate'))):
        t, a, al, dt = str(r.get('trackName') or ''), str(r.get('artistName') or '').replace(' & ', ', '), str(r.get('collectionName') or ''), str(r.get('releaseDate') or '')[:10]
        if fits(t, a, al, dt, e, K, got):
            f = bare(al)
            l.append([t[:110], a[:140], '' if f == bare(t) else f[:80], dt, r.get('primaryGenreName') or ''])
    return l


def from_deezer(e, K):
    """only knows who sang or composed, so it cannot help with lyricists"""
    if e['r'] == 'l':
        raise Gone('no other place to ask about a lyricist')
    hit = next((r for r in ask(DEEZER + '/search/artist', {'q': e['n'], 'limit': 6}).get('data', []) if akey(r.get('name')) == akey(e['n'])), None)
    if not hit:
        return []
    got, l = set(), []
    al = [x for x in ask('%s/artist/%d/albums' % (DEEZER, hit['id']), {'limit': 100}).get('data', []) if str(x.get('release_date') or '')[:4] >= str(e['y'])]
    for x in sorted(al, key=lambda x: x['release_date'], reverse=True)[:8]:
        for r in ask('%s/album/%d/tracks' % (DEEZER, x['id']), {'limit': 40}).get('data', []):
            a = (r.get('artist') or {}).get('name') or e['n']
            if e['r'] == 'm' or akey(a) == akey(e['n']):
                if fits(str(r.get('title') or ''), a, str(x.get('title') or ''), x['release_date'], e, K, got):
                    l.append([r['title'][:110], a[:140], '' if bare(x['title']) == bare(r['title']) else bare(x['title'])[:80], x['release_date'], ''])
        time.sleep(QUICK * .3)
    return l


def new_songs():
    old = read('new.json') or {}
    if EVENT == 'push' and age(old) < 5:
        return tell('New songs: looked up %d days ago, so left for the weekly run.' % age(old))
    d = load()
    mine = library(d)
    L, K = loved(d, mine), known_songs(d, mine)
    before = {(e['r'], akey(e['n'])): e for e in old.get('by', [])}
    seen = {akey(x[0]) + akey(x[1]) for e in old.get('by', []) for x in e['l']}
    print('%d songs, asking about %d people' % (len(mine), len(L)), flush=True)
    out, down, fail = [], 0, 0
    for e in L:
        key, l = (e['r'], akey(e['n'])), None
        for ask1 in ((from_itunes, from_deezer) if down < 3 else (from_deezer,)):
            try:
                l = ask1(e, K)
                down = 0 if ask1 is from_itunes else down
                break
            except Gone as x:
                down += ask1 is from_itunes
                print('  %s: %s' % (e['n'], x), flush=True)
        if l is None:
            fail += 1
            if key in before:
                out.append(before[key])
        else:
            out.append(dict(r=e['r'], n=e['n'], y=e['y'], at=int(time.time() * 1000), l=sorted(l, key=lambda x: x[3], reverse=True)[:14]))
            print('%s, since %d: %d' % (e['n'], e['y'], len(l)), flush=True)
        time.sleep(QUICK * 3.2)
    if fail and fail == len(L):
        return tell('New songs: nobody answered today. The old list stays as it is.')
    write('new.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': out})
    new = [(x, e) for e in out for x in e['l'] if akey(x[0]) + akey(x[1]) not in seen]
    tell('**New songs:** %d from %d people%s.%s' % (sum(len(e['l']) for e in out), sum(1 for e in out if e['l']), ', %d of them not on the last list' % len(new) if before else '', ' %d people could not be looked up.' % fail if fail else ''))
    for x, e in sorted(new, key=lambda z: z[0][3], reverse=True)[:15]:
        tell('- %s, %s (%s)' % (x[0], x[1], x[3]))


# ---------- 1b. the rest of an album he has a song from ----------
FROMF = re.compile(r'\s*[-(\[]*\s*from ["\u201c\u2018\'].*$|\s*\((?:original|title|movie|film) (?:version|track|song)\)$', re.I)


def core(t):
    return akey(re.split(r' - ', short(FROMF.sub('', t or '')), maxsplit=1)[0])


def whole():
    """the albums the files here know nothing about: their song lists come from Apple Music, one question an album"""
    latest()
    d, old, day = load(), read('whole.json') or {}, int(time.time() // 86400)
    want, links = d.get('whole') or [], (read('apple.json') or {}).get('by', {})
    if not want:
        return
    mine, here = library(d), collections.defaultdict(list)
    for s in mine:
        here[s['p']].append(s)
    by, tried = dict(old.get('by') or {}), {p: t for p, t in (old.get('tried') or {}).items() if day - t < 40}
    start, limit, down, asked, added = time.time(), float(os.environ.get('WHOLE_MINUTES', '40')) * 60, 0, 0, 0

    def songs(cid):
        nonlocal asked
        asked += 1
        try:
            j = ask(LOOKUP, {'id': cid, 'entity': 'song', 'country': 'IN', 'limit': 200}, wait=25)
        finally:
            time.sleep(QUICK * 3.1)
        r = j.get('results') or []
        return next((x for x in r if x.get('collectionName')), {}), [x for x in r if x.get('trackId') and x.get('trackName') and x.get('kind') == 'song']
    for p in want:
        L = [s for s in here.get(p, []) if not str(s['id']).startswith('w')]
        if p in by or p in tried or not L or down > 5 or time.time() - start > limit:
            continue
        leaf = p.split(' > ')[-1]
        name, year = re.sub(r'\s*\(\d{4}\)$', '', leaf), re.search(r'\((\d{4})\)$', leaf)
        k = akey(name)
        ids = [c for c, _ in collections.Counter(links[s['id']].split('.')[0] for s in L if s['id'] in links).most_common(3)]
        best, top = None, 0
        try:
            if not ids or len(ids) < 2:
                j = ask(ITUNES, {'term': (name + ' ' + (lead(L[0]['a']) if not year else '')).strip(), 'country': 'IN', 'media': 'music', 'entity': 'album', 'limit': 15}, wait=25)
                asked += 1
                time.sleep(QUICK * 3.1)
                near = [x for x in j.get('results') or [] if x.get('collectionId') and akey(bare(x.get('collectionName') or '')) == k and (not year or abs(int((x.get('releaseDate') or '0')[:4] or 0) - int(year[1])) <= 1 or len(k) > 7)]
                ids += [str(x['collectionId']) for x in near[:2] if str(x['collectionId']) not in ids]
            for c in ids[:4]:
                head, rows = songs(c)
                n, title = len(rows), str(head.get('collectionName') or '')
                a = akey(bare(title))
                called = a == k or min(len(a), len(k)) > 3 and (a.startswith(k) or k.startswith(a))
                hits = sum(any(twin(s['t'], x['trackName']) == 2 for x in rows) for s in L)
                if NOTNEW.search(title) and not called or not 2 <= n <= 60 or not (called and hits or hits >= 3 and hits >= .6 * len(L) and n <= 25):
                    continue
                v = 4 * called + min(hits, 6) + min(n, 20) / 20
                if v > top:
                    best, top = (c, title, rows), v
            down = 0
        except Gone as x:
            down += 1
            print('  %s: %s' % (name, x), flush=True)
            continue
        tried[p] = day
        if not best:
            continue
        have, out = {core(s['t']) for s in here[p]}, []
        for x in best[2]:
            t = re.sub(r'\s*[-(\[]*\s*from ["\u201c\u2018\'].*$', '', str(x['trackName']), flags=re.I).strip()
            c = core(t)
            if not c or c in have or re.search(r'karaoke|lo-?fi|slowed|reverb|remix|8d|mash-?up|sped up|jukebox', t, re.I) or any(twin(t, s['t']) for s in here[p]):
                continue
            have.add(c)
            out.append(['w' + np36(int(x['trackId'])), t[:120], str(x.get('artistName') or '').replace(' & ', ', ')[:160], name, int(year[1]) if year else int((x.get('releaseDate') or '0')[:4] or 0), '%s.%s' % (best[0], x['trackId'])])
        by[p] = {'c': best[0], 'n': best[1], 's': out}
        tried.pop(p, None)
        added += len(out)
        print('%s: %d more songs' % (leaf, len(out)), flush=True)
    write('whole.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': by, 'tried': tried})
    tell('**Whole albums:** %d songs joined from %d albums. %d albums were not found on Apple Music.' % (added, sum(1 for p in by if p not in (old.get('by') or {})), len(tried)))


def np36(n):
    o = ''
    while n:
        n, k = divmod(n, 36)
        o = '0123456789abcdefghijklmnopqrstuvwxyz'[k] + o
    return o or '0'


# ---------- 2. the workbook ----------
def excel():
    d = load()
    mine = library(d)
    clean = lambda v: escape(re.sub('[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]', '', str(v)), {'"': '&quot;'})

    def cell(v, st=0):
        if v == '' or v is None:
            return '<c/>'
        if isinstance(v, tuple):
            return '<c s="3" t="str"><f>HYPERLINK("%s","Open")</f><v>Open</v></c>' % clean(v[0]) if v[0] else '<c/>'
        if isinstance(v, datetime.date):
            return '<c s="2"><v>%d</v></c>' % (v - datetime.date(1899, 12, 30)).days
        if isinstance(v, (int, float)):
            return '<c s="%d"><v>%s</v></c>' % (st, v)
        return '<c s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (st, clean(v))

    def sheet(head, wide, rows):
        end = chr(64 + len(head)) + str(len(rows) + 1)
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>'
                + ''.join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w) for i, w in enumerate(wide)) + '</cols><sheetData><row>' + ''.join(cell(h, 1) for h in head) + '</row>'
                + ''.join('<row>' + ''.join(cell(c) for c in r) + '</row>' for r in rows) + '</sheetData><autoFilter ref="A1:%s"/></worksheet>' % end)

    made = film_facts(d)

    def line(s):
        dr, ac = made(film_key(s['p'])) if film_key(s['p']) else ([], [])
        at = datetime.datetime.fromtimestamp(s['at'] / 1000, IST).date() if s['at'] else ''
        return [short(s['t']), s['a'], s['f'], s['y'] or '', s['ly'], ', '.join(s['mu']), s['p'], MOODS[s['m']] if isinstance(s['m'], int) and 0 <= s['m'] < 16 else '', s.get('g', ''), s.get('l', ''), s['s'] or '', s['n'], at, s['h'] or '',
                ('https://open.spotify.com/track/' + s['sp'],) if s['sp'] else '', ('https://www.youtube.com/watch?v=' + s['v'],) if s['v'] else '', ', '.join(dr), ', '.join(ac[:5])]
    H, W = ['Song', 'Singer', 'Album or film', 'Year', 'Words by', 'Music by', 'Folder', 'Mood', 'Genre', 'Language', 'Stars', 'Note', 'Added on', 'Spotify plays', 'Spotify', 'YouTube', 'Directed by', 'Actors'], [34, 34, 28, 8, 22, 26, 48, 16, 24, 16, 8, 28, 13, 13, 10, 10, 24, 44]
    order = sorted(mine, key=lambda s: (s['p'], fold(s['t']), s['id']))
    ly = collections.Counter(s['ly'] for s in mine if s['ly'] and s['ly'] not in ('Traditional', 'Instrumental'))
    tabs = [('Library', sheet(H, W, [line(s) for s in order])), ('Added by you', sheet(H, W, [line(s) for s in sorted((s for s in mine if s['at']), key=lambda s: (-s['at'], s['id']))])),
            ('Folders', sheet(['Folder', 'Songs'], [70, 10], sorted(collections.Counter(s['p'] for s in mine).items()))), ('Lyricists', sheet(['Lyricist', 'Songs'], [34, 10], sorted(ly.items(), key=lambda x: (-x[1], x[0])))),
            ('Well known, added', sheet(H, W, [line(s) for s in order if s['x']]))]
    O = 'http://schemas.openxmlformats.org/'
    top = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    files = [('[Content_Types].xml', top + '<Types xmlns="%spackage/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>%s</Types>' % (O, ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1) for i in range(len(tabs))))),
             ('_rels/.rels', top + '<Relationships xmlns="%spackage/2006/relationships"><Relationship Id="rId1" Type="%sofficeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>' % (O, O)),
             ('xl/workbook.xml', top + '<workbook xmlns="%sspreadsheetml/2006/main" xmlns:r="%sofficeDocument/2006/relationships"><sheets>%s</sheets></workbook>' % (O, O, ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (n, i + 1, i + 1) for i, (n, _) in enumerate(tabs)))),
             ('xl/_rels/workbook.xml.rels', top + '<Relationships xmlns="%spackage/2006/relationships">%s<Relationship Id="rId99" Type="%sofficeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' % (O, ''.join('<Relationship Id="rId%d" Type="%sofficeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, O, i + 1) for i in range(len(tabs))), O)),
             ('xl/styles.xml', top + '<styleSheet xmlns="%sspreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="d mmm yyyy"/></numFmts><fonts count="3"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Arial"/></font><font><u/><sz val="11"/><color rgb="FF0563C1"/><name val="Arial"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF24102E"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>' % O)]
    files += [('xl/worksheets/sheet%d.xml' % (i + 1), x) for i, (_, x) in enumerate(tabs)]
    with zipfile.ZipFile(HERE / EXCEL, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, x in files:                      # one fixed date, so an unchanged library gives an unchanged file
            i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, x.encode('utf-8'))
    tell('**Excel:** %d songs, %d lyricists, %d songs still without one.' % (len(mine), len(ly), sum(1 for s in mine if not s['ly'])))


# ---------- 3. videos that are gone ----------
VID = re.compile(r'^[\w-]{11}$')
SPOILT = re.compile(r'cover|karaoke|remix|status|lo-?fi|slowed|reverb|reaction|instrumental|mash-?up|8d|ringtone|teaser|trailer|tutorial|lesson|jukebox|nightcore', re.I)


def videos(d):
    """{video: (song, singers, film)}, the ones in lists before the ones inside albums"""
    o = {}

    def add(v, t, a, f=''):
        if isinstance(v, str) and VID.match(v):
            o.setdefault(v, (t, a or '', f or ''))
    for p in d['mine']['picks'].values():
        for x in p['items'].values():
            add(x.get('v'), x['t'], x.get('a'), x.get('f'))
    for x in d['library']:
        add(x[8], x[1], x[2], x[3])
    for r in (d.get('starter') or {'s': []})['s']:
        add(r[7], r[1], r[2], r[3])
    for q, i in (('older', 8), ('since', 8), ('hindi', 5)):
        for x in d[q]:
            add(x[i], x[1], x[2], x[3])
    for x in d['atlas']['s']:
        add(x[5], x[1], x[2])
        add(x[7], x[1], x[2])
    for p in d['paths']:
        for x in p[3]:
            add(x[10], x[4], x[5], x[6])
    for f in (read('albums.json') or {}).values():
        for z in f or []:
            for s in (z[4] if z else []):
                add(s[2], s[0], s[1], z[0])
    return o


def state(v):
    """yes, no, or None when YouTube did not say"""
    c = ask(OEMBED, {'url': 'https://www.youtube.com/watch?v=' + v, 'format': 'json'}, wait=20, raw=True)
    if c in (200, 401):          # 401: it plays on YouTube, only not inside other pages
        return 'yes'
    if c in (400, 404):
        return 'no'
    if c == 403:                 # private, or YouTube is refusing us: the still picture settles it
        return 'no' if ask(THUMB + v + '/mqdefault.jpg', raw=True) == 404 else None
    return None


def another(song, V, dead, spare):
    """another video of the same song: first from this library, then from YouTube if there is a key"""
    t, a, f = song
    k, who = akey(short(t)), {akey(n) for n in names(a)}
    for v in spare.get(k, []):
        if v not in dead and who & {akey(n) for n in names(V[v][1])} and state(v) == 'yes':
            return v
    if not YTKEY or another.asked >= 90 or not k:
        return ''
    another.asked += 1
    try:
        j = ask(YTAPI, {'part': 'snippet', 'type': 'video', 'videoEmbeddable': 'true', 'maxResults': 8, 'regionCode': 'IN', 'q': ' '.join(x for x in (short(t), lead(a), bare(f), 'song') if x), 'key': YTKEY}, tries=2)
    except Gone as x:
        print('  YouTube search stopped: %s' % x)
        another.asked = 999
        return ''
    for r in j.get('items', []):
        n = (r.get('snippet') or {})
        title = str(n.get('title') or '')
        about = akey(title + ' ' + str(n.get('channelTitle') or '') + ' ' + str(n.get('description') or ''))
        if k in akey(title) and not SPOILT.search(title) and (not who or any(w and w in about for w in who) or f and akey(bare(f)) in about):
            return r['id']['videoId']
    return ''


another.asked = 0


def links():
    old = read('links.json') or {}
    if EVENT == 'push' and age(old) < 5:
        return tell('Links: checked %d days ago, so left for the weekly run.' % age(old))
    d = load()
    V = videos(d)
    if state('dQw4w9WgXcQ') != 'yes' or state('AAAAAAAAAAA') != 'no':
        return tell('**Links:** YouTube is not giving clear answers today, so nothing was changed.')
    dead = dict(old.get('dead', {}))
    # everything the first time, then a quarter each week, so each link is seen once a month
    week = now().isocalendar()[1] % 4
    turn = [v for i, v in enumerate(V) if v not in dead and (not old or sum(map(ord, v)) % 4 == week)]
    print('%d videos in all, %d to check now' % (len(V), len(turn)), flush=True)
    stop, got, lock = time.time() + 60 * float(os.environ.get('MINUTES', '150')), {}, threading.Lock()

    def one(v):
        if time.time() > stop or one.quiet > 40:
            return
        s = state(v)
        time.sleep(QUICK * .5)
        with lock:
            one.quiet = one.quiet + 1 if s is None else 0
            got[v] = s
            if len(got) % 1000 == 0:
                print('  %d checked, %d gone' % (len(got), sum(1 for x in got.values() if x == 'no')), flush=True)
    one.quiet = 0
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, turn))
    first = [v for v, s in got.items() if s == 'no']
    if len(got) > 100 and len(first) > len(got) * .4:
        return tell('**Links:** YouTube called %d of %d videos gone, which cannot be right. Nothing was changed.' % (len(first), len(got)))
    time.sleep(QUICK * 20)
    lost = [v for v in first if state(v) == 'no']           # asked twice before a link is given up
    spare = collections.defaultdict(list)
    for v, (t, _, _) in V.items():
        spare[akey(short(t))].append(v)
    for v in lost:
        dead[v] = ''
    back = [v for v in list(dead) if v in V and v not in lost and state(v) == 'yes']
    for v in back:
        del dead[v]
    for v in [v for v in dead if v in V and (not dead[v] or state(dead[v]) == 'no')]:
        dead[v] = another(V[v], V, dead, spare)
    dead = {v: n for v, n in dead.items() if v in V}
    write('links.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'checked': len(got), 'videos': len(V), 'dead': dead})
    n = sum(1 for x in dead.values() if x)
    tell('**Links:** %d videos checked, %d newly gone. In all %d are gone: %d replaced, %d now open a search instead.' % (len(got), len(lost), len(dead), n, len(dead) - n))
    if len(got) < len(turn):
        tell('YouTube slowed us down, so %d were left for another week.' % (len(turn) - len(got)))


# ---------- saving ----------
def latest():
    """another run may have saved something meanwhile"""
    if os.environ.get('GITHUB_ACTIONS'):
        subprocess.run(['git', 'pull', '--rebase', '-q'], cwd=HERE, capture_output=True)


# ---------- 4. each song's own page on Apple Music ----------
def twin(a, b):
    """the same title, or a short title that is part of a longer first line"""
    a, b = [' '.join(filter(None, (akey(w) for w in re.split(r'[^\w]+', short(t))))) for t in (a, b)]
    if not a or not b:
        return 0
    if a.replace(' ', '') == b.replace(' ', ''):
        return 2
    a, b = (a, b) if len(a) > len(b) else (b, a)
    return 1 if len(b) >= 5 and len(a.split()) >= 3 and ' %s ' % b in ' %s ' % a else 0


def apple():
    start, limit = time.time(), float(os.environ.get('APPLE_MINUTES', '170')) * 60
    latest()
    d, old = load(), read('apple.json') or {}
    mine, by, tried = library(d), old.get('by', {}), old.get('tried', {})
    ids, day = {s['id'] for s in mine}, int(time.time() // 86400)
    by = {i: v for i, v in by.items() if i in ids}
    tried = {k: t for k, t in tried.items() if day - t < 45}
    film = {}
    for s in mine:
        m = re.match(r'(.+) \((\d{4})\)$', s['p'].split(' > ')[-1])
        film[s['id']] = bare(s['f']) or (m[1] if m else '')
    first, left = len(by), {s['id']: s for s in mine if s['id'] not in by}
    asked = down = 0
    saved = time.time()

    def keep():
        write('apple.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': by, 'tried': tried})

    def go(key, group, **q):
        nonlocal asked, down, saved
        if key in tried or down > 5 or time.time() - start > limit:
            return
        try:
            j = ask(ITUNES, {'country': 'IN', 'media': 'music', 'entity': 'song', 'limit': 200, **q}, wait=25)
            down = 0
        except Gone as x:
            down += 1
            return print('  %s: %s' % (q['term'], x), flush=True)
        finally:
            asked += 1
            time.sleep(QUICK * 3.1)
        rows = [r for r in j.get('results', []) if r.get('trackId') and r.get('collectionId') and r.get('trackName')]
        for s in group:
            best, top = None, 0
            who, f = [k for k in (akey(n) for n in names(s['a']) + s['mu']) if len(k) > 2], akey(film[s['id']])
            for r in rows:
                t = twin(s['t'], r['trackName'])
                if not t:
                    continue
                album, singers = str(r.get('collectionName') or ''), akey(r.get('artistName'))
                if NOTNEW.search(r['trackName'] + ' ' + album) and not NOTNEW.search(s['t']):
                    odd = 1.5
                else:
                    odd = 0
                w, al = any(k in singers for k in who), bool(f) and (akey(bare(album)) == f or f in akey(r['trackName'] + ' ' + album) and len(f) > 4)
                if not (w or al) or t == 1 and not w:
                    continue
                v = 3 * w + 2 * al + t - odd
                if v > top:
                    best, top = r, v
            if best:
                by[s['id']] = '%d.%d' % (best['collectionId'], best['trackId'])
                left.pop(s['id'], None)
        tried[key] = day
        if asked % 100 == 0:
            print('%d questions, %d songs with a link' % (asked, len(by)), flush=True)
        if time.time() - saved > 1200:
            saved = time.time()
            keep()
            if os.environ.get('GITHUB_ACTIONS'):
                try:
                    save('Apple Music links found')
                except (SystemExit, subprocess.CalledProcessError):
                    pass

    def groups(of):
        g = {}
        for s in left.values():
            for k in of(s):
                g.setdefault(k, []).append(s)
        # what you collected yourself counts first
        return sorted(g.items(), key=lambda x: -sum(.2 if s['x'] else 1 for s in x[1]))
    for f, g in groups(lambda s: [film[s['id']]] if film[s['id']] else []):
        if len(g) > 1:
            go('f|' + akey(f), g, term=f, attribute='albumTerm')
    for a, g in groups(lambda s: names(s['a'])[:2]):
        g = [s for s in g if s['id'] in left]
        if len(g) > 2:
            go('a|' + akey(a), g, term=a, attribute='artistTerm')
    for s in sorted(left.values(), key=lambda s: (s['x'], -s['s'], -s['at'])):
        if s['id'] in left:
            go(s['id'], [s], term=(short(s['t']) + ' ' + (lead(s['a']) or film[s['id']])).strip(), limit=25)
    keep()
    tell('**Apple Music:** %d of %d songs have their own link, %d of them found now.%s' % (len(by), len(mine), len(by) - first, ' Apple stopped answering, so the rest waits for the next run.' if down > 5 else ' The rest continues in the next run.' if time.time() - start > limit else ''))


# ---------- 5. each song's own track on Spotify ----------
SPAWN = re.compile(r'karaoke|lo-?fi|slowed|reverb|remix|cover|tribute|instrumental|8d|mash-?up|sped up|jukebox|recreat', re.I)


def spotify():
    """asks Spotify itself, with the person's own developer id. What it does not have is looked for on YouTube."""
    start, limit = time.time(), float(os.environ.get('SPOTIFY_MINUTES', '110')) * 60
    latest()
    d, old = load(), read('spotify.json') or {}
    by, none, yt = old.get('by', {}), old.get('none', {}), old.get('yt', {})
    mine, day = library(d), int(time.time() // 86400)
    todo = sorted((s for s in mine if not s['sp'] and s['id'] not in by and day - none.get(s['id'], -99) > 45), key=lambda s: (s['x'], -s['at'], -s['s']))
    token, until, stop, found, asked, saved = '', 0, '', 0, 0, time.time()

    def keep():
        write('spotify.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': by, 'none': none, 'yt': yt})

    def search(q):
        nonlocal token, until, stop
        for k in range(4):
            if time.time() > until - 60:
                r = urllib.request.Request(SPAUTH, data=b'grant_type=client_credentials', headers={'Authorization': 'Basic ' + base64.b64encode((SPID + ':' + SPSECRET).encode()).decode(), 'Content-Type': 'application/x-www-form-urlencoded'})
                try:
                    with urllib.request.urlopen(r, timeout=30) as a:
                        j = json.loads(a.read())
                except urllib.error.HTTPError as e:
                    stop = 'Spotify did not accept SPOTIFY_ID and SPOTIFY_SECRET (%d). Check both in Settings, Secrets.' % e.code
                    return None
                token, until = j['access_token'], time.time() + j.get('expires_in', 3600)
            try:
                with urllib.request.urlopen(urllib.request.Request(SPAPI + '/search?' + urllib.parse.urlencode({'q': q[:120], 'type': 'track', 'limit': 10, 'market': 'IN'}), headers={'Authorization': 'Bearer ' + token}), timeout=30) as a:
                    return [x for x in json.loads(a.read()).get('tracks', {}).get('items', []) if x]
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait = int(e.headers.get('Retry-After') or 10)
                    if wait > 300 or time.time() + wait - start > limit:
                        stop = 'Spotify asks to wait %d minutes, so the rest is left for the next run.' % (wait // 60 + 1)
                        return None
                    time.sleep(QUICK * (wait + 1))
                elif e.code == 401:
                    until = 0
                elif e.code == 403:
                    stop = 'Spotify refused. The account that owns the developer app needs Premium.'
                    return None
                else:
                    time.sleep(QUICK * 3)
            except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
                time.sleep(QUICK * 3)
        return []

    def pick(s, items):
        t, film = short(re.sub(r'\s+-\s+.*$', '', s['t'])), bare(s['f'])
        if not film:
            m = re.match(r'(.+) \((\d{4})\)$', s['p'].split(' > ')[-1])
            film = m[1] if m else ''
        who, f = [k for k in (akey(n) for n in names(s['a']) + s['mu']) if len(k) > 2], akey(film)
        best, top, years = None, 0, []
        for r in items:
            name = re.sub(r'\s+-\s+.*$', '', re.sub(r'\s*[-(\[]*\s*from ["\u201c\'].*$', '', r['name'], flags=re.I))
            album, singers, z = (r.get('album') or {}).get('name') or '', ', '.join(a['name'] for a in r.get('artists', [])), twin(t, name)
            if not z:
                continue
            w, al = any(k in akey(singers) for k in who), len(f) > 3 and f in akey(r['name'] + ' ' + album) or bool(f) and akey(bare(album)) == f
            if not (w or al) or z == 1 and not w:
                continue
            v = 3 * w + 2 * al + z - (2.5 if SPAWN.search(r['name'] + ' ' + album) and not SPAWN.search(s['t']) else 0)
            y = str((r.get('album') or {}).get('release_date') or '')[:4]
            if y.isdigit():
                years.append(int(y))
            if v > top:
                best, top = r, v
        return best and [best['id'], min(years) if years else 0], top

    if not SPID or not SPSECRET:
        tell('**Spotify:** %d songs have no direct link yet. Add SPOTIFY_ID and SPOTIFY_SECRET under Settings, Secrets and variables, Actions, and they are looked up here.' % len(todo))
    else:
        for s in todo:
            if stop or time.time() - start > limit:
                break
            t, hit, top = short(re.sub(r'\s+-\s+.*$', '', s['t'])), None, 0
            film = bare(s['f']) or re.sub(r'\s*\(\d{4}\)$', '', s['p'].split(' > ')[-1] if re.search(r'\(\d{4}\)$', s['p']) else '')
            for q in dict.fromkeys(x for x in (t + ' ' + lead(s['a']), film and t + ' ' + film) if x):
                items = search(q.strip())
                if items is None:
                    break
                h, v = pick(s, items)
                if v > top:
                    hit, top = h, v
                asked += 1
                time.sleep(QUICK * .4)
                if top >= 5:
                    break
            if stop:
                break
            if hit:
                by[s['id']] = hit
                none.pop(s['id'], None)
                found += 1
            else:
                none[s['id']] = day
            if asked % 200 == 0:
                print('%d questions, %d found' % (asked, found), flush=True)
            if time.time() - saved > 1200:
                saved = time.time()
                keep()
                if os.environ.get('GITHUB_ACTIONS'):
                    try:
                        save('Spotify links found')
                    except (SystemExit, subprocess.CalledProcessError):
                        pass
    tubes = 0
    for s in mine:                               # not on Spotify, and no video either
        if YTKEY and s['id'] in none and not s['v'] and s['id'] not in yt and another.asked < 90:
            v = another((s['t'], s['a'], s['f']), {}, {}, {})
            if v:
                yt[s['id']] = v
                tubes += 1
    keep()
    if not SPID or not SPSECRET:
        return
    left = sum(1 for s in todo if s['id'] not in by and s['id'] not in none)
    tell('**Spotify:** %d new direct links, %d songs in all. %d are not on Spotify%s. %d still to look up. %s' % (found, sum(1 for s in mine if s['sp']) + found, len(none), ', %d of them found on YouTube today' % tubes if tubes else '', left, stop))


def pool_songs(d):
    """the songs offered in Listen and Explore, in the shape library() uses"""
    N, out = d['credits']['n'], {}

    def put(i, t, a, f, y, v, mu=()):
        out.setdefault(i, dict(h=0, id=i, t=t, a=a or '', f=f or '', y=y or 0, ly='', mu=list(mu), p='', m=-1, v=v or '', sp='', at=0, x=1.5, s=0, n=''))
    for x in d['since'] + d['older']:
        put(x[0], x[1], x[2], x[3], x[4], x[8])
    for x in d['atlas']['s']:
        put(x[0], x[1], x[2], '', x[3], x[5])
    for x in d['hindi']:
        put(x[0], x[1], x[2], x[3], x[4], x[5], [N[k] for k in x[8] if N[k]])
    return list(out.values())


def hook(j):
    """the second where the part people replay most begins, out of what YouTube sends with a video's page; 0 if it has no curve"""
    marks, label = [], 0
    for m in (((j.get('frameworkUpdates') or {}).get('entityBatchUpdate') or {}).get('mutations') or []):
        e = (m.get('payload') or {}).get('macroMarkersListEntity') or {}
        l = e.get('markersList') or {}
        if l.get('markerType') == 'MARKER_TYPE_HEATMAP':
            marks = [(int(x['startMillis']) / 1000, int(x.get('durationMillis') or 0) / 1000, float(x.get('intensityScoreNormalized') or 0)) for x in l.get('markers') or [] if 'startMillis' in x]
            for x in ((l.get('markersDecoration') or {}).get('timedMarkerDecorations') or []):
                label = label or int(x.get('visibleTimeRangeStartMillis') or 0) / 1000
    if len(marks) < 20:
        return 0
    total, step = marks[-1][0] + marks[-1][1], (marks[-1][0] - marks[0][0]) / (len(marks) - 1)
    if not 70 < total < 1000 or step <= 0:
        return 0
    if label > max(15, total * .08):             # YouTube's own "Most replayed" label
        return int(max(1, label - 2))
    w, k = [x[2] for x in marks], max(1, round(24 / step))
    first, last = max(18, total * .1), total * .95 - 24
    best, at = -9, 0
    for i in range(len(w) - k + 1):              # half a minute that stands out from what is around it; the opening always scores high, so it is left out
        if not first <= marks[i][0] <= last:
            continue
        near = w[max(0, i - 12):i + k + 12]
        here = sum(w[i:i + k]) / k
        score = here - .65 * sum(near) / len(near)
        if score > best + 1e-9:
            best, at = score, marks[i][0]
    return int(max(1, at - 2)) if at else 0


def hooks():
    """asks YouTube for the replay curve it draws over each video, three at a time. No key and no sign-in.
    This is not an official door either: without it, previews play the half minute that Apple Music or Deezer give."""
    start, limit = time.time(), float(os.environ.get('HOOK_MINUTES', '80')) * 60
    latest()
    d, old = load(), read('hooks.json') or {}
    by, none, day = old.get('by', {}), old.get('none', {}), int(time.time() // 86400)
    more, order = (read('youtube.json') or {}).get('by', {}), {}
    al = read('albums.json') or {}
    for rank, songs in enumerate((pool_songs(d), [s for s in library(d) if s['x']], [s for s in library(d) if not s['x']],
                                  [dict(id=x[4], v=x[2]) for f in sorted(al) for z in al[f] or [] if z for x in z[4] if x[2] and (x[3] or 0) >= 30])):
        for s in songs:
            v = s['v'] or more.get(s['id'], '')
            if re.fullmatch(r'[\w-]{11}', v or ''):
                order.setdefault(v, rank)
    todo = [v for v in sorted(order, key=order.get) if v not in by and day - none.get(v, -999) > 120]
    if not todo:
        return tell('**Most replayed parts:** every video has been asked about.')
    lock, S = threading.Lock(), dict(n=0, hit=0, down=0, page=False, stop='', why='', dry=0)
    agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'

    def fetch(v):
        if S['page']:
            q = urllib.request.Request(YTSITE + '/watch?v=' + v + '&hl=en', headers={'User-Agent': agent, 'Accept-Language': 'en', 'Cookie': 'SOCS=CAI'})
            with urllib.request.urlopen(q, timeout=30) as r:
                m = re.search(r'ytInitialData\s*=\s*(\{.+?\});\s*</script>', r.read().decode('utf-8', 'replace'), re.S)
            return json.loads(m[1]) if m else {}
        body = {'context': {'client': {'clientName': 'WEB', 'clientVersion': '2.20260708.00.00', 'hl': 'en', 'gl': 'IN'}}, 'videoId': v}
        q = urllib.request.Request(YTSITE + '/youtubei/v1/next?prettyPrint=false', data=json.dumps(body).encode(), headers={
            'Content-Type': 'application/json', 'User-Agent': agent, 'Origin': 'https://www.youtube.com', 'X-YouTube-Client-Name': '1', 'X-YouTube-Client-Version': '2.20260708.00.00'})
        with urllib.request.urlopen(q, timeout=30) as r:
            return json.loads(r.read())

    def one(v):
        if S['stop'] or time.time() - start > limit:
            return
        try:
            at = hook(fetch(v))
        except (OSError, ValueError, KeyError, TypeError) as x:
            with lock:
                S['down'] += 1
                S['why'] = type(x).__name__ + ' ' + str(x)[:80]
                if S['down'] >= 15:
                    S['stop'] = 'YouTube stopped answering (%s)' % S['why']
            time.sleep(QUICK * 4)
            return
        with lock:
            S['down'], S['n'] = 0, S['n'] + 1
            if at:
                by[v], S['hit'], S['dry'] = at, S['hit'] + 1, 0
                none.pop(v, None)
            else:
                none[v] = day
                S['dry'] += 1
                if not S['hit'] and S['dry'] >= 60:      # not one curve in sixty: try the other way in, then give up
                    if S['page']:
                        S['stop'] = 'YouTube sends no replay curves here'
                    S['page'], S['dry'] = True, 0
                    none.clear()
            if S['n'] % 200 == 0:
                print('%d asked, %d found' % (S['n'], S['hit']), flush=True)
        time.sleep(QUICK * .4)

    def keep():
        with lock:
            write('hooks.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': dict(by), 'none': {} if S['stop'] and not S['hit'] else dict(none)})
    saved = time.time()
    with concurrent.futures.ThreadPoolExecutor(3) as ex:
        for i in range(0, len(todo), 60):
            if S['stop'] or time.time() - start > limit:
                break
            list(ex.map(one, todo[i:i + 60]))
            if time.time() - saved > 600:
                saved = time.time()
                keep()
                if os.environ.get('GITHUB_ACTIONS'):
                    try:
                        save('Most replayed parts found')
                    except (SystemExit, subprocess.CalledProcessError):
                        pass
    keep()
    left = sum(1 for v in todo if v not in by and v not in none)
    tell('**Most replayed parts:** %d new, %d videos in all. %d have no curve. %d still to ask. %s' % (S['hit'], len(by), len(none), left, S['stop'] + '. Previews go on with the short clips.' if S['stop'] else ''))


def tube():
    """asks YouTube Music for every song that has no video yet, as its own website does. No key and no sign-in.
    This is not an official door: if YouTube closes it, the songs found so far stay and the run says so."""
    start, limit = time.time(), float(os.environ.get('TUBE_MINUTES', '150')) * 60
    latest()
    d, old = load(), read('youtube.json') or {}
    by, none = old.get('by', {}), old.get('none', {})
    mine, day = library(d), int(time.time() // 86400)
    have = {s['id'] for s in mine}
    todo = sorted((s for s in mine + [s for s in pool_songs(d) if s['id'] not in have] if not s['v'] and s['id'] not in by and day - none.get(s['id'], -99) > 45), key=lambda s: (s['x'], -s['at'], -s['s'], -s['h']))
    if not todo:
        return tell('**YouTube Music:** every song has been looked up.')
    try:
        from ytmusicapi import YTMusic
        yt = YTMusic(language='en', location='IN')
    except Exception as x:                       # not installed, or YouTube does not answer
        return tell('**YouTube Music:** could not start (%s). %d songs still have no link.' % (type(x).__name__, len(todo)))
    found = asked = down = 0
    why, saved = '', time.time()

    def keep():
        write('youtube.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': by, 'none': none})

    def look(q, kind):
        nonlocal asked, down, why
        for k in range(3):
            asked += 1
            try:
                got = yt.search(q[:120], filter=kind, limit=8) or []
                down = 0
                time.sleep(QUICK * .35)
                return [x for x in got if re.fullmatch(r'[\w-]{11}', x.get('videoId') or '')]
            except Exception as x:               # the package raises many kinds
                down += 1
                why = type(x).__name__ + ' ' + str(x)[:120]
                if down >= 9:
                    return None
                time.sleep(QUICK * 12 * (k + 1))
        return []

    def pick(s, film, items):
        t = short(re.sub(r'\s+-\s+.*$', '', s['t']))
        who, f = [k for k in (akey(n) for n in names(s['a']) + s['mu']) if len(k) > 2], akey(film)
        best, top = '', 0
        for r in items[:12]:
            title, album = r.get('title') or '', (r.get('album') or {}).get('name') or ''
            singers = ', '.join(a.get('name') or '' for a in r.get('artists') or [])
            z = max(twin(t, re.sub(r'\s+-\s+.*$', '', re.sub(r'\s*[-(\[]*\s*from ["\u201c\'].*$', '', title, flags=re.I))), *(min(1.5, twin(t, x)) for x in re.split(r'\s*[|\u2013:-]\s+', title)))
            if not z:
                continue
            w, al = any(k in akey(singers + ' ' + title) for k in who), len(f) > 3 and f in akey(title + ' ' + album) or bool(f) and akey(bare(album)) == f
            if not (w or al) or z < 2 and not w:
                continue
            v = 3 * w + 2 * al + z - (2.5 if SPAWN.search(title + ' ' + album) and not SPAWN.search(s['t']) else 0)
            if v > top:
                best, top = r['videoId'], v
        return best, top

    for s in todo:
        if time.time() - start > limit:
            break
        t, best, top = short(re.sub(r'\s+-\s+.*$', '', s['t'])), '', 0
        film = bare(s['f']) or re.sub(r'\s*\(\d{4}\)$', '', s['p'].split(' > ')[-1] if re.search(r'\(\d{4}\)$', s['p']) else '')
        for q, kind in dict.fromkeys([(t + ' ' + lead(s['a']), 'songs'), (t + ' ' + (film or lead(s['a'])), 'songs' if film else 'videos'), (t + ' ' + lead(s['a']), 'videos')]):
            items = look(q.strip(), kind)
            if items is None:
                break
            v, z = pick(s, film, items)
            if z > top:
                best, top = v, z
            if top >= 5:
                break
        if down >= 9:
            break
        if best:
            by[s['id']] = best
            none.pop(s['id'], None)
            found += 1
        elif not down:                           # a question that failed is asked again next time
            none[s['id']] = day
        if (found + len(none)) % 100 == 0:
            print('%d questions, %d found' % (asked, found), flush=True)
        if time.time() - saved > 900:
            saved = time.time()
            keep()
            if os.environ.get('GITHUB_ACTIONS'):
                try:
                    save('YouTube Music links found')
                except (SystemExit, subprocess.CalledProcessError):
                    pass
    keep()
    left = sum(1 for s in todo if s['id'] not in by and s['id'] not in none)
    tell('**YouTube Music:** %d new links, %d of %d songs have one now. %d were not there. %d still to look up%s' % (found, sum(1 for s in mine if s['v']) + found, len(mine), len(none), left, '. YouTube stopped answering (%s), the next run goes on from here.' % why if down >= 9 else '.'))


# ---------- 7. who made each film, who is in it, and the year of a song that has none ----------
FACT_MINUTES = float(os.environ.get('FACT_MINUTES', '8'))
FACE_MINUTES = float(os.environ.get('FACE_MINUTES', '15'))
WIKI = os.environ.get('WIKI_API', 'https://en.wikipedia.org/w/api.php')
WDATA = os.environ.get('WDATA_API', 'https://www.wikidata.org/w/api.php')
LANGS = {'Bollywood': 'Hindi'}
GATHER = re.compile(r'\b(best|hits?|greatest|collection|classics?|golden|legends?|essential|gems|jukebox|evergreen|forever|memories|vol\.?|volume|songs of|remaster\w*|anniversary|tribute|playlist|top \d+)\b', re.I)


def wiki_ask(**q):
    q.update(format='json', formatversion=2)
    return ask(WIKI, q, wait=5)


def box_facts(page):
    """directed by, starring and music by, from the box on a film's page"""
    import lyricists as ly
    p = ly.Page()
    p.feed(page)
    for t in p.tables:
        if 'infobox' not in t['cls']:
            continue
        o = {}
        for r in ly.grid(t):
            if len(r) < 2:
                continue
            h, c = r[0][1].replace('\n', ' ').strip().lower(), r[1][1]
            k = 'd' if h.startswith('directed by') else 'a' if re.match('starring|cast', h) else 'm' if h.startswith('music by') else ''
            if not k or k in o:
                continue
            l = [re.sub(r'\s+', ' ', re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', x)).strip() for x in re.split(r'\n|,|;', c)]
            o[k] = [x for x in l if 1 < len(x) < 45 and not re.search(r':$|^(score|songs?|background|and|see below)\b', x, re.I)][:{'d': 3, 'a': 6, 'm': 4}[k]]
        if o.get('d') or o.get('a'):
            return o
    return None


def one_film(k):
    m = re.match(r'^(?:(\w+)\|)?(.*?) \((\d{4})\)$', k)
    if not m:
        return None
    lang, f, y = LANGS.get(m[1] or 'Bollywood', m[1]), m[2], int(m[3])
    tries = ['%s (%d film)' % (f, y), '%s (%s film)' % (f, lang), f + ' (film)', f]
    q = (wiki_ask(action='query', titles='|'.join(tries), redirects=1) or {}).get('query') or {}
    there = {p['title'] for p in q.get('pages', []) if not p.get('missing') and not p.get('invalid')}
    move = {x['from']: x['to'] for x in q.get('normalized', []) + q.get('redirects', [])}
    for t in tries:
        for _ in range(3):
            t = move.get(t, t)
        if t not in there:
            continue
        there.discard(t)
        h = ((wiki_ask(action='parse', page=t, prop='text', redirects=1) or {}).get('parse') or {}).get('text') or ''
        h = h if isinstance(h, str) else h.get('*', '')
        o = box_facts(h)
        if o and re.search(r'\b(%d|%d|%d)\b' % (y - 1, y, y + 1), h[:60000]):
            return o
    return None


def facts():
    d, old = load(), read('facts.json') or {}
    mine, made = library(d), film_facts(d)
    films, by, tried = dict(old.get('films') or {}), dict(old.get('by') or {}), dict(old.get('tried') or {})
    stop, day = time.time() + 60 * FACT_MINUTES, now().date()
    fresh = lambda i: i in tried and (day - datetime.date.fromisoformat(tried[i])).days < 40
    want = collections.Counter()
    for s in mine:
        k = film_key(s['p'])
        if k and k not in films and not fresh(k):
            dr, ac = made(k)
            if not dr or not ac:
                want[k] += 1
    n0, down = len(films), 0
    for k, _ in want.most_common():
        if time.time() > stop or down > 4:
            break
        try:
            o = one_film(k)
            down = 0
        except Gone as x:
            down += 1
            print('  %s: %s' % (k, x), flush=True)
            continue
        if o:
            films[k] = o
        else:
            tried[k] = day.isoformat()
        time.sleep(QUICK * .4)
    # years: the store's own page of the song, when that page is not a collection made later
    seen = collections.defaultdict(list)
    for s in mine:
        if s['y']:
            seen[akey(lead(s['a']))].append(s['y'])
    ap = (read('apple.json') or {}).get('by') or {}
    todo = [s for s in mine if not s['y'] and not fresh(s['id']) and re.match(r'^\d+\.\d+$', str(ap.get(s['id']) or ''))]
    ny = 0
    for a in range(0, len(todo), 150):
        if time.time() > stop or down > 4:
            break
        part = todo[a:a + 150]
        try:
            r = ask('https://itunes.apple.com/lookup', {'id': ','.join(str(ap[s['id']]).split('.')[1] for s in part), 'country': 'IN'}, wait=30) or {}
        except Gone as x:
            down += 1
            print('  years: %s' % x, flush=True)
            continue
        got = {str(x.get('trackId')): x for x in r.get('results') or []}
        for s in part:
            x = got.get(str(ap[s['id']]).split('.')[1]) or {}
            y, L = int(str(x.get('releaseDate') or '0')[:4] or 0), seen.get(akey(lead(s['a'])))
            if y > 1920 and not GATHER.search(x.get('collectionName') or '') and (y <= max(L) + 3 if L else y >= 2000):
                by[s['id']] = {**by.get(s['id'], {}), 'y': y}
                ny += 1
            else:
                tried[s['id']] = day.isoformat()
        time.sleep(QUICK * 3.2)
    write('facts.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'films': films, 'by': by, 'tried': tried})
    tell('**Song details:** %d films looked up, %d found. %d years found.' % (len(want), len(films) - n0, ny))


# ---------- 8. a photo for everybody ----------
RIGHT = {'d': re.compile(r'director|film ?maker|film producer|screenwriter|auteur|cinematographer|actor|playwright', re.I), 'a': re.compile(r'actor|actress|film|performer|dancer|comedian|model|theat|television|personality|politician', re.I)}
MUSIC = re.compile(r'poet|lyric|song|sing|vocal|music|compos|writer|rapper|band|saint|mystic|playwright|author|novelist|screenwriter|guitar|pianist|violin|cell|sitar|sarod|flaut|flut|drum|percussion|trumpet|saxoph|bassist|duo|trio|quartet|ensemble|orchestra|qawwal|griot|kora|oud|player|DJ|group', re.I)
WRONG = re.compile(r'album|\b(19|20)\d\d (film|song|novel)|song by|disambiguation|topics referred|given name|surname|genre|instrument\b', re.I)
BACK = {'s': ['singer', 'musician'], 'b': ['band', 'musical group'], 'c': ['composer', 'musician'], 'l': ['lyricist', 'poet'], 'd': ['director', 'film director'], 'a': ['actor', 'actress', 'Indian actor']}
WORD = {'s': 'singer', 'b': 'band', 'c': 'music composer', 'l': 'lyricist poet', 'd': 'film director', 'a': 'film actor'}


def fits_role(role, text):
    return bool(RIGHT.get(role, MUSIC).search(text or '')) and not WRONG.search(text or '')


def page_face(p, role):
    u = ((p or {}).get('thumbnail') or {}).get('source') or ''
    return [u, 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(p['title'].replace(' ', '_')), 'Wikipedia'] if u.startswith('https://upload.wikimedia.org/') and fits_role(role, p.get('description')) else None


def everybody(d):
    """[(role, name)] for whoever stands in People, those with most songs first"""
    mine, made, same = library(d), film_facts(d), d.get('same') or {}
    band = {akey(x) for x in d.get('band') or []}
    poets = {akey(x[0]) for x in d.get('poetlines') or []}
    C, nm = collections.Counter(), {}

    def see(r, n):
        n = n.strip()
        if r != 'a':
            n = same.get(akey(n), n)
        k = (r, n if r == 'a' else akey(n))
        if k[1] and not re.match(r'(traditional|unknown|various|instrumental|chorus)\b', n, re.I):
            C[k] += 1
            nm.setdefault(k, n)
    for s in mine:
        for n in s['ly'].split(', ') if s['ly'] else []:
            see('l', n)
        for n in s['mu']:
            see('c', n)
        for n in s['a'].split(','):
            see('b' if akey(n) in band else 's', n)
        k = film_key(s['p'])
        if k:
            dr, ac = made(k)
            for n in dr:
                see('d', n)
            for n in ac:
                see('a', n)
    return [(r, nm[(r, k)], k) for (r, k), c in C.most_common() if c >= 8 or r == 'b' or k in poets]


def faces():
    d, old = load(), read('faces.json') or {}
    by, none = dict(old.get('by') or {}), dict(old.get('none') or {})
    stop, day, W = time.time() + 60 * FACE_MINUTES, now().date(), d.get('wiki') or {}
    key = lambda r, k: (r + ':' if r in 'da' else '') + k
    fresh = lambda i: i in none and (day - datetime.date.fromisoformat(none[i])).days < 25
    L, had = [], set()
    for r, n, k in everybody(d):
        q = key(r, k)
        if q not in by and q not in had and not fresh(q):
            had.add(q)
            L.append((r, n, q))
    print('%d people without a photo yet' % len(L), flush=True)
    n0, down, left = len(by), 0, []

    def titles(r, n):
        t = (W.get('a') or {}).get(n) if r == 'a' else (W.get('r') or {}).get('d:' + n if r == 'd' else n) or (None if r == 'd' else (W.get('w') or {}).get(n))
        return t or list(dict.fromkeys([n, re.sub(r'\s+', ' ', re.sub(r'\.(?=\S)', '. ', n))] + ['%s (%s)' % (n, x) for x in BACK[r][:1 if re.search('[ .-]', n) else 3]]))
    # many names in one question
    part, size, parts = [], 0, []
    for r, n, q in L:
        t = titles(r, n)
        if size + len(t) > 45:
            parts.append(part)
            part, size = [], 0
        part.append((r, n, q, t))
        size += len(t)
    for part in parts + [part]:
        if not part:
            continue
        if time.time() > stop or down > 4:
            break
        try:
            Q = (wiki_ask(action='query', titles='|'.join(t for x in part for t in x[3]), redirects=1, prop='pageimages|description', piprop='thumbnail', pithumbsize=500, pilimit=50) or {}).get('query') or {}
            down = 0
        except Gone as x:
            down += 1
            print('  photos: %s' % x, flush=True)
            continue
        move, pg = {x['from']: x['to'] for x in Q.get('normalized', []) + Q.get('redirects', [])}, {p['title']: p for p in Q.get('pages', [])}
        for r, n, q, T in part:
            for t in T:
                for _ in range(4):
                    t = move.get(t, t)
                h = page_face(pg.get(t), r)
                if h:
                    by[q] = h
                    break
            else:
                left.append((r, n, q))
        time.sleep(QUICK * .5)
    write('faces.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': by, 'none': none})

    def deezer(r, n):
        for x in (ask('https://api.deezer.com/search/artist', {'q': n, 'limit': 8}) or {}).get('data') or []:
            u = x.get('picture_big') or ''
            if akey(x.get('name') or '') == akey(n) and u and '/artist//' not in u:
                return [u, x.get('link') or 'https://www.deezer.com', 'Deezer']

    def search(r, n):
        Q = (wiki_ask(action='query', generator='search', gsrsearch=n + ' ' + WORD[r], gsrlimit=6, prop='pageimages|description', piprop='thumbnail', pithumbsize=500) or {}).get('query') or {}
        for p in sorted(Q.get('pages') or [], key=lambda p: p.get('index', 9)):
            if akey(re.sub(r'\s*\(.*', '', p['title'])) == akey(n):
                h = page_face(p, r)
                if h:
                    return h

    def wikidata(r, n):
        l = [x['id'] for x in (ask(WDATA, dict(action='wbsearchentities', format='json', language='en', type='item', limit=6, search=n)) or {}).get('search') or [] if akey(re.sub(r'\s*\(.*', '', x.get('label') or '')) == akey(n) and fits_role(r, x.get('description'))]
        E = (ask(WDATA, dict(action='wbgetentities', format='json', props='claims', ids='|'.join(l))) or {}).get('entities') or {} if l else {}
        for i in l:
            try:
                f = E[i]['claims']['P18'][0]['mainsnak']['datavalue']['value']
            except (KeyError, IndexError, TypeError):
                continue
            return ['https://commons.wikimedia.org/wiki/Special:FilePath/%s?width=500' % urllib.parse.quote(f), 'https://www.wikidata.org/wiki/' + i, 'Wikidata']
    down = 0
    for r, n, q in left:
        if time.time() > stop or down > 6:
            break
        h, sure = None, True
        for ask1 in (() if r in 'da' else (deezer,)) + (search, wikidata):
            try:
                h = ask1(r, n)
                down = 0
            except Gone:
                down += 1
                sure = False
            if h:
                break
        if h:
            by[q] = h
        elif sure:
            none[q] = day.isoformat()
        time.sleep(QUICK * .25)
    write('faces.json', {'v': 1, 'at': now().isoformat(timespec='seconds'), 'by': by, 'none': none})
    tell('**Photos:** %d new, %d people have one. %d have none anywhere, and show a cover from their songs.' % (len(by) - n0, len(by), len(none)))


def save(message):
    git = lambda *a, ok=True: subprocess.run(['git', *a], cwd=HERE, check=ok, capture_output=True, text=True)
    git('config', 'user.name', 'My jukebox')
    git('config', 'user.email', 'actions@users.noreply.github.com')
    # two runs can look things up at the same time: what the other one saved is kept too
    git('fetch', '-q', ok=False)
    for f in ('apple.json', 'spotify.json', 'youtube.json'):
        ours, r = read(f), git('show', '@{u}:./' + f, ok=False)
        if ours and r.returncode == 0:
            try:
                theirs = json.loads(r.stdout)
            except ValueError:
                continue
            for k, v in theirs.items():
                if isinstance(v, dict) and isinstance(ours.get(k), dict):
                    ours[k] = {**v, **ours[k]}
            write(f, ours)
    for f in ('new.json', 'whole.json', 'links.json', 'apple.json', 'spotify.json', 'youtube.json', 'hooks.json', 'facts.json', 'faces.json', EXCEL):
        if (HERE / f).exists():
            git('add', '--', f)
    if git('diff', '--cached', '--quiet', ok=False).returncode == 0:
        return print('Nothing new to save')
    git('commit', '-m', message)
    for k in range(4):
        if git('push', ok=False).returncode == 0:
            return print('Saved: ' + message)
        time.sleep(QUICK * 3 * (k + 1))
        r = git('pull', '--rebase', '-X', 'theirs', ok=False)
        if r.returncode:
            git('rebase', '--abort', ok=False)
            print(r.stderr)
    sys.exit('Could not save. The next run will try again.')


if __name__ == '__main__':
    todo = sys.argv[1] if len(sys.argv) > 1 else ''
    if todo == 'save':
        save(sys.argv[2] if len(sys.argv) > 2 else 'Jukebox updated')
    elif todo == 'new':
        # each part on its own: one that stumbles does not stop the others
        bad = None
        for part in (new_songs, whole, facts, faces):
            try:
                part()
            except Exception as x:
                bad = bad or x
                print('%s: %s' % (part.__name__, x), flush=True)
        if bad:
            raise bad
    elif todo in ('whole', 'excel', 'links', 'apple', 'spotify', 'tube', 'hooks', 'facts', 'faces'):
        {'facts': facts, 'faces': faces, 'whole': whole, 'hooks': hooks, 'excel': excel, 'links': links, 'apple': apple, 'spotify': spotify, 'tube': tube}[todo]()
    else:
        sys.exit(__doc__)
