"""python tools/build_site.py --pyodide PLACE [--out FOLDER] [--serve PORT]: the simulator as a folder of files, for GitHub Pages or any other web server.

Python runs in the browser there, by Pyodide. It is copied next to the page and not taken from a CDN: then the page asks nobody but its own site,
goes on without a network, and what it runs was checked here by fingerprint. PLACE is the archive pyodide-core-VERSION.tar.bz2 from
https://github.com/pyodide/pyodide/releases or a folder with its files. Only listed files get in. The site never lies inside the project, where it could
slip into the repository; without --out it goes to the folder for temporary files.
"""
import argparse
import contextlib
import functools
import hashlib
import html
import http.server
import io
import json
import pathlib
import shutil
import sys
import tarfile
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from x415sim import browser, files     # noqa: E402

PYODIDE = '314.0.8'
PYODIDE_FILES = {
    'pyodide.mjs': '1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70',
    'pyodide.asm.mjs': '22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972',
    'pyodide.asm.wasm': 'e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329',
    'python_stdlib.zip': '2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28',
    'pyodide-lock.json': '5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010'}
FETCHED = ('pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json')        # these the page can count while they come
NOTICE = f"""Pyodide {PYODIDE}, unchanged files of its release. License: Mozilla Public License 2.0, https://mozilla.org/MPL/2.0/
Source code: https://github.com/pyodide/pyodide/tree/{PYODIDE}
It contains CPython (Python Software Foundation License, https://docs.python.org/3/license.html) and parts of Emscripten (MIT).
"""
SCRIPTS = ('app.js', 'deep.js', 'board.js', 'passport.js')      # the page itself, the same as behind the server
OWN = ('old.js', 'site.js', 'worker.js')                        # only here
# 'wasm-unsafe-eval' allows WebAssembly and no eval; the workers begin from a blob, so they obey this policy too
POLICY = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; "
          "worker-src 'self' blob:; base-uri 'none'; form-action 'none'")
KINDS = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm',
         '.zip': 'application/zip', '.txt': 'text/plain', '.md': 'text/plain'}


def core():
    """The Python part in one archive, the same bytes every time."""
    package = ROOT / 'x415sim'
    names = [package / '__init__.py', package / 'files.py', package / 'browser.py', *package.glob('*.json'), *(package / 'core').glob('*.py'), package / 'core' / 'recordings.json',
             *(ROOT / 'ec_emulator').glob('*.py'), ROOT / 'ec_emulator' / 'LICENSE', ROOT / 'LICENSE']
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(names):
            archive.writestr(zipfile.ZipInfo(path.relative_to(ROOT).as_posix(), (2000, 1, 1, 0, 0, 0)), path.read_bytes(), zipfile.ZIP_DEFLATED, 9)
    return out.getvalue()


def pyodide(place, trust=False):
    """-> name -> bytes of the five files that are needed. ``trust``: only for tests."""
    place = pathlib.Path(place)
    if place.is_dir():
        found = {name: (place / name).read_bytes() for name in PYODIDE_FILES if (place / name).is_file()}
    elif place.is_file():
        with tarfile.open(place) as archive:
            found = {name: archive.extractfile('pyodide/' + name).read() for name in PYODIDE_FILES}
    else:
        found = {}
    for name, digest in PYODIDE_FILES.items():
        if name not in found:
            sys.exit(f'{place}: no {name}. Get pyodide-core-{PYODIDE}.tar.bz2 from https://github.com/pyodide/pyodide/releases and give it with --pyodide.')
        if not trust and hashlib.sha256(found[name]).hexdigest() != digest:
            sys.exit(f'{place}: {name} is not the file of Pyodide {PYODIDE}.')
    return found


def swap(text, old, new):
    if text.count(old) != 1:
        sys.exit(f'index.html has changed: {old}')
    return text.replace(old, new)


def page(version, words):
    text = (ROOT / 'x415sim' / 'web' / 'index.html').read_text('utf-8')
    text = swap(text, '<meta charset="utf-8">\n', f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{POLICY}">\n')
    say = lambda key: ' '.join(f'<span lang="{lang}">{html.escape(w["ui"]["site"][key])}</span><br>' for lang, w in words.items())
    text = swap(text, '<div id="app"></div>\n', f'<div id="app"><p class="plain" id="begins">{say("begins")}</p></div>\n'
                + ''.join(f'<p class="plain" id="cannot_{key}" hidden>{say(key)}</p>\n' for key in ('old', 'file')) + f'<noscript><p class="plain">{say("no_script")}</p></noscript>\n'
                + f'<script src="old.js?v={version}"></script>\n<script src="site.js?v={version}" data-version="{version}"></script>\n')
    text = swap(text, 'href="style.css"', f'href="style.css?v={version}"')
    for name in SCRIPTS:
        text = swap(text, f'src="{name}"', f'src="{name}?v={version}"')
    return text


def build(out, place, trust=False):
    python, words = pyodide(place, trust), files.load_words()
    front, folder = browser.Front(lambda *_: None), f'pyodide-{PYODIDE}/'
    ready = {path: json.loads(front.answer('GET', path + more)) for path, more in (('/api/state', '?stream=all&hood=1'), ('/api/shelf', ''), ('/api/job', ''), ('/api/passport', ''))}
    made = {name: (ROOT / 'x415sim' / 'web' / name).read_bytes() for name in (*SCRIPTS, *OWN, 'style.css')}
    made.update({f'strings_{lang}.json': front.answer('GET', '/strings.json?lang=' + lang).encode() for lang in words})
    made['core.zip'] = core()
    made['first.json'] = json.dumps(dict(python=folder, bytes=len(made['core.zip']) + sum(len(python[n]) for n in FETCHED), answers=ready), ensure_ascii=False, separators=(',', ':')).encode()
    version = hashlib.sha256(b''.join(name.encode() + hashlib.sha256(made[name]).digest() for name in sorted(made))).hexdigest()[:10]     # another one: the browser takes nothing old from its cache
    made['index.html'] = page(version, words).encode()
    made.update({folder + name: data for name, data in python.items()})
    made.update({folder + 'NOTICE.txt': NOTICE.encode(), 'LICENSE.txt': (ROOT / 'LICENSE').read_bytes(), 'THIRD-PARTY.md': (ROOT / 'THIRD-PARTY.md').read_bytes(), '.nojekyll': b''})
    out = pathlib.Path(out).resolve()
    if out.is_relative_to(ROOT):
        sys.exit(f'{out} is inside the project. Choose another folder with --out.')
    if out.exists():
        if any(out.iterdir()) and not (out / 'first.json').is_file():
            sys.exit(f'{out} is not a site made here, nothing is deleted.')
        shutil.rmtree(out)
    for name, data in made.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(data)
    print(f'{out}: {len(made)} files, {sum(map(len, made.values())) / 1e6:.1f} MB, version {version}')


class Handler(http.server.SimpleHTTPRequestHandler):
    """Like GitHub Pages: in a folder of the site, kinds by the ending, ten minutes in the cache."""
    extensions_map = {**KINDS, '': 'application/octet-stream'}
    FOLDER = '/interactive-laptop-board-simulator/'

    def translate_path(self, path):
        return super().translate_path(path[len(self.FOLDER) - 1:]) if path.startswith(self.FOLDER) else str(ROOT / 'nothing')

    def end_headers(self):
        self.send_header('Cache-Control', 'max-age=600')
        super().end_headers()

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--pyodide', required=True, metavar='PLACE', help=f'pyodide-core-{PYODIDE}.tar.bz2 or a folder with its files')
    parser.add_argument('--out', default=pathlib.Path(tempfile.gettempdir()) / 'x415sim-site', metavar='FOLDER')
    parser.add_argument('--serve', type=int, metavar='PORT', help='then show it on this computer')
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    build(options.out, options.pyodide)
    if options.serve:
        print(f'http://127.0.0.1:{options.serve}{Handler.FOLDER}')
        with http.server.ThreadingHTTPServer(('127.0.0.1', options.serve), functools.partial(Handler, directory=str(options.out))) as server:
            with contextlib.suppress(KeyboardInterrupt):
                server.serve_forever()


if __name__ == '__main__':
    main()
