#!/usr/bin/env python3
"""Checks a static site before it goes live. bin/test runs it in a container, over public/.

    check-site.py <folder>

Every page (.html):
  - HTML a browser reads as it was written: a doctype, the page's language, one title, the
    character set and the viewport; every element closed, in order; no attribute twice on an
    element, no id twice on a page; an alt text on every image; no element HTML no longer has.
  - Every link, image, stylesheet, script, frame and media file inside the site points at a file
    in the folder, found the way the web server finds it (docker/Caddyfile: /about is about.html),
    and every #fragment at an element of the page with that id.
  - Nothing loaded over plain http (the site is HTTPS, so browsers block it), and no form that
    sends to the site itself, which has no code to receive one.

Every stylesheet (.css): its braces balanced, its url()s and @imports inside the site there. The
stylesheet the build makes from tailwind.css (the Dockerfile's css stage) is there when that file
is beside the folder, as it is in a project; bin/test checks the one made.

Across the site: a home page (index.html), the same navigation (the element marked
data-site-nav) on every page, 404.html's links starting with / (it is shown at any address), and
no page where the health path (/up) is.

Python's standard library only. Exit 0 when there is no problem, 1 when there is (each printed as
file:line: problem), 2 when the folder cannot be read. With AI_AGENT set, the result is one line of
JSON instead: {"passed": ..., "pages": ..., "problems": [{"file", "line", "problem"}...]}.
"""

import json
import os
import posixpath
import re
import sys
from html.parser import HTMLParser
from urllib.parse import unquote

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}

# Elements whose end tag may be left out.
OPTIONAL_END = {
    'html', 'head', 'body', 'p', 'li', 'dt', 'dd', 'option', 'optgroup', 'colgroup', 'caption',
    'thead', 'tbody', 'tfoot', 'tr', 'td', 'th', 'rb', 'rt', 'rtc', 'rp',
}

# The start tags that end an open <p>.
CLOSES_P = {
    'address', 'article', 'aside', 'blockquote', 'details', 'dialog', 'div', 'dl', 'fieldset',
    'figcaption', 'figure', 'footer', 'form', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header',
    'hgroup', 'hr', 'main', 'menu', 'nav', 'ol', 'p', 'pre', 'search', 'section', 'table', 'ul',
}

# What ends an open element of the key, besides its own end tag.
IMPLIED_END = {
    'li': {'li'},
    'dt': {'dt', 'dd'},
    'dd': {'dt', 'dd'},
    'option': {'option', 'optgroup'},
    'optgroup': {'optgroup'},
    'td': {'td', 'th', 'tr', 'thead', 'tbody', 'tfoot'},
    'th': {'td', 'th', 'tr', 'thead', 'tbody', 'tfoot'},
    'tr': {'tr', 'thead', 'tbody', 'tfoot'},
    'thead': {'tbody', 'tfoot'},
    'tbody': {'tbody', 'tfoot'},
    'rt': {'rt', 'rp'},
    'rp': {'rt', 'rp'},
    'head': {'body'},
}

OBSOLETE = {'acronym', 'applet', 'basefont', 'big', 'blink', 'center', 'dir', 'font', 'frame', 'frameset', 'marquee', 'strike', 'tt'}

# SVG and MathML: elements may close themselves (<path />) there.
FOREIGN = {'svg', 'math'}

# What a page links to (its #fragments checked too), and what it loads.
LINKS = [('a', 'href'), ('area', 'href')]
LOADS = [
    ('link', 'href'), ('img', 'src'), ('script', 'src'), ('iframe', 'src'), ('source', 'src'),
    ('audio', 'src'), ('video', 'src'), ('video', 'poster'), ('track', 'src'), ('embed', 'src'),
    ('object', 'data'), ('input', 'src'),
]
SRCSETS = [('img', 'srcset'), ('source', 'srcset')]

# A URL with a scheme (https:, mailto:, tel:, data:...) or a host (//cdn...): not the site's.
ELSEWHERE = re.compile(r'^(?:[A-Za-z][A-Za-z0-9+.-]*:|//)')

# The stack's health path (web.health_path), which docker/Caddyfile answers itself.
HEALTH = 'up'

# What the build makes, in the folder, from a file beside it.
BUILT = {'assets/css/style.css': 'tailwind.css'}

# Fragments a browser understands without an element of that id.
ANY_PAGE_FRAGMENTS = {'', 'top'}

CSS_URL = re.compile(r'url\(\s*(?:"([^"]*)"|\'([^\']*)\'|([^)\s]*))\s*\)', re.IGNORECASE)
CSS_IMPORT = re.compile(r'@import\s+(?:"([^"]*)"|\'([^\']*)\')', re.IGNORECASE)
CSS_COMMENT = re.compile(r'/\*.*?\*/', re.DOTALL)
CSS_STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')

MAX_PROBLEMS = 60


def blanked(match):
    """The text a pattern matched, as spaces: its lines kept, so later line numbers stay right."""
    return re.sub(r'[^\n]', ' ', match.group(0))


class Page(HTMLParser):
    """One page, read once: its problems as HTML, and what it links to and loads."""

    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.problems = []
        self.stack = []
        self.ids = {}
        self.anchors = set()
        self.refs = []
        self.styles = []
        self.nav = None
        self.nav_depth = None
        self.doctype = False
        self.started = False
        self.lang = None
        self.charset = False
        self.viewport = False
        self.titles = 0
        self.title = ''

    def problem(self, line, message):
        self.problems.append((line, message))

    def foreign(self):
        return any(tag in FOREIGN for tag, _ in self.stack)

    def handle_decl(self, decl):
        if decl.strip().lower() == 'doctype html' and not self.started:
            self.doctype = True

    def handle_starttag(self, tag, attrs):
        self.start(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID and not self.foreign():
            self.problem(self.getpos()[0], f'<{tag} /> does not close itself in HTML: write <{tag}></{tag}>.')
        self.start(tag, attrs, True)

    def start(self, tag, attrs, closed):
        line = self.getpos()[0]
        self.started = True
        foreign = self.foreign()

        names = [name for name, _ in attrs]
        for name in sorted({name for name in names if names.count(name) > 1}):
            self.problem(line, f'<{tag}> has the attribute {name} more than once.')
        # As a browser reads them: the first of an attribute given twice.
        a = {}
        for name, value in attrs:
            a.setdefault(name, value if value is not None else '')

        if not foreign:
            self.close_implied(tag)
            self.html_element(tag, a, line)

        if 'id' in a:
            if a['id'] in self.ids:
                self.problem(line, f'the id "{a["id"]}" is already used on line {self.ids[a["id"]]}; an id is given once per page.')
            else:
                self.ids[a['id']] = line
        if tag == 'a' and 'name' in a:
            self.anchors.add(a['name'])
        if 'style' in a:
            self.styles.append((line, a['style']))

        if self.nav_depth is not None and tag == 'a' and 'href' in a:
            self.nav.append(a['href'])

        if not closed and (foreign or tag not in VOID):
            if 'data-site-nav' in a and self.nav is None:
                self.nav = []
                self.nav_depth = len(self.stack)
            self.stack.append((tag, line))

    def html_element(self, tag, a, line):
        if tag in OBSOLETE:
            self.problem(line, f'<{tag}> is no longer part of HTML; use CSS for how things look.')
        if tag == 'html':
            self.lang = (a.get('lang') or '').strip()
        elif tag == 'meta':
            if 'charset' in a or a.get('http-equiv', '').lower() == 'content-type':
                self.charset = True
            if a.get('name', '').lower() == 'viewport':
                self.viewport = True
        elif tag == 'title':
            self.titles += 1
        elif tag == 'img' and 'alt' not in a:
            self.problem(line, '<img> has no alt text: describe the image, or write alt="" for one that is only decoration.')
        elif tag == 'form':
            method = a.get('method', 'get').strip().lower()
            action = a.get('action', '').strip()
            if method == 'post' and action.lower().startswith('http:'):
                self.problem(line, f'this form sends to {action} over plain http: use the form service\'s https:// address.')
            elif method == 'post' and not action.lower().startswith('https:'):
                self.problem(line, 'this form sends to the site itself, which has no code to receive it: send it to the https:// address of the customer\'s form service, or use links (phone, WhatsApp, email) instead.')
            elif action:
                self.refs.append((line, action, 'link'))

        for (element, attribute) in LINKS:
            if tag == element and attribute in a:
                self.refs.append((line, a[attribute], 'link'))
        for (element, attribute) in LOADS:
            if tag == element and attribute in a:
                self.refs.append((line, a[attribute], 'load'))
        for (element, attribute) in SRCSETS:
            if tag == element and attribute in a:
                for candidate in a[attribute].split(','):
                    if candidate.strip():
                        self.refs.append((line, candidate.split()[0], 'load'))

    def close_implied(self, tag):
        while self.stack:
            top = self.stack[-1][0]
            if (top == 'p' and tag in CLOSES_P) or tag in IMPLIED_END.get(top, ()):
                self.pop()
            else:
                return

    def pop(self):
        tag, _ = self.stack.pop()
        if self.nav_depth is not None and len(self.stack) <= self.nav_depth:
            self.nav_depth = None
        return tag

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if tag in VOID and not self.foreign():
            self.problem(line, f'</{tag}>: <{tag}> has no end tag.')
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                break
        else:
            self.problem(line, f'</{tag}> closes nothing: no <{tag}> is open here.')
            return
        for inner, opened in self.stack[i + 1:]:
            if inner not in OPTIONAL_END:
                self.problem(opened, f'<{inner}> is not closed before </{tag}> on line {line}.')
        while len(self.stack) > i:
            self.pop()

    def handle_data(self, data):
        if not self.stack:
            return
        top = self.stack[-1][0]
        if top == 'title' and not self.foreign():
            self.title += data
        elif top == 'style':
            self.styles.append((self.getpos()[0], data))

    def finish(self):
        self.close()
        for tag, line in self.stack:
            if tag not in OPTIONAL_END:
                self.problem(line, f'<{tag}> is never closed.')
        if not self.doctype:
            self.problem(1, 'the page does not start with <!doctype html>.')
        if not self.lang:
            self.problem(1, 'the page has no language: <html lang="en"> (or "bn" for a page in Bangla).')
        if not self.charset:
            self.problem(1, 'the page has no <meta charset="utf-8">.')
        if not self.viewport:
            self.problem(1, 'the page has no <meta name="viewport" content="width=device-width, initial-scale=1">, so phones show it zoomed out.')
        if self.titles == 0:
            self.problem(1, 'the page has no <title>.')
        elif self.titles > 1:
            self.problem(1, 'the page has more than one <title>.')
        elif not self.title.strip():
            self.problem(1, 'the page\'s <title> is empty.')


class Site:
    def __init__(self, root, shown):
        self.root = root
        self.shown = shown
        self.files = set()
        for folder, folders, names in os.walk(root):
            folders.sort()
            for name in names:
                self.files.add(os.path.relpath(os.path.join(folder, name), root).replace(os.sep, '/'))
        # Not made yet, so there to link to but not to read.
        self.built = {path for path, source in BUILT.items()
                      if path not in self.files and os.path.isfile(os.path.join(root, os.pardir, source))}
        self.files |= self.built
        self.pages = {}
        self.problems = []

    def show(self, path):
        return posixpath.join(self.shown, path)

    def problem(self, path, line, message):
        self.problems.append((self.show(path), line, message))

    def resolve(self, base, url):
        """Where a URL used in the file `base` points: ('elsewhere',), ('outside',),
        ('missing', path) or ('found', file, fragment). Found the way docker/Caddyfile serves it."""
        url = url.strip()
        if ELSEWHERE.match(url):
            return ('elsewhere',)
        path, _, fragment = url.partition('#')
        path = unquote(path.split('?', 1)[0])
        fragment = unquote(fragment)
        if path == '':
            return ('found', base, fragment)
        joined = path.lstrip('/') if path.startswith('/') else posixpath.join(posixpath.dirname(base), path)
        normal = posixpath.normpath(joined) if joined else '.'
        if normal == '..' or normal.startswith('../'):
            return ('outside',)
        normal = '' if normal == '.' else normal
        if path.endswith('/') or normal == '':
            candidates = [posixpath.join(normal, 'index.html')]
        elif '.' in posixpath.basename(normal):
            candidates = [normal, normal + '.html', normal + '/index.html']
        else:
            candidates = [normal + '.html', normal, normal + '/index.html']
        for candidate in candidates:
            if candidate in self.files:
                return ('found', candidate, fragment)
        return ('missing', candidates[0])

    def check_ref(self, base, line, url, kind):
        if url.strip().lower().startswith('http:') and kind == 'load':
            self.problem(base, line, f'{url} is loaded over plain http, which browsers block on an https site: use https://.')
            return
        where = self.resolve(base, url)
        if where[0] == 'outside':
            self.problem(base, line, f'{url} points outside the site.')
        elif where[0] == 'missing':
            self.problem(base, line, f'{url} points at {self.show(where[1])}, which is not there.')
        elif where[0] == 'found':
            _, target, fragment = where
            if base == '404.html' and kind != 'css' and url.strip() and not url.strip().startswith(('/', '#')):
                self.problem(base, line, f'{url}: 404.html is shown at any address that has no page, so its links start with / (/{target}).')
            page = self.pages.get(target)
            if fragment not in ANY_PAGE_FRAGMENTS and page is not None and fragment not in page.ids and fragment not in page.anchors:
                self.problem(base, line, f'{url}: {self.show(target)} has no element with id="{fragment}".')

    def check_css(self, base, first_line, text):
        # Comments and strings out, keeping their lines, so braces and lines count right.
        code = CSS_COMMENT.sub(blanked, text)
        for pattern in (CSS_URL, CSS_IMPORT):
            for match in pattern.finditer(code):
                url = next((group for group in match.groups() if group is not None), '').strip()
                if url and not url.startswith('#') and not url.lower().startswith('data:'):
                    line = first_line + code.count('\n', 0, match.start())
                    self.check_ref(base, line, url, 'css' if not url.lower().startswith('http:') else 'load')
        code = CSS_STRING.sub(blanked, code)
        opened = []
        for number, line in enumerate(code.split('\n')):
            for character in line:
                if character == '{':
                    opened.append(first_line + number)
                elif character == '}':
                    if opened:
                        opened.pop()
                    else:
                        self.problem(base, first_line + number, 'a } here closes no block.')
        for line in opened:
            self.problem(base, line, 'a { here opens a block that is never closed with }.')

    def check(self):
        if 'index.html' not in self.files:
            self.problem('index.html', 0, 'the site has no home page.')
        for health in (HEALTH, HEALTH + '.html', HEALTH + '/index.html'):
            if health in self.files:
                self.problem(health, 0, f'/{HEALTH} is the address the platform checks the site on, so this page would never be shown: give it another name.')

        for path in sorted(self.files):
            if not path.endswith(('.html', '.htm', '.css')) or path in self.built:
                continue
            try:
                with open(os.path.join(self.root, path), encoding='utf-8-sig') as file:
                    text = file.read()
            except UnicodeDecodeError:
                self.problem(path, 0, 'the file is not UTF-8 text.')
                continue
            if path.endswith('.css'):
                self.check_css(path, 1, text)
                continue
            page = Page(path)
            try:
                page.feed(text)
                page.finish()
            except Exception as error:  # an older Python's parser gives up on some markup
                page.problem(page.getpos()[0], f'the page could not be read as HTML ({error}).')
            self.pages[path] = page
            for line, message in page.problems:
                self.problem(path, line, message)

        for path, page in self.pages.items():
            for line, url, kind in page.refs:
                self.check_ref(path, line, url, kind)
            for line, css in page.styles:
                self.check_css(path, line, css)

        self.check_navigation()
        self.problems.sort()

    def check_navigation(self):
        """Every page carries the same navigation: a page added to it is added on every page."""
        reference = 'index.html' if self.pages.get('index.html') and self.pages['index.html'].nav is not None else next(
            (path for path, page in sorted(self.pages.items()) if page.nav is not None), None)
        if reference is None:
            return

        def targets(path):
            found = {}
            for url in self.pages[path].nav:
                where = self.resolve(path, url)
                key = url.strip() if where[0] != 'found' else where[1] + ('#' + where[2] if where[2] else '')
                found.setdefault(key, url)
            return found

        expected = targets(reference)
        for path, page in sorted(self.pages.items()):
            if path == reference:
                continue
            if page.nav is None:
                self.problem(path, 0, f'the page has no navigation (the element marked data-site-nav), unlike {self.show(reference)}: copy it from there.')
                continue
            here = targets(path)
            missing = [expected[key] for key in expected if key not in here]
            extra = [here[key] for key in here if key not in expected]
            if missing or extra:
                details = '; '.join(filter(None, [
                    'no link to ' + ', '.join(missing) if missing else '',
                    'links ' + ', '.join(extra) + ' that it does not' if extra else '',
                ]))
                self.problem(path, 0, f'its navigation differs from {self.show(reference)}\'s ({details}): every page has the same links.')


def main(argv):
    if len(argv) != 2:
        print('usage: check-site.py <folder>', file=sys.stderr)
        return 2
    folder = argv[1].rstrip('/') or '/'
    if not os.path.isdir(folder):
        print(f'There is no folder {folder}.', file=sys.stderr)
        return 2

    site = Site(folder, folder)
    site.check()
    pages = len(site.pages)
    stylesheets = len([path for path in site.files if path.endswith('.css')])

    if os.environ.get('AI_AGENT'):
        result = {'passed': not site.problems, 'pages': pages, 'stylesheets': stylesheets}
        if site.problems:
            result['problems'] = [{'file': path, 'line': line, 'problem': message} for path, line, message in site.problems[:MAX_PROBLEMS]]
            if len(site.problems) > MAX_PROBLEMS:
                result['more'] = len(site.problems) - MAX_PROBLEMS
        print(json.dumps(result, ensure_ascii=False))
    else:
        for path, line, message in site.problems:
            print(f'{path}:{line}: {message}' if line else f'{path}: {message}')
        if site.problems:
            print(f'{len(site.problems)} problem(s) in {len({problem[0] for problem in site.problems})} file(s).')
        else:
            print(f'Checked {pages} page(s) and {stylesheets} stylesheet(s): no problems.')

    return 1 if site.problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
