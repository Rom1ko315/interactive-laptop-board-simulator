/* Python in a worker of the page, for the version without a server. What it does is in browser.py; here are only the start, the messages and the pause
   between two turns. 'front' carries the laptop, 'back' does long work. */
let begin, stopped = false;
const boot = new Promise(yes => { begin = yes; }).then(start);        // whoever asks earlier waits for it
const fail = e => { if (!stopped) { stopped = true; postMessage({ failed: String(e?.message || e).trim().split('\n').at(-1).slice(0, 300) }); } };

/* how much has come: the answers go on untouched, a copy of them is counted */
function countBytes() {
  const real = self.fetch; let got = 0, told = 0;
  self.fetch = async (...a) => {
    const r = await real(...a), copy = r.clone().body?.getReader();
    if (copy) (async () => { for (;;) { const { done, value } = await copy.read(); if (done) break; got += value.length; if (performance.now() - told > 80) { told = performance.now(); postMessage({ got }); } } postMessage({ got }); })().catch(() => {});
    return r;
  };
}

async function start({ role, python, core }) {
  if (role === 'front') countBytes();
  const { loadPyodide } = await import(python + 'pyodide.mjs'), warn = console.warn;
  /* when the browser refuses the WebAssembly, Pyodide says so in the console and then waits for ever */
  const refused = new Promise((_, no) => { console.warn = (...a) => { if (/wasm instantiation failed/.test(a[0])) setTimeout(() => no(new Error('WebAssembly'))); else warn(...a); }; });
  const [py, zip] = await Promise.race([Promise.all([loadPyodide({ indexURL: python }), fetch(core).then(r => { if (!r.ok) throw new Error('core.zip: ' + r.status); return r.arrayBuffer(); })]), refused]);
  console.warn = warn;
  py.unpackArchive(zip, 'zip', { extractDir: '/sim' });
  py.runPython("import sys; sys.path.insert(0, '/sim')");
  const module = py.pyimport('x415sim.browser'), carry = (role === 'front' ? front : back)(module);
  module.tidy(); return carry;
}

/* Every method is taken out once: each look at an attribute of a Python object makes a new object that nobody would free */
function front(module) {
  const it = module.Front((task, data) => postMessage({ task, data })), { turn, answer, piece, lost, cancel } = it;
  const { port1, port2 } = new MessageChannel(); let go = null; port1.onmessage = () => go();
  const pause = ms => new Promise(r => { if (ms) setTimeout(r, ms); else { go = r; port2.postMessage(0); } });
  (async () => { for (;;) await pause(turn()); })().catch(fail);
  postMessage({ ready: true });
  return d => {
    if ('n' in d) { try { postMessage({ n: d.n, text: answer(d.method, d.path, d.body) }); } catch (e) { postMessage({ n: d.n, error: String(e) }); if (/fatal|memory/i.test(e)) fail(e); } }
    else if ('piece' in d) piece(d.piece, d.data);
    else if ('lost' in d) lost(d.lost, d.error);
    else if (d.cancel) cancel();
  };
}
function back(module) {
  const { work } = module.Back();
  return d => { work(d.data, data => postMessage({ piece: d.task, data })); postMessage({ free: true }); };
}

boot.catch(fail);
onmessage = async ({ data }) => {
  if (data.role) return begin(data);
  if (data.body instanceof Blob) data.body = new Uint8Array(await data.body.arrayBuffer());
  try { (await boot)(data); } catch (e) { fail(e); }
};
