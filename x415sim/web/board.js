'use strict';
/* The board: supplies with a multimeter, the inside of the charger, the lines around the controller, and everything that can be broken there. */

const insideCard = () => h('section', { class: 'card', id: 'insideCard' }, h('div', { class: 'head' }, h('h2', {}, U.inside.title), tags('own')), h('div', { style: 'margin:4px 0 8px' }, select('input_fault', Object.entries(U.inside.faults), U.inside.fault), h('p', { class: 'small', id: 'faultSign' })), h('table', { class: 'regs' }, h('tbody', { id: 'inside' })));
/* a number is "measured" only while it is that very number */
/* a number nobody has measured says so in words, right beside itself */
const unmeasured = () => h('span', { class: 'unmeasured' }, tag('exp'), U.inside.unmeasured);
const origin = (id, now) => !known2(id) ? unmeasured() : tag(typeof now === 'number' && Math.abs(now - S.board.values[id].measured) < .006 ? 'meas' : 'own');
const PIN_VALUE = { INPUT: 'charger_volts', BUS: 'bus_volts', ACDET: 'acdet_volts', REGN: 'regn', ACOK: 'acok', ILIM: 'ilim' };
let pulledAt = 0; const insideWas = {}, insideHot = {};
function drawInside() {
  const i = U.inside, p = st.power, key = JSON.stringify([p, st.cfg.input_fault]); if ($.inside._k === key) return; $.inside._k = key;
  const moved = (n, v) => { v = String(v); if (insideWas[n] !== undefined && insideWas[n] !== v && Date.now() - pulledAt < 900) insideHot[n] = Date.now(); insideWas[n] = v; const age = Date.now() - (insideHot[n] || 0); return age < 1400 ? { class: 'hot', style: `--age:-${age}ms` } : {}; };
  const row = (a, v, more, id, now) => h('tr', moved(a, v), h('td', {}, a, more && h('div', { class: 'small' }, more)), h('td', {}, v, id && h('div', {}, origin(id, now)))), sensor = (real, seen) => Math.abs(real - seen) > 1 ? ' · ' + fmt(i.sensor, num(seen)) : '';
  const say = (n, v) => v === null ? i.unsure : typeof v === 'string' ? i[v] : unit(v, 'V', v ? 2 : 0), pinRow = (n, text, real) => { const [now, should] = p.pins[n], off = now !== should && !(typeof now === 'number' && typeof should === 'number' && Math.abs(now - should) < .05); return h('tr', moved(n, now), h('td', {}, text, ' ', h('code', { class: 'real' }, real), off && h('div', { class: 'small', style: 'color:var(--warn)' }, fmt(i.should, say(n, should))), i.notes[n] && known2(PIN_VALUE[n]) && now > 0 && h('div', { class: 'small' }, i.notes[n])), h('td', {}, say(n, now), typeof now === 'number' ? h('div', {}, PIN_VALUE[n] ? origin(PIN_VALUE[n], now) : unmeasured()) : null)); };
  put($.faultSign, p.latched ? i.latched[p.latched] : st.cfg.input_fault === 'none' ? '' : st.cfg.adapter ? i.signs[st.cfg.input_fault] : i.no_adapter);
  $.inside.replaceChildren(row(i.source, i.states[p.source], p.steady ? null : i.unsteady), row(i.volts, unit(p.volts, 'V', 2), null, 'adapter_volts', p.volts), ...Object.entries(i.pins).map(([n, [text, real]]) => pinRow(n, text, real)),
    row(i.input, unit(p.input, 'mA'), fmt(i.drop, num(p.drop_input, 1)) + sensor(p.input, p.sensed_input)), row(i.battery, (p.battery > 0 ? '+' : '') + unit(p.battery, 'mA'), fmt(i.drop, num(p.drop_battery, 1)) + sensor(p.battery, p.sensed_battery) + '; ' + i.sign), row(i.prochot, [...p.prochot, ...(p.throttle.includes('SAG') ? [i.sag] : [])].join(', ') || i.quiet, p.prochot.length && !p.throttle.length ? i.path : null));
}

/* --- the circuit --- */
const BLIND = ['E1'];                                 // nobody asks about USB power
const ROWS = [['standby', ['E5', 'I4', 'E3', 'E4', 'I1']], ['wake', ['H4', 'H3', 'B5']], ['main', ['E1', 'E2', 'E0', 'I2', 'I3']], ['reset', ['H5', 'H6']], ['light', ['A0', 'A1', 'A2', 'H7']]];
const IN = new Set(['B0', 'B1', 'B3', 'C6', 'I1', 'I2', 'I3', 'I4']);
let tool = 'menu';
const fix = (line, state = {}) => act('wire', { line, ...state });
const damaged = line => st?.wires.find(w => w.line === line);
function lineMenu(id, ev, part = 'pin') {
  const m = U.circuit.menu, w = damaged(id) || {}, kind = /^R_/.test(id) ? 'part' : /^S.._/.test(id) ? 'branch' : /^S/.test(id) ? 'bus' : /^K/.test(id) ? 'matrix' : id === 'ADC' ? 'adc' : 'line';
  const go = state => { fix(id, state); closeBubble(); }, b = (text, state, on) => h('button', { class: on ? 'on' : '', onclick: () => go(state) }, text);
  const next = { SDA: 'SCL', SCL: 'SDA', I1: 'I2', I2: 'I3', I3: 'I2' }[id] || (kind === 'matrix' ? (id.startsWith('KSO') ? 'KSO' + (+id.slice(3) < 15 ? +id.slice(3) + 1 : 14) : 'KSI' + (+id.slice(3) < 7 ? +id.slice(3) + 1 : 6)) : null);
  const withNumber = (mode, text, value, max) => { const box = h('input', { type: 'number', min: 0, max, value: w.mode === mode ? w.value : value, style: 'width:84px', 'aria-label': text }); return h('div', { class: 'row' }, h('button', { class: w.mode === mode ? 'on' : '', style: 'flex:1;text-align:left', onclick: () => go({ mode, value: +box.value }) }, text), box); };
  openBubble(ev, sig(id), h('div', { class: 'menu' }, b('✓ ' + m.asis, {}, !damaged(id)),
    h('h3', {}, m.copper), h('div', { class: 'row' }, b('✂ ' + (kind === 'branch' ? m.cut_branch : m.cut_pin), { cut: 'pin' }, w.cut === 'pin'), !['part', 'branch'].includes(kind) && b('✂ ' + m.cut_far, { cut: 'far' }, w.cut === 'far')),
    !['part', 'branch'].includes(kind) && h('div', { class: 'row' }, b('⏚ ' + m.gnd, { short: 'gnd' }, w.short === 'gnd'), kind !== 'matrix' && b(m.vcc, { short: 'vcc' }, w.short === 'vcc')),
    next && b(fmt(m.next, known(next).simple), { short: 'next' }, w.short === 'next'),
    kind === 'line' && [h('h3', {}, m.signal), h('div', { class: 'row' }, b(m.absent, { mode: 'absent' }, w.mode === 'absent'), b(m.zero, { mode: 'zero' }, w.mode === 'zero'), b(m.one, { mode: 'one' }, w.mode === 'one')),
      withNumber('late', m.late, 500, 60000), withNumber('lost', m.lost, 5, 600), withNumber('dip', m.dip, 100, 60000)],
    w.hangs && [h('h3', {}, m.hang), h('div', { class: 'row' }, [[m.hang0, 0], [m.hang1, 1], ...(kind === 'line' ? [[m.bounce, 'bounce']] : [])].map(([t, v]) => b(t, { cut: w.cut, hang: v }, w.hang === v)))]));
}
function touchLine(id, ev, part) {
  if (tool === 'menu') return lineMenu(id, ev, part);
  const kind = /^R_|^S.._/.test(id);
  if (tool === 'mend') return fix(id);
  if (tool === 'cut') return fix(id, { cut: kind ? 'pin' : part });
  if (kind) return lineMenu(id, ev, part);
  fix(id, { short: 'gnd' });
}
function deviceMenu(name, ev) {
  const d = U.circuit.device, option = { charger: 'charger_silent', battery: 'battery', sensor: 'board_sensor', therm: 'thermistors' }[name], c = st.cfg;
  const there = { charger: !c.charger_silent, battery: c.battery === 'ok', sensor: c.board_sensor, therm: c.thermistors }[name], now = st.answers[name] || { delay: 0, set: {} };
  const regs = S.names.registers[{ charger: 'charger', battery: 'battery', sensor: 'temperature', therm: 'thermistors' }[name]], first = Object.keys(now.set)[0] || { charger: '12', battery: '0D', sensor: '00', therm: '03' }[name];
  const box = h('input', { type: 'checkbox', checked: there, onchange: () => { set({ [option]: { charger: !box.checked, battery: box.checked ? 'ok' : 'silent', sensor: box.checked, therm: box.checked }[name] }); closeBubble(); } });
  const delay = h('input', { type: 'number', min: 0, max: 1000, value: now.delay, style: 'width:90px', 'aria-label': d.delay }), reg = h('select', { 'aria-label': d.reg }, Object.entries(regs).map(([a, n]) => h('option', { value: a, selected: a === first }, `${a} ${n.simple}`))), value = h('input', { type: 'text', size: 6, value: now.set[first] === undefined ? '' : hex(now.set[first]), 'aria-label': d.value });
  const send = lie => { act('answer', { device: name, delay: +delay.value, set: lie && value.value ? { [reg.value]: parseInt(value.value, 16) || 0 } : lie === null ? {} : now.set }); closeBubble(); };
  openBubble(ev, h('h2', {}, U.circuit[name]), h('div', { class: 'menu' }, h('label', { class: 'check' }, box, d.answers), h('div', { class: 'row' }, h('span', { class: 'grow' }, d.delay), delay, h('button', { onclick: () => send(false) }, 'OK')),
    h('h3', {}, d.lie), h('div', { class: 'row' }, reg, value, h('button', { onclick: () => send(true) }, d.apply)), h('button', { onclick: () => { delay.value = 0; send(null); } }, '✓ ' + d.asis)));
}
function circuit() {
  const c = U.circuit, T = (x, y, text, cls = '', more = {}) => h('text', { x, y, class: cls, ...more }, text), X = 836, F = 1150;
  const box = (x, y, w, hh, cls = '') => h('rect', { x, y, width: w, height: hh, rx: 9, class: 'box ' + cls });
  const line = (id, x1, x2, y, mirror, shift = 0) => {                       /* two halves: the one near the controller and the one near the board */
    const mid = (x1 + x2) / 2, hit = (a, b, part) => h('rect', { x: Math.min(a, b), y: y - 13, width: Math.abs(b - a), height: 24, class: 'hit', onclick: ev => touchLine(id, ev, part) });
    const tx = Math.min(x1, x2) + 9 + shift;
    const out = !mirror && !IN.has(id) || id === 'SCL', end = out ? x2 : x1, dir = end > (x1 + x2) / 2 ? 1 : -1, tri = (x, d) => h('path', { class: 'arrow', d: `M${x} ${y}l${-9 * d} -5v10z` });
    return h('g', { class: 'line', id: 'g_' + id, tabindex: 0, role: 'button', 'aria-label': `${known(id).simple} ${known(id).real || ''}`, onkeydown: e => byKey(e, ev => touchLine(id, ev, 'pin')) }, h('path', { class: 'wire', d: `M${x1} ${y}H${x2}`, id: 'w_' + id }), tri(end - dir * 2, dir), id === 'SDA' && tri(x2 - 2 * (x2 > x1 ? 1 : -1), x2 > x1 ? 1 : -1), T(tx, y - 8, known(id).simple, 'plain'), T(tx, y + 16, known(id).real || (/^[A-Z]\d$/.test(id) ? id : ''), 'real'),
      T(mid, y + 6, '', 'mark', { id: 'm_' + id, 'text-anchor': 'middle' }), hit(x1, mid, 'pin'), hit(mid, x2, 'far'));
  };
  const node = (id, x, y, w, hh, tap) => h('g', { class: 'tap', id: 'n_' + id, onclick: tap, tabindex: 0, role: 'button', onkeydown: e => byKey(e, tap) }, box(x, y, w, hh), T(x + 12, y + 22, c[id]), T(x + 12, y + 41, '', 'm', { id: 'v_' + id }));
  const ohm = (option, x, y) => { const i = h('input', { type: 'number', min: 0.1, max: 2000, step: 'any', 'aria-label': c[option] }); i.addEventListener('change', () => set({ [option]: +i.value })); bound.push(cfg => { if (document.activeElement !== i) i.value = cfg[option]; }); return h('foreignObject', { x, y, width: 88, height: 36 }, i); };
  const zig = (id, x, y) => h('g', { class: 'line', id: 'g_' + id, tabindex: 0, role: 'button', 'aria-label': known(id).simple, onkeydown: e => byKey(e, ev => touchLine(id, ev, 'pin')) }, h('path', { class: 'wire', id: 'w_' + id, d: `M${x} ${y}v12l7 4l-14 8l14 8l-14 8l14 8l-7 4v12` }), h('rect', { x: x - 16, y, width: 32, height: 64, class: 'hit', onclick: ev => touchLine(id, ev, 'pin') }));
  const right = []; let y = 62;
  for (const [group, ids] of ROWS) { const top = y - 24; ids.forEach(id => { right.push(line(id, X, F, y)); right.push(h('foreignObject', { x: X - 70, y: y - 12, width: 64, height: 24 }, h('div', { class: 'pinno' }, id))); y += 47; }); right.push(box(F, top, 236, y - top - 24), T(F + 14, top + 24, c.group[group], '', { 'font-weight': 600 }), T(F + 14, top + 46, '', 'm', { id: 'grp_' + group })); y += 6; }
  const H = y - 10, L = 760, C = 662;                   /* two drawings side by side; on a narrow page one stands above the other */
  const left = h('svg', { viewBox: `0 0 ${L} ${H + 10}`, role: 'img', 'aria-label': c.title, style: `flex:${L}` }, h('path', { class: 'box ec', d: `M${L} 30H569q-9 0 -9 9V${H - 9}q0 9 9 9H${L}` }), T(C, 62, c.ec, '', { 'text-anchor': 'middle', 'font-weight': 600 }), T(C, 83, c.ec_sub, 'm', { 'text-anchor': 'middle' }), T(C, 200, '', '', { id: 'ecState', 'text-anchor': 'middle', 'font-weight': 600 }), h('foreignObject', { x: C - 92, y: 210, width: 184, height: 120 }, h('div', { id: 'ecStage', class: 'small', style: 'text-align:center' })),
    T(44, 26, unit(3.3, 'V', 1), 'm'), h('path', { class: 'wire', d: 'M60 34v8M60 106v16M60 186v12M46 198h28M51 204h18M56 210h8' }), zig('R_TOP', 60, 42), zig('R_BOTTOM', 60, 122), ohm('r_top', 84, 56), ohm('r_bottom', 84, 134), T(180, 76, c.r_top, 'm'), T(180, 156, c.r_bottom, 'm'), h('path', { class: 'wire', d: 'M60 114H290' }), line('ADC', 560, 290, 114, true),
    line('B0', 560, 210, 262, true), node('adapter', 20, 236, 190, 52, () => set({ adapter: !st.cfg.adapter })), line('B3', 560, 210, 324, true), node('button', 20, 298, 190, 52, () => act('power', { seconds: 0.2 })), line('B1', 560, 210, 386, true), node('lid', 20, 360, 190, 52, () => set({ lid: !st.cfg.lid })),
    line('C6', 560, 210, 450, true), line('SDA', 560, 300, 572, true, 36), line('SCL', 560, 330, 622, true, 6), h('path', { class: 'wire', d: 'M300 496V776', id: 'trunk_SDA' }), h('path', { class: 'wire', d: 'M330 512V792', id: 'trunk_SCL' }),
    [['battery', 424, 100, 72], ['charger', 548, 62, 22], ['sensor', 640, 72, 56], ['therm', 742, 62, 34]].map(([n, at, hh, dy]) => [node(n, 20, at, 190, hh, ev => deviceMenu(n, ev)), [['SDA', 300, 0], ['SCL', 330, 16]].map(([w, x, d2]) => n === 'therm' ? h('path', { class: 'wire', id: `w_${w}_therm`, d: `M210 ${at + dy + d2}H${x}` }) : h('g', { class: 'line', id: `g_${w}_${n}`, tabindex: 0, role: 'button', 'aria-label': known(`${w}_${n}`)?.simple || `${w} ${c[n]}`, onkeydown: e => byKey(e, ev => touchLine(`${w}_${n}`, ev, 'pin')) }, h('path', { class: 'wire', id: `w_${w}_${n}`, d: `M210 ${at + dy + d2}H${x}` }), T(222, at + dy + d2 + 5, '', 'mark', { id: `m_${w}_${n}` }), h('rect', { x: 210, y: at + dy + d2 - 8, width: x - 210, height: 15, class: 'hit', onclick: ev => touchLine(`${w}_${n}`, ev, 'pin') })))]),
    h('rect', { x: 10, y: 828, width: 420, height: 98, rx: 10, class: 'around' }), T(24, 850, c.around, 'm'), node('chipset', 24, 862, 190, 52, () => set({ chipset_silent: !st.cfg.chipset_silent })), node('computer', 226, 862, 190, 52, () => set({ computer: { windows: 'bios', bios: 'none', none: 'windows' }[st.cfg.computer] })), h('path', { class: 'wire', d: 'M430 888H560' }), h('path', { class: 'arrow', d: 'M560 888l-9 -5v10zM430 888l9 -5v10z' }), T(495, 880, 'eSPI', 'm', { 'text-anchor': 'middle' }));
  const svg = h('div', { class: 'halves' }, left, h('svg', { viewBox: `${L} 0 ${1400 - L} ${H + 10}`, role: 'img', 'aria-label': c.title, style: `flex:${1400 - L}` }, h('path', { class: 'box ec', d: `M${L} 30H827q9 0 9 9V${H - 9}q0 9 -9 9H${L}` }), right));
  return h('section', { class: 'card circuit', id: 'linesCard' }, h('div', { class: 'head' }, h('h2', {}, c.title), h('div', { class: 'group', id: 'tools' }, Object.entries(c.tools).map(([k, t]) => h('button', { onclick: () => { tool = k; drawCircuit(); } }, t))), h('button', { onclick: () => act('wire', { mend: 'all' }) }, c.damage.mend), h('button', { onclick: () => act('repower') }, c.repower), tags('fw own')),
    h('p', { class: 'small text' }, c.intro, ' ', c.tool_hint),
    h('div', { class: 'chain' }, c.chain.map((t, i) => h('div', {}, h('div', { class: 'row small' }, t, i > 2 ? tag('fw') : i ? tag('own') : known2('power_top') && known2('power_bottom') ? tag('meas') : unmeasured()), h('b', { id: 'chain' + i }, '—'), h('span', { class: 'small', id: 'chainMore' + i })))),
    h('div', { class: 'banner row hide', id: 'stale' }, h('span', { class: 'grow', id: 'staleText' }), h('button', { class: 'main', onclick: () => act('repower') }, c.repower)),
    h('div', { class: 'row small', style: 'margin:8px 0' }, c.presets, h('div', { class: 'group' }, WATTS.map(([w, t, b]) => h('button', { onclick: () => set({ r_top: t, r_bottom: b }) }, w + ' ' + U.power.watts_unit))), h('span', {}, c.presets_note, ' ', c.scale)), h('div', { class: 'wideview' }, svg));
}
const byKey = (e, go) => { if (e.key !== 'Enter' && e.key !== ' ' || e.target !== e.currentTarget) return; e.preventDefault(); go(e); };
const matrixCard = () => { const c = U.circuit; return h('section', { class: 'card', id: 'matrixCard' }, h('div', { class: 'head' }, h('h2', {}, c.matrix), tags('fw')), h('p', { class: 'small' }, c.matrix_hint), h('div', { class: 'wideview' }, h('table', { class: 'matrix' }, h('tbody', { id: 'matrix' })))); };
const damageCard = () => h('section', { class: 'card', id: 'damageCard' }, h('div', { class: 'head' }, h('h2', {}, U.circuit.damage.title), tag('own')), h('div', { id: 'damage' }));
const removedCard = () => { const c = U.circuit.removed; return h('section', { class: 'card', id: 'removedCard' }, h('div', { class: 'head' }, h('h2', {}, c.title), tags('fw own'), h('span', { class: 'small', id: 'removedState', role: 'status' }), h('button', { class: 'main', id: 'removedRun', onclick: () => startJob('removed') }, c.run)), h('p', { class: 'small' }, c.hint, ' ', c.note), h('p', { id: 'removedStale', class: 'banner hide', style: 'margin-top:8px' }), h('div', { id: 'removedTable' })); };
/* supplies, the charger and the lines on one page: what is broken in one place is seen in the others */
function boardPage() {
  const o = U.rails;
  return h('div', { class: 'column' }, can('board', [['railsCard', o.title], ['insideCard', U.inside.title], ['linesCard', U.circuit.title], ['matrixCard', U.circuit.matrix], ['removedCard', U.circuit.removed.title]]),
    railsPart(), circuit(), h('div', { class: 'two' }, damageCard(), matrixCard()), removedCard());
}
const markOf = w => w ? w.cut ? '✂' : w.short ? '⏚' : w.mode ? '!' : '' : '';
function drawCircuit() {
  const c = U.circuit, cfg = st.cfg, p = st.pins, d = st.divider, wires = Object.fromEntries(st.wires.map(w => [w.line, w]));
  [...$.tools.children].forEach((b, i) => flip(b, 'on', Object.keys(c.tools)[i] === tool));
  put($.chain0, `${num(cfg.r_top, cfg.r_top % 1 ? 1 : 0)} / ${unit(cfg.r_bottom, 'kohm', cfg.r_bottom % 1 ? 1 : 0)}`); put($.chain1, d.code === null ? c.no_power : unit(d.volts, 'V', 2)); put($.chain2, d.code === null ? '—' : `${d.code}  (${adr(d.code, 3)})`);
  put($.chain3, d.watts && d.word !== null ? `${unit(d.watts, 'W')} → 3F=${hex(d.word)}` : '—'); put($.chainMore3, d.word ? `${U.charger.limit}: ${unit(d.word / 1000, 'A', 2)}${d.doubt ? '. ' + c['watts_' + d.doubt] : ''}` : d.read || !st.image ? '' : c.not_read);
  const stale = d.read && d.code !== null && d.seen !== null && d.seen !== d.code; flip($.stale, 'hide', !stale); if (stale) put($.staleText, fmt(c.stale, d.seen));
  put($.v_charger, st.charger.state === 'ok' ? c.answers : st.charger.state === 'silent' ? c.silent : c.asleep); put($.v_battery, U.battery[cfg.battery] + (cfg.battery === 'ok' ? `, ${percent(st.battery.charge)}` : '')); put($.v_sensor, cfg.board_sensor ? unit(cfg.board_temp, 'C') : c.absent); put($.v_therm, cfg.thermistors ? adr(cfg.thermistor_code, 2) : c.absent);
  put($.v_adapter, cfg.adapter ? c.inserted : c.removed_); put($.v_lid, cfg.lid ? c.closed : c.opened); put($.v_button, 'B3 = ' + (p.B3 ?? '—')); put($.v_chipset, cfg.chipset_silent ? c.silent : c.answers); put($.v_computer, U.faults[cfg.computer]);
  for (const n of ['charger', 'battery', 'sensor']) if (st.answers[n]) put($['v_' + n], $['v_' + n].textContent + ' *');
  const paint = (id, level) => { const w = wires[id]; $['w_' + id].setAttribute('class', 'wire ' + (w && (w.cut || w.short || w.mode) ? 'cut' : level ? 'hi' : 'lo')); if ($['m_' + id]) put($['m_' + id], markOf(w)); };
  for (const id of ['B0', 'B1', 'B3', 'C6', ...ROWS.flatMap(r => r[1])]) paint(id, p[id]);
  paint('ADC', 1); paint('R_TOP', 0); paint('R_BOTTOM', 0); for (const w of ['SDA', 'SCL']) { paint(w, 1); $['trunk_' + w].setAttribute('class', 'wire ' + (wires[w]?.short ? 'cut' : 'hi')); $[`w_${w}_therm`].setAttribute('class', 'wire ' + (cfg.thermistors ? 'hi' : 'lo')); for (const n of ['charger', 'battery', 'sensor']) paint(`${w}_${n}`, { charger: !cfg.charger_silent, battery: cfg.battery === 'ok', sensor: cfg.board_sensor }[n]); }
  const all = ids => ids.every(i => p[i]); put($.grp_standby, all(['I4', 'I1']) ? '✓' : '…'); put($.grp_wake, all(['H4', 'H3']) ? '✓' : '…'); put($.grp_main, all(['I2', 'I3']) ? '✓' : '…'); put($.grp_reset, st.running ? '✓ PLT_RST#' : '…'); put($.grp_light, st.leds.light ? '✓' : '…');
  const [name, more, real] = stateText(); put($.ecState, name); put($.ecStage, more + (real && /waiting|stuck/.test(st.status.code) ? ' · ' + real : ''));
  drawDamage(); drawMatrix();
}
function damageText(w) {
  const d = U.circuit.damage;
  if (w.kind === 'part' || w.kind === 'branch') return d[w.kind];
  const out = []; if (w.cut) out.push(d['cut_' + w.cut]); if (w.short) out.push(d[w.short]); if (w.mode) out.push(fmt(d[w.mode], num(w.value ?? 0))); return out.join(', ');
}
function drawDamage() {
  const d = U.circuit.damage, lies = Object.entries(st.answers), faults = ['I1', 'I2', 'I3', 'I4'].filter(x => st.cfg['no_' + x]), volt = v => v === null || v === undefined ? d.unsure : v ? d.high : d.low;
  const key = JSON.stringify([st.wires.map(w => ({ ...w, value: w.value })), lies, faults, st.status.code, st.status.stage, Math.floor(st.t / 2)]); if ($.damage._k === key) return; $.damage._k = key;
  if (!st.wires.length && !lies.length && !faults.length) return $.damage.replaceChildren(h('p', { class: 'mute' }, d.none));
  const [name, more, real] = stateText(), since = t => { const n = { charger: [0, 0], battery: [0, 0], other: [0, 0] }; for (const m of st.bus) if ((m.last ?? m.t) >= t) n[n[m.who] ? m.who : 'other'][m.kind === 'N' ? 1 : 0] += m.count; return n; };
  $.damage.replaceChildren(...st.wires.map(w => {
    const steps = [damageText(w)], n = since(w.since), silent = !Object.values(n).flat().some(Boolean);
    if (w.hangs && (w.hang === null || w.hang === undefined)) steps.push(d.hangs); else if (w.kind === 'in' || w.kind === 'out') steps.push(fmt(d.at_pin, w.pin ?? '—')); if (w.kind === 'out') steps.push(fmt(d.at_board, w.far ?? '—')); if (w.fight) steps.push(d.fight);
    if (w.kind === 'bus') steps.push(d.bus[w.bus]); if (w.code !== undefined) steps.push(fmt(d.code, w.code)); steps.push(name + (more ? ': ' + more : '') + (real && /waiting|stuck/.test(st.status.code) ? ` (${real})` : ''));
    return h('div', { class: 'fault' }, h('div', { class: 'row' }, h('div', { class: 'grow' }, sig(w.line)), h('button', { onclick: () => fix(w.line) }, d.undo)), h('p', {}, steps.map((s, i) => [i ? h('span', { class: 'mute' }, ' → ') : '', h('span', {}, s)])),
      h('p', { class: 'small' }, h('b', {}, d.master + '. '), d.unproved, ' ', silent ? d.no_words : fmt(d.words, ...['charger', 'battery', 'other'].map(k => n[k][1] ? `${num(n[k][0])} (${fmt(d.unanswered, num(n[k][1]))})` : num(n[k][0]))), '. ', w.kind === 'in' || w.kind === 'out' ? fmt(d.measure, volt(w.hangs ? null : w.pin), volt(w.far)) : w.kind === 'bus' ? `SCL ${volt(w.scl)}, SDA ${volt(w.sda)}.` : ''));
  }), ...faults.map(x => h('div', { class: 'fault row' }, h('div', { class: 'grow' }, sig(x)), d.absent, h('button', { onclick: () => set({ ['no_' + x]: false }) }, d.undo))),
    ...lies.map(([n, a]) => h('div', { class: 'fault row' }, h('b', { class: 'grow' }, U.circuit[n]), [a.delay ? fmt(d.delay, num(a.delay)) : '', ...Object.entries(a.set).map(([r, v]) => fmt(d.lie, `0x${r} = ${adr(v, 4)}`))].filter(Boolean).join(', '), h('button', { onclick: () => act('answer', { device: n }) }, d.undo))));
}
function drawMatrix() {
  const seen = new Set((st.seen || []).map(([c, r]) => c + ',' + r)), wires = Object.fromEntries(st.wires.map(w => [w.line, w])), key = JSON.stringify([[...seen], Object.keys(wires).filter(k => k[0] === 'K').map(k => [k, wires[k].cut, wires[k].short]), st.cfg.keyboard]);
  if ($.matrix._k === key) return; $.matrix._k = key;
  const names = {}; for (const [n, [c, r]] of Object.entries(st.layout || {})) names[c + ',' + r] = n;
  const head = (id, text) => h('th', {}, h('button', { class: markOf(wires[id]) ? 'bad' : '', title: known(id).simple, onclick: ev => touchLine(id, ev, 'pin') }, markOf(wires[id]) || text));
  $.matrix.replaceChildren(h('tr', {}, h('th', {}, 'KSI \\ KSO'), Array.from({ length: 16 }, (_, c) => head('KSO' + c, c))), ...Array.from({ length: 8 }, (_, r) => h('tr', {}, head('KSI' + r, r), Array.from({ length: 16 }, (_, c) => h('td', { class: seen.has(c + ',' + r) ? 'on' : '', title: names[c + ',' + r] || '' }, (SHORT[names[c + ',' + r]] ?? names[c + ',' + r] ?? '').replace('Num ', 'n'))))));
}
function drawRemoved() {
  const r = U.circuit.removed, rows = job.results; put($.removedState, job.running ? fmt(r.running, rows.length, jobTotal) : job.error || (st.patches.length ? U.check.original : '')); staleNote($.removedStale);
  $.removedTable.replaceChildren(table([r.who, r.stop, r.words, r.orders, r.light], rows.map(x => {
    const stage = S.stage[String(x.status.stage)], wait = /waiting|stuck/.test(x.status.code), real = stage && (stage[1] ? known(stage[1]).real : S.stage_real[String(x.status.stage)]);
    return h('tr', {}, h('td', { style: 'width:290px' }, x.line ? sig(x.line) : r.none), h('td', { class: 'verdict ' + (x.status.code === 'on' ? 'good' : 'warn'), style: 'white-space:normal;width:290px' }, wait && stage ? stage[0][0].toUpperCase() + stage[0].slice(1) + ' ' : S.status[x.status.code][0], wait && h('code', { class: 'real' }, real || ''), BLIND.includes(x.line) && h('div', { class: 'small' }, r.blind)),
      h('td', {}, x.words ? [x.words, ', ', x.charging ? r.charging : r.no_charging] : r.never), h('td', { class: 'small' }, x.orders.map((o, i) => [i ? ', ' : '', known(o).real])), h('td', {}, x.light ? '✓' : '—'));
  })));
}

/* --- supplies and the multimeter --- */
const RAILS = { command: ['E5', 'E3', 'E4', 'E1', 'E2', 'E0'], standby: ['5VSUS', '3VA_DSW', '12VSUS', '3VSUS', '1V8SUS', 'VCCIN_AUX'], ready1: ['I4', 'I1', 'PG_AUX'], memory: ['2V5', '1V2', 'VTT'], work: ['3VS', '5VS', '1V8S', 'CORE'], ready2: ['PG_2V5', 'PG_1V2', 'I2', 'I3'], chipset: ['RSMRST', 'PWROK', 'SYSPWROK'] };
const RAIL_FAULTS = { '5VSUS': 'dead en short', '3VA_DSW': 'dead en short', '12VSUS': 'dead', '3VSUS': 'dead en short', '1V8SUS': 'dead en short', VCCIN_AUX: 'dead en', '2V5': 'dead en short', '1V2': 'dead en short', '3VS': 'dead short', '5VS': 'dead short', '1V8S': 'dead', CORE: 'dead en', VTT: 'dead', I4: 'held', I1: 'held', PG_1V2: 'held', PG_2V5: 'held', PG_AUX: 'held', I2: 'held pull', I3: 'held' };
let point = 'I2';
const about = id => S.names.supplies[id] || S.names.signals[id];
const dotted = (a, b) => a === b ? num(a, a && a < 10 ? 2 : a % 1 ? 1 : 0) : `${num(a, a ? 1 : 0)}–${num(b, 1)}`;
const reading = (id, r) => { const o = U.rails; return r === null ? id === 'CORE' ? o.cpu : o.unknown : dotted(...r) + ' ' + o.volts; };
const pointMark = id => id === 'CORE' ? null : tag(known2('v_' + id) ? 'meas' : 'exp');
function railsPart() {
  const o = U.rails, node = id => h('div', { class: 'pointrow' }, h('button', { class: 'point', id: 'p_' + id, onclick: () => { point = id; drawRails(); } }, h('i'), h('span', { class: 'grow' }, h('span', { class: 'simple' }, about(id).simple), ' ', h('code', { class: 'real' }, about(id).real)), h('b', { id: 'pv_' + id })), h('span', { class: 'at' }, pointMark(id)));
  return h('section', { id: 'railsCard' }, h('p', { class: 'mute text', style: 'margin-bottom:12px' }, o.intro), h('div', { class: 'railpage' }, h('div', { class: 'column' }, h('div', { class: 'railgroups' }, Object.entries(RAILS).map(([g, ids]) => h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, o.groups[g]), tags(g === 'command' ? 'fw' : 'own')), ids.map(node), g === 'ready2' && h('p', { class: 'small', id: 'heldNow', style: 'margin-top:8px' })))), insideCard()),
    h('div', { class: 'column meterside' }, h('section', { class: 'card', 'aria-live': 'polite' }, h('div', { class: 'head' }, h('h2', {}, o.meter), tags('own')), h('div', { id: 'meter' })), h('section', { class: 'card' }, h('div', { class: 'head' }, h('h2', {}, o.list), h('button', { onclick: () => act('wire', { mend: 'all' }) }, o.mend_all)), h('div', { id: 'railFaults' })))));
}
function railWhy(id, now, should) {
  const w = U.rails.why, r = st.rails, names = ids => ids.map(x => about(x).real).join(', '), low = x => r.points[x]?.[0]?.[1] < 1, fault = r.faults[id];
  if (!r.alive) return U.rails.off;
  if (now === null) return id === 'CORE' ? '' : r.wires[id]?.length > 1 ? w.between : w.floats;
  const short = /^I\d/.test(id) && r.shorts[id]; if (short) return short === 'gnd' ? w.shorted : short === 'one' ? w.raised : w.forced;
  if (fault) return fmt(w.fault, U.rails.kinds[fault]);
  if (r.latched.includes(id)) return w.latch;
  if (JSON.stringify(now) === JSON.stringify(should) || should === null && now === null) return U.rails.same;
  if (r.wires[id]?.includes('I2')) return now[1] === 0 ? w.nopull : now[0] ? fmt(w.diode, names(r.held)) : w.held;
  if (id in { RSMRST: 1, PWROK: 1, SYSPWROK: 1 }) return now[0] ? fmt(w.chip, names({ RSMRST: ['I4', 'PG_AUX'], PWROK: ['I3', 'I4'], SYSPWROK: ['I4'] }[id].filter(low))) : w.upstream;
  if (should && now[1] > should[1]) return w.extra;
  return /^(I\d|PG)/.test(id) ? w.held : w.upstream;
}
function drawRails() {
  const o = U.rails, r = st.rails;
  for (const id of Object.values(RAILS).flat()) { const [now, should] = r.points[id], wrong = JSON.stringify(now) !== JSON.stringify(should); put($['pv_' + id], now === null && id === 'CORE' ? '✓' : reading(id, now)); $['p_' + id].setAttribute('class', 'point ' + (id === point ? 'picked ' : '') + (wrong ? 'wrong' : now === null || now[0] > 1.0 || id === 'VTT' && now[0] > .3 ? 'live' : '') + ($['p_' + id].classList.contains('found') ? ' found' : '')); }
  put($.heldNow, !r.alive ? '' : r.held.length ? fmt(o.held_now, r.held.map(x => about(x).real).join(', ')) : o.all_ready);
  const [now, should] = r.points[point], key = JSON.stringify([point, now, should, r, st.wires.map(w => [w.line, damageText(w)])]); if ($.meter._k === key) return; $.meter._k = key;
  const info = about(point), kinds = (RAIL_FAULTS[point] || '').split(' ').filter(Boolean);
  $.meter.replaceChildren(h('div', { class: 'display' }, reading(point, now)), h('p', {}, h('b', {}, info.simple), ' ', h('code', { class: 'real' }, info.real)), h('p', { class: 'small' }, info.by || [info.gives, ' → ', info.hears].join('')),
    h('p', { style: 'margin-top:8px' }, o.should + ': ', h('b', {}, reading(point, should)), ' ', known2('v_' + point) ? tag('meas') : unmeasured()), h('p', { style: 'margin-top:6px' }, railWhy(point, now, should)), h('p', { class: 'small', style: 'margin-top:6px' }, h('b', {}, o.if_lost), info.lost),
    ...!kinds.length ? [] : [h('h3', { style: 'margin-top:12px' }, o.break), h('div', { class: 'row' }, kinds.map(k => h('button', { class: r.faults[point] === k ? 'on' : '', onclick: () => act('fault', { part: point, kind: r.faults[point] === k ? null : k }) }, o.kinds[k])))], point === '5VSUS' ? h('p', { class: 'small', style: 'margin-top:8px' }, o.latch_note) : '', h('p', { class: 'small', style: 'margin-top:8px' }, known2('v_' + point) ? o.proved : o.unproved));
  const list = Object.entries(r.faults), lines = st.wires.map(w => h('div', { class: 'fault row' }, h('span', { class: 'grow' }, sig(w.line), ' ', h('span', { class: 'small' }, damageText(w))), h('button', { onclick: () => fix(w.line) }, o.mend)));       /* broken lines belong to the same board */
  $.railFaults.replaceChildren(...lines, ...(list.length ? list.map(([id, k]) => h('div', { class: 'fault row' }, h('span', { class: 'grow' }, about(id).real, ': ', o.kinds[k]), h('button', { onclick: () => act('fault', { part: id, kind: null }) }, o.mend))) : lines.length ? [] : [h('p', { class: 'mute' }, o.none)]), ...r.latched.map(id => h('p', { class: 'small', style: 'margin-top:6px;color:var(--warn)' }, fmt(o.latched, about(id).real))));
}

