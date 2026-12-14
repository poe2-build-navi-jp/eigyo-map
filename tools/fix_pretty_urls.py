#!/usr/bin/env python3
"""Cloudflare Pages の「.html なしURL」に、canonical・サイトマップ・内部リンクをそろえる。

Cloudflare Pages は /guide.html を /guide へ、/kiji/index.html を /kiji/ へ
リダイレクトします。ところが各ページの canonical・og:url・JSON-LD・サイトマップ・
内部リンクが .html のURLを指していると、Googleには
「サイトマップのURLはリダイレクトする」「表示されるページの canonical は
リダイレクトするURLを指す」という食い違った合図が届き、インデックス登録が進みません。

このスクリプトは、サイトのフォルダの中で次を書き換えます。
  - https://<サイト>/xxx.html（canonical・og:url・JSON-LD・sitemap.xml など）→ https://<サイト>/xxx
  - https://<サイト>/dir/index.html → https://<サイト>/dir/
  - 内部リンク href="xxx.html" → href="xxx"、href="index.html" → href="./"
  - sitemap.xml の各URLに、記事の JSON-LD の dateModified（なければ datePublished）を lastmod として付ける
何度実行しても結果は同じです（2回目以降は何も変わりません）。

使い方:
  python3 fix_pretty_urls.py <サイトのフォルダ>            # 書き換える
  python3 fix_pretty_urls.py <サイトのフォルダ> --dry-run  # 変わるファイルを表示するだけ
  python3 fix_pretty_urls.py <サイトのフォルダ> --check    # 書き換えずに、残っている問題を数える（問題があれば終了コード1）
サイトのURLは robots.txt の Sitemap: 行から読みます。--base https://example.pages.dev で指定もできます。
"""
import argparse
import json
import os
import re
import sys
from urllib.parse import urlsplit

SKIP_FILES = re.compile(r'^google[0-9a-f]+\.html$')  # Search Console の確認用ファイルは触らない
NO_CANONICAL = {'404.html'}


def find_base(root, base):
    if base:
        return base.rstrip('/')
    try:
        txt = open(os.path.join(root, 'robots.txt'), encoding='utf-8').read()
    except OSError:
        txt = ''
    m = re.search(r'^Sitemap:\s*(https?://[^/\s]+)', txt, re.M | re.I)
    if not m:
        sys.exit('サイトのURLがわかりません。--base https://example.pages.dev を指定してください。')
    return m.group(1)


def html_files(root):
    out = []
    for d, _, fs in os.walk(root):
        for f in fs:
            if f.endswith('.html') and not SKIP_FILES.match(f):
                out.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/'))
    return sorted(out)


def pretty(rel):
    """サイト内の相対パス（kiji/x.html）を、公開されるパス（kiji/x）に直す。"""
    if rel == 'index.html':
        return ''
    if rel.endswith('/index.html'):
        return rel[:-len('index.html')]
    return rel[:-len('.html')]


def make_abs_sub(base, pages):
    pat = re.compile(re.escape(base) + r'/((?:[A-Za-z0-9._~%-]+/)*[A-Za-z0-9._~%-]+\.html)(?=[#?"\'<\s]|$)')

    def sub(m):
        rel = m.group(1)
        if rel not in pages:
            return m.group(0)
        return base + '/' + pretty(rel)
    return pat, sub


HREF = re.compile(r'(href=)(["\'])([^"\']*)\2')


def fix_relative(src_rel, pages):
    src_dir = os.path.dirname(src_rel)

    def sub(m):
        val = m.group(3)
        low = val.lower()
        if not val or low.startswith(('http:', 'https:', 'mailto:', 'tel:', '//', '#', 'data:', 'javascript:')):
            return m.group(0)
        cut = len(val)
        for ch in '#?':
            i = val.find(ch)
            if i != -1:
                cut = min(cut, i)
        path, rest = val[:cut], val[cut:]
        if not path.endswith('.html'):
            return m.group(0)
        if path.startswith('/'):
            target = os.path.normpath(path.lstrip('/'))
        else:
            target = os.path.normpath(os.path.join(src_dir, path))
        target = target.replace(os.sep, '/')
        if target not in pages:
            return m.group(0)
        if path == 'index.html' or path == './index.html':
            new = './'
        elif path.endswith('/index.html'):
            new = path[:-len('index.html')]
        else:
            new = path[:-len('.html')]
        return m.group(1) + m.group(2) + new + rest + m.group(2)
    return sub


def page_date(root, rel):
    try:
        s = open(os.path.join(root, rel), encoding='utf-8').read()
    except OSError:
        return None
    best = None
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        try:
            d = json.loads(m.group(1))
        except ValueError:
            continue
        for item in (d if isinstance(d, list) else [d]):
            if isinstance(item, dict):
                v = item.get('dateModified') or item.get('datePublished')
                if isinstance(v, str) and re.match(r'^\d{4}-\d{2}-\d{2}', v):
                    best = max(best or v, v)
    return best


def fix_sitemap(s, base, url_to_rel, root):
    def sub(m):
        block = m.group(0)
        loc = re.search(r'<loc>\s*([^<\s]+)\s*</loc>', block)
        if not loc:
            return block
        rel = url_to_rel.get(loc.group(1))
        date = page_date(root, rel) if rel else None
        if not date:
            return block
        if '<lastmod>' in block:
            return re.sub(r'<lastmod>[^<]*</lastmod>', '<lastmod>' + date + '</lastmod>', block)
        return re.sub(r'(<loc>[^<]*</loc>)', r'\1\n    <lastmod>' + date + '</lastmod>', block)
    return re.sub(r'<url>.*?</url>', sub, s, flags=re.S)


def rewrite(root, base, dry):
    pages = set(html_files(root))
    pat, abs_sub = make_abs_sub(base, pages)
    url_to_rel = {base + '/' + pretty(p): p for p in pages}
    changed = []
    for rel in sorted(pages):
        path = os.path.join(root, rel)
        s = open(path, encoding='utf-8', newline='').read()
        n = pat.sub(abs_sub, s)
        n = HREF.sub(fix_relative(rel, pages), n)
        if n != s:
            changed.append(rel)
            if not dry:
                open(path, 'w', encoding='utf-8', newline='').write(n)
    sm = os.path.join(root, 'sitemap.xml')
    if os.path.exists(sm):
        s = open(sm, encoding='utf-8', newline='').read()
        n = fix_sitemap(pat.sub(abs_sub, s), base, url_to_rel, root)
        if n != s:
            changed.append('sitemap.xml')
            if not dry:
                open(sm, 'w', encoding='utf-8', newline='').write(n)
    return changed


def check(root, base):
    pages = set(html_files(root))
    problems = []
    self_html = re.compile(re.escape(base) + r'/[^"\'<>\s#?]*\.html')
    for rel in sorted(pages):
        s = open(os.path.join(root, rel), encoding='utf-8').read()
        for u in sorted(set(self_html.findall(s))):
            problems.append(f'{rel}: .html のURLが残っています: {u}')
        for m in HREF.finditer(s):
            val = m.group(3)
            p = val.split('#')[0].split('?')[0]
            if p.endswith('.html') and not val.lower().startswith(('http:', 'https:', '//')):
                problems.append(f'{rel}: .html への内部リンクが残っています: {val}')
        want = base + '/' + pretty(rel)
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', s)
        if rel in NO_CANONICAL:
            continue
        if not canon:
            problems.append(f'{rel}: canonical がありません')
        elif canon.group(1) != want:
            problems.append(f'{rel}: canonical {canon.group(1)} が、公開URL {want} と違います')
        og = re.search(r'<meta property="og:url" content="([^"]+)"', s)
        if og and og.group(1) != want:
            problems.append(f'{rel}: og:url {og.group(1)} が、公開URL {want} と違います')
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
            try:
                json.loads(m.group(1))
            except ValueError as e:
                problems.append(f'{rel}: JSON-LD が読めません: {e}')
    sm = os.path.join(root, 'sitemap.xml')
    if os.path.exists(sm):
        s = open(sm, encoding='utf-8').read()
        locs = re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', s)
        url_to_rel = {base + '/' + pretty(p): p for p in pages}
        for u in locs:
            if u not in url_to_rel:
                problems.append(f'sitemap.xml: {u} に当たるページがありません（リダイレクトするURLか、ないページ）')
        listed = set(locs)
        for u, rel in sorted(url_to_rel.items()):
            if rel not in NO_CANONICAL and u not in listed:
                problems.append(f'sitemap.xml: {u}（{rel}）が載っていません')
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root')
    ap.add_argument('--base')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    base = find_base(root, a.base)
    if a.check:
        probs = check(root, base)
        for p in probs:
            print(p)
        print(f'問題 {len(probs)} 件（{base}）')
        sys.exit(1 if probs else 0)
    changed = rewrite(root, base, a.dry_run)
    verb = '変わるファイル' if a.dry_run else '書き換えたファイル'
    print(f'{verb}: {len(changed)} 件（{base}）')
    for c in changed:
        print('  ' + c)
    if not a.dry_run:
        probs = check(root, base)
        for p in probs:
            print(p)
        print(f'書き換え後の問題: {len(probs)} 件')
        sys.exit(1 if probs else 0)


if __name__ == '__main__':
    main()
