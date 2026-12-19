from pathlib import Path
from urllib.parse import urlsplit, unquote, quote, urlunsplit
from html import escape
from collections import Counter
import posixpath
import argparse
import hashlib
import json
import subprocess
import re
import shutil
import mistune
from bs4 import BeautifulSoup

parser = argparse.ArgumentParser(description="Convert repository Markdown to the ehDonate static site.")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
source = Path(__file__).resolve().parents[2]
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=False)
revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
repo_url = 'https://github.com/kk9448/ehDonate-en'
pages = {
    'README.md': ('index.html', 'EH Donation Guide'),
    'donor-benefits.md': ('donor-benefits.html', 'Special Benefits for E-Hentai Donors'),
    'us-stocks.md': ('us-stocks.html', 'Buying US Stocks on Binance'),
    'app-downloads.md': ('app-downloads.html', 'Ehv and Binance App Downloads'),
    'proxy-donation.md': ('proxy-donation.html', 'Donations on Your Behalf'),
    'binance-promotion.md': ('binance-promotion.html', 'Binance Promotion Guide'),
    'binance-android.md': ('binance-android.html', 'Downloading Binance on Android'),
    'binance-ios.md': ('binance-ios.html', 'Downloading Binance on iPhone'),
    'binance-new-user.md': ('binance-new-user.html', 'Binance Account Opening Rewards'),
    'futures-tutorial.md': ('futures-tutorial.html', 'Futures Trading Tutorial'),
    'spot-trading.md': ('spot-trading.html', 'How to Complete $100 in Spot Trades'),
    'first-deposit.md': ('first-deposit.html', 'First Deposit of $20'),
}
documents = sorted(p.relative_to(source).as_posix() for p in source.rglob("*.md")
                   if not any(part.startswith(".") for part in p.relative_to(source).parts))
pages = {doc: info for doc, info in pages.items() if doc in documents}
for doc in documents:
    if doc not in pages:
        path = Path(doc)
        label = path.parent.name if path.name.lower() == "readme.md" else path.stem
        digest = hashlib.sha256(doc.encode("utf-8")).hexdigest()[:16]
        pages[doc] = ("document-" + digest + ".html", label)
if "README.md" not in pages:
    raise ValueError("README.md is required for the homepage.")

markdown = mistune.create_markdown(escape=False, plugins=['url', 'table', 'strikethrough', 'task_lists'])
style = (Path(__file__).parent / 'theme.css').read_text(encoding='utf-8')
shutil.copyfile(Path(__file__).parent / 'favicon.png', output / 'favicon.png')
navigation = [
    ('Donations and Services', [
        ('index.html', '⌂', 'EH Donation Guide'),
        ('donor-benefits.html', '☆', 'Special Benefits for E-Hentai Donors'),
        ('proxy-donation.html', '◇', 'Donations on Your Behalf'),
        ('binance-promotion.html', '▤', 'Binance Promotion Guide'),
        ('us-stocks.html', '▥', 'Buying US Stocks on Binance'),
        ('app-downloads.html', '⇩', 'Ehv and Binance App Downloads'),
    ]),
    ('More Tutorials', [
        ('binance-android.html', '▣', 'Downloading Binance on Android'),
        ('binance-ios.html', '◉', 'Downloading Binance on iPhone'),
        ('first-deposit.html', '↓', 'First Deposit of $20'),
        ('spot-trading.html', '↔', 'How to Complete $100 in Spot Trades'),
        ('futures-tutorial.html', '⇄', 'Futures Trading Tutorial'),
    ]),
]
published = {v[0] for v in pages.values()}
navigation = [(section, [entry for entry in entries if entry[0] in published])
              for section, entries in navigation]
listed = {filename for _, entries in navigation for filename, _, _ in entries}
for filename, title in pages.values():
    if filename not in listed and filename != "binance-new-user.html":
        navigation[1][1].append((filename, "▤", title))

def document_target(path):
    candidate = path
    if candidate in pages:
        return candidate
    return (candidate.rstrip('/') + '/README.md') if candidate.rstrip('/') + '/README.md' in pages else None

missing = []
assets = set()
link_count = Counter()

def localize(url, current, attr):
    parts = urlsplit(url)
    path = unquote(parts.path)
    if parts.netloc.lower() == 'github.com':
        match = re.fullmatch(r'/kk9448/ehDonate-en(?:/(?:blob|tree|raw)/main(?:/(.*))?)?/?', path, re.I)
        if not match:
            return url, None
        candidate = (match.group(1) or 'README.md').rstrip('/')
    elif parts.netloc.lower() == 'raw.githubusercontent.com' and path.startswith('/kk9448/ehDonate-en/main/'):
        candidate = path.removeprefix('/kk9448/ehDonate-en/main/')
    elif parts.scheme or parts.netloc or not path:
        return url, None
    else:
        candidate = posixpath.normpath(posixpath.join(posixpath.dirname(current), path))
    target = document_target(candidate)
    if target and attr == 'href':
        link_count[current] += 1
        return urlunsplit(('', '', '/' + pages[target][0], parts.query, parts.fragment)), target
    p = source / candidate
    if p.is_file() and p.resolve().is_relative_to(source.resolve()) and p.suffix.lower() in {'.png','.jpeg','.jpg','.gif','.webp','.svg','.pdf'}:
        asset = Path('repo-media') / candidate
        dest = output / asset
        if asset not in assets:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest)
            assets.add(asset)
        return urlunsplit(('', '', '/' + quote(asset.as_posix(), safe='/'), parts.query, parts.fragment)), None
    missing.append((current, attr, url, candidate))
    return url, None

def slug(label):
    return re.sub(r'[^\w\-\u4e00-\u9fff ]', '', label.lower()).replace(' ', '-').strip('-')

for current, (filename, label) in pages.items():
    body = BeautifulSoup(markdown((source / current).read_text(encoding="utf-8")), 'html.parser')
    first = body.find('h1')
    if first is None or not first.get_text(strip=True) or current == 'app-downloads.md':
        heading = body.new_tag('h1')
        heading.string = label
        if first is not None and not first.get_text(strip=True):
            first.replace_with(heading)
        else:
            body.insert(0, heading)
    used = Counter()
    for heading in body.find_all(['h1', 'h2', 'h3', 'h4']):
        name = heading.get_text(' ', strip=True)
        root = slug(name) or 'section'
        used[root] += 1
        identifier = root if used[root] == 1 else f'{root}-{used[root]}'
        heading['id'] = identifier
    for tag in body.find_all(['a', 'img']):
        attr = 'href' if tag.name == 'a' else 'src'
        if not tag.get(attr):
            continue
        original = tag[attr]
        tag[attr], target = localize(original, current, attr)
        if tag.name == 'a' and target and tag.get_text(strip=True) == unquote(original):
            tag.string = pages[target][1]
        if tag.name == 'img':
            tag['loading'] = 'lazy'
            tag['decoding'] = 'async'
            if not tag.get('alt'):
                tag['alt'] = Path(unquote(urlsplit(original).path)).stem
    assert not body.find(['script','iframe','object','embed'])
    sections = []
    for section, entries in navigation:
        links = []
        for outfile, icon, title in entries:
            active = ' aria-current="page"' if filename == outfile else ''
            href = '/' if outfile == 'index.html' else '/' + outfile
            links.append(f'<li><a href="{href}"{active}><span class="menu-icon" aria-hidden="true">{escape(icon)}</span><span>{escape(title)}</span></a></li>')
        sections.append(f'<div class="sidebar-section">{escape(section)}</div><ul>{"".join(links)}</ul>')
    sidebar = ''.join(sections)
    original_url = repo_url + '/blob/main/' + quote(current, safe='/')
    html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="source-revision" content="{revision}">
<title>{escape(label)} | ehDonate</title>
<link rel="icon" type="image/png" href="/favicon.png?v=fc31f45f">
<link rel="apple-touch-icon" href="/favicon.png?v=fc31f45f">
<style>{style}</style>
</head>
<body>
<aside class="site-sidebar" id="site-sidebar">
<a class="sidebar-brand" href="/"><img class="brand-icon" src="/favicon.png?v=fc31f45f" width="35" height="35" alt=""><span>ehDonate</span></a>
<nav class="sidebar-nav" aria-label="Site navigation">{sidebar}</nav>
</aside>
<div class="site-body">
<header class="site-header"><button class="menu-toggle" type="button" aria-controls="site-sidebar" aria-expanded="false" aria-label="Open navigation">☰</button><a class="mobile-brand" href="/"><img class="brand-icon" src="/favicon.png?v=fc31f45f" width="25" height="25" alt="">ehDonate</a><a class="source-link" href="{original_url}" rel="noopener" target="_blank">View on GitHub</a></header>
<main class="site-content">
<article class="readme" id="readme">{body}</article>
</main>
<footer class="site-footer"><div class="site-footer-inner"><a href="/">Back to home</a><a href="{original_url}" rel="noopener" target="_blank">View on GitHub</a></div></footer>
</div>
<script>
const menuButton = document.querySelector('.menu-toggle');
const sidebar = document.querySelector('.site-sidebar');
function setMenu(open) {{
  sidebar.classList.toggle('is-open', open);
  menuButton.setAttribute('aria-expanded', String(open));
  menuButton.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
}}
menuButton.addEventListener('click', () => setMenu(menuButton.getAttribute('aria-expanded') !== 'true'));
document.addEventListener('keydown', (event) => {{
  if (event.key === 'Escape' && menuButton.getAttribute('aria-expanded') === 'true') {{
    setMenu(false);
    menuButton.focus();
  }}
}});
</script>
</body>
</html>
'''
    (output / filename).write_text(html, encoding="utf-8")
    print(f'{filename}: {link_count[current]} local document links')
print(f'{len(pages)} pages, {len(assets)} images/assets')
for issue in missing:
    print('MISSING', *issue)
if missing:
    raise SystemExit(1)

manifest = {
    "revision": revision,
    "files": {p.relative_to(output).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(output.rglob("*")) if p.is_file()},
}
(output / "build.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
