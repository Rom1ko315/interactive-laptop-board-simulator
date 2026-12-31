"""python run.py [--firmware FILE] [--port 8810] [--open] [--lang en|ru]"""
import argparse
import sys
import webbrowser

if sys.version_info < (3, 10):
    sys.exit('Python 3.10 or newer is required.')

from x415sim.server import LANGUAGES, read, serve, wanted_language


def main():
    lang = wanted_language(sys.argv[1:])
    words = read(f'strings_{lang}.json')['console']
    parser = argparse.ArgumentParser(description=words['about'])
    parser.add_argument('--firmware', action='append', default=[], metavar=words['file'], help=words['firmware'])
    parser.add_argument('--port', type=int, default=8810, help=words['port'])
    parser.add_argument('--open', action='store_true', help=words['open'])
    parser.add_argument('--lang', choices=LANGUAGES, default='en', help=words['lang'])
    options = parser.parse_args()
    return serve(options.port, options.firmware, ready=webbrowser.open if options.open else None, lang=options.lang)


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    sys.exit(main())
