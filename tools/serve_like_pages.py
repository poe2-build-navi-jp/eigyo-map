#!/usr/bin/env python3
"""Cloudflare Pages と同じURLの扱いで、サイトのフォルダを手元で表示・点検する。

Cloudflare Pages の動き（このサーバーも同じように動きます）:
  /guide.html        → 308 で /guide へ
  /kiji/index.html   → 308 で /kiji/ へ
  /guide             → guide.html を表示（200）
  /kiji              → 308 で /kiji/ へ
  ない URL           → 404.html を 404 で返す

使い方:
  python3 serve_like_pages.py <サイトのフォルダ>           # http://127.0.0.1:8788/ で表示（.html なしのリンクも開ける）
  python3 serve_like_pages.py <サイトのフォルダ> --crawl   # トップとサイトマップから全リンクをたどって点検
--crawl は、次を問題として数えます（問題があれば終了コード1）。
  - 内部リンク・サイトマップのURLが 200 以外（リダイレクト・404）
  - 表示したページの canonical が、そのページのURLと違う
"""
import argparse
import os
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


def make_handler(root):
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=root, **k)

        def log_message(self, *a):
            pass

        def _redirect(self, loc):
            self.send_response(308)
            self.send_header('Location', loc)
            self.send_header('Content-Length', '0')
            self.end_headers()

        def _resolve(self):
            parts = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parts.path)
            q = ('?' + parts.query) if parts.query else ''
            fs = os.path.join(root, path.lstrip('/'))
            if path.endswith('/index.html'):
                return ('redirect', path[:-len('index.html')] + q)
            if path.endswith('.html'):
                if os.path.isfile(fs):
                    return ('redirect', path[:-len('.html')] + q)
                return ('404', None)
            if path.endswith('/'):
                if os.path.isfile(os.path.join(fs, 'index.html')):
                    return ('file', os.path.join(fs, 'index.html'))
                if path != '/' and os.path.isfile(fs.rstrip('/') + '.html'):
                    return ('redirect', path.rstrip('/') + q)
                return ('404', None)
            if os.path.isfile(fs + '.html'):
                return ('file', fs + '.html')
            if os.path.isdir(fs) and os.path.isfile(os.path.join(fs, 'index.html')):
                return ('redirect', path + '/' + q)
            if os.path.isfile(fs):
                return ('file', fs)
            return ('404', None)

        def _send_file(self, fs, code):
            data = open(fs, 'rb').read()
            self.send_response(code)
            self.send_header('Content-Type', self.guess_type(fs))
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def do_GET(self):
            kind, val = self._resolve()
            if kind == 'redirect':
                return self._redirect(val)
            if kind == 'file':
                return self._send_file(val, 200)
            nf = os.path.join(root, '404.html')
            if os.path.isfile(nf):
                return self._send_file(nf, 404)
            self.send_error(404)

        do_HEAD = do_GET
    return H


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(opener, url):
    try:
        r = opener.open(url, timeout=10)
        return r.status, r.headers.get('Location'), r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Location'), ''


def crawl(root, port):
    srv = ThreadingHTTPServer(('127.0.0.1', port), make_handler(root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    local = f'http://127.0.0.1:{port}'
    robots = open(os.path.join(root, 'robots.txt'), encoding='utf-8').read() if os.path.exists(os.path.join(root, 'robots.txt')) else ''
    m = re.search(r'^Sitemap:\s*(https?://[^/\s]+)', robots, re.M | re.I)
    public = m.group(1) if m else local
    opener = urllib.request.build_opener(NoRedirect)
    problems = []
    seen, queue, refs = set(), ['/'], {}
    sm = os.path.join(root, 'sitemap.xml')
    if os.path.exists(sm):
        for u in re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', open(sm, encoding='utf-8').read()):
            p = urllib.parse.urlsplit(u).path or '/'
            queue.append(p)
            refs.setdefault(p, set()).add('sitemap.xml')
    pages = 0
    while queue:
        p = queue.pop(0)
        if p in seen:
            continue
        seen.add(p)
        code, loc, body = fetch(opener, local + p)
        if code != 200:
            where = ', '.join(sorted(refs.get(p, [])))[:200]
            problems.append(f'{p} → {code}{" → " + loc if loc else ""}（リンク元: {where}）')
            continue
        if not body.lstrip().lower().startswith('<!doctype html'):
            continue
        pages += 1
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', body)
        if canon and canon.group(1) != public + p:
            problems.append(f'{p}: canonical が {canon.group(1)}（このページのURLは {public + p}）')
        for href in re.findall(r'href=["\']([^"\']+)["\']', body):
            u = urllib.parse.urljoin(public + p, href)
            sp = urllib.parse.urlsplit(u)
            if f'{sp.scheme}://{sp.netloc}' != public:
                continue
            q = sp.path or '/'
            refs.setdefault(q, set()).add(p)
            if q not in seen:
                queue.append(q)
    srv.shutdown()
    for x in problems:
        print(x)
    print(f'ページ {pages} 件・URL {len(seen)} 件をたどりました。問題 {len(problems)} 件')
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root')
    ap.add_argument('--port', type=int, default=8788)
    ap.add_argument('--crawl', action='store_true')
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if a.crawl:
        sys.exit(crawl(root, a.port))
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), make_handler(root))
    print(f'http://127.0.0.1:{a.port}/ で表示しています（Ctrl+C で終了）')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
