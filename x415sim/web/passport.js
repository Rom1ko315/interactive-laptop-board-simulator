'use strict';
/* The firmware page: files a person has brought, the passport of one, a comparison of two. */

let stock = [], shown = null, passport = null, passportOf = null;       // shown: whose passport is open
function shelfPage() {
  const s = U.shelf, file = h('input', { type: 'file', class: 'hide', onchange: () => { upload(file.files[0]); file.value = ''; } });
  const drop = h('div', { class: 'drop', id: 'drop', tabIndex: -1 }, h('p', { class: 'row' }, h('span', { class: 'lead' }, s.drop), h('button', { class: 'main', onclick: () => file.click() }, s.choose)), file, h('p', { class: 'small text' }, s.kinds), h('p', { id: 'uploadState', role: 'status' }), link.remembers?.());
  const get = h('section', { class: 'card' }, h('h2', {}, s.get.title), h('ol', {}, s.get.steps.map((t, i) => h('li', {}, t, i ? '' : [' ', h('a', { href: 'https://www.asus.com/supportonly/x415ea/helpdesk_bios/', target: '_blank', rel: 'noopener noreferrer' }, s.get.link)]))), h('p', { class: 'small' }, s.get.own));
  return h('div', { class: 'column' }, can('shelf', [['passportCard', U.passport.title], ['shelf', s.title], ['compareCard', s.compare]]), drop, passportCard(), h('div', { class: 'shelf', id: 'shelf' }),
    h('section', { class: 'card', id: 'compareCard' }, h('div', { class: 'head' }, h('h2', {}, s.compare), tag('fw')), h('p', { class: 'mute' }, s.compare_hint),
      h('div', { class: 'row', style: 'margin-top:10px' }, h('select', { id: 'cmpA', 'aria-label': 'A' }), h('select', { id: 'cmpB', 'aria-label': 'B' }), h('select', { id: 'cmpK', 'aria-label': U.keyboard.body }, h('option', { value: '14' }, U.keyboard.k14), h('option', { value: '15' }, U.keyboard.k15)),
        h('button', { class: 'main', id: 'compareRun', onclick: () => startJob('compare', { a: $.cmpA.value, b: $.cmpB.value, keyboard: $.cmpK.value }) }, s.go), h('span', { id: 'compareState', class: 'mute', role: 'status' })), h('div', { id: 'compareTable', style: 'margin-top:12px' })),
    get, h('section', { class: 'card' }, h('h2', {}, s.links), h('p', { class: 'mute' }, s.links_hint), h('div', { class: 'row', id: 'links', style: 'margin-top:8px;gap:16px' })));
}
async function upload(file, again) {              /* again: the browser had kept it, so it runs at once and is not examined anew */
  if (!file) return;
  await open('shelf'); put($.uploadState, U.shelf.reading);
  if (file.size > 64 << 20) return put($.uploadState, S.upload.big_file);
  const r = await call('/api/upload?name=' + encodeURIComponent(file.name), file, true).catch(() => ({ ok: false, code: 'failed' }));
  if (!r.ok) return put($.uploadState, file.name + ': ' + fmt(S.upload[r.code] || link.unsent?.() || S.upload.failed, r.detail || ''));
  put($.uploadState, r.found.map(i => `${i.version || i.label}: ${S.verdict[i.verdict]}`).join('; '));
  const best = r.found.find(i => i.kin.startsWith('native')) || r.found[0], runs = best.verdict.startsWith('runs');
  if (!again) link.keep?.(file); shown = best.sha256; await shelf(); if (!st?.image && runs) await use(best, !again);
  if (runs && !again) makePassport();                     /* a file is dropped, and what it can do is found out at once */
}
const use = (info, stay) => call('/api/use', { sha256: info.sha256 }).then(async r => { if (r.error) return toast(refusal(r)); await (stay ? refresh() : open('bench')); return shelf(); });
async function shelf() {
  const r = await call('/api/shelf').catch(() => null); if (!r) return;
  stock = r.shelf; const s = U.shelf; if (!stock.some(i => i.sha256 === shown)) shown = null;
  $.shelf.replaceChildren(...stock.map(i => {
    const now = st?.image?.sha256 === i.sha256, good = i.verdict === 'runs' ? 'good' : i.verdict.startsWith('runs') ? 'warn' : 'bad', where = adr(i.probe.address);
    const line = (a, b, mono) => h('tr', {}, h('td', { class: 'mute', style: 'width:110px' }, a), h('td', { class: mono ? 'mono' : '', style: 'text-align:left;overflow-wrap:anywhere' }, b));
    return h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', { class: 'mono' }, i.version || i.label), h('button', { onclick: () => { shown = i.sha256; loadPassport().then(() => $.passportCard.scrollIntoView({ block: 'start' })); } }, U.passport.title), h('button', { class: now ? 'on' : '', disabled: now || !i.verdict.startsWith('runs'), onclick: () => use(i) }, now ? s.used : s.use)),
      h('p', {}, h('b', {}, S.kin[i.kin])), h('p', { class: 'verdict ' + good, style: 'white-space:normal' }, S.verdict[i.verdict]), h('p', { class: 'small' }, fmt(S.verdict_more[i.verdict], where)), i.altered ? h('p', { class: 'verdict warn', style: 'white-space:normal' }, s.altered) : i.known ? '' : h('p', { class: 'small' }, s.unchecked),
      h('table', { class: 'regs', style: 'margin-top:8px' }, h('tbody', {}, line(s.label, i.label, true), line(s.where, fmt(s.offset, i.file, adr(i.offset, 6)) + (i.tail ? s.tail : '')), line(s.size, `${count(i.size)} ${S.unit.B}`), line('SHA-256', i.sha256, true),
        line(s.addresses, i.known ? s.known : i.missing.length ? fmt(s.notfound, i.missing.map(m => S.missing[m]).join(', ')) : s.found))), journal(i));
  }));
  for (const [n, k] of [['cmpA', 0], ['cmpB', 1]]) { const was = $[n].value, ok = stock.filter(i => i.verdict.startsWith('runs')); $[n].replaceChildren(...ok.map(i => h('option', { value: i.sha256 }, i.version || i.label))); $[n].value = ok.some(i => i.sha256 === was) ? was : ok[Math.min(k, ok.length - 1)]?.sha256 || ''; }
  const enough = $.cmpA.children.length > 1; $.compareRun.disabled = !enough; if (!job?.running && job?.kind !== 'compare') put($.compareState, enough ? '' : s.one);
  $.links.replaceChildren(...r.links.map(l => h('a', { href: l.url, target: '_blank', rel: 'noopener noreferrer' }, `BIOS ${l.bios}, ${unit(l.size / 1e6, 'MB', 1)}`)));
  await loadPassport();
}
function drawCompare() {
  const s = U.shelf, r = job.results[0];
  put($.compareState, job.running ? s.busy : job.error || ''); if (!r) return $.compareTable.replaceChildren();
  const crash = r.crash.find(Boolean), differ = r.keys.filter(k => !k.same), names = [r.names?.[0] || 'A', r.names?.[1] || 'B'];
  const align = (a, b) => { const marks = []; for (let i = 0; i < Math.max(a.length, b.length); i++) if (a[i] !== b[i]) marks.push(i); return marks; };
  $.compareTable.replaceChildren(crash ? h('p', { class: 'banner bad' }, fmt(s.crashed, crash.text)) : '',
    h('h3', {}, s.words), table(['', names[0], names[1], ''], r.steps.map(x => { const m = align(x.a, x.b); return h('tr', {}, h('td', { style: 'width:130px' }, s.step[x.id]), h('td', {}, wordSpans(x.a, m)), h('td', {}, wordSpans(x.b, m)), h('td', { class: 'verdict ' + (x.same ? 'good' : 'warn') }, x.same ? '✓ ' + s.same : '≠')); })),
    h('h3', { style: 'margin-top:14px' }, `${s.keys}: ${differ.length ? fmt(s.differ, differ.length, r.keys.length) : s.same}`),
    differ.length ? h('div', { style: 'columns:180px;margin-top:8px' }, differ.map(k => h('div', { class: 'mono' }, h('b', {}, k.key), `: ${k.a ?? '—'} | ${k.b ?? '—'}`))) : '');
}

/* --- the passport: what this firmware does, read in its bytes or seen in a run --- */
const passportCard = () => h('section', { class: 'card', id: 'passportCard' }, h('div', { class: 'head' }, h('h2', { id: 'passTitle' }), tag('fw'),
  h('button', { class: 'main', id: 'passRun', onclick: () => makePassport() }), h('button', { id: 'passLong', title: U.passport.long_more, onclick: () => makePassport(true) }, U.passport.long), h('button', { id: 'passText', onclick: () => savePassport(false) }, U.passport.text), h('button', { id: 'passJson', onclick: () => savePassport(true) }, U.passport.json)),
  h('p', { class: 'mute text' }, U.passport.intro), h('p', { class: 'small', id: 'passState', role: 'status' }), h('progress', { id: 'passBar', max: 1, class: 'hide', 'aria-label': U.passport.title }), h('div', { id: 'passTable' }));
const passed = () => stock.find(i => i.sha256 === shown) || stock.find(i => i.sha256 === st?.image?.sha256) || stock[0];
async function makePassport(long = false) { const i = passed(); if (i) await startJob('passport', { sha256: i.sha256, long }); }
async function loadPassport() {
  const i = passed(); passportOf = i?.sha256; const r = i && await call('/api/passport?sha256=' + i.sha256).catch(() => null);
  if (passportOf !== i?.sha256) return;
  passport = r; showPassport();
}
const drawPassport = () => loadPassport();
const volts = code => unit(code * (S.board.values.adc_scale.measured ?? S.board.values.adc_scale.expected) / 1023, 'V', 2);
const seconds = x => unit(x, 's', x % 1 ? x < .1 ? 3 : 1 : 0);
const chassis = size => U.passport.chassis[size];
/* a finding -> [what it is, the answer, a note]: the words are here, the numbers come from core/passport.py */
const FINDING = {
  build: (v, p) => [v.version || v.label, `SHA-256 ${v.sha256}. ${v.altered ? U.shelf.altered : v.known ? p.whole : U.shelf.unchecked}`],
  start: (v, p, x) => [v.main ? fmt(p.main, count(v.main.executed), num(v.main.time, 3)) : p.no_main, [v.first && fmt(p.first, v.first), v.main && x.from_list && p.main_list].filter(Boolean).join('. ')],
  addresses: (v, p, x) => { const lost = v.filter(a => a[1] === null).length; return [lost ? fmt(p.some, v.length - lost, v.length) : fmt(p.every, v.length), h('table', { class: 'mini' }, h('tbody', {}, v.map(([n, a, found]) => h('tr', {}, h('td', {}, S.missing[n]), h('td', { class: 'mono' }, adr(a)), h('td', {}, a === null || x.how === 'code' ? '' : found === a ? p.confirmed : p.only_table)))))]; },
  keys: (v, p, x) => [v.keyboard ? fmt(p.keys, chassis(v.keyboard), v.letters) : p.strange_keys, fmt(p.keys_more, adr(x.at), v.empty)],
  typed: (v, p) => { const o = Object.entries(v.other); return [fmt(p.typed, v.keys - o.length, v.keys, chassis(v.keyboard)), o.length && `${p.other} ${o.map(([k, n]) => `${k}: ${n ?? U.keyboard.silent}`).join(', ')}`]; },
  windows: (v, p, x) => [p.windows, fmt(p.windows_more, v, adr(x.at))],
  polls: (v, p) => [[v.period && fmt(p.period, seconds(v.period)), v.silent.every(Boolean) && fmt(p.silent, ...v.silent.map(x => unit(x * 1000, 'ms'))), v.full && fmt(p.full, unit(v.full / 1000, 'A', 2))].filter(Boolean).join('; '),
    [h('div', {}, p.first_words, ' ', wordSpans(v.words.map(w => 'W' + w))), v.wake.length ? h('div', {}, p.wake, ' ', wordSpans(v.wake.map(w => 'W' + w))) : null]],
  rating: (v, p) => [h('table', { class: 'mini' }, h('tbody', {}, v.map(([code, w], i) => h('tr', {}, h('td', {}, `${code}–${i + 1 < v.length ? v[i + 1][0] - 1 : 1023}`), h('td', {}, i ? fmt(p.from, volts(code)) : ''), h('td', { class: 'mono' }, w === null ? '—' : '3F=' + hex(w)), h('td', {}, w === null ? '' : unit(w / 1000, 'A', 2)))))), p.rating_more],
  charge: (v, p, x) => edgeOf(v, p, x, y => percent(y)), heat: (v, p, x) => edgeOf(v, p, x, y => adr(y, 2)),
  step: (v, p) => [v.length > 2 ? fmt(p.steps, v.slice(1, -1).map(w => unit(parseInt(w.slice(3), 16) / 1000, 'A', 2)).join(', ')) : p.no_step, wordSpans(v.map(w => 'W' + w))],
  hold: (v, p, x) => [v.seconds === null ? fmt(p.holds, seconds(x.looked)) : fmt(p.lets_go, seconds(v.seconds))],
  fan: (v, p) => [v.own ? p.fan : p.no_fan],
  blind: (v, p, x) => [v.seconds === null ? fmt(p.holds, seconds(x.looked)) : fmt(p.goes_out, seconds(v.seconds))],
  wait: (v, p, x) => [v.limit === null ? fmt(p.late, seconds(x.looked)) : fmt(p.gives_up, seconds(v.limit)), v.stage !== null && fmt(p.stage, adr(v.stage, 2), S.stage[v.stage]?.[0] || '')]
};
const edgeOf = (v, p, x, say) => [fmt(p[x.id], say(v.edge)), [x.at ? h('div', {}, fmt(p.compare, adr(x.at), x.text)) : null, ...v.words.map((w, i) => w.length ? h('div', {}, fmt(U.hood.why.words, say([v.good, v.bad][i])) + ': ', wordSpans(w.map(y => 'W' + y))) : null)]];
const findingName = x => U.passport.items[x.id] || fmt(U.passport.wait, known(x.line || x.id.slice(5)).simple);
function finding(x) {
  const p = U.passport; if (x.skipped) return [findingName(x), p.skipped]; if (x.value === null) return [findingName(x), p.nothing];
  return [findingName(x), ...FINDING[x.line ? 'wait' : x.id](x.value, p, x)];
}
const GROUP = { build: 'what', start: 'what', addresses: 'what', keys: 'keys', typed: 'keys', windows: 'talk', polls: 'talk', rating: 'limits', charge: 'limits', heat: 'limits', step: 'limits', hold: 'guards', fan: 'guards', blind: 'guards' };
function showPassport() {
  const p = U.passport, i = passed(); flip($.passportCard, 'hide', !i); if (!i) return;
  const mine = job?.kind === 'passport' && job.running && job.stamp.sha256 === i.sha256, items = passport?.items || [], done = !!passport?.done && !mine, at = mine && job.progress, runs = i.verdict.startsWith('runs');
  put($.passTitle, `${p.title}: ${i.version || i.label}`); put($.passRun, items.length ? p.again : p.make); flip($.passRun, 'main', !items.length); $.passRun.disabled = $.passLong.disabled = !!job?.running || !runs;
  flip($.passLong, 'hide', !done || passport.long); for (const b of [$.passText, $.passJson]) flip(b, 'hide', !done);
  flip($.passBar, 'hide', !at || at.id === null); if (at) $.passBar.value = at.progress;
  put($.passState, !runs ? S.verdict_more[i.verdict].replace('{}', adr(i.probe.address)) : at?.native ? p.native_now : at?.id ? fmt(p.now, findingName(at)) : mine ? p.now_short : job?.kind === 'passport' && job.error ? job.error : done ? '' : link.slow?.() || p.idle);
  const native = done && passport.native, differs = new Set(native ? native.differs : []), groups = Object.keys(p.groups).map(g => [g, items.filter(x => (GROUP[x.id] || 'waits') === g)]).filter(([, l]) => l.length);
  $.passTable.replaceChildren(...!items.length ? [] : [done ? h('p', { class: 'verdict ' + (differs.size ? 'warn' : 'plain'), style: 'margin:8px 0;white-space:normal' }, native ? differs.size ? fmt(p.differs, native.version, differs.size) : fmt(p.same, native.version) : i.kin === 'native' ? p.is_native : p.no_native) : '',
    ...groups.map(([g, list]) => h('div', { class: 'passgroup' }, h('h3', {}, p.groups[g]), h('table', { class: 'wide pass' }, h('tbody', {}, list.map(x => { const [name, answer, note] = finding(x); return h('tr', { class: differs.has(x.id) ? 'other' : '' }, h('td', {}, name, differs.has(x.id) && h('div', { class: 'small differs' }, p.not_native)), h('td', {}, h('b', {}, answer), note && h('div', { class: 'small' }, note)), h('td', { class: 'small how' }, x.skipped ? '' : p.how[x.how])); })))))]);
}
/* JSON is codes and numbers, equal in every language; the text is for a person */
const plainText = e => e === null || e === undefined || e === false ? '' : Array.isArray(e) ? e.map(plainText).filter(Boolean).join('\n    ') : !e.nodeType ? String(e) : e.tagName === 'TABLE' ? [...e.querySelectorAll('tr')].map(r => [...r.children].map(c => c.textContent).join('  ')).join('\n    ') : [...e.childNodes].map(c => c.textContent).join(' ').replace(/\s+/g, ' ');
function savePassport(json) {
  const i = passed(), name = 'passport-' + (i.version || i.sha256.slice(0, 8)), p = U.passport, native = passport.native;
  if (json) return save(JSON.stringify({ format: 'x415sim-passport-1', sha256: i.sha256, version: i.version, items: passport.items, native: native || null }, null, 1), name + '.json', 'application/json');
  const out = [`${p.title}: ${i.version || i.label}`, p.intro, ''];
  for (const x of passport.items) { const [a, b, c] = finding(x), more = c && (Array.isArray(c) && c[0]?.classList?.contains('word') ? c.map(w => w.textContent).join('  ') : plainText(c)); out.push(`${a}: ${plainText(b)}${x.skipped ? '' : ` [${p.how[x.how]}]`}`); if (more) out.push('    ' + more); }
  if (native) out.push('', native.differs.length ? `${fmt(p.differs, native.version, native.differs.length)} ${native.differs.map(id => findingName(passport.items.find(x => x.id === id))).join('; ')}` : fmt(p.same, native.version));
  save(out.join('\n').replace(/\n/g, '\r\n') + '\r\n', name + '.txt', 'text/plain');
}

/* what the loader did, step by step */
function journal(i) {
  const j = U.shelf.steps, src = i.source, rows = [], add = (text, at) => rows.push(h('li', {}, text, at !== undefined && h('button', { class: 'mono', onclick: () => { if (st.image?.sha256 === i.sha256) hexGo(at); else use(i).then(() => hexGo(at)); } }, 'hex'))), h6 = v => adr(v, 6);
  add(fmt(j.file, src.name, count(src.size), src.sha256.slice(0, 16) + '…')); if (src.zip) add(fmt(j.zip, i.file, count(i.body), i.body_sha256.slice(0, 16) + '…')); if (i.tail) add(j.tail);
  add(fmt(j.label, i.label, h6(i.label_at)), 0x90); add(fmt(j.start, h6(i.offset), count(i.size))); add(fmt(j.load, adr(i.size - 1)), 0); if (i.probe.first) add(fmt(j.reset, i.probe.first), 0);
  if (i.signature) add(fmt(j.signature, adr(i.signature.at), i.signature.bytes, i.signature.sum), i.signature.at); else add(j.no_signature); if (i.version) add(fmt(j.version, i.version)); add(i.known ? j.known : j.search);
  for (const [n, a] of Object.entries(i.addresses)) if (a !== null) add(fmt(j.table, S.missing[n], adr(a)), a); if (i.missing.length) add(fmt(j.missing, i.missing.map(m => S.missing[m]).join(', ')));
  add(i.probe.main ? fmt(j.main, count(i.probe.main.executed), num(i.probe.main.time, 3)) : j.no_main); add(fmt(j.end, S.verdict[i.verdict]));
  const w = Math.max(0.6, i.size / i.body * 100), x = Math.min(100 - w, i.offset / i.body * 100);
  return h('details', {}, h('summary', {}, U.shelf.journal), h('p', { class: 'small' }, U.shelf.map), h('div', { class: 'filemap' }, h('i', { style: `left:${x}%;width:${w}%` })), h('div', { class: 'mapscale small mono' }, h('span', { style: 'left:0' }, i.offset / i.body > .12 ? '0' : ''), h('span', { style: `left:${Math.min(84, x)}%` }, h6(i.offset)), h('span', { style: 'right:0' }, i.offset / i.body < .8 ? h6(i.body) : '')), h('ol', {}, rows));
}
start();
