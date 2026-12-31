'use strict';
/* The version without a server only. The core runs in a worker of this page (worker.js), and this file is what app.js calls a link to it.
   A second worker does long work; it is made when it is needed and ended to cancel its work or after a rest, which gives its memory back.
   Both begin from a blob: only such a worker obeys the Content-Security-Policy of the page, one from a file has no policy at all. */
window.NO_SERVER = (() => {
  if (window.CANNOT) return { words: () => new Promise(() => {}) };        /* old.js has already told why, and the page stays with those words */
  const own = document.currentScript, at = name => new URL(name, own.src).href, REST = 120e3, RELEASES = 'https://github.com/Rom1ko315/interactive-laptop-board-simulator/releases/latest';
  const asked = new Map(), brought = new Map(), first = fetch(at('first.json?v=' + own.dataset.version)).then(r => r.json());
  let number = 0, ready = false, dead = null, got = 0, front = null, back = null, task = null, resting = 0, keeps = false, kept = [];

  function worker(role, hear, broken) {
    const code = URL.createObjectURL(new Blob([`import ${JSON.stringify(at('worker.js?v=' + own.dataset.version))};`], { type: 'text/javascript' })), w = new Worker(code, { type: 'module' });
    w.onmessage = e => 'failed' in e.data ? broken(e.data.failed) : hear(e.data);
    w.onerror = e => { e.preventDefault(); broken(e.message || 'worker'); };
    first.then(f => w.postMessage({ role, python: at(f.python), core: at('core.zip?v=' + own.dataset.version) }), () => broken('first.json'));
    return w;
  }

  /* --- the laptop --- */
  function die(why) {
    if (dead !== null) return;
    dead = why; front.terminate(); stopBack(); draw();
    for (const [, [, no]] of asked) no(new TypeError('fetch: ' + why)); asked.clear();
  }
  front = worker('front', d => {
    if ('n' in d) { const [yes, no] = asked.get(d.n) || []; asked.delete(d.n); if (yes) 'text' in d ? yes(JSON.parse(d.text)) : no(new Error(d.error)); }
    else if ('task' in d) { task = d.task; clearTimeout(resting); (back ||= newBack()).postMessage(d); }
    else if ('got' in d) { got = d.got; draw(); }
    else if (d.ready) { ready = true; draw(); refresh(); }
  }, die);
  /* Until Python has started the page gets the answers that were written down when it was built: a laptop without firmware. Orders wait. */
  async function ask(path, body, raw) {
    const f = await first, name = path.split('?')[0];
    if (!ready && body === undefined && name in f.answers) return f.answers[name];
    if (dead !== null) throw new TypeError('fetch: ' + dead);
    return new Promise((yes, no) => { asked.set(++number, [yes, no]); front.postMessage({ n: number, method: body === undefined ? 'GET' : 'POST', path, body: raw ? body : body && JSON.stringify(body) }); });
  }

  /* --- long work --- */
  const newBack = () => worker('back', d => { if (d.free) resting = setTimeout(stopBack, REST); else if ('piece' in d) front.postMessage(d); }, why => { stopBack(); front.postMessage({ lost: task, error: why }); });
  function stopBack() { clearTimeout(resting); back?.terminate(); back = null; }
  async function cancel() { stopBack(); front.postMessage({ cancel: true }); await watchJob(); }
  function working(job) {
    const old = document.getElementById('working'); if (!job.running) return old?.remove();
    const names = { check: U.check.title, timeline: U.check.full.title, why: U.hood.why.title, proof: U.own.title, removed: U.circuit.removed.title, compare: U.shelf.compare, passport: U.passport.title }, part = job.progress?.progress ?? (job.kind === 'check' ? job.results.length / 11 : job.kind === 'removed' ? job.results.length / jobTotal : null);
    const e = old || h('div', { id: 'working', role: 'status' }, h('span'), h('b'), h('button', { onclick: cancel })), [name, done, stop] = e.children; if (!old) document.body.append(e);
    put(name, names[job.kind]); put(done, part === null ? '' : percent(100 * part)); put(stop, U.site.cancel);
  }

  /* --- how far it is --- */
  const megabytes = x => num(x / 1e6, 1);
  function loading() { const e = h('div', { id: 'loading', class: 'banner row', role: 'status' }, h('span', { class: 'grow' }), h('progress', { max: 1 }), h('button', { class: 'hide', onclick: () => location.reload() }, U.site.reload)); draw(e); return e; }
  async function draw(e = document.getElementById('loading')) {
    if (!e) return;
    const f = await first.catch(() => ({ bytes: 1 })), [text, bar, button] = e.children;
    flip(e, 'hide', ready && dead === null); flip(e, 'bad', dead !== null); flip(bar, 'hide', dead !== null); flip(button, 'hide', dead === null);
    put(text, dead !== null ? fmt(ready ? U.site.stopped : U.site.failed, dead) : got < f.bytes ? fmt(U.site.loading, megabytes(got), megabytes(f.bytes)) : U.site.starting);
    if (got < f.bytes) bar.value = got / f.bytes; else bar.removeAttribute('value');
  }

  /* --- files that a person wants to find here next time --- */
  const store = (mode, work) => new Promise((yes, no) => {
    const o = indexedDB.open('x415sim', 1); o.onupgradeneeded = () => o.result.createObjectStore('files', { keyPath: 'name' }); o.onerror = () => no(o.error);
    o.onsuccess = () => { const t = o.result.transaction('files', mode), r = work(t.objectStore('files')), end = act => () => { o.result.close(); act(); }; t.oncomplete = end(() => yes(r?.result)); t.onabort = end(() => no(t.error)); };
  });
  const write = files => store('readwrite', s => { for (const file of files) s.put({ name: file.name, file, at: Date.now() }); });
  async function look() { kept = (await store('readonly', s => s.getAll()).catch(() => [])).sort((a, b) => b.at - a.at); keeps = kept.length > 0; drawKept(); }
  function drawKept() {
    const e = document.getElementById('kept'); if (!e) return;
    e.querySelector('input').checked = keeps; put(e.querySelector('.small'), kept.length ? fmt(U.site.kept, kept.map(x => x.name).join(', ')) : U.site.remember_more); flip(e.querySelector('button'), 'hide', !kept.length);
  }
  async function forget() { keeps = false; await store('readwrite', s => s.clear()).catch(() => {}); await look(); toast(U.site.forgotten); }
  async function remember(on) { if (!on) return forget(); keeps = true; if (brought.size) await putAway([...brought.values()]); }
  async function putAway(files) { try { await write(files); } catch { toast(U.site.not_kept); } await look(); keeps = true; drawKept(); }
  function keep(file) { brought.set(file.name, file); if (keeps) return putAway([file]); }
  function remembers() {
    const e = h('div', { id: 'kept', class: 'row' }, h('label', { class: 'check' }, h('input', { type: 'checkbox', onchange: x => remember(x.target.checked) }), h('span', {}, U.site.remember)), h('span', { class: 'small grow' }), h('button', { class: 'hide', onclick: forget }, U.site.forget));
    setTimeout(drawKept); return e;
  }
  /* what was kept last time: the newest file runs */
  async function begin() { await look(); for (const x of kept) { brought.set(x.name, x.file); await upload(x.file, true); } if (kept.length && offered) offer(offered); }          /* now it is known whether the saved run fits the firmware */
  const gone = () => fmt(U.site.stopped, dead ?? '…');

  return {
    ask, cancel, working, loading, keep, remembers, begin, gone, unsent: gone, pace: () => U.site.pace, slow: () => U.site.passport,
    words: async lang => (await fetch(at(`strings_${lang || 'en'}.json?v=${own.dataset.version}`))).json(),
    download: () => h('p', { id: 'download' }, h('a', { href: RELEASES, target: '_blank', rel: 'noopener noreferrer' }, U.site.download), ' ', h('span', { class: 'small' }, U.site.download_more))
  };
})();
