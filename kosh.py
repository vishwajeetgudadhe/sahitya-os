"""Builds Sahitya OS's dictionaries for meaning-on-tap (the kosh/ folder).
Run it from GitHub: Actions -> Build dictionaries -> Run workflow. It takes about half an hour.

1) Hindi and Marathi WordNet (IndoWordNet, CFILT, IIT Bombay; the data file that the pyiwn package
   downloads): meanings in Hindi and in Marathi, with an example and synonyms.
     kosh/hw/<a>-<b>.json  word -> synset numbers      kosh/hs/<n>.json  number -> [part of speech, meaning, example, synonyms]
     kosh/mw/..., kosh/ms/...   the same for Marathi
2) John T. Platts, A Dictionary of Urdu, Classical Hindi, and English (1884, public domain), from the typed
   text at DSAL (Digital South Asia Library, University of Chicago), read page by page, slowly.
     kosh/pl/<xy>.json  consonant skeleton -> [[urdu, devanagari, roman, entry], ...]
     kosh/pu/<n>.json   urdu spelling -> skeletons
3) kosh/meta.json: what was built, and when.

The log shows what it reads, so that anything that goes wrong can be fixed. Running it again is safe.
Personal, non-commercial use, with credit to the sources (shown in the app)."""
import html, io, json, os, re, sys, tarfile, time, unicodedata, urllib.parse, urllib.request

OUT = 'kosh'
UA = {'User-Agent': 'Sahitya OS dictionary builder (personal use, about one request a second)'}
ONLY = os.environ.get('KOSH_ONLY', '').strip().lower()   # '', 'wordnet', 'english' or 'platts'


def get(url, binary=False, tries=3, timeout=90):
    err = None
    for k in range(tries):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
            return raw if binary else raw.decode('utf-8', 'replace')
        except Exception as e:
            err = e; time.sleep(3 + 6 * k)
    raise err


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


# ---------- shared with the app (src/39-reader.js: shardKey, dvUnits, dvRoman, skel): keep in step ----------
def shard_key(w):
    return '%d-%d' % (ord(w[0]), ord(w[1]) if len(w) > 1 else 0)


NUK = '़'
DVC = {'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n', 'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n',
       'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n', 'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'ळ': 'l', 'व': 'v',
       'श': 'sh', 'ष': 'sh', 'स': 's', 'ह': 'h', 'क' + NUK: 'q', 'ख' + NUK: 'kh', 'ग' + NUK: 'gh', 'ज' + NUK: 'z', 'ड' + NUK: 'r', 'ढ' + NUK: 'rh', 'फ' + NUK: 'f',
       'य' + NUK: 'y', 'र' + NUK: 'r', 'ळ' + NUK: 'l', 'न' + NUK: 'n'}
DVV = {'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ii', 'उ': 'u', 'ऊ': 'uu', 'ऋ': 'ri', 'ॠ': 'ri', 'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au', 'ऍ': 'e', 'ऑ': 'o',
       'ा': 'aa', 'ि': 'i', 'ी': 'ii', 'ु': 'u', 'ू': 'uu', 'ृ': 'ri', 'ॄ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ॅ': 'e', 'ॉ': 'o'}


def dv_units(w):
    a = list(unicodedata.normalize('NFD', w).replace('‌', '').replace('‍', ''))
    out, i = [], 0
    while i < len(a):
        ch = a[i]
        if i + 1 < len(a) and a[i + 1] == NUK and (ch + NUK) in DVC:
            out.append((DVC[ch + NUK], 'c')); i += 2; continue
        if ch in DVC: out.append((DVC[ch], 'c'))
        elif ch in DVV: out.append((DVV[ch], 'v'))
        elif ch in ('ं', 'ँ'): out.append(('n', 'n'))
        elif ch == 'ः': out.append(('h', 'c'))
        elif ch == '्': out.append(('', 'x'))
        i += 1
    return out


def dv_roman(w):
    u, syl, i = dv_units(w), [], 0
    while i < len(u):
        r, k = u[i]
        if k == 'c':
            nx = u[i + 1] if i + 1 < len(u) else None
            if nx and nx[1] == 'v': syl.append({'c': r, 'v': nx[0], 'sch': False}); i += 1
            elif nx and nx[1] == 'x': syl.append({'c': r, 'v': '', 'sch': False}); i += 1
            else: syl.append({'c': r, 'v': 'a', 'sch': True})
        elif k == 'v': syl.append({'c': '', 'v': r, 'sch': False})
        elif k == 'n' and syl: syl[-1]['n'] = syl[-1].get('n', '') + 'n'
        i += 1
    if len(syl) > 1 and syl[-1]['sch'] and not syl[-1].get('n'): syl[-1]['v'] = ''
    for i in range(len(syl) - 2, 0, -1):
        s, p, n = syl[i], syl[i - 1], syl[i + 1]
        if s['sch'] and not s.get('n') and s['v'] and p['v'] and n['c'] and n['v']: s['v'] = ''
    return ''.join(s['c'] + s['v'] + s.get('n', '') for s in syl)


def strip_marks(s):
    return ''.join(c for c in unicodedata.normalize('NFD', str(s)) if not ('̀' <= c <= 'ͯ'))


def skel(t):
    s = re.sub(r'[^a-z]', '', strip_marks(t).lower())
    s = s.replace('chh', 'c')
    s = re.sub(r'([kgcjtdpbsrz])h', r'\1', s)
    s = re.sub(r'[qx]', 'k', s).replace('z', 'j').replace('f', 'p').replace('w', 'v')
    s = re.sub(r'[aeiou]', '', s)
    s = re.sub(r'[nm](?=[^nm])', '', s)
    return re.sub(r'(.)\1+', r'\1', s)


AR_MARKS = re.compile('[ً-ٰٟـ]')
def ur_norm(s):
    return AR_MARKS.sub('', s).strip()


# ---------------------------------------------------------------- 1) WordNet ----------------------------------------------------------------
IWN_URLS = ['https://dl.dropboxusercontent.com/s/t29eqq19nt5eygs/iwn_data.tar.gz', 'https://www.dropbox.com/s/t29eqq19nt5eygs/iwn_data.tar.gz?raw=1', 'https://www.dropbox.com/s/t29eqq19nt5eygs/iwn_data.tar.gz?dl=1']
POS = {'hindi': {'NOUN': 'संज्ञा', 'VERB': 'क्रिया', 'ADJECTIVE': 'विशेषण', 'ADVERB': 'क्रिया-विशेषण'},
       'marathi': {'NOUN': 'नाम', 'VERB': 'क्रियापद', 'ADJECTIVE': 'विशेषण', 'ADVERB': 'क्रियाविशेषण'}}
LINE = re.compile(r'^([0-9]+)\t(.+?)\t(.*)\t([A-Za-z_]+)\s*$')


def wn_parse(text, lang):
    """one synset per line: id <tab> word1,word2 <tab> gloss:"example" / "example" <tab> POS"""
    syn, idx, bad = {}, {}, 0
    for line in text.splitlines():
        if not line.strip() or 'null' in line.split('\t')[:2]: continue
        m = LINE.match(line.strip('\r'))
        if not m: bad += 1; continue
        sid, words, ge, pos = int(m.group(1)), m.group(2), m.group(3), m.group(4).upper()
        ws = []
        for w in words.split(','):
            w = unicodedata.normalize('NFC', w.replace('_', ' ').strip())
            if w and w not in ws and len(w) < 60: ws.append(w)
        if not ws: continue
        k = ge.find(':"')
        gloss, ex = (ge[:k], ge[k + 1:]) if k >= 0 else (ge, '')
        ex = ' / '.join(x.strip().strip('"').strip() for x in ex.split('/') if x.strip().strip('"').strip())[:300]
        gloss = re.sub(r'\s+', ' ', gloss).strip().strip('"')[:400]
        syn[sid] = [POS[lang].get(pos, ''), gloss, ex, ', '.join(ws[:10])]
        for w in ws: idx.setdefault(w, []).append(sid)
    return syn, idx, bad


def wn_write(prefix, syn, idx):
    for d in (prefix + 'w', prefix + 's'):
        p = os.path.join(OUT, d)
        if os.path.isdir(p):
            for f in os.listdir(p): os.remove(os.path.join(p, f))
    sh = {}
    for w, ids in idx.items(): sh.setdefault(shard_key(w), {})[w] = ids[:12]
    for k, v in sh.items(): dump(os.path.join(OUT, prefix + 'w', k + '.json'), v)
    ss = {}
    for sid, v in syn.items(): ss.setdefault(sid // 100, {})[str(sid)] = v
    for k, v in ss.items(): dump(os.path.join(OUT, prefix + 's', '%d.json' % k), v)
    return len(sh), len(ss)


def wordnet(meta):
    print('--- WordNet: downloading the IndoWordNet data (about 31 MB)', flush=True)
    tf = None
    for url in IWN_URLS:
        try:
            raw = get(url, binary=True, timeout=300)
            print(url, 'downloaded', len(raw), 'bytes', flush=True)
            tf = tarfile.open(fileobj=io.BytesIO(raw), mode='r:*'); break
        except Exception as e:
            print('  not usable:', str(e)[:200])
    if tf is None:
        print('WordNet could not be downloaded; Platts still works.'); return False
    names = tf.getnames()
    ok = True
    for lang, prefix in (('hindi', 'h'), ('marathi', 'm')):
        name = next((n for n in names if n.endswith('synsets/all.' + lang)), None)
        if not name:
            print('no synsets/all.%s in the archive; it holds:' % lang, [n for n in names if 'synsets' in n][:30]); ok = False; continue
        text = tf.extractfile(name).read().decode('utf-8', 'replace')
        syn, idx, bad = wn_parse(text, lang)
        print('%s: %d synsets, %d words, %d lines not read' % (lang, len(syn), len(idx), bad), flush=True)
        if len(syn) < 1000:
            print('too few; first lines:', text[:800]); ok = False; continue
        nw, ns = wn_write(prefix, syn, idx)
        meta[prefix + 'w'] = len(idx); meta[prefix + 's'] = len(syn)
        for w in (['पानी', 'आँख', 'किताब', 'समझना'] if lang == 'hindi' else ['पाणी', 'घर', 'डोळा', 'वारा']):
            ids = idx.get(w, [])
            print('  ', w, '=>', [syn[i][1][:60] for i in ids[:2]])
    meta['wn_source'] = 'IndoWordNet (Hindi and Marathi WordNet), CFILT, IIT Bombay'
    return ok


# ---------------------------------------------------------------- 2) Platts ----------------------------------------------------------------
BASE = 'https://dsal.uchicago.edu/cgi-bin/app/platts_query.py'
PAGE_URLS = [BASE + '?page=%d', BASE + '?page=%d&searchhws=yes']
SEARCH_URL = BASE + '?qs=%s&searchhws=yes&matchtype=default'
AR = '؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿'
DEV = 'ऀ-ॿ'
ARUN = re.compile('[%s][%s‌ ]*[%s]|[%s]' % (AR, AR, AR, AR))
DVRUN = re.compile('[%s][%s‌‍]*' % (DEV, DEV))
ROM = re.compile(r"[A-Za-zÀ-ɏḀ-ỿ][A-Za-zÀ-ɏḀ-ỿ̀-ͯ'ʻʼ\-]*")
BLOCK = re.compile(r"<div class=['\"](?:hw_result|container mb-3[^'\"]*)['\"][^>]*>", re.I)
GENERIC = re.compile(r'<div\b[^>]*>|</div>|<p\b[^>]*>|</p>|<hr\b[^>]*>|<li\b[^>]*>|<tr\b[^>]*>|<br\s*/?>\s*(?:<br\s*/?>\s*)+', re.I)
STOP = re.compile(r'(Previous Page|Next Page|Digital Dictionaries|Copyright|University of Chicago|Search options|Look up a word|No results for search term)', re.I)
ORIGIN = re.compile(r'^(?:(?:A|P|H|S|T|E|Prk|Pa|Ar|Pers|Hind|Skt|Turk|Port|Eng|Fr|D|M)\.?\s+|&c\.?\s+)+')


def clean(s):
    s = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', s)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


def fields(head_html, hint, body):
    """-> (urdu, devanagari, roman, text) or None"""
    head = clean(head_html) if head_html else ''
    hint = re.split(r'\bfrom\b', hint or '')[0]
    st = STOP.search(body)
    if st and st.start() > 20: body = body[:st.start()]
    body = re.sub(r'\(p\. ?\d+\)\s*$', '', body.strip())
    lead = ORIGIN.sub('', body)[:160]
    m = ARUN.search(head) or ARUN.search(hint) or ARUN.search(lead[:60])
    if not m: return None
    urdu = ur_norm(m.group(0))
    pre = lead.split('[')[0][:90]
    d = DVRUN.search(head) or DVRUN.search(hint) or DVRUN.search(pre)
    deva = d.group(0) if d else ''
    roman = re.sub(r'\s+', ' ', DVRUN.sub(' ', ARUN.sub(' ', hint))).strip(' ,;:.')
    if not roman:
        r = ROM.search(DVRUN.sub(' ', ARUN.sub(' ', pre)))
        roman = r.group(0) if r else ''
        if roman in ('s', 'adj', 'v', 'A', 'P', 'H', 'S'): roman = ''
    text = body[:4000]
    if not roman and not deva: return None
    return urdu, deva, roman, text


def entries(page, lead=None):
    page = re.sub(r'(?is)<(script|style|head|nav|form)\b.*?</\1>', ' ', page)
    out = []
    if '<hw>' in page:
        for m in re.finditer(r'<span class=["\']new_p["\']>(.*?)</span>\s*</div>', page, re.S):
            raw = m.group(1)
            h = re.search(r'<hw>(.*?)</hw>', raw, re.S)
            if not h: continue
            pa = re.search(r'<pa>(.*?)</pa>', h.group(1), re.S)
            ro = re.search(r'<i>(.*?)</i>', h.group(1), re.S)
            body = clean(raw)
            dv = DVRUN.search(clean(h.group(1))) or DVRUN.search(body.split('[')[0][:90])
            if pa: out.append([ur_norm(clean(pa.group(1))), dv.group(0) if dv else '', clean(ro.group(1)) if ro else '', body[:4000]])
        if out: return out
    chunks = BLOCK.split(page)
    if len(chunks) > 1:
        for blk in chunks[1:]:
            hm = re.search(r'(?:\d+\)\s*)?<a\b[^>]*>(.*?)</a>[ \t]*([^\n<(]*)', blk, re.S)
            gm = re.search(r"<blockquote\b[^>]*>(.*?)</blockquote>|<div class=['\"]px-4['\"][^>]*>(.*)", blk, re.S)
            body = clean((gm.group(1) or gm.group(2)) if gm else (blk[hm.end():] if hm else blk))
            f = fields(hm.group(1) if hm else '', clean(hm.group(2)) if hm else '', body)
            if f: out.append(list(f))
        return out
    for blk in GENERIC.split(page):
        txt = clean(blk)
        if not txt or STOP.search(txt) and len(txt) < 200: continue
        lead_txt = ORIGIN.sub('', txt)
        f = fields('', '', txt) if ARUN.match(lead_txt[:3]) or re.match(r'^\d+\)\s*[%s]' % AR, txt) else None
        if f: out.append(list(f))
        elif out and len(out[-1][3]) < 4000: out[-1][3] = (out[-1][3] + ' ' + txt)[:4000]
        elif not out and lead is not None: lead.append(txt)
    return out


def show(label, page, ents):
    body = re.sub(r'(?is)<(script|style|head)\b.*?</\1>', ' ', page)
    body = re.sub(r'\s+', ' ', body)
    i = body.find('<body'); body = body[i:] if i >= 0 else body
    print('---', label, '| entries read:', len(ents))
    print('raw page (start):', body[:3000])
    for e in ents[:6]: print('   ', e[0], '|', e[1], '|', e[2], '=>', e[3][:160])
    sys.stdout.flush()


PL = {}
def keep(ents):
    """the same spelling twice (homographs) stays as one entry, the texts joined by ‖"""
    n = 0
    for u, d, r, t in ents:
        k = (u, r)
        if k not in PL: PL[k] = [u, d, r, t]; n += 1
        elif t and t not in PL[k][3] and PL[k][3] not in t: PL[k][3] = (PL[k][3] + ' ‖ ' + t)[:6000]
        elif len(t) > len(PL[k][3]): PL[k][3] = t
        if d and not PL[k][1]: PL[k][1] = d
    return n


def pl_write(ents):
    """files Platts entries by consonant skeleton (of the roman and of the Devanagari), and an Urdu-spelling index"""
    for d in ('pl', 'pu'):
        p = os.path.join(OUT, d)
        if os.path.isdir(p):
            for f in os.listdir(p): os.remove(os.path.join(p, f))
    by, ub = {}, {}
    for u, d, r, t in ents:
        keys = set()
        for part in re.split(r'[,;/]| or ', r):
            k = skel(part)
            if k: keys.add(k)
        for dv in (d.split() if d else []):
            k = skel(dv_roman(dv))
            if k: keys.add(k)
        if not keys: keys.add('')
        for k in keys:
            by.setdefault((k + '__')[:2], {}).setdefault(k, []).append([u, d, r, t])
            if u: ub.setdefault(str(ord(u[0])), {}).setdefault(u, [])
            if u and k not in ub[str(ord(u[0]))][u]: ub[str(ord(u[0]))][u].append(k)
    for f, v in by.items(): dump(os.path.join(OUT, 'pl', f + '.json'), v)
    for f, v in ub.items(): dump(os.path.join(OUT, 'pu', f + '.json'), v)
    return len(by) + len(ub)


def platts(meta):
    mode = None
    for url in PAGE_URLS:
        try:
            t = get(url % 50); e = entries(t); show('probe ' + (url % 50), t, e)
            if len(e) >= 5 and sum(1 for x in e if re.search(r'[a-z]{3}', x[3])) >= 3:
                mode = url; break
        except Exception as ex:
            print('probe failed', url % 50, ex)
        time.sleep(1)
    if mode:
        print('Reading page by page:', mode, flush=True)
        empty, p = 0, 1
        while p <= 1400 and empty < 12:
            try:
                e = entries(get(mode % p)); keep(e)
                empty = empty + 1 if not e else 0
            except Exception as ex:
                print('skip page', p, ex); empty += 1
            if p % 50 == 0: print('page', p, 'entries so far:', len(PL), flush=True)
            p += 1; time.sleep(1)
    if not mode or len(PL) < 20000:
        seeds = [a + b for a in 'abcdefghijklmnoprstuvwyz' for b in 'aeiou' + 'bcdfghjklmnprstvwyz']
        print('Searching by first letters,', len(seeds), 'searches', flush=True)
        first = True
        for k, q in enumerate(seeds):
            try:
                t = get(SEARCH_URL % urllib.parse.quote(q)); e = entries(t)
                if first: show('search ' + q, t, e); first = False
                keep(e)
            except Exception as ex:
                print('skip', q, ex)
            if k % 50 == 0: print(k, '/', len(seeds), 'entries so far:', len(PL), flush=True)
            time.sleep(1)
    if len(PL) < 1000:
        print('Only %d Platts entries came back. Copy the lines above (from the first "---") and send them to Claude.' % len(PL))
        return False
    nf = pl_write(PL.values())
    meta['pl'] = len(PL)
    meta['pl_source'] = 'John T. Platts, A Dictionary of Urdu, Classical Hindi, and English (1884), typed text via DSAL, University of Chicago'
    print('Platts entries:', len(PL), 'files:', nf)
    for w in ['पानी', 'किताब', 'आँख', 'दिल', 'इश्क़']:
        k = skel(dv_roman(w)); f = os.path.join(OUT, 'pl', (k + '__')[:2] + '.json')
        hits = (json.load(open(f, encoding='utf-8')).get(k, []) if os.path.exists(f) else [])[:2]
        print('  ', w, k, '=>', [(e[2], e[3][:80]) for e in hits])
    return True


EN_POS = {'n': 'noun', 'v': 'verb', 'a': 'adjective', 's': 'adjective', 'r': 'adverb'}
def english(meta):
    """Princeton WordNet 3.0 (free licence, notice kept in kosh/ew/LICENSE.txt): English meanings on tap, from this site."""
    print('--- English WordNet: downloading (about 11 MB)', flush=True)
    try: raw = get('https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip', binary=True, timeout=300)
    except Exception as e: print('English WordNet could not be downloaded:', str(e)[:200]); return False
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(raw)); rd = lambda n: z.read('wordnet/' + n).decode('utf-8', 'replace')
    syn, off2sid, sid = {}, {}, 0
    for pf in ('noun', 'verb', 'adj', 'adv'):
        for line in rd('data.' + pf).splitlines():
            if not line or line.startswith('  '): continue
            head, _, gl = line.partition(' | ')
            t = head.split(); off, ss = t[0], t[2]; n = int(t[3], 16)
            words = [t[4 + 2 * i].replace('_', ' ') for i in range(n)]
            words = [re.sub(r'\([a-z]+\)$', '', w) for w in words]
            exs = re.findall(r'"([^"]+)"', gl); g = re.sub(r';?\s*"[^"]*"', '', gl).strip().rstrip(';').strip()
            sid += 1; off2sid[(pf, off)] = sid
            syn[sid] = [EN_POS.get(ss, ''), g[:400], ' / '.join(exs[:2])[:300], ', '.join(dict.fromkeys(words))[:200]]
    idx, byp = {}, {}
    for pf in ('noun', 'verb', 'adj', 'adv'):   # sense order = how common each meaning is
        for line in rd('index.' + pf).splitlines():
            if not line or line.startswith('  '): continue
            t = line.split(); lemma = t[0].replace('_', ' '); cnt = int(t[2]); offs = t[-cnt:]
            ids = [off2sid[(pf, o)] for o in offs if (pf, o) in off2sid]
            idx.setdefault(lemma, []).extend(ids); byp.setdefault(pf, {})[lemma] = ids
    for pf in ('noun', 'verb', 'adj', 'adv'):   # irregular forms: went → go, mice → mouse
        for line in rd(pf + '.exc').splitlines():
            t = line.split()
            if len(t) >= 2:
                for b in t[1:]:
                    for i in byp.get(pf, {}).get(b.replace('_', ' '), []):
                        if i not in idx.setdefault(t[0].replace('_', ' '), []): idx[t[0].replace('_', ' ')].append(i)
    nw, ns = wn_write('e', syn, idx)
    os.makedirs(os.path.join(OUT, 'ew'), exist_ok=True)
    open(os.path.join(OUT, 'ew', 'LICENSE.txt'), 'w', encoding='utf-8').write(rd('LICENSE'))
    meta['ew'] = len(idx); meta['es'] = len(syn); meta['en_source'] = 'Princeton WordNet 3.0'
    print('English: %d meanings, %d words, %d + %d files' % (len(syn), len(idx), nw, ns), flush=True)
    for w in ['luminous', 'went', 'reticent', 'mice']: print('  ', w, '=>', [syn[i][1][:60] for i in idx.get(w, [])[:2]])
    return len(syn) > 100000

if __name__ == '__main__':
    meta = {}
    try: meta = json.load(open(os.path.join(OUT, 'meta.json'), encoding='utf-8'))
    except Exception: pass
    ok = True
    if ONLY in ('', 'wordnet'): ok = wordnet(meta) and ok
    if ONLY in ('', 'english') or not meta.get('ew'): ok = english(meta) and ok
    if ONLY == 'platts' or (ONLY == '' and (meta.get('pl') or 0) < 60000): ok = platts(meta) and ok
    meta['built'] = time.strftime('%Y-%m-%d')
    dump(os.path.join(OUT, 'meta.json'), meta)
    print('meta:', meta)
    sys.exit(0 if ok else 1)