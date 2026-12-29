/* Sahitya OS + Bimbkosh -> one Google Doc in your own Drive.
   The two apps send each saved word, clipping and notebook entry here; this script writes it into the Doc.
   Nothing is ever deleted from the Doc by the apps. Sahitya OS and Bimbkosh's workshop get a separate Doc for each kind
   of entry, where entries are only added (a changed entry is added again, marked सुधारित).

   Since version 14 the apps can also read back what the Docs hold (Sahitya OS's flashcards use this); reading never
   changes a Doc.

   Setup: see the steps Claude gave you. The only thing to change is SECRET below (any long password of your own). */
const SECRET = 'PUT-YOUR-OWN-LONG-PASSWORD-HERE';
const TITLE = 'साहित्य OS आणि बिंबकोश: शब्द, टिपणं, नोंदी';
const SECTIONS = {sahitya: 'साहित्य OS', bimbkosh: 'बिंबकोश'};

function doPost(e){
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (x) { return out({ok: false, err: 'bad_json'}); }
  if (!d || d.secret !== SECRET) return out({ok: false, err: 'secret'});
  /* reading back (flashcards): no lock needed, nothing is written to any Doc */
  if (d.read){ try { return out(readBack(d)); } catch (x) { return out({ok: false, version: VERSION, err: String(x && x.message || x).slice(0, 200)}); } }
  const lock = LockService.getScriptLock(); lock.waitLock(30000);
  /* Sahitya OS, and Bimbkosh's workshop (poems, readings, seeds…): a separate Doc for each kind of entry, add-only */
  if (d.app === 'sahitya' || d.sep){ try { return out(separate(d)); } finally { lock.releaseLock(); } }
  try {
    const doc = getDoc(), done = [];
    /* a tab named after the app if the Doc has one (साहित्य OS, बिंबकोश); otherwise a section in the first tab */
    const tab = findTab(doc, SECTIONS[d.app] || ''), place = tab ? tab.asDocumentTab() : doc, body = place.getBody();
    const errs = [];
    for (const it of (d.items || []).slice(0, 60)){
      if (!it || !it.id) continue;
      try {
        const name = 'e_' + String(it.id).replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 200);
        const old = place.getNamedRanges(name);
        if (old.length && !it.replace){ done.push(it.id); continue; }
        let at = -1;
        /* a word list only ever grows: words already in the Doc or ever received are kept, even if this copy of the app has fewer */
        if (it.flow){
          /* if reading the old list fails for any reason, the words are still saved: never block a save */
          let seen = []; try { seen = old.length ? readFlow(old) : []; } catch (x) { seen = []; }
          try { it.flow = mergeWords(it.id, seen, it.flow); } catch (x) {}
          if (it.title) it.title = String(it.title).replace(/·\s*\d+\s*$/, '· ' + it.flow.length);
        }
        if (old.length){
          const els = []; old.forEach(r => r.getRange().getRangeElements().forEach(x => { let el = x.getElement(); while (el.getParent() && el.getParent().getType() !== DocumentApp.ElementType.BODY_SECTION) el = el.getParent(); if (els.indexOf(el) < 0) els.push(el); }));
          if (els.length) try { at = body.getChildIndex(els[0]); } catch (x) {}
          old.forEach(r => { try { r.remove(); } catch (x) {} });
          els.forEach(el => { try { el.removeFromParent(); } catch (x) { try { el.asParagraph().clear(); } catch (y) {} } });
        }
        if (it.move) at = -1;
        /* within the app's tab: its own section, newest first (just under the section's heading) */
        if (at < 0 && it.sec) at = secTop(body, it.sec, d.secs || []);
        if (at < 0 || at > body.getNumChildren()) at = tab ? body.getNumChildren() : sectionEnd(body, d.app);
        if (it.clean) try { cleanOld(place, body, it.clean, it.keep || []); } catch (x) {}
        if (it.clean) at = Math.min(at, body.getNumChildren());
        const made = draw(body, at, it);
        if (made.length){ const rb = place.newRange(); made.forEach(p => rb.addElement(p)); place.addNamedRange(name, rb.build()); }
        done.push(it.id);
      } catch (x) { errs.push(String(it.id) + ': ' + String(x && x.message || x).slice(0, 200)); }
    }
    try { rbNote(doc.getId(), doc.getName(), place.getNamedRanges().length); } catch (x) {}
    doc.saveAndClose();
    return out({ok: true, version: VERSION, done: done, errs: errs, url: 'https://docs.google.com/document/d/' + getDocId() + '/edit'});
  } finally { lock.releaseLock(); }
}
/* how an entry looks: compact, quiet, readable */
const GREY = '#7a7a7a';
function draw(body, at, it){
  const made = [];
  const para = text => { const p = ins(body, at++, text); p.setHeading(DocumentApp.ParagraphHeading.NORMAL); p.setSpacingBefore(0); p.setSpacingAfter(0); p.setLineSpacing(1.15); const t = p.editAsText(); t.setBold(false).setItalic(false).setFontSize(11).setForegroundColor('#222222'); made.push(p); return p; };
  if (it.clip){
    const COLS = ['#1f4e79', '#8a4b08'], col = COLS[(+it.n || 0) % 2];
    let first = true;
    String(it.text || '').split(/\n\s*\n/).map(x => x.trim()).filter(Boolean).forEach((stanza, i) => stanza.split('\n').forEach((line, j) => {
      const p = para(line.trim() || ' '); p.setSpacingBefore(first ? 16 : j ? 0 : 8); p.setLineSpacing(1.35); p.editAsText().setFontSize(12).setForegroundColor(col); first = false;
    }));
    if (it.src){ const s = para(it.src); s.setSpacingBefore(2); s.editAsText().setFontSize(8).setItalic(true).setForegroundColor(GREY); }
    return made;
  }
  if (it.flow){
    /* words one after another: bold, coloured, a thin bar between them; a short meaning in grey.
       Alphabetical, under a small heading for each first letter, so the Doc's outline can jump to a letter. */
    if (it.title){ const h = para(it.title); h.setSpacingBefore(6); h.editAsText().setFontSize(9).setForegroundColor(GREY); }
    const groups = {}, order = [];
    it.flow.forEach(x => { const w = String(Array.isArray(x) ? x[0] : x && (x.w || x.word) || '').trim(); if (!w) return; const k = firstLetter(w); if (!groups[k]){ groups[k] = []; order.push(k); } groups[k].push(x); });
    order.sort((a, b) => a.localeCompare(b, 'mr'));
    order.forEach(k => {
      const h = para(k + '  ·  ' + groups[k].length); h.setHeading(DocumentApp.ParagraphHeading.HEADING3); h.setSpacingBefore(10); h.setSpacingAfter(2); h.editAsText().setFontSize(11).setBold(true).setForegroundColor('#666666');
      flowPara(groups[k].sort((a, b) => wOf(a).localeCompare(wOf(b), 'mr')));
    });
    return made;
  }
  function flowPara(list){
    const SEP = '   │   ', parts = []; let txt = '';
    list.forEach((x, i) => {
      /* accepts {w, m} and the older [word, meaning] */
      const w = String(Array.isArray(x) ? x[0] : x && (x.w || x.word) || '').trim(), m = String(Array.isArray(x) ? x[1] || '' : x && (x.m || x.mean) || '').trim();
      if (!w) return;
      if (parts.length) txt += SEP; const w0 = txt.length; txt += w; parts.push([w0, txt.length, 'w']); if (m){ const m0 = txt.length; txt += ' ' + m; parts.push([m0, txt.length, 'm']); } });
    if (!txt) return;
    const p = para(txt); p.setLineSpacing(1.6); const t = p.editAsText();
    t.setFontSize(9).setForegroundColor('#bdbdbd');
    const COLS = it.app === 'bimbkosh' || it.id === 'bk_list' ? ['#b3261e', '#1b6b52'] : ['#1f4e79', '#8a4b08']; let n = 0;
    parts.forEach(([a, b, k]) => { if (b <= a) return; if (k === 'w') t.setBold(a, b - 1, true).setFontSize(a, b - 1, 14).setForegroundColor(a, b - 1, COLS[n++ % 2]); else t.setFontSize(a, b - 1, 10).setForegroundColor(a, b - 1, GREY); });
  }
  if (it.table){
    if (it.title){ const h = para(it.title); h.setSpacingBefore(6); h.editAsText().setFontSize(9).setForegroundColor(GREY); }
    const rows = it.table.map(r => r.map(c => c || ''));
    const tb = at >= body.getNumChildren() ? body.appendTable(rows) : body.insertTable(at, rows); at++;
    tb.setBorderColor('#e3e3e3');
    for (let r = 0; r < tb.getNumRows(); r++) for (let c = 0; c < tb.getRow(r).getNumCells(); c++){
      const cell = tb.getRow(r).getCell(c), t = cell.editAsText(), s = cell.getText(), nl = s.indexOf('\n');
      cell.setPaddingTop(4).setPaddingBottom(4).setPaddingLeft(6).setPaddingRight(6);
      t.setFontSize(12).setBold(false).setForegroundColor('#222222');
      if (s) t.setBold(0, (nl < 0 ? s.length : nl) - 1, true);
      if (nl >= 0 && nl < s.length - 1) t.setFontSize(nl + 1, s.length - 1, 9).setForegroundColor(nl + 1, s.length - 1, GREY);
    }
    made.push(tb);
    return made;
  }
  if (it.inline){
    const head = String(it.title || ''), rest = (it.lines || []).filter(Boolean), p = para(head + (rest.length ? '  ' + rest.join('  ·  ') : ''));
    p.setSpacingBefore(6); const t = p.editAsText();
    if (head) t.setBold(0, head.length - 1, true);
    if (rest.length && rest.length > 1){ const k = head.length + 2 + rest[0].length; t.setForegroundColor(k, t.getText().length - 1, GREY).setFontSize(k, t.getText().length - 1, 9); }
    return made;
  }
  const h = para(String(it.title || '').slice(0, 300)); h.setSpacingBefore(12); h.editAsText().setBold(true);
  (it.lines || []).filter(Boolean).forEach((line, i, all) => { const p = para(String(line).slice(0, 20000)); if (i > 0 && i === all.length - 1) p.editAsText().setFontSize(9).setForegroundColor(GREY).setItalic(true); });
  return made;
}
/* sections as level-2 headings, kept in the order the app gives; returns the place right under the heading */
function secTop(body, title, order){
  const find = t => { const n = body.getNumChildren(); for (let i = 0; i < n; i++){ const c = body.getChild(i); if (c.getType() === DocumentApp.ElementType.PARAGRAPH && c.asParagraph().getHeading() === DocumentApp.ParagraphHeading.HEADING2 && c.asParagraph().getText().trim() === t) return i; } return -1; };
  let i = find(title);
  if (i < 0){
    const k = order.indexOf(title); let before = -1;
    for (const t of order.slice(k + 1)){ const j = find(t); if (j >= 0){ before = j; break; } }
    const h = before >= 0 ? body.insertParagraph(before, title) : body.appendParagraph(title);
    h.setHeading(DocumentApp.ParagraphHeading.HEADING2); h.editAsText().setForegroundColor('#444444').setFontSize(15).setBold(true); h.setSpacingBefore(22);
    i = body.getChildIndex(h);
  }
  return i + 1;
}
/* entries from an older layout (one per word) give way to the new list */
function cleanOld(place, body, prefix, keep){
  const doc = getDoc(), places = [doc];
  try { const walk = ts => ts.forEach(t => { places.push(t.asDocumentTab()); walk(t.getChildTabs()); }); walk(doc.getTabs()); } catch (x) {}
  places.forEach(pl => { try { pl.getNamedRanges().forEach(r => { const n = r.getName(); if (n.indexOf(prefix) !== 0 || keep.indexOf(n) >= 0) return; const els = r.getRange().getRangeElements().map(x => x.getElement()); r.remove(); els.forEach(el => { try { el.removeFromParent(); } catch (x) {} }); }); } catch (x) {} });
}
function findTab(doc, title){ if (!title || !doc.getTabs) return null; const walk = ts => { for (const t of ts){ if (t.getTitle().trim() === title) return t; const c = walk(t.getChildTabs()); if (c) return c; } return null; }; try { return walk(doc.getTabs()); } catch (x) { return null; } }
function ins(body, at, text){ return at >= body.getNumChildren() ? body.appendParagraph(text) : body.insertParagraph(at, text); }
/* ---- word lists that never shrink ---- */
const wOf = x => String(Array.isArray(x) ? x[0] : x && (x.w || x.word) || '').trim();
const mOf = x => String(Array.isArray(x) ? x[1] || '' : x && (x.m || x.mean) || '').trim();
const wKey = w => String(w).normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim();
function firstLetter(w){
  const m = String(w).normalize('NFC').match(/^[\u0904-\u0914\u0960\u0961\u0972-\u0977]|^[\u0915-\u0939\u0958-\u095F\u0978-\u097F]\u093C?/);
  if (m) return m[0];
  const c = String(w).trim().charAt(0); return /[a-z]/i.test(c) ? c.toUpperCase() : (c || '#');
}
/* the words already written in the Doc: bold runs are words, the grey text after each is its meaning */
function readFlow(ranges){
  const out = [];
  ranges.forEach(r => r.getRange().getRangeElements().forEach(x => {
    let el = x.getElement(); if (el.getType() !== DocumentApp.ElementType.PARAGRAPH) return;
    const p = el.asParagraph(); if (p.getHeading() !== DocumentApp.ParagraphHeading.NORMAL) return;
    const t = p.editAsText(), s = t.getText(); if (!s.trim()) return; if (s.indexOf('│') < 0 && !t.isBold(0)) return;
    const idx = t.getTextAttributeIndices().concat([s.length]);
    let cur = null;
    for (let i = 0; i < idx.length - 1; i++){
      const a = idx[i], b = idx[i + 1], seg = s.slice(a, b);
      if (t.isBold(a)){ if (cur) out.push(cur); cur = {w: seg.trim(), m: ''}; }
      else if (cur){ const m = seg.split('│')[0].trim(); if (m) cur.m = (cur.m ? cur.m + ' ' : '') + m; if (seg.indexOf('│') >= 0){ out.push(cur); cur = null; } }
    }
    if (cur) out.push(cur);
  }));
  return out.filter(x => x.w);
}
/* remembered list (script properties, in pieces), merged with what the Doc shows and what the app sends; nothing is dropped */
function mergeWords(id, seen, incoming){
  const P = PropertiesService.getScriptProperties(), key = 'W_' + String(id).replace(/[^A-Za-z0-9_]/g, '_');
  let stored = [];
  try { let s = '', i = 0, part; while ((part = P.getProperty(key + '_' + i)) !== null){ s += part; i++; } if (s) stored = JSON.parse(s); } catch (x) { stored = []; }
  const map = {}, order = [];
  const add = (w, m) => { w = String(w || '').trim(); if (!w) return; const k = wKey(w); if (!map[k]){ map[k] = {w: w, m: m || ''}; order.push(k); } else if (m && !map[k].m) map[k].m = m; else if (m && m !== map[k].m && m.length > 0) map[k].m = m; };
  stored.forEach(x => add(x.w, x.m)); seen.forEach(x => add(x.w, x.m)); incoming.forEach(x => add(wOf(x), mOf(x)));
  const list = order.map(k => map[k]);
  try {
    const s = JSON.stringify(list), n = Math.ceil(s.length / 2500);
    for (let i = 0; i < n; i++) P.setProperty(key + '_' + i, s.slice(i * 2500, (i + 1) * 2500));
    let j = n; while (P.getProperty(key + '_' + j) !== null){ P.deleteProperty(key + '_' + j); j++; }
  } catch (x) {}
  return list;
}
/* ================= Sahitya OS: one Doc per kind of entry; entries are only ever added ================= */
const SO_PREFIX = 'साहित्य OS · ';
function propsGet(k){ return PropertiesService.getScriptProperties().getProperty(k); }
function propsSet(k, v){ PropertiesService.getScriptProperties().setProperty(k, v); }
function hash8(s){ const b = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, String(s), Utilities.Charset.UTF_8); return b.slice(0, 4).map(x => ((x + 256) % 256).toString(16).padStart(2, '0')).join(''); }
function indexDoc(){
  const id = propsGet('SO_INDEX'); if (id){ try { return DocumentApp.openById(id); } catch (x) {} }
  const d = DocumentApp.create(SO_PREFIX + 'अनुक्रमणिका'); propsSet('SO_INDEX', d.getId());
  const b = d.getBody(); b.clear(); const h = b.appendParagraph('साहित्य OS'); h.setHeading(DocumentApp.ParagraphHeading.HEADING1);
  b.appendParagraph('प्रत्येक प्रकारासाठी वेगळं डॉक्युमेंट. यातलं काहीही अ‍ॅप कधी बदलत किंवा काढत नाही; नवीन नोंदी फक्त जोडल्या जातात.').editAsText().setFontSize(10).setForegroundColor(GREY);
  d.saveAndClose(); return DocumentApp.openById(d.getId());
}
function kindDoc(sec, pfx){
  pfx = pfx || SO_PREFIX;
  const key = 'SO_DOC_' + hash8(pfx === SO_PREFIX ? sec : pfx + sec), id = propsGet(key);
  if (id){ try { return DocumentApp.openById(id); } catch (x) {} }
  const d = DocumentApp.create(pfx + sec); propsSet(key, d.getId());
  const b = d.getBody(); b.clear(); const h = b.appendParagraph(sec); h.setHeading(DocumentApp.ParagraphHeading.HEADING1);
  try { const ix = indexDoc(), ib = ix.getBody(), p = ib.appendParagraph(pfx === SO_PREFIX ? sec : pfx + sec); p.setLinkUrl('https://docs.google.com/document/d/' + d.getId() + '/edit'); p.editAsText().setFontSize(13); ix.saveAndClose(); } catch (x) {}
  return d;
}
/* the text an item would write, used to notice when an entry was changed in the app */
function itemText(it){ return it.clip ? String(it.text || '') + '\n' + String(it.src || '') : JSON.stringify([it.title || '', it.lines || [], it.flow || []]); }
function separate(d){
  const done = [], errs = [], docs = {}, pfx = d.app === 'bimbkosh' ? 'बिंबकोश · ' : SO_PREFIX;
  const order = d.secs || [];
  for (let it of (d.items || []).slice(0, 60)){
    if (!it || !it.id) continue;
    try {
      const sec = String(it.sec || 'इतर').slice(0, 60);
      if (it.flow){
        /* words go to a Doc for their language; Devanagari words not yet marked Hindi or Urdu wait in their own Doc */
        const LN = {mr: 'मराठी', hi: 'हिंदी', ur: 'उर्दू', en: 'English', '?': 'हिंदी की उर्दू? (ठरायचं)'}, groups = {};
        it.flow.forEach(x => { const l = x && typeof x === 'object' && !Array.isArray(x) && x.l; const k = LN[l] ? l : ''; (groups[k] = groups[k] || []).push(x); });
        Object.keys(groups).forEach(k => { const sk = k ? sec + ' · ' + LN[k] : sec; const dd = docs[sk] || (docs[sk] = kindDoc(sk, pfx)); addWords(dd, dd.getBody(), groups[k]); });
        done.push(it.id); continue;
      }
      const doc = docs[sec] || (docs[sec] = kindDoc(sec, pfx)), body = doc.getBody();
      const base = 'e_' + String(it.id).replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 150), name = base + '__' + hash8(itemText(it));
      const have = doc.getNamedRanges().map(r => r.getName());
      if (have.indexOf(name) >= 0){ done.push(it.id); continue; }          /* already there, unchanged */
      /* new entry, or a changed one: added at the top (just under the title); nothing is removed */
      const at = 1 < body.getNumChildren() ? 1 : body.getNumChildren();
      if (have.some(n => n.indexOf(base + '__') === 0)) it = Object.assign({}, it, {src: [it.src, 'सुधारित'].filter(Boolean).join(' · ')});
      const made = draw(body, at, it);
      if (made.length){ const rb = doc.newRange(); made.forEach(p => rb.addElement(p)); doc.addNamedRange(name, rb.build()); }
      done.push(it.id);
    } catch (x) { errs.push(String(it.id) + ': ' + String(x && x.message || x).slice(0, 200)); }
  }
  Object.keys(docs).forEach(k => { try { rbNote(docs[k].getId(), docs[k].getName(), docs[k].getNamedRanges().length); } catch (x) {} try { docs[k].saveAndClose(); } catch (x) {} });
  let url = ''; try { url = 'https://docs.google.com/document/d/' + indexDoc().getId() + '/edit'; } catch (x) {}
  return {ok: true, version: VERSION, done: done, errs: errs, url: url};
}
/* words: one line each, placed in A–Z order under a heading for its letter; a word already there is left exactly as it is */
function addWords(doc, body, flow){
  const have = {}; doc.getNamedRanges().forEach(r => { const n = r.getName(); if (n.indexOf('w_') === 0) have[n] = 1; });
  const COLS = ['#1f4e79', '#8a4b08'];
  flow.forEach(x => {
    const w = wOf(x), m = mOf(x); if (!w) return;
    const name = 'w_' + hash8(wKey(w)); if (have[name]) return;
    const L = firstLetter(w);
    /* find or make the letter heading, in order */
    let hi = -1, n = body.getNumChildren();
    for (let i = 0; i < n; i++){ const c = body.getChild(i); if (c.getType() !== DocumentApp.ElementType.PARAGRAPH) continue; const p = c.asParagraph(); if (p.getHeading() === DocumentApp.ParagraphHeading.HEADING3){ const t = p.getText().trim(); if (t === L){ hi = i; break; } if (t.localeCompare(L, 'mr') > 0){ const h = body.insertParagraph(i, L); h.setHeading(DocumentApp.ParagraphHeading.HEADING3); h.editAsText().setFontSize(12).setBold(true).setForegroundColor('#666666'); h.setSpacingBefore(12); hi = i; break; } } }
    if (hi < 0){ const h = body.appendParagraph(L); h.setHeading(DocumentApp.ParagraphHeading.HEADING3); h.editAsText().setFontSize(12).setBold(true).setForegroundColor('#666666'); h.setSpacingBefore(12); hi = body.getChildIndex(h); }
    /* the place inside the letter */
    let at = hi + 1; n = body.getNumChildren();
    while (at < n){ const c = body.getChild(at); if (c.getType() !== DocumentApp.ElementType.PARAGRAPH) break; const p = c.asParagraph(); if (p.getHeading() !== DocumentApp.ParagraphHeading.NORMAL) break; const t = p.getText().split(' — ')[0].trim(); if (t && t.localeCompare(w, 'mr') > 0) break; at++; }
    const txt = w + (m ? ' — ' + m : ''), p = ins(body, at, txt);
    p.setHeading(DocumentApp.ParagraphHeading.NORMAL); p.setSpacingBefore(2); p.setSpacingAfter(2);
    const t = p.editAsText(); t.setFontSize(10).setBold(false).setItalic(false).setForegroundColor(GREY);
    t.setBold(0, w.length - 1, true).setFontSize(0, w.length - 1, 13).setForegroundColor(0, w.length - 1, COLS[(at - hi) % 2]);
    const rb = doc.newRange(); rb.addElement(p); doc.addNamedRange(name, rb.build()); have[name] = 1;
  });
}
const VERSION = 14;
function doGet(){ return out({ok: true, version: VERSION, note: 'working'}); }
function out(o){ return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function getDocId(){ return PropertiesService.getScriptProperties().getProperty('DOC_ID'); }
function getDoc(){
  const id = getDocId();
  if (id){ try { return DocumentApp.openById(id); } catch (x) {} }
  const doc = DocumentApp.create(TITLE);
  PropertiesService.getScriptProperties().setProperty('DOC_ID', doc.getId());
  return doc;
}
/* the two sections: Sahitya OS first, then Bimbkosh; new entries go to the end of their own section */
function heading(body, text){
  const n = body.getNumChildren();
  for (let i = 0; i < n; i++){ const c = body.getChild(i); if (c.getType() === DocumentApp.ElementType.PARAGRAPH && c.asParagraph().getHeading() === DocumentApp.ParagraphHeading.HEADING1 && c.asParagraph().getText() === text) return i; }
  return -1;
}
function sectionEnd(body, app){
  if (heading(body, SECTIONS.sahitya) < 0) body.appendParagraph(SECTIONS.sahitya).setHeading(DocumentApp.ParagraphHeading.HEADING1);
  if (heading(body, SECTIONS.bimbkosh) < 0) body.appendParagraph(SECTIONS.bimbkosh).setHeading(DocumentApp.ParagraphHeading.HEADING1);
  return app === 'bimbkosh' ? body.getNumChildren() : heading(body, SECTIONS.bimbkosh);
}
/* run this once from the editor (▶ Run) to create the Doc and give the script permission */
function setup(){ const doc = getDoc(); sectionEnd(doc.getBody(), 'sahitya'); Logger.log('Your Doc: https://docs.google.com/document/d/' + getDocId() + '/edit'); }

/* ================= reading back (version 14): what the Docs hold, for Sahitya OS's flashcards =================
   Only reads. The apps ask for the list of Docs, then one Doc at a time, then the remembered word lists. */
/* your own two Docs (the Marathi one and the index), so they are always read, with every Doc linked from them */
const MY_DOCS = ['1ZnorGqMN5Cfo4HrQOIXSKLsdVjgUqsX04BzmmEtulSM', '12x9jr7ykOvZeJKdHPCMvOHloA8fqhRMTUEArJZQg0kw'];
function readBack(d){
  if (d.read === 'list') return {ok: true, version: VERSION, docs: rbList()};
  if (d.read === 'doc') return rbDoc(String(d.id || ''));
  if (d.read === 'words') return {ok: true, version: VERSION, lists: rbWords()};
  return {ok: false, version: VERSION, err: 'read'};
}
/* every Doc the apps know: the main Doc, the index, each kind's Doc, your own Docs, and the Docs they link to */
function rbIds(){
  const P = PropertiesService.getScriptProperties().getProperties(), ids = {};
  const add = (id, k) => { id = String(id || '').trim(); if (/^[\w-]{20,}$/.test(id) && !ids[id]) ids[id] = k; };
  add(P.DOC_ID, 'main'); add(P.SO_INDEX, 'index');
  Object.keys(P).forEach(k => { if (k.indexOf('SO_DOC_') === 0) add(P[k], 'kind'); });
  MY_DOCS.forEach(id => add(id, 'mine'));
  Object.keys(ids).filter(id => ids[id] === 'index' || ids[id] === 'mine').forEach(id => { try { rbLinks(DocumentApp.openById(id)).forEach(x => add(x, 'linked')); } catch (x) {} });
  return ids;
}
function rbLinks(doc){
  const found = [], b = doc.getBody(), n = b.getNumChildren();
  for (let i = 0; i < n; i++){
    const c = b.getChild(i), ty = c.getType();
    if (ty !== DocumentApp.ElementType.PARAGRAPH && ty !== DocumentApp.ElementType.LIST_ITEM) continue;
    const t = c.editAsText(); if (!t.getText()) continue;
    t.getTextAttributeIndices().forEach(j => { const u = t.getLinkUrl(j), m = u && String(u).match(/\/document\/d\/([\w-]{20,})/); if (m && found.indexOf(m[1]) < 0) found.push(m[1]); });
  }
  return found;
}
/* the name and number of entries of each Doc, remembered so the apps only re-read a Doc that grew */
function rbMetaAll(){ try { return JSON.parse(propsGet('RB_META') || '{}'); } catch (x) { return {}; } }
function rbNote(id, name, n){ const M = rbMetaAll(); M[id] = [String(name || '').slice(0, 120), n]; propsSet('RB_META', JSON.stringify(M)); }
function rbList(){ const ids = rbIds(), M = rbMetaAll(); try { propsSet('RB_IDS', JSON.stringify(ids)); } catch (x) {} return Object.keys(ids).map(id => ({id: id, k: ids[id], name: M[id] ? M[id][0] : '', n: M[id] ? M[id][1] : -1})); }
/* the Docs found by the last list, so reading one Doc does not open the index again */
function rbKnown(){ let ids = {}; try { ids = JSON.parse(propsGet('RB_IDS') || '{}'); } catch (x) {} return ids; }
/* one Doc: each entry the apps wrote (its text, its small source line, its place from the top); a Doc written by hand gives its paragraphs */
function rbDoc(id){
  let ids = rbKnown(); if (!ids[id]) ids = rbIds(); if (!ids[id]) return {ok: false, version: VERSION, err: 'unknown_doc'};
  const doc = DocumentApp.openById(id), body = doc.getBody(), name = doc.getName(), items = [], nr = doc.getNamedRanges(), seen = {};
  nr.forEach(r => {
    const k = r.getName(); if (seen[k] || !/^(e_|w_)/.test(k)) return; seen[k] = 1;
    const paras = [], small = []; let top = 1e9;
    r.getRange().getRangeElements().forEach(x => {
      const el = x.getElement(); let p = el;
      while (p.getParent() && p.getParent().getType() !== DocumentApp.ElementType.BODY_SECTION) p = p.getParent();
      try { const i = body.getChildIndex(p); if (i < top) top = i; } catch (e) {}
      const ty = el.getType();
      if (ty === DocumentApp.ElementType.PARAGRAPH){
        const s = el.asParagraph().getText(); if (!s.trim()) return;
        let sm = false; try { const tx = el.asParagraph().editAsText(); sm = tx.isItalic(0) === true && (tx.getFontSize(0) || 11) <= 9; } catch (e) {}
        (sm ? small : paras).push(s);
      } else if (ty === DocumentApp.ElementType.TABLE) paras.push(el.asTable().getText());
    });
    items.push({k: k, t: paras.join('\n').slice(0, 3000), s: small.join(' · ').slice(0, 400), i: top});
  });
  if (!nr.length){
    const n = body.getNumChildren();
    for (let i = 0; i < n && items.length < 4000; i++){
      const c = body.getChild(i); if (c.getType() !== DocumentApp.ElementType.PARAGRAPH) continue;
      const p = c.asParagraph(); if (p.getHeading() !== DocumentApp.ParagraphHeading.NORMAL) continue;
      const s = p.getText().trim(); if (s) items.push({k: 'p_' + i, t: s.slice(0, 3000), s: '', i: i});
    }
  }
  try { rbNote(id, name, nr.length); } catch (x) {}
  return {ok: true, version: VERSION, id: id, name: name, k: ids[id], n: nr.length, items: items};
}
/* the word lists the script remembers in full (Bimbkosh's वही, and older Sahitya OS lists) */
function rbWords(){
  const P = PropertiesService.getScriptProperties().getProperties(), parts = {}, lists = {};
  Object.keys(P).forEach(k => { const m = k.match(/^W_(.+)_(\d+)$/); if (m) (parts[m[1]] = parts[m[1]] || [])[+m[2]] = P[k]; });
  Object.keys(parts).forEach(id => { const a = parts[id]; for (let i = 0; i < a.length; i++) if (a[i] === undefined) return; try { lists[id] = JSON.parse(a.join('')); } catch (x) {} });
  return lists;
}
