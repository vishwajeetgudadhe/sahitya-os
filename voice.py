#!/usr/bin/env python3
"""Sahitya OS · reading voices made on GitHub, once, kept for good (AI4Bharat Indic-TTS).

A phone makes this voice more slowly than it is spoken, so the app asks GitHub to make it instead. When an article
is opened, the app sends its text here (a 'voice' repository_dispatch); this script speaks it with the same
AI4Bharat FastPitch + HiFi-GAN voices the app used (tts/<lang>/*.onnx), sentence by sentence, joins it into one
MP3 and puts it on the 'voice' branch:  a/<id>.mp3  and  a/<id>.json (when each paragraph starts, for the
paragraph highlight and ⏮ ⏭). The app then plays it at once, any time, at any speed, offline once fetched.
The daily run also voices the next days' passages of the day and the Poetry Foundation poem, and keeps the
branch within its size.

  python3 voice.py --out DIR [--req request.json] [--daily] [--keep-mb 600]"""
import os, sys, json, gzip, base64, time, re, subprocess, argparse, datetime, html as H
import numpy as np, onnxruntime as ort

TTS = 'tts'; SR = 22050
DIGW = {'mr': 'शून्य एक दोन तीन चार पाच सहा सात आठ नऊ'.split(), 'hi': 'शून्य एक दो तीन चार पाँच छह सात आठ नौ'.split(), 'en': 'zero one two three four five six seven eight nine'.split()}
def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)

# ---- the app's own text steps, line for line (48-reader.js ttsClean / ttsIds / ttsSplit) ----
def clean(s, L):
    s = str(s).lower(); s = re.sub(r'[०-९]', lambda m: str(ord(m.group()) - 0x966), s)
    s = re.sub(r'\d', lambda m: ' ' + DIGW[L][int(m.group())] + ' ', s)
    s = s.replace(';', ',').replace(':', ','); s = re.sub(r'[-–—]', ' ', s); s = re.sub(r'[<>()\[\]"“”«»]+', '', s); s = s.replace('&', ' and ' if L == 'en' else ' व ')
    return re.sub(r'\s+', ' ', s).strip()
def split(t):
    out = []
    for s0 in re.split(r'(?<=[।॥.?!])\s+|\n+', str(t)):
        s = s0.strip()
        while len(s) > 220:
            k = s.rfind(',', 0, 221)
            if k < 60: k = s.rfind(' ', 0, 221)
            if k < 60: k = 220
            out.append(s[:k + 1].strip()); s = s[k + 1:].strip()
        if s: out.append(s)
    return out
class Voice:
    def __init__(self, L):
        tj = json.load(open(f'{TTS}/{L}/fastpitch-{L}.tokens.json', encoding='utf-8'))
        seq = tj if isinstance(tj, list) else sorted(tj, key=lambda a: tj[a])
        self.map = {}
        for k, s in enumerate(seq):
            if isinstance(s, str) and s and not s.startswith('<') and s not in self.map: self.map[s] = k
        self.max = max(map(len, self.map)); self.L = L
        o = ort.SessionOptions(); o.intra_op_num_threads = os.cpu_count() or 2
        self.fp = ort.InferenceSession(f'{TTS}/{L}/fastpitch-{L}.onnx', o, providers=['CPUExecutionProvider'])
        self.hg = ort.InferenceSession(f'{TTS}/{L}/hifigan-{L}.onnx', o, providers=['CPUExecutionProvider'])
    def ids(self, s):
        out = []; i = 0
        while i < len(s):
            for n in range(min(self.max, len(s) - i), 0, -1):
                k = self.map.get(s[i:i + n])
                if k is not None: out.append(k); i += n; break
            else: i += 1
        return out
    def feed(self, sess, main):
        f = {}
        for k, x in enumerate(sess.get_inputs()):
            if k == 0: f[x.name] = main
            elif re.search(r'pace|speed|length', x.name, re.I): f[x.name] = np.array([1], np.float32)
            else: f[x.name] = np.array([0], np.int64)
        return f
    def say(self, s):
        ids = self.ids(clean(s, self.L))
        if not ids: return np.zeros(0, np.float32)
        a = self.fp.run(None, self.feed(self.fp, np.array([ids], np.int64)))[0]
        return np.asarray(self.hg.run(None, self.feed(self.hg, a))[0], np.float32).reshape(-1)
VOICES = {}
def voice(L):
    if L not in VOICES: log('loading the', L, 'voice'); VOICES[L] = Voice(L)
    return VOICES[L]

def speak(item, out):
    """item: {id, lang, title, blocks:[text]} → out/a/<id>.mp3 + .json"""
    L = item['lang'] if item.get('lang') in ('hi', 'mr', 'en') else 'hi'
    v = voice(L); pcm = []; starts = []; t = 0.0; t0 = time.time()
    gap_s, gap_b = np.zeros(int(SR * 0.22), np.float32), np.zeros(int(SR * 0.45), np.float32)
    for b in item['blocks']:
        starts.append(round(t, 2))
        for s in split(b):
            w = v.say(s)
            if w.size: pcm += [w, gap_s]; t += (w.size + gap_s.size) / SR
        pcm.append(gap_b); t += gap_b.size / SR
    if not pcm or t < 0.5: log('nothing to say in', item['id']); return None
    x = np.concatenate(pcm); x = x / max(1e-6, float(np.abs(x).max())) * 0.89
    os.makedirs(f'{out}/a', exist_ok=True)
    mp3 = f"{out}/a/{item['id']}.mp3"
    p = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', '-c:a', 'libmp3lame', '-b:a', '40k', mp3], input=(x * 32767).astype('<i2').tobytes())
    if p.returncode: raise SystemExit('ffmpeg failed')
    meta = {'id': item['id'], 'title': item.get('title', ''), 'lang': L, 'dur': round(t, 1), 'b': starts, 'made': datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).strftime('%Y-%m-%dT%H:%MZ'), 'v': 'AI4Bharat Indic-TTS'}
    json.dump(meta, open(f"{out}/a/{item['id']}.json", 'w', encoding='utf-8'), ensure_ascii=False)
    log(f"{item['id']} · {L} · {t / 60:.1f} min of speech in {time.time() - t0:.0f} s · {os.path.getsize(mp3) // 1024} KB")
    return meta

def from_request(path):
    r = json.load(open(path, encoding='utf-8'))
    if 'z' in r: r.update(json.loads(gzip.decompress(base64.b64decode(r.pop('z'))).decode('utf-8')))
    r['id'] = re.sub(r'[^\w-]', '', str(r.get('id', '')))[:40]
    r['blocks'] = [re.sub(r'\s+', ' ', str(b)).strip() for b in r.get('blocks', []) if str(b).strip()][:600]
    return r if r['id'] and r['blocks'] else None

def hashid(u):   # the app's own id for a link (feeds.py fid)
    x = 0x811c9dc5
    for ch in u: x = ((x ^ ord(ch)) * 0x01000193) & 0xffffffff
    d, o = '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while True:
        o = d[x % 36] + o; x //= 36
        if not x: return o
def text_blocks(h):
    h = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', h or '')
    parts = re.split(r'(?i)</p>|<br\s*/?>|</h\d>|</li>|\n\s*\n', h)
    return [x for x in (re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', p))).strip() for p in parts) if len(x) > 1]
def daily_items():
    """the next three days' passages of the day, and today's Poetry Foundation poem: already voiced each morning"""
    items = []; ist = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5, minutes=30)
    try:
        P = json.load(open('passages.json', encoding='utf-8')); L = P['list']; start = datetime.date.fromisoformat(P.get('start', '2026-12-16'))
        for k in range(3):
            day = ist.date() + datetime.timedelta(days=k); p = L[((day - start).days % len(L) + len(L)) % len(L)]
            u = p['u']; blocks = [x for x in re.split(r'\n\n+', p['p'])] + [f"{p['a']}, {p['t']}."]
            items.append({'id': 'q' + hashid(u + '#' + p['p'][:40]), 'lang': 'en', 'title': f"{p['a']} — {p['t']}", 'blocks': [b.replace('\n', ' ') for b in blocks]})
    except Exception as e: log('passages:', e)
    try:
        pk = json.load(open('picks.json', encoding='utf-8')); po = pk.get('poetry') or {}
        if po.get('url') and po.get('html'): items.append({'id': 'z' + hashid(po['url']), 'lang': 'en', 'title': po.get('title', ''), 'blocks': [po.get('title', '') + (', by ' + po['author'] if po.get('author') else '') + '.'] + text_blocks(po['html'])})
    except Exception as e: log('poem:', e)
    return items

def prune(out, keep_mb):
    def made(f):   # oldest first, by when it was made (a fresh clone gives every file the same time)
        try: return json.load(open(f'{out}/a/{f[:-4]}.json', encoding='utf-8'))['made']
        except Exception: return ''
    fs = sorted((made(f), f) for f in os.listdir(f'{out}/a') if f.endswith('.mp3')) if os.path.isdir(f'{out}/a') else []
    tot = sum(os.path.getsize(f'{out}/a/{f}') for _, f in fs)
    while fs and tot > keep_mb * 1048576:
        _, f = fs.pop(0); tot -= os.path.getsize(f'{out}/a/{f}'); os.remove(f'{out}/a/{f}')
        j = f'{out}/a/{f[:-4]}.json'
        if os.path.exists(j): os.remove(j)
        log('made room: removed', f)
def write_index(out):
    idx = {}
    for f in sorted(os.listdir(f'{out}/a')) if os.path.isdir(f'{out}/a') else []:
        if f.endswith('.json'):
            try: m = json.load(open(f'{out}/a/{f}', encoding='utf-8')); idx[m['id']] = {'dur': m['dur'], 'lang': m['lang'], 'made': m['made']}
            except Exception: pass
    json.dump(idx, open(f'{out}/index.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log(len(idx), 'voiced pieces on the branch')

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); ap.add_argument('--req'); ap.add_argument('--daily', action='store_true'); ap.add_argument('--keep-mb', type=int, default=600)
    a = ap.parse_args(); todo = []
    if a.req:
        r = from_request(a.req)
        if r: todo.append(r)
    if a.daily: todo += daily_items()
    for it in todo:
        if os.path.exists(f"{a.out}/a/{it['id']}.mp3") and not it.get('again'): log('already voiced:', it['id']); continue
        try: speak(it, a.out)
        except Exception as e: log('could not voice', it['id'], e)
    prune(a.out, a.keep_mb); write_index(a.out)
