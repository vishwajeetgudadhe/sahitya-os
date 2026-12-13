#!/usr/bin/env python3
"""Make the AI4Bharat Indic-TTS voices runnable in a phone browser.

The ONNX voices published by EchoBharat (AI4Bharat FastPitch + HiFi-GAN, int8) use ConvInteger and MatMulInteger,
which onnxruntime-web does not implement ("Could not find an implementation for ConvInteger"). This rewrites each
such node into ordinary operations the browser engine has (Cast, Sub, Conv / MatMul), computing the same integer
sums, while the weights stay stored as int8, so the files stay small. Each rewritten model is checked against the
original with onnxruntime before it is kept.

Writes tts/<lang>/fastpitch-<lang>.onnx, hifigan-<lang>.onnx, fastpitch-<lang>.tokens.json and tts/meta.json.
Run by .github/workflows/tts.yml; locally: python3 tts_convert.py [lang ...]"""
import os, sys, json, time, urllib.request
import numpy as np, onnx
from onnx import helper as h, TensorProto as P

BASE = 'https://huggingface.co/RaunakSaha/echobharat-models/resolve/main/'
LANGS = sys.argv[1:] or ['hi', 'mr', 'en']
OUT = 'tts'
def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)

def fetch(path, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 1000: return dst
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    for i in range(4):
        try:
            req = urllib.request.Request(BASE + path, headers={'User-Agent': 'sahitya-os-tts/1'})
            with urllib.request.urlopen(req, timeout=300) as r, open(dst + '.part', 'wb') as f:
                while True:
                    b = r.read(1 << 20)
                    if not b: break
                    f.write(b)
            os.replace(dst + '.part', dst); return dst
        except Exception as e:
            log('retry', path, e); time.sleep(5 * (i + 1))
    sys.exit('Could not download ' + path + '. Nothing was changed.')

def rewrite(model):
    """ConvInteger(x, w, xz, wz) → Cast(int32) of Conv(float(x) - float(xz), float(w) - float(wz)); same for MatMulInteger."""
    g = model.graph; out = []; n = 0
    def f32(name, tag):
        c = name + '__f' + tag; out.append(h.make_node('Cast', [name], [c], to=P.FLOAT)); return c
    def centred(x, z, tag):
        xf = f32(x, tag)
        if not z: return xf
        zf = f32(z, tag + 'z'); s = xf + '_c'; out.append(h.make_node('Sub', [xf, zf], [s])); return s
    for node in g.node:
        if node.op_type in ('ConvInteger', 'MatMulInteger'):
            ins = list(node.input) + [''] * (4 - len(node.input))
            tag = '_%d' % n; n += 1
            a = centred(ins[0], ins[2], 'a' + tag); b = centred(ins[1], ins[3], 'b' + tag)
            y = node.output[0] + '__f32'
            if node.op_type == 'ConvInteger':
                attrs = {a_.name: h.get_attribute_value(a_) for a_ in node.attribute}
                out.append(h.make_node('Conv', [a, b], [y], name=(node.name or 'conv') + '_float' + tag, **attrs))
            else:
                out.append(h.make_node('MatMul', [a, b], [y], name=(node.name or 'mm') + '_float' + tag))
            out.append(h.make_node('Cast', [y], [node.output[0]], to=P.INT32))
        else:
            out.append(node)
    del g.node[:]; g.node.extend(out)
    # the opset must have Conv/MatMul on float and Cast; any opset ≥ 10 does
    return model, n

def check(orig, new, kind, lang, ids):
    import onnxruntime as ort
    so = ort.SessionOptions(); so.log_severity_level = 3
    a = ort.InferenceSession(orig, so, providers=['CPUExecutionProvider']); b = ort.InferenceSession(new, so, providers=['CPUExecutionProvider'])
    def feed(s, main):
        f = {}
        for k, i in enumerate(s.get_inputs()):
            if k == 0: f[i.name] = main
            elif any(x in i.name.lower() for x in ('pace', 'speed', 'length')): f[i.name] = np.array([1.0], dtype=np.float32)
            else: f[i.name] = np.array([0], dtype=np.int64)
        return f
    if kind == 'fp': x = np.array([ids], dtype=np.int64)
    else: x = np.random.default_rng(0).normal(size=(1, 80, 60)).astype(np.float32)
    ya = a.run(None, feed(a, x))[0]; yb = b.run(None, feed(b, x))[0]
    if ya.shape != yb.shape: sys.exit(f'{lang} {kind}: shapes differ {ya.shape} {yb.shape}. Nothing was changed.')
    diff = np.abs(ya.astype(np.float64) - yb); m = float(np.mean(np.abs(ya))) or 1.0
    rel = float(np.mean(diff)) / m; big = float(np.mean(diff > 0.1 * (float(np.max(np.abs(ya))) or 1.0)))
    corr = float(np.corrcoef(ya.ravel().astype(np.float64), yb.ravel().astype(np.float64))[0, 1]) if ya.size > 1 else 1.0
    log(f'{lang} {kind}: mean difference {rel:.2%} of the signal, {big:.2%} of values differ noticeably, correlation {corr:.5f}, shape {ya.shape}')
    # integer sums are done in float32 in the browser version; a duration sitting on a rounding edge may shift a frame,
    # so a few local differences are expected. A real error changes the whole output.
    if rel > 0.03 or big > 0.02 or corr < 0.99: sys.exit(f'{lang} {kind}: rewritten model differs from the original (mean {rel:.2%}, correlation {corr:.4f}). Nothing was changed.')
    return ya

def main():
    meta = {'v': 2, 'src': 'AI4Bharat Indic-TTS (MIT) via EchoBharat ONNX; ConvInteger/MatMulInteger rewritten for onnxruntime-web', 'langs': {}, 'made': time.strftime('%Y-%m-%d')}
    for L in LANGS:
        tmp = os.path.join('.tts-src', L)
        fp = fetch(f'{L}/fastpitch-{L}.int8.onnx', os.path.join(tmp, 'fp.onnx'))
        hg = fetch(f'{L}/hifigan-{L}.int8.onnx', os.path.join(tmp, 'hg.onnx'))
        tk = fetch(f'{L}/fastpitch-{L}.tokens.json', os.path.join(tmp, 'tokens.json'))
        toks = json.load(open(tk, encoding='utf-8'))
        seq = toks if isinstance(toks, list) else sorted(toks, key=lambda k: toks[k])
        ids = [i for i, s in enumerate(seq) if isinstance(s, str) and s and not s.startswith('<')][30:60] or [1, 2, 3]
        os.makedirs(os.path.join(OUT, L), exist_ok=True)
        for kind, src, name in (('fp', fp, f'fastpitch-{L}.onnx'), ('hg', hg, f'hifigan-{L}.onnx')):
            m = onnx.load(src); ops = sorted({n.op_type for n in m.graph.node})
            log(L, kind, 'ops:', ', '.join(ops))
            m, n = rewrite(m); log(L, kind, f'rewrote {n} integer nodes')
            dst = os.path.join(OUT, L, name); onnx.save(m, dst + '.tmp')
            check(src, dst + '.tmp', kind, L, ids); os.replace(dst + '.tmp', dst)
            log(L, kind, f'{os.path.getsize(dst) / 1e6:.1f} MB')
        json.dump(toks, open(os.path.join(OUT, L, f'fastpitch-{L}.tokens.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        meta['langs'][L] = {'fp': f'{L}/fastpitch-{L}.onnx', 'hg': f'{L}/hifigan-{L}.onnx', 'tok': f'{L}/fastpitch-{L}.tokens.json', 'mb': round(sum(os.path.getsize(os.path.join(OUT, L, x)) for x in os.listdir(os.path.join(OUT, L))) / 1e6)}
    json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    log('done', meta['langs'])

if __name__ == '__main__': main()
