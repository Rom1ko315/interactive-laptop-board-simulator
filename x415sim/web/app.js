'use strict';
/* The page. Everything a person reads comes from strings.json in the chosen language, numbers and codes come from the core;
   untrusted text goes in through textContent only. */
let jobTotal = 21, S, U, st = null, stream = 'charger', tab = 'bench', look = null, picked = null, lost = 0, job = null, jobTimer = 0;
let $ = {};                                     // named elements; new ones after every build()
const NS = 'http://www.w3.org/2000/svg';

function h(tag, props = {}, ...children) {
  const svg = ['svg', 'g', 'path', 'rect', 'line', 'text', 'circle', 'foreignObject'].includes(tag);
  const e = svg ? document.createElementNS(NS, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'id') { $[v] = e; e.id = v; }
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.setAttribute('class', v);
    else if (k in e && !svg && k !== 'list') e[k] = v;
    else e.setAttribute(k, v);
  }
  for (const c of children.flat(9)) if (c !== null && c !== undefined && c !== false) e.append(c.nodeType ? c : String(c));
  return e;
}
const put = (e, text) => { text = String(text); if (e.textContent !== text) e.textContent = text; };
const flip = (e, name, on) => { if (e.classList.contains(name) !== !!on) e.classList.toggle(name, !!on); };
const fmt = (s, ...a) => a.reduce((t, x) => t.replace('{}', x), s);
/* A quantity and a count are written differently: 4096 mA, but 14,098 lines. How, says the "format" part of the strings. */
const num = (x, d = 0) => Number(x).toLocaleString(S.format.locale, { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: !!S.format.thousands });
const count = x => Number(x).toLocaleString(S.format.locale);
const unit = (x, name, d = 0) => `${num(x, d)} ${S.unit[name]}`;
const percent = (x, d = 0) => fmt(S.format.percent, num(x, d));
const hex = (x, n = 4) => x === null || x === undefined ? '—' : Number(x).toString(16).toUpperCase().padStart(n, '0');
const clock = t => { const m = Math.floor(t / 60); return m + ':' + (t - 60 * m).toFixed(1).padStart(4, '0').replace('.', S.format.decimal); };

/* Where the core is: behind the server, or in a worker of this very page (site.js, only in the version without a server). Nothing else here knows it.
   What only the other link can do it offers as functions of its own, and the page asks ``link.something?.()``. */
const SERVER = {
  async ask(path, body, raw) {
    const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'X-Simulator': '1' }, body: raw ? body : JSON.stringify(body) });
    return r.json();
  },
  words: lang => SERVER.ask('/strings.json' + (lang ? '?lang=' + lang : '')),
  gone: () => U.no_server
};
const link = window.NO_SERVER || SERVER, call = link.ask;
const refusal = r => r.code && S.errors[r.code] ? fmt(S.errors[r.code], r.about ?? '') : r.error;
const act = (name, more = {}) => call('/api/do', { do: name, ...more }).then(r => { if (r.error) toast(refusal(r)); return refresh().then(() => r); }).catch(() => {});
const set = values => act('set', { values });
let toastTimer;
function toast(text, seconds = 5) {
  document.querySelector('.toast')?.remove();
  const e = h('div', { class: 'toast', role: 'status' }, text);
  document.body.append(e); clearTimeout(toastTimer); toastTimer = setTimeout(() => e.remove(), seconds * 1000);
}
/* Where a number or a decision comes from: a small sign, its meaning in the tip and at a touch, and once for all in the footer */
const SHAPE = { fw: () => h('rect', { x: 2.5, y: 2.5, width: 9, height: 9, rx: 1.5 }), rec: () => [h('circle', { cx: 7, cy: 7, r: 5 }), h('circle', { cx: 7, cy: 7, r: 1.6, class: 'core' })], meas: () => h('circle', { cx: 7, cy: 7, r: 5 }), own: () => h('path', { d: 'M7 1.6L12.4 7L7 12.4L1.6 7Z' }), exp: () => h('circle', { cx: 7, cy: 7, r: 4.8 }) };
const sign = kind => h('svg', { viewBox: '0 0 14 14', width: 14, height: 14, class: 'sign ' + kind, 'aria-hidden': 'true' }, SHAPE[kind]());
const tag = kind => h('button', { type: 'button', class: 'mark', title: `${U.tag[kind]}. ${U.tag_more[kind]}`, 'aria-label': U.tag[kind], onclick: ev => { ev.preventDefault(); ev.stopPropagation(); openBubble(ev, h('h2', { class: 'row' }, sign(kind), U.tag[kind]), h('p', { style: 'margin-top:6px' }, U.tag_more[kind])); } }, sign(kind));
const tags = kinds => kinds ? h('span', { class: 'marks' }, kinds.split(' ').map(tag)) : null;             /* a card may mix the work of the firmware and of the model */
const card = (title, kinds, ...body) => h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, title), tags(kinds)), body);
const table = (heads, rows, more = {}) => h('table', { class: 'wide', ...more }, heads && h('thead', {}, h('tr', {}, heads.map(t => h('th', {}, t)))), h('tbody', {}, rows.map(r => { if (heads) [...r.children].forEach((c, i) => { if (heads[i]) c.dataset.th = heads[i]; }); return r; })));       /* on a narrow page a row becomes a card, and data-th its captions */
const adr = (x, n = 5) => x === null || x === undefined ? '—' : '0x' + hex(x, n);

/* --- controls bound to one option of the simulator --- */
const bound = [];
function check(option, text, title) {
  const box = h('input', { type: 'checkbox', onchange: () => set({ [option]: box.checked }) });
  bound.push((c, s) => { box.checked = option === 'autostart' ? s.cleared : c[option]; });         /* the laptop itself changes this one */
  return h('label', { class: 'check', title }, box, h('span', {}, text));
}
function slider(option, text, min, max, step, show) {
  const value = h('span', {}, ''), range = h('input', { type: 'range', min, max, step, 'aria-label': text });
  let timer = 0, own = 0;
  range.addEventListener('input', () => { own = Date.now(); put(value, show(+range.value)); clearTimeout(timer); timer = setTimeout(() => set({ [option]: +range.value }), 60); });
  bound.push((c, s) => { if (Date.now() - own < 700) return; const v = option === 'charge' ? s.battery.charge : c[option]; if (+range.value !== v) range.value = v; put(value, show(v)); });
  return h('label', { class: 'field' }, h('span', {}, text), value, range);
}
function entry(option, text, kind = 'number', base = 10) {
  const box = h('input', { type: kind, size: 9, step: 'any', style: 'width:112px', 'aria-label': text });
  box.addEventListener('change', () => set({ [option]: base === 16 ? parseInt(box.value, 16) || 0 : kind === 'number' ? +box.value : box.value }));
  bound.push(c => { if (document.activeElement !== box) { const v = base === 16 ? hex(c[option]) : String(c[option]); if (box.value !== v) box.value = v; } });
  return h('label', { class: 'field' }, h('span', {}, text), box);
}
function choice(option, items) {
  const buttons = items.map(([v, text]) => h('button', { onclick: () => set({ [option]: v }) }, text));
  bound.push(c => buttons.forEach((b, i) => { flip(b, 'on', c[option] === items[i][0]); b.setAttribute('aria-pressed', c[option] === items[i][0]); }));
  return h('div', { class: 'group' }, buttons);
}
function select(option, items, text) {
  const box = h('select', { 'aria-label': text, class: 'wide', onchange: () => set({ [option]: box.value }) }, items.map(([v, t]) => h('option', { value: v }, t)));
  bound.push(c => { if (box.value !== c[option]) box.value = c[option]; });
  return h('label', { class: 'field' }, h('span', {}, text), h('span'), box);
}

/* --- header --- */
const TABS = ['bench', 'board', 'hood', 'check'];
const SPEEDS = [0.1, 1, 5, 1000];
const LANGS = { en: 'EN', ru: 'RU' };
function header() {
  const head = U.head, power = h('button', { class: 'headpower', title: U.power.button, 'aria-label': U.power.button }, '⏻');
  hold(power, () => act('power', { down: true }), () => act('power', { down: false }));
  return h('header', {},
    h('div', { class: 'row top' },
      h('div', { class: 'brand' }, h('b', {}, U.title), h('span', {}, U.subtitle)),
      h('button', { class: 'state', id: 'state', title: head.state_more, onclick: () => { const to = whereTo(); if (to) goTo(to); } }, h('i'), h('b', { id: 'stateName' }), h('span', { id: 'stateMore', class: 'small' }), h('code', { id: 'stateReal', class: 'real' }), h('span', { id: 'stateGo', class: 'go' }, '→')),
      h('button', { id: 'fwButton', class: 'right', title: head.firmware_more, onclick: () => open('shelf') }, h('span', { class: 'small' }, head.firmware), ' ', h('b', { id: 'fwName', class: 'mono' })),
      h('div', { class: 'group', id: 'langs', role: 'group', 'aria-label': head.language }, Object.entries(LANGS).map(([k, t]) => h('button', { class: k === S.lang ? 'on' : '', 'aria-pressed': k === S.lang, lang: k, onclick: () => speak(k) }, t)))),
    h('div', { class: 'row second' },
      h('nav', { role: 'tablist', 'aria-label': head.pages, onkeydown: walkTabs }, TABS.map(t => h('button', { id: 'tab_' + t, role: 'tab', 'aria-controls': 'page_' + t, onclick: () => open(t) }, U.tabs[t]))),
      h('div', { class: 'row clockwork right' }, power,
        h('span', { class: 'mono', id: 'time', title: U.model_time }), h('span', { class: 'small', id: 'rate', title: link.pace?.() }),
        h('div', { class: 'group', id: 'speeds', role: 'group', title: link.pace?.() || U.speed_more, 'aria-label': U.speed_more }, SPEEDS.map(v => h('button', { onclick: () => act('speed', { value: v }) }, v < 1000 ? '×' + num(v, v < 1 ? 1 : 0) : U.max))),
        h('button', { id: 'pause', onclick: () => act('pause', { on: !st?.paused }) }, U.pause),
        h('button', { title: U.restart_more, onclick: () => act('reset') }, U.restart), runMenu())));
}
function walkTabs(e) {
  const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!by) return;
  e.preventDefault(); const next = TABS[(Math.max(0, TABS.indexOf(tab)) + by + TABS.length) % TABS.length]; open(next); $['tab_' + next].focus();
}
function open(name) {
  if (name !== tab) scrollTo(0, 0);              /* another page begins at its top; whoever wants a place on it scrolls afterwards */
  tab = name; const known = TABS.includes(name);
  for (const t of [...TABS, 'shelf']) flip($['page_' + t], 'hide', t !== name);
  for (const t of TABS) { flip($['tab_' + t], 'on', t === name); $['tab_' + t].setAttribute('aria-selected', t === name); $['tab_' + t].tabIndex = t === name || !known && t === TABS[0] ? 0 : -1; }
  flip($.fwButton, 'on', name === 'shelf'); $.fwButton.setAttribute('aria-pressed', name === 'shelf');
  if (name === 'shelf') shelf();
  return refresh();
}
/* what a hand can do on this page, in one line on top of it, and where to find it */
const can = (name, jumps = []) => h('div', { class: 'can' }, h('p', {}, h('b', {}, U.can.title), ' ', U.can[name]), jumps.length ? h('div', { class: 'row jumps' }, jumps.map(([id, text]) => h('button', { onclick: () => { const d = $[id].querySelector('details:not([open])'); if (d && !$[id].querySelector('details[open]')) d.open = true; $[id].scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth', block: 'start' }); } }, text))) : null);
const calm = matchMedia('(prefers-reduced-motion: reduce)');

/* --- the state in the header leads to the place it speaks about --- */
const STAGE_POINT = { 80: 'I4', 81: 'I1', 86: 'I2', 87: 'I3' };
const isWrong = id => { const [now, should] = st.rails.points[id]; return JSON.stringify(now) !== JSON.stringify(should); };
function whereTo() {
  if (!st) return null;
  const { code, stage } = st.status, wrong = ids => ids.find(isWrong);
  if (code === 'no_image' || code === 'unknown') return { tab: 'shelf', id: 'drop' };
  if (code === 'crash') return { tab: 'hood', id: 'asm' };
  if (code === 'no_power' || code === 'released') return { tab: 'bench', id: 'powerCard' };
  if (code === 'held_hot' || code === 'held_stuck') return { tab: 'bench', id: 'sensorCard' };
  if (code === 'held_button') return { tab: 'bench', id: 'powerbtn' };
  if (code === 'no_memory') return { tab: 'board', point: wrong(['2V5', '1V2', 'VTT', 'CORE', '3VS']) || 'CORE' };
  if (code === 'reset_held') return { tab: 'board', point: wrong(['I3', 'PWROK', 'SYSPWROK', 'I2']) || 'SYSPWROK' };
  if (code !== 'waiting' && code !== 'stuck') return null;
  if (STAGE_POINT[stage]) return { tab: 'board', point: STAGE_POINT[stage] };
  const held = wrong(stage === 0x52 ? ['PWROK', 'SYSPWROK', 'RSMRST', 'I2', 'I3'] : ['RSMRST', 'I4', 'I1']); return held ? { tab: 'board', point: held } : { tab: 'board', id: 'n_chipset' };       /* the chipset is waited for: is it held by a line, or silent itself? */
}
async function goTo(to) {
  if (to.point) point = to.point;
  await open(to.tab); const e = $[to.id || 'p_' + to.point]; if (!e) return;
  e.scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth', block: 'center' }); e.focus?.({ preventScroll: true });
  e.classList.remove('found'); void e.getBoundingClientRect(); e.classList.add('found'); setTimeout(() => e.classList.remove('found'), 3200);
}

/* --- the first minute: one byte of the real firmware, one key, one letter --- */
let heroBytes = {};
function hero() {
  const f = U.first, more = h('details', { class: 'more' }, h('summary', {}, f.more), h('p', {}, U.intro.text));
  return h('section', { class: 'card hero', id: 'hero' },
    h('div', { class: 'head' }, h('h2', {}, f.title), tags('fw')),
    h('p', { class: 'mute', id: 'heroLead' }, f.lead),
    h('div', { class: 'proof', id: 'heroProof' },
      h('div', {}, h('div', { class: 'small' }, f.byte), h('button', { class: 'mono link', id: 'heroAddress', title: f.show_byte, onclick: () => hexGo(st.image.first.address) }), h('div', { class: 'swap mono' }, h('span', { id: 'heroOld' }), h('i', {}, '→'), h('b', { id: 'heroNew' })), h('div', { class: 'strip mono', id: 'heroStrip', 'aria-hidden': 'true' })),
      h('div', {}, h('div', { class: 'small' }, f.key), h('div', { class: 'cap', id: 'heroKey' }), h('div', { class: 'small', id: 'heroPlace' })),
      h('div', {}, h('div', { class: 'small' }, f.typed), h('div', { class: 'swap' }, h('span', { id: 'heroBefore' }), h('i', {}, '→'), h('b', { id: 'heroAfter' })), h('div', { class: 'small', id: 'heroCodes' }))),
    h('div', { class: 'row' }, h('button', { class: 'main', id: 'heroGo', onclick: heroGo }), h('button', { id: 'heroBack', onclick: heroBack }, f.back),
      h('label', { class: 'row small', id: 'heroPick' }, h('span', { id: 'heroPickText' }), h('select', { id: 'heroLetter', onchange: heroGo })), h('span', { class: 'small grow', id: 'heroSays', role: 'status' })), more);
}
const heroReady = f => st.picture && !st.paused && st.cfg.keyboard === f.keyboard && !st.muted[f.key];
const heroPresses = f => st.keys.filter(k => k.key === f.key && k.at === f.address && k.names.length);
async function heroGo() {
  const f = st?.image?.first; if (!st?.image) return open('shelf'); if (!f.ok) return act('scenario', { id: 'dec31' });
  if (!heroReady(f) || !heroPresses(f).length) return act('speed', { value: 1 }).then(() => act('scenario', { id: 'byte' }));         /* from the start, the same every time; afterwards on the running laptop */
  await act('poke', { address: f.address, bytes: [f.letters[$.heroLetter.value] ?? f.letters[f.wanted]] }); return act('key', { name: f.key });
}
async function heroBack() { const f = st.image.first; await act('poke', { undo: f.address }); if (heroReady(f)) return act('key', { name: f.key }); }
function drawHero() {
  const w = U.first, f = st.image?.first, ok = !!f?.ok, patch = ok && st.patches.find(p => p.address === f.address);
  flip($.heroProof, 'hide', !ok); flip($.heroBack, 'hide', !patch); put($.heroLead, !st.image ? w.no_image : ok ? w.lead : w.why[f.why]);
  put($.heroGo, !st.image ? w.load : !ok ? w.other : patch ? w.again : w.go); flip($.heroGo, 'main', !patch);
  if (!ok) { flip($.heroPick, 'hide', true); return put($.heroSays, ''); }
  const presses = heroPresses(f), before = presses.findLast(k => k.byte === f.old), after = presses.findLast(k => k.byte !== f.old), last = presses.at(-1), letter = k => k ? k.names[0][0] : '?', playing = st.scenario?.id === 'byte' && !st.scenario.finished;
  put($.heroAddress, adr(f.address)); put($.heroOld, hex(f.old, 2)); put($.heroNew, patch ? hex(patch.new, 2) : '?'); flip($.heroNew, 'changed', patch);
  put($.heroKey, f.key); put($.heroPlace, fmt(w.place, f.column, f.row)); put($.heroBefore, letter(before)); put($.heroAfter, patch ? letter(after?.byte === patch.new ? after : null) : '?'); flip($.heroAfter, 'changed', patch && after);
  put($.heroCodes, last ? fmt(w.sent, last.codes.map(c => hex(c, 2)).join(' ')) : w.not_yet);
  flip($.heroPick, 'hide', !patch); put($.heroPickText, fmt(w.pick, f.key)); $.heroGo.disabled = playing;
  if (!$.heroLetter.children.length) $.heroLetter.append(...Object.keys(f.letters).filter(x => x !== f.key).map(x => h('option', { value: x }, x)));
  if (patch && document.activeElement !== $.heroLetter) { const now = Object.keys(f.letters).find(x => f.letters[x] === patch.new); if (now) $.heroLetter.value = now; }
  const strange = patch && after && after.byte === patch.new && f.letters[after.names[0][0]] !== patch.new;
  put($.heroSays, playing ? U.scenarios.captions[st.scenario.caption] : st.muted[f.key] ? fmt(U.keyboard[st.muted[f.key][0]], st.muted[f.key][1]) : strange ? w.strange : patch ? fmt(w.yours, f.key) : before && !patch && after ? fmt(w.returned, f.key) : '');
  const at = f.address & ~7, key = at + ':' + st.revision + ':' + st.image.sha256;
  if (heroBytes.key !== key) { heroBytes = { key }; call(`/api/memory?at=${at.toString(16)}&n=8`).then(r => { if (r.bytes) $.heroStrip.replaceChildren(...r.bytes.map((b, i) => h('span', { class: at + i === f.address ? 'here' : '' }, hex(b, 2)))); }); }
}

/* --- bench: left column --- */
function hold(button, down, up) {
  button.addEventListener('pointerdown', e => { e.preventDefault(); button.setPointerCapture(e.pointerId); down(); });
  for (const n of ['pointerup', 'pointercancel']) button.addEventListener(n, up);
  button.addEventListener('keydown', e => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); e.stopPropagation(); down(); } });
  button.addEventListener('keyup', e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); up(); } });
}
const WATTS = [['33', 100, 33], ['45', 100, 56], ['65', 100, 130], ['90', 100, 330], ['120', 100, 900]];
function wattChoice() {
  const buttons = WATTS.map(([w, t, b]) => h('button', { onclick: () => set({ r_top: t, r_bottom: b }).then(() => act('repower')) }, w));
  WATTS[1][1] = S.defaults.r_top; WATTS[1][2] = S.defaults.r_bottom;
  bound.push(c => buttons.forEach((b, i) => flip(b, 'on', c.r_top === WATTS[i][1] && c.r_bottom === WATTS[i][2])));
  return h('div', { class: 'group' }, buttons);
}
const named = (id, make) => (...a) => { const e = make(...a); e.id = id; e.tabIndex = -1; return $[id] = e; };
function left() {
  const p = U.power, b = U.battery, n = U.sensors, f = U.faults;
  return h('div', { class: 'column' },
    h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, U.scenarios.title), tags('fw own')),
      h('div', { class: 'scen', id: 'scen' }), h('div', { class: 'caption hide', id: 'caption', role: 'status' })),
    named('powerCard', card)(p.title, 'own', check('adapter', p.adapter), check('lid', p.lid), check('autostart', p.autostart, p.autostart_hint),
      h('div', { class: 'row', style: 'margin-top:6px' }, h('button', { class: 'main', onclick: () => act('power', { seconds: 0.2 }) }, p.press),
        h('button', { id: 'os_shutdown', title: p.os, onclick: () => act('os', { what: 'shutdown' }) }, p.shutdown),
        h('button', { id: 'os_reboot', title: p.os, onclick: () => act('os', { what: 'reboot' }) }, p.reboot),
        h('button', { id: 'os_sleep', title: p.os, onclick: () => act('os', { what: st.asleep ? 'wake' : 'sleep' }) }, p.sleep)),
      h('div', { class: 'field', title: p.watts_hint }, h('span', {}, p.watts), h('span'), wattChoice())),
    card(b.title, 'own', choice('battery', [['ok', b.ok], ['none', b.none], ['silent', b.silent]]),
      slider('battery_speed', b.speed, 0, 200, 1, v => v ? '×' + v : b.off),
      h('details', {}, h('summary', {}, b.more),
        entry('maker', b.maker, 'text'), h('p', { class: 'small' }, b.maker_hint), entry('battery_name', b.name, 'text'),
        check('status_manual', b.status + ': ' + b.manual), entry('status', b.status, 'text', 16))),
    named('sensorCard', card)(n.title, 'own', check('board_sensor', n.board), slider('board_temp', n.board_temp, 0, 120, 1, v => unit(v, 'C')),
      h('p', { class: 'small', id: 'sensorLimit' }), select('thermal_out', Object.entries(n.outs), n.out),
      check('thermistors', n.therm, n.therm_hint), slider('thermistor_code', n.therm_code, 0, 255, 1, v => '0x' + hex(v, 2) + ' ' + (v <= 0x50 ? n.therm_hot : n.therm_ok)),
      h('p', { class: 'small' }, n.therm_hint)),
    card(f.title, 'own', h('h3', {}, f.missing), ['I4', 'I1', 'I2', 'I3'].map(x => { const c = check('no_' + x, ''); c.append(sig(x)); return c; }), h('h3', { style: 'margin-top:8px' }, f.silent), check('chipset_silent', f.chipset), check('charger_silent', f.charger), check('cpu_silent', f.cpu),
      select('computer', [['windows', f.windows], ['bios', f.bios], ['none', f.none]], f.computer)));
}

/* --- bench: the laptop --- */
const LINES = {
  14: [['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Print Screen', 'Delete'],
    ['`', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', ['Backspace', 2]],
    [['Tab', 1.5], 'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', '[', ']', ['\\', 1.5]],
    [['Caps Lock', 1.75], 'A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', ';', "'", ['Enter', 2.25]],
    [['Left Shift', 2.25], 'Z', 'X', 'C', 'V', 'B', 'N', 'M', ',', '.', '/', ['Right Shift', 2.75]],
    [['Left Ctrl', 1.25], 'Fn', 'Left Win', ['Left Alt', 1.1], ['Space', 5.2], ['Right Alt', 1.1], ['Right Ctrl', 1.35], 'Left', ['Up', 'Down'], 'Right']]
};
const PAD = [['Num Lock', 'Num /', 'Num *', 'Num -'], ['Num 7', 'Num 8', 'Num 9', 'Num +'], ['Num 4', 'Num 5', 'Num 6', 'Home'], ['Num 1', 'Num 2', 'Num 3', 'End'], [['Num 0', 2], 'Num .', 'Num Enter']];
LINES[15] = LINES[14].map((l, i) => [...l, null, ...(i ? PAD[i - 1] : ['Insert', 'Pause', 'Page Up', 'Page Down'])]);
const SHORT = { 'Print Screen': 'PrSc', 'Delete': 'Del', 'Insert': 'Ins', 'Pause': 'Pau', 'Page Up': 'PgU', 'Page Down': 'PgD', 'Backspace': '⌫', 'Caps Lock': 'Caps', 'Left Shift': 'Shift', 'Right Shift': 'Shift', 'Left Ctrl': 'Ctrl', 'Right Ctrl': 'Ctrl', 'Left Win': '⊞', 'Left Alt': 'Alt', 'Right Alt': 'Alt', 'Space': ' ', 'Left': '←', 'Right': '→', 'Up': '↑', 'Down': '↓', 'Num Lock': 'NL', 'Num Enter': '⏎', 'Home': 'Hm', 'End': 'End' };
const CODES = { Escape: 'Esc', Backquote: '`', Minus: '-', Equal: '=', Backspace: 'Backspace', Tab: 'Tab', BracketLeft: '[', BracketRight: ']', Backslash: '\\', CapsLock: 'Caps Lock', Semicolon: ';', Quote: "'", Enter: 'Enter', ShiftLeft: 'Left Shift', ShiftRight: 'Right Shift', Comma: ',', Period: '.', Slash: '/', Space: 'Space', ArrowLeft: 'Left', ArrowRight: 'Right', ArrowUp: 'Up', ArrowDown: 'Down', Delete: 'Delete', NumpadAdd: 'Num +', NumpadSubtract: 'Num -', NumpadMultiply: 'Num *', NumpadDivide: 'Num /', NumpadDecimal: 'Num .', NumpadEnter: 'Num Enter' };
for (const c of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') CODES['Key' + c] = c;
for (const c of '0123456789') { CODES['Digit' + c] = c; CODES['Numpad' + c] = 'Num ' + c; }
let caps = {}, drawn = null, catching = true;
const heldKeys = new Set();
const keyDown = k => { if (!heldKeys.has(k)) { heldKeys.add(k); act('key', { name: k, down: true }); } };
const keyUp = k => { if (heldKeys.delete(k)) act('key', { name: k, down: false }); };
function drawKeys(size) {
  drawn = size; caps = {};
  const make = (name, width) => {
    const text = SHORT[name] ?? name.replace('Num ', '');
    const e = h('button', { class: 'key' + (text.length > 3 ? ' tiny' : ''), tabIndex: -1, title: name, style: width ? `flex-grow:${width}` : '' }, text);
    hold(e, () => keyDown(name), () => keyUp(name));
    return caps[name] = e;
  };
  $.keys.replaceChildren(...LINES[size].map(line => h('div', { class: 'line' }, line.map(k =>
    k === null ? h('span', { style: 'flex:0 0 5px' }) : !Array.isArray(k) ? make(k) : typeof k[1] === 'number' ? make(...k) : h('div', { class: 'stack' }, k.map(x => make(x)))))));
}
function middle() {
  const k = U.keyboard;
  const fan = h('svg', { viewBox: '0 0 100 100', class: 'fan', 'aria-hidden': 'true' }, h('circle', { cx: 50, cy: 50, r: 47, fill: '#12161b', stroke: '#39424e', 'stroke-width': 2 }),
    h('g', { id: 'blades' }, Array.from({ length: 9 }, (_, i) => h('path', { d: 'M50 50 Q62 26 50 8 Q38 24 50 50', fill: '#4a5563', transform: `rotate(${i * 40} 50 50)` })), h('circle', { cx: 50, cy: 50, r: 12, fill: '#2a313b' })));
  const power = h('button', { class: 'powerbtn', id: 'powerbtn', title: U.power.button, 'aria-label': U.power.button }, '⏻');
  hold(power, () => { flip(power, 'down', true); act('power', { down: true }); }, () => { if (power.classList.contains('down')) { flip(power, 'down', false); act('power', { down: false }); } });
  return h('div', { class: 'column center' }, hero(),
    h('section', { class: 'card laptop' },
      h('div', { class: 'screen', id: 'screen' }, h('div', { class: 'inside' }, h('div', { class: 'big', id: 'screenBig' }), h('div', { class: 'small', id: 'screenSmall' }), h('div', { class: 'typed', id: 'typed' }))),
      h('div', { class: 'deck' }, h('div', { class: 'keys', id: 'keys' }),
        h('div', { class: 'below' },
          h('div', { class: 'row', style: 'flex-wrap:nowrap;gap:16px' }, power, h('div', { class: 'leds' }, [['power', ''], ['charging', 'o'], ['full', 'g']].map(([n, c]) => h('div', { class: 'led ' + c, id: 'led_' + n }, h('i'), U.leds[n])))),
          touchpad(),
          h('div', { class: 'row', style: 'flex-wrap:nowrap;justify-content:flex-end' }, h('div', { style: 'text-align:right' }, h('b', { id: 'rpm', style: 'font-size:18px' }), h('div', { class: 'small' }, U.fan.rpm)), fan))),
      h('div', { class: 'plug' }, h('span', { id: 'plugText', class: 'small' }), h('div', { class: 'gauge' }, h('i', { id: 'gaugeFill' }), h('b', { id: 'gaugeText' })), h('span', { id: 'flow', class: 'small' }), tag('own')), h('div', { id: 'muted', class: 'mutednote hide' })),
    ownPanel(),
    h('div', { class: 'two' },
      h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, k.title), tag('fw')),
        h('div', { class: 'row' }, choice('keyboard', [['14', k.k14], ['15', k.k15]]), h('button', { onclick: () => act('type') }, k.clear)),
        h('label', { class: 'check', style: 'margin-top:6px' }, h('input', { type: 'checkbox', checked: true, id: 'catch', onchange: e => { catching = e.target.checked; } }), h('span', {}, k.catch)),
        h('p', { class: 'small', id: 'match' }),
        h('table', { class: 'regs', style: 'margin-top:8px' }, h('tbody', { id: 'keyinfo' }))),
      h('div', { class: 'column' },
        h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, U.fan.title), h('span', { id: 'fanTag' })), check('finger_on_fan', U.fan.finger), h('p', { class: 'small', id: 'fanHint' })),
        card(U.pad.title, 'rec', h('div', { class: 'mono', id: 'padBytes', style: 'min-height:40px;overflow-wrap:anywhere' }, '—'), h('p', { class: 'small' }, U.pad.bytes)))));
}
function touchpad() {
  const dot = h('b'), label = h('span', {}, U.pad.hint), pad = h('div', { class: 'pad', id: 'pad' }, dot, label), t0 = performance.now();
  const report = (e, on) => {
    const r = pad.getBoundingClientRect(), x = Math.round(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * 3192), y = Math.round(Math.max(0, Math.min(1, (e.clientY - r.top) / r.height)) * 1824);
    dot.style.display = on ? 'block' : 'none'; dot.style.left = x / 31.92 + '%'; dot.style.top = y / 18.24 + '%';
    const scan = Math.round((performance.now() - t0) * 10) & 0xFFFF, w = v => [v & 255, v >> 8];
    const bytes = [0x2B, 0x10, 0x00, 0x04, on ? 3 : 1, ...w(x), ...w(y), ...w(scan), 1, e.buttons & 1].map(v => hex(v, 2)).join(' ') + ' – – – –';
    put($.padBytes, bytes); put(label, on ? `x ${x}  y ${y}` : U.pad.rest);
  };
  pad.addEventListener('pointermove', e => report(e, true)); pad.addEventListener('pointerdown', e => report(e, true)); pad.addEventListener('pointerup', e => report(e, true));
  pad.addEventListener('pointerleave', e => report(e, false));
  return pad;
}

/* --- bench: right column --- */
function right() {
  const f = U.bus.filters;
  return h('div', { class: 'column' },
    h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, U.bus.title), tags('fw own')),
      h('div', { class: 'group', id: 'filters', style: 'margin-bottom:8px' }, Object.keys(f).map(n => h('button', { onclick: () => { stream = n; refresh(); } }, f[n]))),
      h('div', { class: 'bus', id: 'bus' }), h('p', { class: 'small', style: 'margin-top:6px' }, U.bus.hint)),
    h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, U.charger.title), tag('fw')), h('p', { class: 'small' }, U.charger.word_hint), h('table', { class: 'regs' }, h('tbody', { id: 'charger' }))), windowsCard());
}
const rows = new Map();
function keyed(box, items, make, id) {          /* newest on top; rows that stay are not rebuilt, so clicks are never lost */
  const known = box._rows ||= new Map(), keep = new Set(), first = !known.size;
  let before = box.firstChild;
  for (let i = items.length - 1; i >= 0; i--) {
    const key = id(items[i]); keep.add(key);
    let e = known.get(key);
    if (!e) { e = make(items[i]); known.set(key, e); if (!first) e.classList.add('fresh'); }
    e._update?.(items[i]);
    if (e !== before) box.insertBefore(e, before); else before = before.nextSibling;
  }
  for (const [key, e] of known) if (!keep.has(key)) { e.remove(); known.delete(key); }
}
/* a transfer in words: the core gives only codes and numbers, see core/words.py */
function busValue([kind, x]) {
  if (kind === 'A' || kind === 'V') return x ? unit(x, kind, 2) : S.bus.zero;
  return kind === '%' ? percent(x) : kind === 'C' ? unit(x, 'C', x % 1 ? 1 : 0) : kind === 'text' ? fmt(S.bus.quoted, x) : x;
}
function busText(m) {
  const b = S.bus, title = b.who[m.who] || fmt(b.address, hex(m.adr, 2));
  if (m.kind === 'N') return m.fault ? fmt(b.fault[m.fault], title) : b.silent[m.who] || fmt(b.silent_other, title);
  const name = b.registers[m.who]?.[hex(m.reg ?? 0, 2)] || fmt(b.cell, hex(m.reg ?? 0, 2));
  return fmt(m.kind === 'R' ? b.asked : b.ordered, name, busValue(m.value)) + (m.who === 'charger' && m.reg === 0x12 && m.word !== null ? m.word & 1 ? b.charge_off : b.charge_on : '');
}
function message(m) {
  const more = h('span', { class: 'small' }), time = h('time', {}, clock(m.t));
  const e = h('button', { class: 'msg ' + m.kind, onclick: () => inspect(m) }, time, h('span', { class: 'txt' }, busText(m), ' ', regname(m), more), h('span', { class: 'raw' }, m.bytes));
  e._update = x => { if (x.count > 1) put(more, '· ' + fmt(U.bus.times, count(x.count))); };
  return e;
}
function inspect(m) {
  picked = m; look = from(m);
  open('hood');
}

/* --- charts --- */
const CHARTS = [['charge', 1, 1, null], ['volts', 2, 2, null], ['current', 3, 2, 4]];
let asTable = false;
function charts() {
  return h('section', { class: 'card', style: 'margin-top:14px' },
    h('div', { class: 'head' }, h('h2', {}, U.battery.title), tags('own fw'), h('button', { id: 'tableButton', onclick: () => { asTable = !asTable; drawCharts(); } }, U.charts.table)),
    h('div', { class: 'charts', id: 'charts' }, CHARTS.map(([name]) => h('div', { class: 'chart' }, h('h3', {}, U.charts[name]),
      name === 'current' ? h('div', { class: 'legend' }, h('span', {}, h('i', { style: 'background:var(--blue)' }), U.charts.measured), h('span', {}, h('i', { style: 'background:var(--orange)' }), U.charts.limit)) : h('div', { class: 'legend' }, ' '),
      h('div', { id: 'plot_' + name }), h('div', { class: 'tip', id: 'tip_' + name })))),
    h('div', { id: 'chartTable', class: 'hide', style: 'max-height:260px;overflow:auto' }));
}
const scaled = (row, i) => i > 1 ? row[i] / 1000 : row[i];
function ticks(min, max) {
  const raw = (max - min) / 3 || 1, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 5, 10].map(k => k * p).find(k => k >= raw), out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(+v.toFixed(6));
  return out;
}
let lastPlot = 0, hoverAt = null;
function drawCharts() {
  const data = st?.history || [];
  flip($.charts, 'hide', asTable); flip($.chartTable, 'hide', !asTable); put($.tableButton, asTable ? U.charts.chart : U.charts.table);
  if (asTable) {
    const step = Math.max(1, Math.floor(data.length / 40));
    $.chartTable.replaceChildren(h('table', { class: 'wide' }, h('thead', {}, h('tr', {}, [U.charts.time, U.charts.charge, U.charts.volts, U.charts.current, U.charts.limit].map(t => h('th', {}, t)))),
      h('tbody', {}, data.filter((_, i) => i % step === 0 || i === data.length - 1).reverse().map(r => h('tr', {}, [clock(r[0]), num(r[1], 1), num(r[2] / 1000, 2), num(r[3] / 1000, 2), num(r[4] / 1000, 2)].map(t => h('td', {}, t)))))));
    return;
  }
  if (data.length < 2) return;
  for (const [name, col, digits, extra] of CHARTS) {
    const W = $['plot_' + name].clientWidth || 380, H = 150, L = 44, R = 8, T = 8, B = 24, values = data.flatMap(r => extra ? [scaled(r, col), scaled(r, extra)] : [scaled(r, col)]);
    let lo = Math.min(...values), hi = Math.max(...values); const least = { charge: 2, volts: .2, current: .5 }[name];
    if (hi - lo < least) { const m = (hi + lo) / 2; lo = m - least / 2; hi = m + least / 2; }
    if (name === 'charge') { lo = Math.max(0, lo); hi = Math.min(100, Math.max(hi, lo + 1)); }
    const pad = (hi - lo) * .08; lo -= pad; hi += pad;
    const t0 = data[0][0], t1 = data.at(-1)[0] || 1, X = t => L + (W - L - R) * (t - t0) / (t1 - t0 || 1), Y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
    const path = (c, stepped) => data.map((r, i) => (i ? stepped ? `H${X(r[0]).toFixed(1)}V` : 'L' + X(r[0]).toFixed(1) + ' ' : 'M' + X(r[0]).toFixed(1) + ' ') + Y(scaled(r, c)).toFixed(1)).join('');
    const svg = h('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': U.charts[name] },
      ticks(lo, hi).map(v => [h('line', { class: 'grid', x1: L, x2: W - R, y1: Y(v), y2: Y(v) }), h('text', { x: L - 7, y: Y(v) + 4, 'text-anchor': 'end' }, num(v, name === 'charge' ? 0 : hi - lo < 1 ? 2 : 1))]),
      [t0, (t0 + t1) / 2, t1].map((t, i) => h('text', { x: X(t), y: H - 5, 'text-anchor': ['start', 'middle', 'end'][i] }, clock(t))),
      extra && h('path', { d: path(extra, true), fill: 'none', stroke: 'var(--orange)', 'stroke-width': 2 }),
      h('path', { d: path(col), fill: 'none', stroke: 'var(--blue)', 'stroke-width': 2, 'stroke-linejoin': 'round' }));
    const tip = $['tip_' + name];
    if (hoverAt !== null) {
      const r = data.reduce((a, b) => Math.abs(X(b[0]) - L - hoverAt * (W - L - R)) < Math.abs(X(a[0]) - L - hoverAt * (W - L - R)) ? b : a);
      svg.append(h('line', { class: 'cross', x1: X(r[0]), x2: X(r[0]), y1: T, y2: H - B }), h('circle', { cx: X(r[0]), cy: Y(scaled(r, col)), r: 4, fill: 'var(--blue)', stroke: 'var(--card)', 'stroke-width': 2 }));
      tip.replaceChildren(h('b', {}, num(scaled(r, col), digits)), extra ? ` / ${num(scaled(r, extra), 2)}` : '', h('div', { class: 'mute' }, clock(r[0])));
      tip.style.display = 'block'; tip.style.left = Math.min(X(r[0]) + 10, W - 120) + 'px'; tip.style.top = '46px';
    } else tip.style.display = 'none';
    svg.addEventListener('pointermove', e => { const b = svg.getBoundingClientRect(); hoverAt = Math.max(0, Math.min(1, ((e.clientX - b.left) / b.width * W - L) / (W - L - R))); drawCharts(); });
    svg.addEventListener('pointerleave', () => { hoverAt = null; drawCharts(); });
    $['plot_' + name].replaceChildren(svg);
  }
}

/* --- check against the board --- */
const near = t => t.sim !== null && Math.abs(t.sim - t.board) <= t.board * .05;
const pauses = r => { const all = r.flatMap(x => x.times); return [all.filter(near).length, all.length]; };
function checkPage() {
  const c = U.check, list = items => h('ul', { class: 'dots' }, items.map(m => h('li', {}, m))), part = (id, title, ...body) => named(id, card)(title, null, ...body);
  return h('div', { class: 'column' }, can('check', [['checkCard', c.title], ['fullCard', c.full.title], ['missCard', c.misses_title], ['truthCard', U.truth.title], ['valuesCard', U.values.title], ['namesCard', U.names.title]]),
    h('section', { class: 'card', id: 'checkCard' }, h('div', { class: 'head' }, h('h2', {}, c.title), tags('meas fw')), h('p', { style: 'margin-bottom:6px' }, h('b', {}, fmt(c.recorded, 'X515EAU.204'))), h('p', { class: 'mute text' }, c.intro),
      h('div', { class: 'row', style: 'margin-top:10px' }, h('button', { class: 'main', id: 'checkRun', onclick: () => startJob('check') }, c.run), h('span', { id: 'checkState', class: 'mute', role: 'status' })),
      h('p', { id: 'checkStale', class: 'banner hide', style: 'margin:10px 0 0' }), h('p', { id: 'checkOther', class: 'banner hide', style: 'margin:10px 0 0' }), h('div', { id: 'checkTable', style: 'margin-top:10px' })),
    fullCard(),
    h('div', { class: 'two' }, part('missCard', c.misses_title, list(c.misses)), part('limitCard', c.limits_title, h('p', {}, c.limits), h('p', { style: 'margin-top:10px' }, c.gaps))),
    part('truthCard', U.truth.title, h('p', { class: 'mute text', style: 'margin-bottom:8px' }, U.truth.intro), Object.entries(U.truth.groups).map(([kind, title]) => { const list = S.facts.filter(([k]) => k === kind); return h('details', { class: 'facts' }, h('summary', {}, sign(kind), h('b', {}, title), h('span', { class: 'small' }, count(list.length))), h('ul', { class: 'dots' }, list.map(([, text]) => h('li', {}, text)))); })),
    part('valuesCard', U.values.title, h('details', {}, h('summary', {}, fmt(U.values.open, count(Object.keys(S.board.values).length))), valuesTable())),
    part('namesCard', U.names.title, h('details', {}, h('summary', {}, U.names.open), h('input', { type: 'text', placeholder: U.names.search, 'aria-label': U.names.search, class: 'finder', oninput: e => findNames(e.target.value) }), h('table', { class: 'wide names' }, h('tbody', { id: 'nameTable' }, nameRows())), h('p', { class: 'small' }, S.names.register_source))));
}
const wordSpans = (words, marks) => words.map((w, i) => h('span', { onclick: ev => { const m = w.match(/^[WR](..)=(....)$/); if (m) showWord(ev, m[1], parseInt(m[2], 16)); }, class: 'word' + ((marks || []).includes(i) ? ' bad' : '') + (w[0] === 'R' ? ' read' : '') }, w.replace(/^W/, '').replace(/^R/, '→ ').replace(/^S/, '0x90: ').replace(/^B/, '0x16: ')));
/* the three whole recordings */
function fullCard() {
  const f = U.check.full;
  return h('section', { class: 'card', id: 'fullCard' }, h('div', { class: 'head' }, h('h2', {}, f.title), tags('meas fw')), h('p', { class: 'mute text' }, f.intro),
    h('div', { class: 'row', style: 'margin-top:10px' }, h('button', { class: 'main', id: 'fullRun', onclick: () => startJob('timeline') }, f.run), h('span', { id: 'fullState', class: 'mute' })),
    h('p', { id: 'fullStale', class: 'banner hide', style: 'margin:10px 0 0' }), h('p', { id: 'fullOther', class: 'banner hide', style: 'margin:10px 0 0' }), h('div', { id: 'fullTable', style: 'margin-top:10px' }),
    h('h3', { style: 'margin-top:12px' }, f.fitted_title), h('ul', { style: 'padding-left:20px;margin:8px 0' }, f.fitted.map(t => h('li', { style: 'margin:4px 0' }, t))));
}
const rowText = (row, f) => { const m = row.match(/^([RW]) (..) ?(.*)$/); return m && f.rows[m[1] + m[2]] ? fmt(f.rows[m[1] + m[2]], m[3]) : row; };
function drawFull() {
  const f = U.check.full, r = job.results, p = job.progress, total = way => r.filter(x => x.way === way).reduce((s, x) => [s[0] + x.matched, s[1] + x.total], [0, 0]);
  put($.fullState, job.running ? fmt(f.running, p ? f.names[p.id] : '…', p ? Math.floor(100 * p.progress) : 0) : job.error || fmt(U.check.done, num(job.seconds)) + (st.patches.length ? '. ' + U.check.original : ''));
  staleNote($.fullStale);
  const other = r.some(x => x.verdict === 'other'); flip($.fullOther, 'hide', !other); if (other) put($.fullOther, f.other);
  const cell = x => x ? h('td', {}, h('div', { class: 'verdict ' + (x.verdict === 'worse' ? 'bad' : x.verdict === 'other' ? 'plain' : 'good') }, fmt(f.match, count(x.matched), count(x.total))), h('div', { class: 'small' }, fmt(f.poll, count(x.poll[0]), count(x.poll[1]))), h('div', { class: 'small' }, fmt(f.reactions, ...x.reactions)), x.verdict === 'worse' && h('div', { class: 'small' }, f.worse),
    x.problems.length ? h('div', { class: 'small', style: 'margin-top:6px' }, h('div', {}, f.differs), x.problems.map(q => h('div', {}, h('b', {}, num(q.t, 2) + ' ' + f.seconds), ' ', f.side[q.side], ': ', h('span', { class: 'mono' }, rowText(q.row, f)), '. ', f.why[q.why]))) : null) : h('td', { class: 'mute' }, '—');
  $.fullTable.replaceChildren(table([f.what, f.ways.tape, f.ways.model], [...Object.keys(f.names).map(id => h('tr', {}, h('td', { style: 'width:26%' }, h('b', {}, f.names[id]), h('div', { class: 'small' }, f.about[id])), ...['tape', 'model'].map(way => cell(r.find(x => x.id === id && x.way === way))))),
    job.running ? null : h('tr', {}, h('td', {}, h('b', {}, f.all)), ...['tape', 'model'].map(way => h('td', {}, h('b', {}, fmt(f.match, ...total(way).map(n => count(n)))))))].filter(Boolean)));
}
function drawCheck() {
  const c = U.check, all = job.results, r = all.filter(x => x.id !== 'step'), step = all.find(x => x.id === 'step'), kin = st.image?.kin;
  flip($.checkOther, 'hide', kin === 'recorded'); if (kin !== 'recorded') put($.checkOther, fmt(/^native/.test(kin) ? c.native : c.other, st.image?.version || '?'));
  const count = k => r.filter(x => x.verdict === k).length;
  put($.checkState, job.running ? fmt(c.running, r.length) : (job.error || fmt(c.done, num(job.seconds)) + '. ' + fmt(c.total, count('match'), r.length, count('expected'), count('miss')) + '. ' + (step ? c.step[step.verdict] + '. ' : '') + fmt(c.pauses, ...pauses(r))) + (st.patches.length ? '. ' + c.original : ''));
  staleNote($.checkStale);
  $.checkTable.replaceChildren(table([c.what, c.board, c.sim, c.result],
    all.map(x => h('tr', {}, h('td', { style: 'width:23%' }, c.names[x.id], h('div', { class: 'small' }, c.when, ' ', c.when_text[x.when]), x.note && h('div', { class: 'small' }, c.notes[x.note])), h('td', {}, wordSpans(x.board, x.verdict === 'miss' && x.marks)), h('td', {}, wordSpans(x.sim, x.verdict === 'miss' && x.marks)),
      h('td', { style: 'width:21%' }, h('div', { class: 'verdict ' + (x.verdict === 'miss' ? 'bad' : x.verdict === 'expected' || x.when === 'after' ? 'plain' : 'good') }, x.verdict === 'match' ? '✓ ' + (x.when === 'after' ? c.ok_after : c.ok) : x.verdict === 'expected' ? '≠ ' + c.expected : '✗ ' + c.bad), h('div', { class: 'small' }, fmt(c.match, x.matched, x.total)),
        x.times.length ? h('div', { class: 'small', style: 'margin-top:6px' }, h('div', {}, c.gap), x.times.map(t => h('div', {}, t.place.replace(/W/g, ''), ': ', h('b', {}, num(t.board, 2)), ' / ', t.sim === null ? '—' : num(t.sim, 2)))) : '')))));
}
/* an answer belongs to one firmware; the page says so when another one runs now */
const jobStale = () => { const s = job?.stamp; return !!(s?.sha256 && st?.image && (s.sha256 !== st.image.sha256 || job.kind === 'why' && s.revision !== st.revision)); };
function staleNote(e) { flip(e, 'hide', !jobStale()); if (jobStale()) put(e, U.hood.stale); }
async function startJob(kind, body = {}) {
  const r = await call('/api/' + kind, body).catch(() => ({ error: link.gone() }));
  if (r.error) return toast(refusal(r));
  if (!r.ok) return toast(U.head.busy);
  if (r.total) jobTotal = r.total;
  clearInterval(jobTimer); jobTimer = setInterval(watchJob, 400); watchJob();
}
async function watchJob() {
  job = await call('/api/job').catch(() => job);
  if (!job?.kind) return;
  if (job.cancelled) job.error = U.site.cancelled; link.working?.(job);
  for (const b of [$.checkRun, $.fullRun, $.compareRun, $.removedRun, $.whyRun]) b.disabled = job.running;
  ({ check: drawCheck, timeline: drawFull, compare: drawCompare, why: drawWhy, removed: drawRemoved, proof: drawOwn, passport: drawPassport })[job.kind]();
  if (!job.running) clearInterval(jobTimer);
}

/* --- sharing a run: the same file and the same link in every language --- */
const pack = o => btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(o)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const unpack = s => JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0))));
const save = (text, name, type) => { const url = URL.createObjectURL(new Blob([text], { type })); h('a', { href: url, download: name }).click(); setTimeout(() => URL.revokeObjectURL(url), 5000); };
function runMenu() {
  const s = U.share, file = h('input', { type: 'file', accept: '.json', class: 'hide', onchange: async () => { try { offer(JSON.parse(await file.files[0].text())); } catch { toast(s.bad); } file.value = ''; menu.open = false; } });
  const menu = h('details', { id: 'runMenu' }, h('summary', {}, s.menu), h('div', { class: 'sheet' },
    h('button', { onclick: async () => { const r = await call('/api/repro'); if (!r.complete) toast(s.incomplete); save(JSON.stringify(r, null, 1), 'x415-run.json', 'application/json'); menu.open = false; } }, s.file),
    h('button', { onclick: async () => { menu.open = false; const run = await call('/api/repro'), t = pack(run); if (t.length > 6000 || !run.complete) return toast(s.long); const url = location.origin + location.pathname + '#run=' + t; try { await navigator.clipboard.writeText(url); toast(s.copied); } catch { history.replaceState(null, '', location.pathname + location.search + '#run=' + t); toast(s.copied); } } }, s.link),
    h('button', { onclick: () => file.click() }, s.load), file,
    h('h3', {}, U.names.title), h('div', { class: 'group', id: 'nameMode' }, ['simple', 'both', 'real'].map(m => h('button', { onclick: () => nameMode(m) }, U.names[m])))));
  return menu;
}
function fromHash() { try { offer(unpack(location.hash.slice(5))); } catch { toast(U.share.bad); } history.replaceState(null, '', location.pathname + location.search); }
let offered = null;                             // a run that waits for "replay"; it survives a change of the language
function offer(run) {
  const s = U.share;
  if (!/^x415sim-[1-7]$/.test(run?.format) || !Array.isArray(run.actions)) return toast(s.bad);
  offered = run; const other = run.sha256 && st?.image && run.sha256 !== st.image.sha256, away = () => { offered = null; e.remove(); };
  const e = h('div', { class: 'banner row' }, h('span', { class: 'grow' }, fmt(s.found, count(run.actions.filter(a => a[1]?.do !== 'lost').length)), ' ', other ? fmt(s.other, run.version || '?') + ' ' : '', run.board && run.board !== S.board.fingerprint ? s.other_board + ' ' : '', !/-7$/.test(run.format) ? s.older + ' ' : '', run.complete === false ? s.incomplete : ''),
    h('button', { class: 'main', onclick: () => { act('replay', { options: run.options || {}, actions: run.actions, complete: run.complete !== false }); away(); open('bench'); } }, s.play), h('button', { 'aria-label': U.names.card.close, onclick: away }, '✕'));
  $.notice.replaceChildren(e);
}

/* --- footer: the signs once for all, whose project this is --- */
function footer() {
  const a = U.about;
  return h('footer', {}, link.download?.(), h('div', { class: 'legend5' }, ['fw', 'meas', 'rec', 'own', 'exp'].map(k => h('div', {}, sign(k), h('p', {}, h('b', {}, U.tag[k] + '. '), U.tag_more[k])))),
    h('p', {}, a.what, ' ', a.nothing_leaves), h('p', {}, a.independent), h('p', {}, a.emulator, ' ', h('a', { href: 'https://github.com/Rom1ko315/ite-ec-emulator', target: '_blank', rel: 'noopener noreferrer' }, 'ite-ec-emulator')));
}

/* --- drawing the state --- */
function stateText() {
  const s = st.status, [name, more] = S.status[s.code] || ['?', ''], stage = S.stage[String(s.stage)];
  return [name, (s.code === 'waiting' || s.code === 'stuck') && stage ? stage[0] : more, stage ? stage[1] ? S.names.signals[stage[1]].real : S.stage_real[String(s.stage)] : null];
}
const TONE = { on: 'good', asleep: 'good', standby: '', off: '', reset_held: 'bad', released: '', waiting: 'warn', stuck: 'bad', crash: 'bad', no_power: 'warn', held_hot: 'bad', held_stuck: 'bad', held_button: 'warn', no_memory: 'bad', no_image: 'warn', unknown: '' };
let bootText = '';
function draw() {
  const c = st.cfg, p = st.pins, b = st.battery, [name, more, real] = stateText();
  bound.forEach(f => f(c, st));
  $.state.setAttribute('class', 'state ' + (TONE[st.status.code] || '') + ($.state.classList.contains('found') ? ' found' : '')); put($.stateName, name); put($.stateMore, more); put($.stateReal, more && (st.status.code === 'waiting' || st.status.code === 'stuck') && real || '');
  const leads = !!whereTo(); $.state.disabled = !leads; flip($.stateGo, 'hide', !leads); $.state.title = leads ? U.head.state_more : more;
  put($.time, clock(st.t)); put($.rate, st.paused ? U.pause : fmt(U.rate, num(st.rate, st.rate < 3 ? 1 : 0))); flip($.rate, 'slow', link.pace && st.image && !st.paused && st.speed < 1000 && st.rate < .9 * st.speed); put($.pause, st.paused ? U.resume : U.pause);
  [...$.speeds.children].forEach((e, i) => flip(e, 'on', st.speed === SPEEDS[i]));
  put($.fwName, st.image ? (st.image.version || st.image.name).replace(/^F\d{7}\./, '') : U.head.none); $.fwButton.title = st.image ? `${st.image.version || st.image.name}. ${S.kin[st.image.kin]}. ${U.head.firmware_more}` : U.head.firmware_more;
  flip($.foreign, 'hide', !(st.image && st.image.foreign)); if (st.image?.foreign) put($.foreign, fmt(U.foreign, st.image.model || U.foreign_unknown));
  const strange = st.image && !st.image.foreign && !st.image.known; flip($.strange, 'hide', !strange); if (strange) put($.strange, fmt(U.strange, st.image.missing.map(m => S.missing[m]).join(', ') || '—'));
  flip($.crash, 'hide', !st.crash); if (st.crash) { put($.crashTitle, fmt(U.crash.title, adr(st.crash.address))); put($.crashText, U.crash[st.crash.kind] + ' ' + st.crash.text); }
  const mine = tab === 'bench' && st.image?.first?.ok && st.patches.length === 1 && st.patches[0].address === st.image.first.address; flip($.changed, 'hide', !st.patches.length || mine);        /* the card of the first minute says it itself, and nothing jumps */ if (st.patches.length) put($.changedText, fmt(U.hood.changed, st.patches.length));
  if (job && !job.running) for (const [k, e] of [['check', $.checkStale], ['timeline', $.fullStale], ['why', $.whyStale], ['removed', $.removedStale]]) if (job.kind === k) staleNote(e);
  if (tab === 'bench') drawBench(c, p, b);
  if (tab === 'board') { drawRails(); drawInside(); drawCircuit(); }
  if (tab === 'hood') drawHood();
}
function drawBench(c, p, b) {
  const sc = st.scenario, k = U.keyboard;
  const sn = U.scenarios, own = st.image?.model === 'X415EA' ? '@X415EA' : '', word = (set, id) => set[id + own] || set[id];
  if ($.scen._own !== own) { $.scen._own = own; $.scen.replaceChildren(...Object.keys(sn.see).filter(id => !id.includes('@')).map(id => { const e = h('button', { onclick: () => act('scenario', { id }) }, h('b', {}, word(sn.names, id)), h('span', { class: 'small' }, word(sn.see, id))); e._id = id; return e; })); }
  [...$.scen.children].forEach(e => flip(e, 'on', sc && sc.id === e._id && !sc.finished));
  drawHero(); const says = !sc || sc.id === 'byte' ? '' : sc.touched ? sn.touched : sn.captions[sc.caption] || sn.captions[sc.id] || ''; flip($.caption, 'hide', !says); put($.caption, says);
  for (const n of ['shutdown', 'reboot', 'sleep']) $['os_' + n].disabled = !st.running; put($.os_sleep, st.asleep ? U.power.wake : U.power.sleep);
  const lit = st.picture; flip($.screen, 'lit', lit); flip($.screen, 'dim', st.works && !st.leds.light);
  put($.screenBig, !st.image ? S.status.no_image[0] : lit ? U.screen.on : st.running && !st.works ? U.screen.dead : st.works && !st.asleep ? U.screen.no_light : ''); put($.screenSmall, !st.image ? S.status.no_image[1] : lit ? c.computer === 'windows' ? U.screen.hint : U.screen.on_bios : '');
  put($.typed, lit ? st.text : ''); $.typed.style.visibility = lit ? '' : 'hidden';
  if (drawn !== c.keyboard) drawKeys(c.keyboard);
  const f = st.image?.first, edited = new Set(f?.ok ? st.patches.map(p => p.address - f.table) : []);
  for (const n in caps) {
    const bad = st.muted[n], place = st.layout[n], e = caps[n], note = bad ? `${n}. ${fmt(k[bad[0]], bad[1])}` : n; if (e.title !== note) e.title = note;
    flip(e, 'down', st.pressed.includes(n)); flip(e, 'mutedkey', bad); flip(e, 'aim', f?.ok && n === f.key); flip(e, 'edited', place && edited.has(16 * place[1] + place[0]));
  }
  drawMuted();
  for (const n of ['power', 'charging', 'full']) flip($['led_' + n], 'on', st.leds[n]);
  put($.rpm, num(st.fan)); const asks = st.fan_real || st.image && !/X515EAU/.test(st.image.version) && !st.running; if (asks !== $.fanTag._a) { $.fanTag._a = asks; $.fanTag.replaceChildren(tags(asks ? 'fw own' : 'rec')); } put($.fanHint, st.fan_real ? fmt(U.fan.real, st.fan_duty) : asks ? U.fan.idle : st.running && st.fan_duty ? fmt(U.fan.blind, st.fan_duty) : U.fan.hint); const spin = st.fan > 30 ? (60 / st.fan * 14).toFixed(2) : 0; if ($.blades._s !== spin && (!spin || !$.blades._s || Math.abs(spin - $.blades._s) > spin * .06)) { $.blades._s = spin; $.blades.getAnimations().forEach(a => a.cancel()); if (spin) $.blades.animate([{ transform: 'rotate(0)' }, { transform: 'rotate(360deg)' }], { duration: spin * 1000, iterations: Infinity }); }
  put($.plugText, c.adapter ? U.circuit.adapter + ': ' + (st.divider.watts ? st.divider.watts + ' ' + U.power.watts_unit : U.circuit.inserted) : U.circuit.adapter + ': ' + U.circuit.removed_);
  $.gaugeFill.style.width = (c.battery === 'none' ? 0 : b.charge) + '%'; $.gaugeFill.style.background = b.charge < 10 ? 'var(--bad)' : ''; put($.gaugeText, c.battery === 'ok' ? percent(b.charge, 1) : U.battery[c.battery]);
  put($.flow, c.battery === 'ok' ? `${unit(b.millivolts / 1000, 'V', 2)}, ${b.milliamps > 0 ? '+' : ''}${unit(b.milliamps / 1000, 'A', 2)} ` : '');
  const fits = st.image?.model === 'X415EA' ? '14' : st.image?.model?.startsWith('X515') ? '15' : null; put($.match, !st.image ? '' : fits === c.keyboard ? k.hint_ok : fits === '15' ? fmt(k.hint, st.image.model) : '');
  const key = st.keys.at(-1), info = !st.running && !key ? [[k.off, '']] : !key ? [[k.none, '']] : [[k.pressed, key.key], [k.place, `${key.kso}, ${key.ksi}`], [k.byte, key.at === null ? '—' : h('button', { class: 'link mono', onclick: () => hexGo(key.at) }, `${adr(key.at)}: ${hex(key.byte, 2)}`)], [k.code, key.codes.length ? key.codes.map(x => hex(x, 2)).join(' ') : k.silent], [k.name, [...new Set(key.names.map(x => x[0]))].join(', ') || k.silent]];
  const same = JSON.stringify([key, st.running]); if ($.keyinfo._s !== same) { $.keyinfo._s = same; $.keyinfo.replaceChildren(...info.map(([a, v]) => h('tr', {}, h('td', { class: 'mute' }, a), h('td', { class: 'mono' }, v)))); }
  [...$.filters.children].forEach((e, i) => flip(e, 'on', Object.keys(U.bus.filters)[i] === stream));
  if ($.bus._stream !== stream) { $.bus._stream = stream; $.bus._rows = new Map(); $.bus.replaceChildren(); }
  $.bus.querySelector('.none')?.remove(); keyed($.bus, st.bus, message, m => m.n + ':' + m.kind); if (!st.bus.length) $.bus.append(h('p', { class: 'mute none', style: 'padding:6px' }, U.bus.empty));
  drawCharger(); drawOwn(); drawWindows(); put($.sensorLimit, fmt(U.sensors.limit, st.guard.limit));
  if (Date.now() - lastPlot > 600) { lastPlot = Date.now(); drawCharts(); }
}
function drawMuted() {                           /* keys that a cut or a short has spoiled, and why */
  const k = U.keyboard, lines = {}; for (const [n, [how, line]] of Object.entries(st.muted)) (lines[line] ||= { how, keys: [] }).keys.push(n);
  const key = JSON.stringify(lines); if ($.muted._k === key) return; $.muted._k = key; flip($.muted, 'hide', !Object.keys(lines).length);
  $.muted.replaceChildren(...Object.entries(lines).map(([line, x]) => h('div', { class: 'row small' }, h('span', { class: 'grow' }, h('b', {}, fmt(k[x.how], line)), ' ', fmt(k.spoiled, count(x.keys.length)), ': ', x.keys.join(' ')), h('button', { onclick: () => fix(line) }, U.circuit.damage.undo))));
}
let before = {};
function drawCharger() {
  const g = U.charger, r = st.charger.registers, has = '12' in r, amp = v => v === undefined ? '—' : unit(v / 1000, 'A', 2);
  const flow = !has ? '—' : r['12'] & 1 ? g.no : !r['14'] ? g.no_order : st.charger.short ? g.short : st.charger.allowed && !st.charger.charging ? g.no_flow : g.yes;
  const cap = t => t[0].toUpperCase() + t.slice(1), lines = [[g.allowed, flow, r['12'], '12'], [g.current, amp(r['14']), r['14'], '14'], [g.voltage, r['15'] === undefined ? '—' : unit(r['15'] / 1000, 'V', 2), r['15'], '15'], [g.limit, amp(r['3F']), r['3F'], '3F'], ...['39', '3B', '37', '3C', '3D'].map(n => [cap(S.bus.registers.charger[n]), adr(r[n], 4), null, n])];
  const all = JSON.stringify([lines, st.charger.state]); if (before.all === all) return; before.all = all;
  $.charger.replaceChildren(...(st.charger.state === 'ok' ? [] : [h('tr', {}, h('td', { colspan: 2, style: 'color:var(--warn);text-align:left' }, g.states[st.charger.state]))]), ...lines.map(([a, v, raw, n]) => { const hot = before[a] !== undefined && before[a] !== v + raw; before[a] = v + raw; return h('tr', { class: 'press' + (hot ? ' hot' : ''), onclick: ev => showWord(ev, n, r[n]) }, h('td', {}, a, ' ', realname('charger', n)), h('td', { class: raw === null ? 'mono' : '' }, v, raw !== null && raw !== undefined ? h('span', { class: 'mono mute' }, ' ' + adr(raw, 4)) : null)); }));
}
let running = null, again = false;
/* one request at a time; whoever asks in between gets the next one */
function refresh() {
  if (running) { again = true; return running; }
  return running = (async () => { do { again = false; await look1(); } while (again); })().finally(() => { running = null; });
}
async function look1() {
  try {
    const q = new URLSearchParams({ stream: tab === 'hood' || tab === 'board' ? 'all' : stream }); if (tab === 'hood') { q.set('hood', 1); if (look !== null) q.set('look', look.toString(16)); }
    st = await call('/api/state?' + q); lost = 0; flip($.offline, 'hide', true); draw();
  } catch (e) { if (!(e instanceof TypeError) || !/fetch/i.test(e.message)) console.error(e); if (++lost > 3) flip($.offline, 'hide', false); }
}
const typing = () => { const e = document.activeElement; return e && (e.tagName === 'SELECT' || e.tagName === 'INPUT' && !['checkbox', 'range'].includes(e.type)); };
/* --- the language: ?lang= in the address, then what was chosen last time, then what the server was started with --- */
async function words(lang) {
  S = await link.words(lang); U = S.ui;
  document.documentElement.lang = S.lang; document.title = U.page_title;
}
async function speak(lang) {                    /* on the run: the laptop is not touched, only the page is built anew */
  if (lang === S.lang) return;
  try { localStorage.setItem('lang', lang); } catch { /* private window */ }
  const url = new URL(location.href); if (url.searchParams.has('lang')) { url.searchParams.delete('lang'); history.replaceState(null, '', url); }
  const at = scrollY; await words(lang); await build(); scrollTo(0, at); $.langs.querySelector('.on').focus({ preventScroll: true });
}
async function build() {
  await running; closeBubble();
  $ = {}; bound.length = 0; before = {}; drawn = null; lastPlot = 0; heroBytes = {}; heldKeys.clear(); forgetRows(); document.querySelector('.toast')?.remove();
  document.getElementById('app').replaceChildren(header(), h('main', {},
    link.loading?.(), h('p', { class: 'banner bad hide', id: 'offline' }, link.gone()), h('div', { id: 'notice' }), h('p', { class: 'banner hide', id: 'foreign' }), h('p', { class: 'banner hide', id: 'strange' }), h('div', { class: 'banner hide row', id: 'changed' }, h('b', { class: 'grow', id: 'changedText' }), h('button', { onclick: () => act('poke', { undo: 'all' }) }, U.hood.hex.undo_all)),
    h('div', { class: 'banner bad hide row', id: 'crash' }, h('div', { class: 'grow' }, h('b', { id: 'crashTitle' }), h('div', { id: 'crashText' })), h('button', { onclick: () => act('poke', { undo: 'all' }).then(() => act('repower')) }, U.hood.hex.undo_all), h('button', { class: 'main', onclick: () => act('reset') }, U.crash.again)),
    page('bench', h('div', { class: 'bench' }, left(), middle(), right()), charts()), page('board', boardPage()), page('hood', hood()), page('check', checkPage()), page('shelf', shelfPage())), footer());
  nameMode(remembered('names') || 'both'); await open(tab);
  if (offered) offer(offered);
  if (job?.kind) watchJob();
}
const page = (name, ...body) => h('div', { id: 'page_' + name, role: 'tabpanel', class: 'hide' }, body);
const remembered = name => { try { return localStorage.getItem(name); } catch { return null; } };
/* Letters typed anywhere go to the laptop. Tab always belongs to the page, and so do Enter, Space and the arrows while a control of the page has the focus */
const MOVES = new Set(['Enter', 'Space', 'Escape']);
function catches(e) {
  const a = document.activeElement, home = !a || a === document.body || a.closest('.laptop');
  return catching && tab === 'bench' && !typing() && e.code !== 'Tab' && !bubble && (home || !MOVES.has(e.code) && !/^Arrow/.test(e.code)) && !(e.ctrlKey && !/Control/.test(e.code)) && !e.altKey && !e.metaKey;
}
async function start() {
  const asked = new URLSearchParams(location.search).get('lang'), known = x => x in LANGS ? x : null;
  await words(known(asked) || known(remembered('lang')));
  document.addEventListener('keydown', e => { const k = CODES[e.code] || (/^F([1-9]|10)$/.test(e.code) && e.code !== 'F5' ? e.code : null); if (!k || !(k in caps) || !catches(e)) return; e.preventDefault(); if (!e.repeat) keyDown(k); });
  document.addEventListener('keyup', e => { const k = CODES[e.code] || e.code; if (heldKeys.has(k)) { e.preventDefault(); keyUp(k); } });
  window.addEventListener('blur', () => [...heldKeys].forEach(keyUp));
  document.addEventListener('click', e => { if (tab === 'bench' && e.detail) e.target.closest('button')?.blur(); if ($.runMenu?.open && !$.runMenu.contains(e.target)) $.runMenu.open = false; });       /* after a mouse the keys belong to the laptop again */
  for (const n of ['dragenter', 'dragover']) document.addEventListener(n, e => { e.preventDefault(); if (tab !== 'shelf') open('shelf'); flip($.drop, 'over', true); });
  document.addEventListener('dragleave', e => { if (!e.relatedTarget) flip($.drop, 'over', false); });
  document.addEventListener('drop', e => { e.preventDefault(); flip($.drop, 'over', false); upload(e.dataTransfer.files[0]); });
  window.addEventListener('hashchange', () => { if (location.hash.startsWith('#run=')) fromHash(); });
  await build();
  if (st && !st.image) open('shelf');
  if (location.hash.startsWith('#run=')) fromHash();
  link.begin?.();
  setInterval(() => { if (!document.hidden) refresh(); }, 120);
}
