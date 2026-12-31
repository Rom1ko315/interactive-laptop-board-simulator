'use strict';
/* Second half of the page: names of signals, the circuit that can be damaged, and what is under the hood. */

/* --- two names for every signal --- */
function nameMode(m) {
  document.body.dataset.names = m; try { localStorage.setItem('names', m); } catch { /* private window */ }
  [...$.nameMode.children].forEach((b, i) => flip(b, 'on', ['simple', 'both', 'real'][i] === m));
}
const known = id => S.names.signals[id];
function sig(id, quiet) {
  const n = known(id); if (!n) return h('span', { class: 'sig' }, h('span', { class: 'plain' }, id));
  const e = h(quiet ? 'span' : 'button', { class: 'sig' + (n.real ? '' : ' nameless') }, h('span', { class: 'plain' }, n.simple), h('code', { class: 'real' }, n.real || U.names.unknown));
  if (!quiet) e.addEventListener('click', ev => { ev.preventDefault(); ev.stopPropagation(); signalCard(id, ev); });
  return e;
}
const realname = (who, code) => { const n = S.names.registers[who]?.[code]; return h('code', { class: 'real' }, (n?.real ? n.real + ' ' : '') + '0x' + code); };
const regname = m => m.reg === null || m.reg === undefined || m.kind === 'N' ? '' : realname(m.who, hex(m.reg, 2));
let bubble = null, opener = null;
function closeBubble() { const back = bubble?.contains(document.activeElement) && opener; bubble?.remove(); bubble = null; if (back?.isConnected) back.focus(); }
function openBubble(ev, ...content) {
  closeBubble();
  opener = ev.currentTarget?.focus ? ev.currentTarget : document.activeElement;
  bubble = h('div', { class: 'bubble', role: 'dialog', tabIndex: -1 }, content, h('button', { class: 'x', 'aria-label': U.names.card.close, onclick: closeBubble }, '✕'));
  document.body.append(bubble);
  const r = bubble.getBoundingClientRect(), o = opener?.getBoundingClientRect?.(), x = ev.clientX || o?.left || 300, y = ev.clientY || o?.bottom || 300;      /* by the keyboard: beside the thing itself */
  bubble.style.left = Math.max(8, Math.min(x + 12, innerWidth - r.width - 16)) + 'px'; bubble.style.top = Math.max(8, Math.min(y + 12, innerHeight - r.height - 12)) + 'px';
  if (!ev.clientX) bubble.focus();
}
document.addEventListener('pointerdown', e => { if (bubble && !bubble.contains(e.target)) closeBubble(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeBubble(); });
function signalCard(id, ev) {
  const n = known(id), c = U.names.card, line = (a, b) => b && h('tr', {}, h('td', { class: 'mute' }, a), h('td', {}, b));
  openBubble(ev, h('h2', {}, n.simple), h('p', { class: 'mono real' }, n.real || U.names.unknown),
    h('table', { class: 'regs left' }, h('tbody', {}, line(c.gives, n.gives), line(c.hears, n.hears), line(c.one, n.one), line(c.zero, n.zero), line(c.when, n.when), line(c.lost, n.lost),
      /^[A-Z]\d$/.test(id) && line(c.pin, id), line(c.source, S.names.sources[n.source]), line(c.checked, n.checked || c.unchecked))),
    n.real?.includes('#') && h('p', { class: 'small', style: 'margin-top:8px' }, c.hash));
}
let openKeys = false;
const nameRows = (filter = '') => {
  const f = filter.toLowerCase(), hit = (...t) => !f || t.some(x => (x || '').toLowerCase().includes(f));
  const keys = Object.keys(S.names.signals).filter(id => id.startsWith('KS')).length;
  return [...Object.entries(S.names.signals).filter(([id, n]) => (f || openKeys || !id.startsWith('KS')) && hit(id, n.simple, n.real)).map(([id, n]) => h('tr', {}, h('td', { class: 'mono', style: 'width:110px' }, id), h('td', { style: 'width:420px' }, sig(id)), h('td', { class: 'mute' }, n.lost))), !f && !openKeys && h('tr', {}, h('td', { class: 'mono' }, 'KSO KSI'), h('td', { colSpan: 2 }, h('button', { onclick: () => { openKeys = true; findNames(''); } }, fmt(U.names.keys, keys)))),
    ...Object.entries(S.names.registers).flatMap(([who, list]) => Object.entries(list).filter(([a, n]) => hit(a, n.simple, n.real)).map(([a, n]) => h('tr', {}, h('td', { class: 'mono' }, '0x' + a), h('td', {}, n.simple + ' ', n.real && h('code', { class: 'real' }, n.real)), h('td', { class: 'mute' }, S.bus.who[who]))))].filter(Boolean);
};
const findNames = text => $.nameTable.replaceChildren(...nameRows(text));

/* --- values a person sets by hand --- */
/* row: [group, low, high, step, digits]. What stands there, who holds it and who was pulled along is worked out by core/links.py */
const milli = v => v > 32767 ? v - 65536 : v;
const OWN = {
  source_volts: ['source', 0, 30, .1, 1], source_watts: ['source', 0, 150, 1, 0], cpu_watts: ['laptop', 0, 90, .5, 1], rest_watts: ['laptop', 0, 60, .5, 1], cpu_temp: ['laptop', 0, 130, 1, 0],
  charge: ['battery', 0, 100, .1, 1], volts: ['battery', 5000, 10000, 1, 0], cell1: ['battery', 0, 5000, 1, 0], cell2: ['battery', 0, 5000, 1, 0],
  battery_temp: ['battery', -20, 90, 1, 0], ask_current: ['battery', 0, 8000, 10, 0], ask_voltage: ['battery', 0, 10000, 10, 0],
  charge_current: ['current', 0, 8000, 10, 0], shunt_in_r: ['current', 1, 50, 1, 0], shunt_bat_r: ['current', 1, 50, 1, 0], shunt_in: ['current', 0, 10000, 10, 0], shunt_bat: ['current', -10000, 10000, 10, 0], gauge: ['current', -10000, 10000, 10, 0]
};
const LOCK = { charge: 'percent_manual', volts: 'volts_manual', cell1: 'cells_manual', cell2: 'cells_manual', cpu_temp: 'heat_from_load', ask_current: 'ask_manual', ask_voltage: 'ask_manual', charge_current: 'charge_manual', shunt_in: 'shunt_in_manual', shunt_bat: 'shunt_bat_manual', gauge: 'gauge_manual' };
const HOME = { charge: { beyond: 0 }, cell1: { skew: 0 }, cell2: { skew: 0 }, source_watts: { source_manual: false } };       /* what "back" means where it is not just the default number */
const away = name => { const c = st.cfg, d = S.defaults; return name in HOME && name !== 'charge' ? name === 'source_watts' ? c.source_manual : c.skew !== 0 : name in LOCK && name !== 'charge' ? false : Math.abs(c[name] - d[name]) > 1e-9 || name === 'charge' && c.beyond !== 0; };
const goHome = name => set(name in HOME ? { ...(name.startsWith('cell') ? {} : { [name]: S.defaults[name] }), ...HOME[name] } : { [name]: S.defaults[name] });
function glide(range, to) {                    /* a row that was pulled travels to its place, so the eye can follow */
  cancelAnimationFrame(range._ride); const from = +range.value, t0 = performance.now(); range._to = to;
  const step = t => { const k = Math.min(1, (t - t0) / 220); range.value = from + (to - from) * (1 - (1 - k) ** 3); if (k < 1) range._ride = requestAnimationFrame(step); else range._to = null; };
  range._ride = requestAnimationFrame(step);
}
const padlock = () => h('svg', { viewBox: '0 0 16 16', width: 18, height: 18, 'aria-hidden': 'true' }, h('path', { class: 'shackle', d: 'M5 7.5V5a3 3 0 0 1 6 0v2.5' }), h('rect', { x: 3, y: 7.5, width: 10, height: 6.5, rx: 1.4 }));
const MAIN = ['charge', 'volts', 'source_volts', 'source_watts', 'cpu_watts', 'cpu_temp', 'charge_current'];        /* the rest is folded, but its locks are seen */
const ownRows = {};
const forgetRows = () => { for (const n in ownRows) delete ownRows[n]; pulled = null; for (const n in insideWas) delete insideWas[n]; };
function ownPanel() {
  const o = U.own, make = name => {
    const [, low, high, step, digits] = OWN[name], [title, unit] = o.rows[name]; let own = 0, timer = 0, last = 0, until = 0;
    const send = v => { own = Date.now(); last = +v; cancelAnimationFrame(range._ride); range._to = null; timer ||= setTimeout(() => { timer = 0; act('move', { name, value: last }); }, 60); };
    const range = h('input', { type: 'range', min: low, max: high, step, 'aria-label': title, oninput: () => { box.value = range.value; send(range.value); } });
    const box = h('input', { type: 'number', step: 'any', 'aria-label': `${title}, ${unit}`, title: `${num(low)} … ${num(high)} ${unit}`, onchange: () => { if (box.value !== '') send(box.value); } });
    const back = h('button', { class: 'back', title: o.reset, 'aria-label': `${o.reset}: ${title}`, onclick: () => { own = 0; box.blur(); goHome(name); } }, '↺');
    const lock = name in LOCK ? h('button', { class: 'lock', onclick: () => { own = 0; act('lock', { name, on: !st.own.rows[name][1] }); } }, padlock()) : h('span');
    const who = h('div', { class: 'who small' }), says = h('div', { class: 'who small says' }), said = h('div', { class: 'who small said' }), ask = h('button', { class: 'ask', onclick: () => startJob('proof', { name: st.noticed[name] ? name : LOCK[name] }) }, o.proof.go);
    const pull = () => { until = Date.now() + 900; flip(e, 'pulled', true); };
    const update = () => {
      const [v, shut, free] = st.own.rows[name], seen = st.noticed[name] || st.noticed[LOCK[name]], touched = shut || !!seen && (name === 'volts' ? seen.age < 30 : away(name) || name === 'charge');
      if (Date.now() - own > 900 && document.activeElement !== box) {
        const t = v === null ? '' : String(+Number(v).toFixed(digits)); if (box.value !== t) box.value = t; box.placeholder = v === null ? o.auto : '';
        const to = Math.max(low, Math.min(high, v ?? low)); if (v !== null && range._to !== to && Math.abs(range.value - to) >= step / 2) { if (Date.now() < until && !calm.matches) glide(range, to); else if (!range._to) range.value = to; }
      }
      flip(e, 'pulled', Date.now() < until); flip(back, 'hide', !away(name)); flip(e, 'touched', touched); flip(e, 'shut', shut);
      if (name in LOCK && lock._s !== shut) { lock._s = shut; flip(lock, 'on', shut); lock.title = shut ? o.lock.open : o.lock.close; lock.setAttribute('aria-pressed', shut); lock.setAttribute('aria-label', `${lock.title}: ${title}`); }
      put(says, rowSays(name, v, shut, free, digits)); put(who, whoNoticed(name, touched));
      const mine = job?.kind === 'proof' && touched && seen; if (said._t !== seen?.t) { said._t = seen?.t; said._r = null; }
      if (mine && !job.running && job.results[0]?.name && (job.results[0].name === name || job.results[0].name === LOCK[name]) && said._job !== job.started) { said._job = job.started; said._r = proofText(job.results[0]); }
      put(said, touched && said._r || ''); flip(ask, 'hide', !(touched && seen && st.executed)); ask.disabled = !!job?.running; put(ask, mine && job.running ? o.proof.busy : o.proof.go);
    };
    ownRows[name] = { pull, update };
    const e = h('div', { class: 'ownrow', 'data-row': name }, h('span', { class: 'name' }, h('span', {}, title), back), range, h('span', { class: 'value' }, box, h('span', { class: 'small' }, unit)), lock, says, who, ask, said); return e;
  };
  const flag = (option, text, invert) => { const box = h('input', { type: 'checkbox', onchange: () => set({ [option]: invert ? !box.checked : box.checked }) }); bound.push(c => { box.checked = invert ? !c[option] : c[option]; }); return h('label', { class: 'check' }, box, h('span', {}, text)); };
  const extra = { battery: flag('battery_guard', o.unguarded, true) };
  const everything = () => { const v = { battery_guard: true, source_manual: false, skew: 0, beyond: 0 }; for (const n in OWN) v[n] = S.defaults[n]; for (const n in LOCK) v[LOCK[n]] = S.defaults[LOCK[n]]; return set(v); };
  const rest = Object.keys(OWN).filter(n => !MAIN.includes(n)), folded = h('details', { class: 'folded' }, h('summary', {}, h('span', {}, fmt(o.rest, rest.length)), h('span', { id: 'ownLocks', class: 'locks' })),
    h('div', { class: 'owngroups' }, Object.entries(o.groups).filter(([g]) => rest.some(n => OWN[n][0] === g)).map(([g, title]) => h('div', {}, h('h3', {}, title), rest.filter(n => OWN[n][0] === g).map(make), extra[g]))));
  ownRows._rest = rest;
  return h('section', { class: 'card', id: 'own' }, h('div', { class: 'head' }, h('h2', {}, o.title), tags('own'), h('button', { onclick: everything }, o.reset_all)), h('p', { class: 'small' }, o.hint),
    h('div', { class: 'owngroups main7' }, MAIN.map(make)), folded);
}
/* what is folded away and does not follow the others: locked rows, rows a person has changed, a battery without its protection */
function drawFolded() {
  const o = U.own, names = ownRows._rest, shut = names.filter(n => st.own.rows[n][1]), moved = names.filter(n => !shut.includes(n) && away(n)), title = n => o.rows[n][0];
  const text = [shut.length && fmt(o.locked, shut.map(title).join(', ')), moved.length && fmt(o.changed, moved.map(title).join(', ')), !st.cfg.battery_guard && o.unguarded].filter(Boolean).join('. ');
  if ($.ownLocks._t === text) return; $.ownLocks._t = text; $.ownLocks.replaceChildren(...(text ? [shut.length ? h('span', { class: 'lock on', 'aria-hidden': 'true' }, padlock()) : '', text] : []));
}
/* what the core says about this row: where physics ends, and with whom a locked number argues */
function rowSays(name, v, shut, free, digits) {
  const o = U.own, note = st.own.notes[name], out = note ? [fmt(o.notes[note[0]], note[1] === null ? '' : num(note[1]))] : [];
  if (shut) out.unshift(Math.abs(v - free) > (name === 'charge' ? .5 : name === 'cpu_temp' ? 1.5 : 5) ? fmt(o.lock.argues[name], num(free, digits)) : o.lock.agrees);
  return out.map(t => t[0].toUpperCase() + t.slice(1) + '.').join(' ');
}
function proofText(r) {
  const o = U.own.proof, w = U.own, out = [];
  if (!r.found) return o.none;
  if (r.same) return o.same + (st.running ? '' : ' ' + o.sleeping);
  if (r.more.length) out.push(o.because + fmt(w.word, r.more.slice(0, 8).join(', ')));
  if (r.pins_more.length) out.push(o.because + r.pins_more.slice(0, 5).map(p => fmt(w.pin, ...p.split('='))).join(', '));
  if (r.less.length || r.pins_less.length) out.push(fmt(o.gone, [...r.less, ...r.pins_less].slice(0, 6).join(', ')));
  if (r.duty[0] !== r.duty[1]) out.push(fmt(o.fan, ...r.duty));
  if (r.status[0] !== r.status[1]) out.push(fmt(o.status, S.status[r.status[1]]?.[0] || r.status[1]));
  return o.title + (out.join('; ') || o.small) + '.';
}
function whoNoticed(name, touched) {
  if (!touched) return '';
  const o = U.own, p = st.power, manual = LOCK[name], a = st.noticed[name], b = manual && st.noticed[manual], n = !a || b && b.t > a.t ? b : a, out = [], fix2 = v => num(v, 1), edge = S.edges;
  if (name === 'source_volts') out.push(fmt(o.source[p.source], fix2(p.source === 'high' ? edge[2] : edge[0]), fix2(edge[3])));
  if (name === 'source_watts') { if (p.source === 'tripped') out.push(o.source.tripped); if (p.trips) out.push(fmt(o.trips, p.trips)); }
  if (/_watts$|^source|^shunt_in/.test(name)) { if (p.helping) out.push(o.helping); if (st.charger.short) out.push(o.short); if (p.prochot.length) out.push(o.prochot); }
  if (/^volts|^cell|^battery_temp|^charge$/.test(name)) out.push(...p.guards.map(g => o.guards[g]));
  if (o.believe[name] && (name !== 'charge_current' || st.charger.charging)) out.push(o.believe[name]);
  const did = []; if (n?.words.length) did.push(fmt(o.word, [...new Set(n.words)].slice(0, 5).join(', '))); if (n) for (const [pin, level] of n.pins.slice(-3)) did.push(fmt(o.pin, pin, level));
  if (name === 'cpu_temp' && n && st.fan_real && Math.abs(n.duty_now - n.duty) > 1) did.push(fmt(o.fan, n.duty, n.duty_now));
  if (!st.executed || !Object.keys(st.pins).length) out.push(o.off);
  else if (did.length) out.push(o.after + did.join(', '));
  else if (n && n.age < 1.3) out.push(o.wait);
  else if (n?.read) out.push(o.read_only);
  else if (name === 'cpu_temp') out.push(st.running ? o.no_ask : o.sleeping);
  else out.push(name === 'source_volts' ? o.same : o.blind);
  return (o.who + out.join('; ') + '.').replace('….', '…');
}
let pulled = null;
function drawOwn() {
  const p = st.own.pulled, sign = p && p.n + ':' + p.by; if (sign !== pulled) { if (pulled !== null || p?.by) { p?.rows.forEach(n => ownRows[n]?.pull()); pulledAt = Date.now(); } pulled = sign; }
  for (const n in OWN) ownRows[n].update(); drawFolded();
}

/* --- the way of the power --- */
async function showWord(ev, register, word) {
  if (word === undefined || word === null) return;
  const at = { clientX: ev.clientX, clientY: ev.clientY, currentTarget: ev.currentTarget, target: ev.target, stopPropagation() {}, preventDefault() {} }, b = U.charger.bits, r = await call(`/api/word?reg=${register}&word=${hex(word)}&lang=${S.lang}`);
  openBubble(at, h('h2', {}, fmt(b.head, adr(word, 4), '0x' + register)), h('p', { class: 'small' }, S.bits[register]?.title || ''), h('table', { class: 'wide bits' }, h('tbody', {}, r.rows.map(x => h('tr', { class: x.usual ? 'mute' : '' }, h('td', { class: 'mono' }, x.bits), h('td', { class: 'mono' }, x.raw), h('td', {}, x.name), h('td', {}, x.text))))), h('p', { class: 'small', style: 'margin-top:8px' }, b.usual, ' ', b.source));
}
const known2 = id => id in S.board.values && S.board.values[id].measured !== null;
function valuesTable() {
  const v = U.values, show = (x, unit) => num(x, (String(+x.toFixed(3)).split('.')[1] || '').length) + ' ' + unit;     /* as it stands in the file */
  return h('div', {}, h('p', { class: 'small text' }, v.hint), table(v.cols, Object.values(S.board.values).map(x => h('tr', {}, h('td', {}, x.name, x.note && h('div', { class: 'small' }, x.note)), h('td', {}, show(x.expected, x.unit_name)),
    h('td', {}, x.measured === null ? h('span', { class: 'unmeasured' }, tag(x.origin === 'record' ? 'rec' : 'exp'), v.none) : [show(x.measured, x.unit_name), ' ', tag('meas'), x.date && h('div', { class: 'small' }, x.date)]), h('td', {}, x.measured === null ? '—' : (x.measured > x.expected ? '+' : '') + show(+(x.measured - x.expected).toFixed(3), x.unit_name)), h('td', { class: 'small' }, S.board.origins[x.origin])))));
}

/* --- what Windows sees --- */
const windowsCard = () => h('section', { class: 'card', id: 'windowsCard' }, h('div', { class: 'head' }, h('h2', {}, U.windows.title), tags('fw own')), h('p', { class: 'small' }, U.windows.hint), h('p', { id: 'winState', class: 'mute', style: 'margin-top:8px' }), h('div', { class: 'winpage' }, h('table', { class: 'wide' }, h('tbody', { id: 'winRows' })), h('div', {}, h('h3', {}, U.windows.events), h('div', { id: 'winLog' }))));
function drawWindows() {
  const w = U.windows, x = st.windows, p = x.page, key = JSON.stringify([x.state, x.later, p, x.log, Object.values(x.ages).map(a => a[1] && Math.round(a[0]))]); if ($.winRows._k === key) return; $.winRows._k = key;
  put($.winState, [w.states[x.state], x.later && w.later].filter(Boolean).join(' ')); flip($.winState, 'hide', x.state === 'on' && !x.later);
  const there = n => { const [page, at, mem] = x.places[n]; return fmt(w.place, hex(page, 2), hex(at, 2), hex(mem, 5)); }, signed = v => v > 32767 ? v - 65536 : v, battery = p.plugged & 2;
  const say = { plugged: () => p.plugged & 1 ? w.yes : battery ? w.no : w.no_battery, state: () => !battery ? w.absent : { 0x41: w.discharging, 0x42: w.charging }[p.state] || fmt(w.raw, hex(p.state, 2)), percent: () => battery && p.full ? percent(p.left * 100 / p.full) : '—', cpu: () => p.cpu ? unit(p.cpu, 'C') : w.no_cpu, lid: () => w.lid };
  const age = n => { const a = x.ages[n === 'percent' ? 'left' : n], says = [a && a[1] && (a[0] === null ? w.never : a[0] < 4 ? w.turning : fmt(w.old, num(a[0]))), x.ends.includes(n) && w.end].filter(Boolean); return says.length ? h('div', { class: 'small', style: 'color:var(--warn)' }, says.join('; ')) : ''; };
  $.winRows.replaceChildren(...(x.state !== 'on' ? [] : Object.entries(w.rows).map(([n, title]) => h('tr', {}, h('td', {}, title), h('td', {}, h('b', {}, say[n] ? say[n]() : `${num(n === 'current' ? signed(p[n]) : p[n])} ${w.unit[n]}`), age(n)), h('td', { class: 'small' }, n === 'percent' ? w.percent_from : n === 'lid' ? '' : there(n))))));
  $.winLog.replaceChildren(...(x.log.length ? [...x.log].reverse().map(e => { const n = e.number === undefined ? '' : hex(e.number, 2); return h('p', { class: 'small' }, h('time', {}, clock(e.t) + '  '), e.kind === 'event' ? [h('b', {}, fmt(w.event, n, w.numbers[n] || w.unknown)), n in w.numbers && n !== 'B1' ? ', ' + fmt(w.handler, n) : ''] : w[e.kind]); }) : [h('p', { class: 'small' }, w.none)]));
}

/* --- under the hood --- */
let events = 'all', part = 'code';
function hood() {
  const o = U.hood, stop = h('input', { type: 'text', size: 7, placeholder: '0x1836', 'aria-label': o.stop_at }), go = h('input', { type: 'text', size: 7, placeholder: '0x1227E', 'aria-label': o.goto });
  const jump = () => { const v = parseInt(go.value, 16); if (v >= 0) { look = v & ~1; picked = null; refresh(); } }; go.addEventListener('keydown', e => { if (e.key === 'Enter') jump(); });
  return h('div', { class: 'column' }, can('hood', [['asmCard', o.listing], ['hexCard', o.hex.title], ['rawCard', o.raw.title]]), h('div', { class: 'hood' },
    h('div', { class: 'column' },
      card(o.controls, 'fw', h('div', { class: 'row' }, h('button', { id: 'hoodPause', class: 'main', onclick: () => act('pause', { on: !st.paused }) }, o.pause), h('button', { onclick: () => step() }, o.step), h('button', { onclick: () => step('access') }, o.access), h('button', { onclick: () => act('rewind', { seconds: 5 }) }, o.back)),
        h('p', { class: 'small', id: 'hoodWhy', style: 'min-height:20px;margin-top:8px' }), h('span', {}, o.stop_at), h('div', { class: 'row' }, stop, h('button', { onclick: () => act('breakpoint', { address: stop.value || null }) }, o.set), h('button', { onclick: () => act('breakpoint', { address: null }) }, o.clear)),
        h('span', {}, o.goto), h('div', { class: 'row' }, go, h('button', { onclick: jump }, o.go)), h('label', { class: 'check', style: 'margin-top:8px' }, h('input', { type: 'checkbox', checked: true, onchange: e => act('journal', { on: e.target.checked }) }), o.journal)),
      card(o.state, 'fw', h('div', { class: 'stats' }, ['executed', 'pc', 'state', 'stage', 'sleeping', 'blocks', 'interrupts', 'stray'].map(n => [h('span', { class: 'mute' }, o[n]), h('b', { id: 'h_' + n }, '—')]))),
      card(o.unmodelled, 'own', h('p', { class: 'small', id: 'unknownText' }), h('div', { class: 'mono', id: 'unknownList' })), card(o.registers, 'fw', h('div', { class: 'cpu', id: 'cpu' }))),
    h('div', { class: 'column' }, whyCard(), h('section', { class: 'card', id: 'asmCard' }, h('div', { class: 'head' }, h('h2', {}, o.listing), h('button', { onclick: () => { look = null; picked = null; refresh(); } }, o.current)), h('div', { id: 'who', style: 'margin-bottom:10px' }), h('div', { class: 'asm', id: 'asm', tabIndex: -1 }), h('p', { class: 'small', style: 'margin-top:10px' }, o.own))),
    h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, o.events), tags('fw own')), h('div', { class: 'group', id: 'evFilter' }, ['all', 'pins'].map(n => h('button', { onclick: () => { events = n; refresh(); } }, o.filters[n]))), h('p', { class: 'small', style: 'margin:6px 0' }, o.events_hint, '. ', o.events_model), h('div', { class: 'list', id: 'evlist' }))),
    hexCard(), rawCard());
}
const step = until => { look = null; picked = null; act('step', { until }); };
const eventNode = e => e.kind === 'output' || e.kind === 'input' ? h('span', {}, h('b', {}, `${e.what} → ${e.level} `), known(e.what) ? sig(e.what, true) : '') : h('span', {}, 'value' in e ? busText(e) : (e.kind === 'sim' ? S.sim_events[e.what] : e.kind === 'rail' ? fmt(S.sim_events.latched, about(e.what.split(' ')[1]).real) : e.kind === 'chipset' ? S.chipset_events[e.what] : null) || e.what, ' ', e.who ? regname(e) : '');
const from = e => e.chain?.[1] || e.chain?.[0] || e.site || null;       // who called, not the common function that writes the register
const jumpTo = (address, item) => { look = address; picked = item || null; refresh(); };
function drawHood() {
  const o = U.hood, x = st.hood; put($.hoodPause, st.paused ? o.run : o.pause); if (!x) return $.asm.replaceChildren(h('p', { class: 'mute' }, U.keyboard.off));
  put($.hoodWhy, st.rewinding ? o.rewinding : !st.paused ? '' : st.pause_reason === 'breakpoint' ? fmt(o.breakpoint, adr(x.breakpoint)) : st.pause_reason === 'rewound' ? o.rewound : st.pause_reason === 'step' ? o.step_done : U.pause);
  put($.h_executed, count(x.executed)); put($.h_pc, adr(x.pc)); put($.h_state, typeof st.status.state === 'number' ? 'S' + st.status.state : '—'); put($.h_stage, adr(st.status.stage, 2)); put($.h_sleeping, x.sleeping ? o.asleep : o.awake); put($.h_blocks, count(x.blocks)); put($.h_interrupts, count(x.interrupts)); put($.h_stray, count(x.stray));
  put($.unknownText, fmt(o.unmodelled_hint, count(x.unmodelled.total), x.unmodelled.places)); put($.unknownList, x.unmodelled.top.map(([a, n]) => `0xF0${hex(a)} ×${count(n)}`).join('\n'));
  if ($.cpu.children.length !== x.registers.length + 1) $.cpu.replaceChildren(...[...x.registers.map(r => r[0]), 'psw'].map(n => h('div', {}, h('span', {}, n), h('b')))); 
  [...x.registers, ['psw', x.psw]].forEach(([, v], i) => { const e = $.cpu.children[i], t = hex(v, 8), b = e.lastChild; if (b.textContent !== t) { flip(e, 'hot', st.paused && b.textContent !== ''); b.textContent = t; e._at = x.executed; } else if (e._at !== x.executed) flip(e, 'hot', false); });
  const patched = new Set(st.patches.map(q => q.address)), hot = l => [...Array(l.raw.split(' ').length).keys()].some(i => patched.has(l.a + i));
  const sign = JSON.stringify([x.listing, x.pc, look, x.breakpoint, [...patched]]); if ($.asm._k !== sign) { $.asm._k = sign; $.asm.replaceChildren(...x.listing.map(l => h('div', { class: (l.a === x.pc ? 'pc ' : '') + (look !== null && l.a === look ? 'look ' : '') + (hot(l) ? 'patched ' : '') + (l.a === x.breakpoint ? 'bp' : ''), onclick: () => { const t = l.text.match(/(0x[0-9a-f]+)$/); if (t && /^(j|b)/.test(l.text) && parseInt(t[1]) < 0x20000) jumpTo(parseInt(t[1])); else hexGo(l.a); } }, h('span', { class: 'a' }, hex(l.a, 5)), h('span', { class: 'r' }, l.raw), h('span', {}, l.text)))); }
  const s2 = JSON.stringify([picked?.n, picked?.site]); if ($.who._k !== s2) { $.who._k = s2; $.who.replaceChildren(...(picked ? [h('p', {}, eventNode(picked), ' ', h('span', { class: 'mono mute' }, picked.bytes || '')), h('p', { class: 'small' }, picked.site ? fmt(o.sent, adr(picked.site)) : o.no_site), picked.chain?.length ? h('div', { class: 'row small' }, o.called, picked.chain.map(a => h('button', { class: 'mono', onclick: () => jumpTo(a, picked) }, adr(a)))) : ''] : [h('p', { class: 'small' }, o.none)])); suggestWhy(); }
  [...$.evFilter.children].forEach((b, i) => flip(b, 'on', ['all', 'pins'][i] === events));
  keyed($.evlist, [...st.events, ...(events === 'all' ? st.bus : [])].sort((a, b) => a.t - b.t || a.n - b.n).slice(-90), e => h('button', { class: 'ev', onclick: () => jumpTo(from(e), e) }, h('time', { class: 'mute' }, clock(e.t)), eventNode(e), h('span', { class: 'mono' }, from(e) ? hex(from(e), 5) : '')), e => e.n);
  drawRaw(); drawEdits(); if (Date.now() - hexAt > 900) hexLoad();
}

/* who decided */
const REGQ = { 0x37: 'charge', 0x3C: 'charge', 0x3F: 'rating', 0x3B: 'rating', 0x14: 'heat', 0x15: 'heat', 0x12: 'heat', 0x3D: 'adapter' };
function whyCard() {
  const w = U.hood.why;
  return card(w.title, 'fw', h('p', { class: 'small' }, w.hint), h('div', { class: 'row', style: 'margin-top:8px' }, h('select', { id: 'whyWhat', 'aria-label': w.title, class: 'grow' }, Object.entries(w.questions).map(([k, t]) => h('option', { value: k }, t))), h('button', { class: 'main', id: 'whyRun', onclick: () => startJob('why', { question: $.whyWhat.value }) }, w.ask)), h('p', { class: 'small', id: 'whyState' }), h('p', { id: 'whyStale', class: 'banner hide' }), h('div', { id: 'whyAnswer' }));
}
function suggestWhy() { if (picked?.who === 'charger' && REGQ[picked.reg]) $.whyWhat.value = REGQ[picked.reg]; }
function drawWhy() {
  const w = U.hood.why, r = job.results[0]; put($.whyState, job.running ? w.busy : job.error || ''); staleNote($.whyStale); if (!r) return $.whyAnswer.replaceChildren();
  if (!r.found) return $.whyAnswer.replaceChildren(h('p', {}, w.same));
  const c = r.compare, value = c && h('input', { type: 'number', min: 0, max: 127, value: c.number + 4 > 127 ? c.number - 4 : c.number + 4, style: 'width:76px', 'aria-label': w.change });
  $.whyAnswer.replaceChildren(h('p', { style: 'font-size:16px;margin:6px 0' }, h('b', {}, `${w.option[r.option]}: ${fmt(w.edge, r.good, r.bad)}`)), ...r.words.map((x, i) => h('p', {}, h('span', { class: 'small' }, fmt(w.words, [r.good, r.bad][i]) + ': '), wordSpans(x.map(y => 'W' + y)))),
    c ? h('div', { class: 'answer' }, h('button', { class: 'mono', onclick: () => jumpTo(c.address) }, adr(c.address)), h('code', {}, c.text), h('span', {}, fmt(w.compare, `0x${c.number.toString(16)} = ${c.number}`))) : h('p', { class: 'small' }, w.no_compare),
    r.parted !== null ? h('div', { class: 'answer' }, h('button', { class: 'mono', onclick: () => jumpTo(r.parted) }, adr(r.parted)), h('code', {}, r.branch), h('span', { class: 'small' }, w.parted)) : '',
    c?.byte ? h('div', { class: 'row', style: 'margin-top:6px' }, w.change, value, h('button', { onclick: async () => { await act('poke', { address: c.byte, bytes: [+value.value & 127] }); startJob('why', { question: r.id }); } }, w.apply)) : '', h('p', { class: 'small' }, fmt(w.runs, count(r.runs), count(r.steps))));
}

/* memory */
let hexFrom = 0, hexBytes = [], hexChanged = new Set(), hexAt = 0, hexCursor = null, hexHalf = null;
const ROWSHEX = 24;
function hexCard() {
  const x = U.hood.hex, at = h('input', { type: 'text', size: 7, 'aria-label': x.go }), find = h('input', { type: 'text', size: 24, placeholder: x.find, 'aria-label': x.find });
  const search = async () => { const t = find.value.trim(), q = /^([0-9a-f]{2}\s*)+$/i.test(t) ? { hex: t.replace(/\s/g, '') } : { text: t.replace(/^[«“"]|[»”"]$/g, '') }; const r = await call('/api/find?' + new URLSearchParams({ ...q, at: ((hexCursor ?? hexFrom) + 1).toString(16) })); if (r.at === null || r.at === undefined) toast(x.notfound); else hexGo(r.at); };
  at.addEventListener('keydown', e => { if (e.key === 'Enter') hexGo(parseInt(at.value, 16) || 0); }); find.addEventListener('keydown', e => { if (e.key === 'Enter') search(); });
  return h('section', { class: 'card', id: 'hexCard' }, h('div', { class: 'head' }, h('h2', {}, x.title), h('div', { class: 'group' }, h('button', { onclick: () => hexGo(0) }, x.rom), h('button', { onclick: () => hexGo(0x80400) }, x.ram)), at, h('button', { onclick: () => hexGo(parseInt(at.value, 16) || 0) }, U.hood.go), find, h('button', { onclick: search }, x.search)),
    h('p', { class: 'small' }, h('b', {}, x.hint), ' ', x.warn), h('div', { class: 'hexgrid' }, h('div', { class: 'hexview mono', id: 'hex', tabIndex: 0, onkeydown: hexKey, onwheel: e => { e.preventDefault(); hexGo(hexFrom + Math.sign(e.deltaY) * 64, true); } }),
      h('div', {}, h('div', { class: 'row' }, h('h3', { class: 'grow' }, x.edits), h('button', { onclick: () => act('poke', { undo: 'all' }).then(hexLoad) }, x.undo_all), h('button', { onclick: () => act('repower') }, x.reset)), h('div', { id: 'edits' }), h('p', { class: 'small', style: 'margin:8px 0' }, x.tables), h('h3', {}, x.examples), h('div', { class: 'row', style: 'margin-top:6px' }, h('button', { onclick: example41 }, x.ex_41), h('button', { onclick: exampleKey }, x.ex_key), h('button', { onclick: exampleText }, x.ex_text)))));
}
function hexGo(a, keep) { const top = a >= 0x80000 ? 0x90000 : 0x20000, low = a >= 0x80000 ? 0x80000 : 0; if (keep && hexFrom >= 0x80000 && a < 0x80000) a = 0x80000; hexFrom = Math.max(low, Math.min(top - ROWSHEX * 16, (a & ~15) - (keep ? 0 : 64))); if (!keep) { hexCursor = a; hexHalf = null; if (tab !== 'hood') open('hood'); $.hexCard.scrollIntoView({ block: 'nearest' }); } hexLoad(); }
async function hexLoad() {
  hexAt = Date.now(); const r = await call(`/api/memory?at=${hexFrom.toString(16)}&n=${ROWSHEX * 16}`).catch(() => null); if (!r || r.error || r.at !== hexFrom) return;
  hexBytes = r.bytes; hexChanged = new Set(r.changed); hexDraw();
}
function hexDraw() {
  const box = $.hex; if (!hexBytes.length) return;
  if (!box.children.length) box.append(...Array.from({ length: ROWSHEX }, () => h('div', {}, h('span', { class: 'a' }), h('span', { class: 'b' }, Array.from({ length: 16 }, () => h('i'))), h('span', { class: 't' }, Array.from({ length: 16 }, () => h('i'))))));
  for (let r = 0; r < ROWSHEX; r++) { const [a, b, t] = box.children[r].children; put(a, hex(hexFrom + r * 16, 5)); for (let i = 0; i < 16; i++) { const n = r * 16 + i, at = hexFrom + n, v = hexBytes[n], cls = (hexChanged.has(at) ? 'ch ' : '') + (at === hexCursor ? 'cur ' : '') + (at === look ? 'look' : ''), e = b.children[i], c = t.children[i]; put(e, v === undefined ? '' : at === hexCursor && hexHalf !== null ? hexHalf.toUpperCase() + '_' : hex(v, 2)); if (e.className !== cls) e.className = c.className = cls; put(c, v >= 32 && v < 127 ? String.fromCharCode(v) : '·'); e.onclick = c.onclick = () => { hexCursor = at; hexHalf = null; box.focus(); hexDraw(); }; } }
}
function hexKey(e) {
  if (hexCursor === null || e.ctrlKey || e.metaKey) return; const move = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 16, ArrowUp: -16, PageDown: 256, PageUp: -256 }[e.key];
  if (move) { e.preventDefault(); hexCursor = Math.max(hexCursor >= 0x80000 ? 0x80000 : 0, hexCursor + move); hexHalf = null; if (hexCursor < hexFrom || hexCursor >= hexFrom + ROWSHEX * 16) { hexFrom = Math.max(0, (hexCursor & ~15) - 128); hexLoad(); } hexDraw(); return; }
  if (!/^[0-9a-f]$/i.test(e.key)) return; e.preventDefault();
  if (hexHalf === null) { hexHalf = e.key; hexDraw(); return; }
  const value = parseInt(hexHalf + e.key, 16), at = hexCursor; hexHalf = null; hexCursor++; act('poke', { address: at, bytes: [value] }).then(hexLoad);
}
function drawEdits() {
  const x = U.hood.hex, key = JSON.stringify(st.patches); if ($.edits._k === key) return; $.edits._k = key;
  $.edits.replaceChildren(...(st.patches.length ? st.patches.slice(0, 40).map(q => h('div', { class: 'edit' }, h('button', { class: 'mono', onclick: () => hexGo(q.address) }, adr(q.address)), h('b', { class: 'mono' }, `${hex(q.old, 2)} → ${hex(q.new, 2)}`), h('button', { onclick: () => act('poke', { undo: q.address }).then(hexLoad) }, x.undo), h('div', { class: 'small mono' }, q.at !== undefined ? fmt(x.instruction, adr(q.at), q.before, q.after) : x.data))) : [h('p', { class: 'mute' }, x.none)]));
}
async function example41() {                    /* the address is not written here: the firmware is asked where its threshold is */
  toast(U.hood.why.busy); $.whyWhat.value = 'charge'; await startJob('why', { question: 'charge' });
  const wait = setInterval(() => { if (job?.running) return; clearInterval(wait); const c = job.results[0]?.compare; if (!c?.byte) return toast(U.hood.hex.ex_no); act('poke', { address: c.byte, bytes: [45] }).then(() => { hexGo(c.byte); startJob('why', { question: 'charge' }); }); }, 300);
}
async function exampleKey() {                     /* the same byte as in the first minute; the core has found it in the key table */
  const f = st.image?.first; if (!f?.ok) return toast(U.hood.hex.ex_no); if (st.cfg.keyboard !== f.keyboard) await set({ keyboard: f.keyboard });
  await act('poke', { address: f.address, bytes: [f.letters[f.wanted]] }); hexGo(f.address); toast(fmt(U.hood.hex.key_done, f.key, f.wanted));
}
async function exampleText() { const v = st.image?.version, r = v && await call('/api/find?' + new URLSearchParams({ text: v, at: '0' })); if (!r || r.at === null) return toast(U.hood.hex.ex_no); const at = r.at + v.length - 1; await act('poke', { address: at, bytes: [0x39] }); hexGo(at); toast(fmt(U.hood.hex.version_done, adr(at))); }

/* raw data */
let rawRows = {}, rawSeen = -1, rawHold = false, rawInfo = {}, rawBusy = false, rawOn = new Set();
const RAW_KEEP = { interrupts: 4000, registers: 400 };          /* lines of one stream on the page; any other stream keeps 1500, so nobody pushes the others out */
/* An interrupt that comes more often than FEW times a second becomes one line for that second, with a count; a rare one stays a line.
   ``rows``: oldest first -> [time, stream, text, address] */
const FEW = 5;
function foldRaw(rows) {
  const loud = new Map(), out = [], name = text => text.replace(/ \(.*/, '');
  for (const [, t, stream, text] of rows) if (stream === 'interrupts') { const second = Math.floor(t), all = loud.get(second) || new Map(); loud.set(second, all); const x = all.get(name(text)) || { n: 0, from: t }; x.n++; x.to = t; all.set(name(text), x); }
  for (const [, t, stream, text, site] of rows) if (stream !== 'interrupts' || loud.get(Math.floor(t)).get(name(text)).n <= FEW) out.push([t, stream, text, site]);
  for (const all of loud.values()) { const many = [...all].filter(([, x]) => x.n > FEW); if (many.length) { const to = Math.max(...many.map(([, x]) => x.to)); out.push([to, 'interrupts', fmt(U.hood.raw.folded, many.map(([k, x]) => `${k} ×${x.n}`).join(', '), num(to - Math.min(...many.map(([, x]) => x.from)), 2)), null]); } }
  return out.sort((a, b) => a[0] - b[0]);
}
const rawButtons = () => [...$.rawStreams.children].forEach((b, i) => flip(b, 'on', rawOn.has(Object.keys(U.hood.raw.streams)[i])));
function rawCard() {
  const r = U.hood.raw, toggle = n => { rawOn.has(n) ? rawOn.delete(n) : rawOn.add(n); act('raw', { streams: [...rawOn] }); rawButtons(); };
  const dump = async csv => { const all = (await call('/api/raw?all=1')).rows, f = $.rawFilter.value.toLowerCase(), lines = all.filter(x => !f || (x[3] + x[2]).toLowerCase().includes(f)).map(x => csv ? [x[1].toFixed(6), x[2], `"${x[3]}"`, x[4] ? hex(x[4], 5) : ''].join(';') : `${x[1].toFixed(6).padStart(12)}  ${x[2].padEnd(11)} ${(x[4] ? hex(x[4], 5) : '').padEnd(6)} ${x[3]}`);
    save((csv ? 'time_s;stream;data;address\r\n' : '') + lines.join('\r\n'), 'x415-raw.' + (csv ? 'csv' : 'txt'), csv ? 'text/csv' : 'text/plain'); };
  return h('section', { class: 'card', id: 'rawCard' }, h('div', { class: 'head' }, h('h2', {}, r.title), tags('fw own')), h('div', { class: 'row' }, h('div', { class: 'group', id: 'rawStreams' }, Object.entries(r.streams).map(([k, t]) => h('button', { onclick: () => toggle(k) }, t))), h('input', { type: 'text', id: 'rawFilter', placeholder: r.filter, 'aria-label': r.filter, size: 26, oninput: () => drawRaw(true) }), h('button', { id: 'rawPause', onclick: () => { rawHold = !rawHold; put($.rawPause, rawHold ? r.resume : r.pause); } }, r.pause), h('button', { onclick: () => { rawRows = {}; act('raw', { streams: [...rawOn], clear: true }); drawRaw(true); } }, r.clear), h('button', { onclick: () => dump(false) }, r.text), h('button', { onclick: () => dump(true) }, r.csv), h('label', { class: 'check' }, h('input', { type: 'checkbox', id: 'rawFold', checked: true, onchange: () => drawRaw(true) }), h('span', {}, r.fold))),
    h('p', { class: 'small', style: 'margin:8px 0' }, r.hint, ' ', r.ports, ' ', h('span', { id: 'rawInfo' })), h('p', { class: 'banner hide', id: 'rawRests', style: 'margin:8px 0' }, r.rests), h('pre', { class: 'rawlist', id: 'rawList', tabIndex: 0 }, r.empty));
}
async function drawRaw(force) {
  if (!force && (rawHold || rawBusy)) return; rawBusy = true;
  try {
    if (!rawHold) {
      const r = await call('/api/raw?since=' + rawSeen); if (r.total < rawSeen) rawRows = {}; rawSeen = r.total - 1; rawInfo = r; rawOn = new Set(r.streams); rawButtons(); flip($.rawRests, 'hide', !r.rests);
      const fresh = {}; for (const x of r.rows) (fresh[x[2]] ||= []).push(x); for (const n in fresh) rawRows[n] = (rawRows[n] || []).concat(fresh[n]).slice(-(RAW_KEEP[n] || 1500));
    }
    const f = $.rawFilter.value.toLowerCase(), names = U.hood.raw.streams, all = Object.entries(rawRows).flatMap(([n, rows]) => n === 'registers' ? rows.slice(-100) : rows).filter(x => !f || (x[3] + x[2]).toLowerCase().includes(f)).sort((a, b) => a[1] - b[1] || a[0] - b[0]);
    const rows = ($.rawFold.checked ? foldRaw(all) : all.map(x => x.slice(1))).slice(-400).reverse(); put($.rawInfo, fmt(U.hood.raw.shown, count(rows.length), count(rawInfo.kept || 0), count(rawInfo.lost || 0)));
    put($.rawList, rows.length ? rows.map(([t, stream, what, site]) => `${t.toFixed(5).padStart(11)}  ${names[stream].padEnd(22)}${(site ? hex(site, 5) : '').padEnd(7)}${what}`).join('\n') : U.hood.raw.empty);
  } finally { rawBusy = false; }
}

