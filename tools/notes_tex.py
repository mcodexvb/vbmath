"""Clean the HTML of a typed note: turn LaTeX that was left in the text into HTML,
number displayed equations and resolve \\ref and \\eqref, so MathJax only sees maths.

Used by import_notes.py. Pure functions; no file access.
"""
import re, html as H

MATH_ENVS = r'(?:equation|align|gather|multline|eqnarray|alignat|flalign|displaymath|math)\*?'
NUMBERED_ENVS = {'equation', 'align', 'gather', 'multline', 'eqnarray', 'alignat', 'flalign'}

# ---------------------------------------------------------------- masking

def _find_close(s, i, close):
    j = s.find(close, i)
    while j != -1 and s[j - 1] == '\\' and close == '$':
        j = s.find(close, j + 1)
    return j

def mask(s):
    """Replace code blocks, HTML tags and maths by placeholders. Returns (text, store)."""
    store = []
    def put(kind, val):
        store.append((kind, val))
        return f'\x00{len(store) - 1}\x00'
    s = re.sub(r'<pre\b.*?</pre>|<code\b.*?</code>', lambda m: put('raw', m.group(0)), s, flags=re.S)
    s = re.sub(r'\\verb\*?([^a-zA-Z\s])(.*?)\1', lambda m: put('raw', '<code>' + m.group(2) + '</code>'), s)
    s = eqbox(s)
    out, i, n = [], 0, len(s)
    begin = re.compile(r'\\begin\{(' + MATH_ENVS + r')\}')
    while i < n:
        c = s[i]
        if c == '<' and re.match(r'</?[a-zA-Z!]', s[i:i + 3]):
            j = s.find('>', i)
            if j == -1: out.append(s[i:]); break
            out.append(put('tag', s[i:j + 1])); i = j + 1; continue
        if c == '\\' and i + 1 < n:
            d = s[i + 1]
            if d in '[(':
                close = '\\]' if d == '[' else '\\)'
                j = s.find(close, i + 2)
                if j != -1:
                    out.append(put('math' + ('D' if d == '[' else 'I'), s[i:j + 2])); i = j + 2; continue
            m = begin.match(s, i)
            if m:
                env = m.group(1)
                j = s.find('\\end{' + env + '}', m.end())
                if j != -1:
                    j += len('\\end{' + env + '}')
                    out.append(put('mathD', s[i:j])); i = j; continue
            if d in '$\\{}%&#_':  # escaped character: keep both
                out.append(s[i:i + 2]); i += 2; continue
        if c == '$':
            if s.startswith('$$', i):
                j = s.find('$$', i + 2)
                if j != -1:
                    out.append(put('mathD', s[i:j + 2])); i = j + 2; continue
            else:
                j = _find_close(s, i + 1, '$')
                if j != -1 and '\n\n' not in s[i:j] and '</p>' not in s[i:j]:
                    out.append(put('mathI', s[i:j + 1])); i = j + 1; continue
        out.append(c); i += 1
    return ''.join(out), store

def eqbox(s):
    """\\eqbox{maths} written without delimiters -> boxed display maths."""
    out, i = [], 0
    while True:
        j = s.find('\\eqbox{', i)
        if j == -1: out.append(s[i:]); break
        g, k = read_group(s, j + 6)
        if g is None: out.append(s[i:j + 7]); i = j + 7; continue
        out.append(s[i:j])
        if '$' in g or '\\(' in g or '<' in g:
            out.append('<span class="boxed">' + g + '</span>')
        elif '\\\\' in g or '&' in g:
            out.append('\\[\\boxed{\\begin{aligned}' + g + '\\end{aligned}}\\]')
        else:
            out.append('\\[\\boxed{' + g + '}\\]')
        i = k
    return ''.join(out)

def unmask(s, store, kinds=None):
    for _ in range(4):
        new = re.sub(r'\x00(\d+)\x00', lambda m: store[int(m.group(1))][1] if (kinds is None or store[int(m.group(1))][0] in kinds) else m.group(0), s)
        if new == s: break
        s = new
    return s

# ---------------------------------------------------------------- brace parsing

def read_group(s, i):
    """s[i] == '{' : return (content, index after closing brace) or (None, i)."""
    if i >= len(s) or s[i] != '{': return None, i
    depth, j = 0, i
    while j < len(s):
        ch = s[j]
        if ch == '\\': j += 2; continue
        if ch == '{': depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0: return s[i + 1:j], j + 1
        j += 1
    return None, i

def read_opt(s, i):
    if i < len(s) and s[i] == '[':
        depth, j = 0, i
        while j < len(s):
            if s[j] == '[': depth += 1
            elif s[j] == ']':
                depth -= 1
                if depth == 0: return s[i + 1:j], j + 1
            j += 1
    return None, i

def skip_ws(s, i):
    while i < len(s) and s[i] in ' \t': i += 1
    return i

# ---------------------------------------------------------------- text-mode macros

def page_mark(a): return f'<span class="src-page" title="Page in the handwritten or printed original">p.&nbsp;{a[0].strip()}</span>'
def ed_note(a, label='Note'): return f'<span class="ednote"><span class="ednote-lbl">{label}:</span> {a[-1]}</span>'
def ed_fix(a): return f'<span class="ed-fix" title="Corrected in transcription">{a[0]}</span>'
def heading(a, cls='note-h4'): return f'</p><h4 class="{cls}">{a[-1]}</h4><p>'
def strong(a): return f'<strong>{a[-1]}</strong>'

MACROS = {
    # page markers from the scanned original
    **{k: (1, page_mark) for k in ('srcpage', 'pagemark', 'mspage', 'pagebadge', 'pdfpage', 'pgtag', 'origpage', 'pnote', 'notepage', 'pg', 'pagebreaktag', 'pageheader')},
    'pgref': (1, lambda a: f'p.&nbsp;{a[0]}'),
    # transcription notes
    **{k: (1, ed_note) for k in ('fixnote', 'msnote', 'clerical', 'slip', 'remarkbox', 'remarknote', 'typo', 'fixbox', 'marginnotebox', 'marginnote', 'marginbox', 'clericalnote', 'srcnote', 'bnote', 'vecnote', 'footnote', 'footnotetext', 'notebox', 'rem', 'editorial')},
    'remark': (1, lambda a: ed_note(a, 'Remark')),
    'note': (1, lambda a: ed_note(a, 'Note')), 'mtrans': (1, lambda a: ed_note(a, 'Margin note, translated')),
    'subbar': (1, heading), 'part': (1, lambda a: heading(a, 'note-h3 part-h')),
    'EarthFrameDiagram': (0, lambda a: '<span class="fig-missing">Figure not available here; it is in the PDF.</span>'),
    'pnoteinline': (1, ed_note),
    **{k: (1, ed_fix) for k in ('fix', 'inlinefix', 'sic', 'remarkinline')},
    # headings
    'section': (1, lambda a: heading(a, 'note-h3')), 'subsection': (1, lambda a: heading(a, 'note-h3')),
    'subsubsection': (1, heading), 'subhead': (1, heading), 'sechead': (1, heading), 'chaphead': (1, heading),
    'secbanner': (1, heading), 'sectionbanner': (1, heading), 'partbanner': (1, heading), 'unitbanner': (1, heading),
    'partheader': (1, heading), 'assignmentheader': (1, heading), 'problemheader': (1, lambda a: heading(a, 'prob-h')),
    'probheader': (1, lambda a: heading(a, 'prob-h')), 'probheading': (1, lambda a: heading(a, 'prob-h')),
    'problemheading': (1, lambda a: heading(a, 'prob-h')), 'solhead': (1, lambda a: heading(a, 'sol-h')),
    'probhead': (2, lambda a: f'</p><h4 class="prob-h">Problem {a[0]} <span class="muted">· {a[1]}</span></h4><p>'),
    'prob': (1, lambda a: f'</p><h4 class="prob-h">Problem {a[0]}</h4><p>'),
    'qlabel': (1, lambda a: f'<strong>{a[0]}</strong>'),
    'sol': (0, lambda a: '<strong>Solution.</strong>'),
    'paragraph': (1, lambda a: f'<strong class="para-h">{a[0]}</strong>'),
    'subparagraph': (1, lambda a: f'<strong class="para-h">{a[0]}</strong>'),
    'examtag': (1, lambda a: f'<span class="exam-tag">{a[0]}</span>'),
    'glossletter': (1, lambda a: f'</p><h4 class="note-h4">{a[0]}</h4><p>'),
    **{k: (1, lambda a: f'<span class="note-date">{a[0]}</span>') for k in ('mdate', 'notedate', 'srcdate', 'lecturedate')},
    # formatting
    'textbf': (1, strong), 'textit': (1, lambda a: f'<em>{a[0]}</em>'), 'emph': (1, lambda a: f'<em>{a[0]}</em>'),
    'textsl': (1, lambda a: f'<em>{a[0]}</em>'),
    'underline': (1, lambda a: f'<u>{a[0]}</u>'), 'uline': (1, lambda a: f'<u>{a[0]}</u>'),
    'texttt': (1, lambda a: f'<code>{a[0]}</code>'), 'textsc': (1, lambda a: f'<span class="sc">{a[0]}</span>'),
    'textsuperscript': (1, lambda a: f'<sup>{a[0]}</sup>'), 'textsubscript': (1, lambda a: f'<sub>{a[0]}</sub>'),
    **{k: (1, lambda a: a[0]) for k in ('textup', 'textnormal', 'textmd', 'textsf', 'textrm', 'text', 'mbox', 'hbox', 'centerline', 'shortstack', 'makebox', 'phantom', 'boxed', 'eqbox', 'tagbox', 'formulaBox', 'resultbox', 'textcircled')},
    'textcolor': (2, lambda a: a[1]), 'colorbox': (2, lambda a: a[1]), 'fcolorbox': (3, lambda a: a[2]),
    'fbox': (1, lambda a: f'<span class="boxed">{a[0]}</span>'), 'parbox': (2, lambda a: a[1]),
    'texorpdfstring': (2, lambda a: a[0]), 'href': (2, lambda a: a[1]), 'url': (1, lambda a: f'<code>{a[0]}</code>'),
    # dropped
    **{k: (1, lambda a: '') for k in ('label', 'color', 'sectionmark', 'hypersetup', 'pagestyle', 'thispagestyle', 'vspace', 'hspace', 'enlargethispage', 'caption*')},
    'addcontentsline': (3, lambda a: ''), 'setlength': (2, lambda a: ''), 'setcounter': (2, lambda a: ''), 'addtocounter': (2, lambda a: ''),
    'rule': (2, lambda a: ''), 'renewcommand': (2, lambda a: ''), 'newcommand': (2, lambda a: ''),
    'caption': (1, lambda a: f'<span class="fig-cap">{a[0]}</span>'),
    'tallyfive': (0, lambda a: '<span aria-label="five">卌</span>'),
}
DROP = set('''leavevmode phantomsection hrule hrulefill vfill hfill noindent smallskip medskip bigskip newpage clearpage pagebreak
 centering raggedright raggedleft relax appendix normalfont bfseries itshape scshape sffamily ttfamily mdseries upshape rmfamily em
 Huge huge LARGE Large large small footnotesize scriptsize tiny normalsize par linebreak nobreak allowbreak protect
 arraystretch fboxsep fboxrule textwidth linewidth columnwidth dimexpr abovedisplayskip belowdisplayskip abovedisplayshortskip
 belowdisplayshortskip vline hline toprule midrule bottomrule cline footnotemark maketitle tableofcontents qedhere nopagebreak
 indent strut vrule secrule'''.split())
SYMBOLS = {'dots': '…', 'ldots': '…', 'textellipsis': '…', 'S': '§', 'P': '¶', 'checkmark': '✓', 'LaTeX': 'LaTeX', 'TeX': 'TeX',
           'textasciitilde': '~', 'textendash': '–', 'textemdash': '—', 'textbullet': '•', 'qquad': '&emsp;&emsp;', 'quad': '&emsp;',
           'textbackslash': '&#92;', 'textdegree': '°', 'copyright': '©', 'today': '', 'ss': 'ß', 'ae': 'æ', 'o': 'ø',
           'therefore': '∴', 'because': '∵', 'implies': '⇒', 'iff': '⇔', 'Rightarrow': '⇒', 'rightarrow': '→', 'to': '→',
           'leftarrow': '←', 'uparrow': '↑', 'Longleftrightarrow': '⟺', 'times': '×', 'cdot': '·', 'le': '≤', 'ge': '≥', 'ne': '≠', 'neq': '≠',
           'approx': '≈', 'infty': '∞', 'pm': '±', 'mp': '∓', 'circ': '°', 'forall': '∀', 'exists': '∃', 'in': '∈', 'equiv': '≡'}
DECLS = {'bfseries': 'strong', 'bf': 'strong', 'itshape': 'em', 'it': 'em', 'em': 'em', 'scshape': 'span class="sc"', 'sc': 'span class="sc"',
         'ttfamily': 'code', 'tt': 'code'}
SIZE_DECLS = {'Huge', 'huge', 'LARGE', 'Large', 'large', 'small', 'footnotesize', 'scriptsize', 'tiny', 'normalsize', 'normalfont', 'sffamily', 'rmfamily', 'centering', 'raggedright', 'upshape', 'mdseries'}

THEOREMS = {
    'theorem': 'Theorem', 'thm': 'Theorem', 'thm1': 'Theorem', 'rulethm': 'Theorem', 'lemma': 'Lemma', 'lem': 'Lemma',
    'corollary': 'Corollary', 'cor': 'Corollary', 'proposition': 'Proposition', 'prop': 'Proposition', 'definition': 'Definition',
    'defn': 'Definition', 'def': 'Definition', 'example': 'Example', 'examp': 'Example', 'exmp': 'Example', 'examplebox': 'Example',
    'examples': 'Examples', 'remark': 'Remark', 'remarks': 'Remarks', 'rem': 'Remark', 'note': 'Note', 'notebox': 'Note',
    'question': 'Question', 'prob': 'Problem', 'problem': 'Problem', 'exercise': 'Exercise', 'homework': 'Homework',
    'solution': 'Solution', 'sol': 'Solution', 'proof': 'Proof', 'result': 'Result', 'fact': 'Fact', 'observation': 'Observation',
    'clerical': 'Transcription note', 'editorial': 'Editorial note', 'histbox': 'History', 'insightbox': 'Insight',
    'algorithmbox': 'Algorithm', 'algorithm': 'Algorithm', 'abstract': 'Summary', 't2': '', 't3': '',
}
PROOFLIKE = {'proof', 'solution', 'sol'}
BLOCK_ENVS = {'center', 'flushleft', 'flushright', 'minipage', 'tcolorbox', 'mdframed', 'subequations', 'figure', 'table',
              'small', 'footnotesize', 'quote', 'quotation', 'framed', 'multicols', 'adjustwidth', 'samepage', 'spacing'}

def convert_macros(s, unknown):
    """One pass over text: expand known macros, keep the argument of unknown ones."""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c == '{':
            # {\bfseries ...} style declarations
            m = re.match(r'\{\s*\\([a-zA-Z]+)\b', s[i:])
            content, j = read_group(s, i)
            if content is None: out.append(c); i += 1; continue
            inner = convert_macros(content, unknown)
            if m and m.group(1) in DECLS:
                tag = DECLS[m.group(1)]
                inner = convert_macros(re.sub(r'^\s*\\' + m.group(1) + r'\b\s*', '', content), unknown)
                out.append(f'<{tag}>{inner}</{tag.split()[0]}>')
            else:
                out.append(inner)
            i = j; continue
        if c == '}': i += 1; continue  # stray brace
        if c == '\\' and i + 1 < n:
            d = s[i + 1]
            if d == '\\':  # line break, maybe with [len]
                j = i + 2
                if j < n and s[j] == '*': j += 1
                _, j = read_opt(s, skip_ws(s, j))
                out.append('<br>'); i = j; continue
            if d in '%&#_{}': out.append({'&': '&amp;'}.get(d, d)); i += 2; continue
            if d == '$': out.append('\\$'); i += 2; continue
            if d in ' ,;:!': out.append(' ' if d == ' ' else '&thinsp;'); i += 2; continue
            if d == '/': i += 2; continue
            m = re.match(r'[a-zA-Z]+', s[i + 1:])
            if not m: out.append(c); i += 1; continue
            name = m.group(0); j = i + 1 + len(name)
            if name.startswith('bfseries') and len(name) > 8:  # "\bfseriesWord" glued by the converter
                out.append(name[8:]); i = j; continue
            star = j < n and s[j] == '*'
            if star: j += 1
            key = name + ('*' if star and (name + '*') in MACROS else '')
            if key in MACROS:
                nargs, fn = MACROS[key]
                args, k = [], j
                _, k = read_opt(s, skip_ws(s, k))
                for _ in range(nargs):
                    k = skip_ws(s, k)
                    g, k2 = read_group(s, k)
                    if g is None: break
                    args.append(convert_macros(g, unknown)); k = k2
                if len(args) < nargs:
                    if nargs and not args:  # used without argument: drop
                        out.append(''); i = j; continue
                    args += [''] * (nargs - len(args))
                out.append(fn(args)); i = k; continue
            if name in DROP or name in SIZE_DECLS:
                # \setlength-like leftovers: \arraystretch{1.2}
                k = skip_ws(s, j)
                if name in ('arraystretch', 'fboxsep', 'fboxrule', 'textwidth', 'linewidth', 'dimexpr') and k < n and s[k] == '{':
                    _, k = read_group(s, k)
                    out.append(''); i = k; continue
                out.append(''); i = j; continue
            if name in SYMBOLS:
                out.append(SYMBOLS[name]); i = j + (1 if j < n and s[j] == ' ' and name in ('dots', 'ldots') else 0); continue
            if name in DECLS:
                out.append(''); i = j; continue
            # unknown: keep the argument, drop the command
            unknown[name] = unknown.get(name, 0) + 1
            k = skip_ws(s, j)
            _, k = read_opt(s, k)
            g, k2 = read_group(s, k)
            out.append(convert_macros(g, unknown) if g is not None else '')
            i = k2 if g is not None else j; continue
        out.append(c); i += 1
    return ''.join(out)

def split_items(body):
    parts = re.split(r'\\item\b\s*', body)
    head, items = parts[0], []
    for p in parts[1:]:
        label, k = read_opt(p, 0)
        items.append((label, p[k:].strip()))
    return head, items

def convert_tabular(body):
    body = re.sub(r'\\(hline|toprule|midrule|bottomrule)\b|\\cline\{[^}]*\}', '', body)
    rows = [r for r in re.split(r'\\\\(?:\[[^\]]*\])?', body) if r.strip()]
    trs = []
    for r in rows:
        cells = [c.strip() for c in re.split(r'(?<!\\)&', r)]
        cells = [re.sub(r'\\multicolumn\{\d+\}\{[^}]*\}', '', c) for c in cells]
        trs.append('<tr>' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>')
    return '</p><div class="tbl-wrap"><table class="math-tbl">' + ''.join(trs) + '</table></div><p>'

def convert_envs(s, unknown, envs_seen):
    """Innermost-first conversion of text-mode environments."""
    pat = re.compile(r'\\begin\{([a-zA-Z*]+)\}((?:(?!\\begin\{).)*?)\\end\{\1\}', re.S)
    for _ in range(40):
        m = pat.search(s)
        if not m: break
        env, body = m.group(1), m.group(2)
        base = env.rstrip('*')
        envs_seen[base] = envs_seen.get(base, 0) + 1
        title, k = read_opt(body, 0)
        if base in ('tabular', 'tabularx', 'array', 'longtable'):
            # column spec
            b = body
            if base == 'tabularx':
                _, kk = read_group(b, skip_ws(b, 0)); b = b[kk:]
            _, kk = read_opt(b, 0); b = b[kk:]
            _, kk = read_group(b, skip_ws(b, 0)); b = b[kk:]
            rep = convert_tabular(b)
        elif base in ('itemize', 'enumerate', 'description'):
            head, items = split_items(body[k:] if title is not None else body)
            if base == 'description':
                rep = '</p><dl class="note-dl">' + ''.join(f'<dt>{l or ""}</dt><dd>{t}</dd>' for l, t in items) + '</dl><p>'
            else:
                tag = 'ol' if base == 'enumerate' else 'ul'
                lis = ''.join((f'<li><strong>{l}</strong> {t}</li>' if l else f'<li>{t}</li>') for l, t in items)
                rep = f'</p><{tag} class="note-list">{lis}</{tag}><p>'
        elif base == 'titlepage':
            rep = ''
        elif base in THEOREMS:
            label = THEOREMS[base]
            text = body[k:] if title is not None else body
            lbl = (label + (f' ({title})' if title else '')) if label else (title or '')
            if base in PROOFLIKE:
                rep = f'</p><div class="proof-box"><span class="proof-lbl">{lbl}.</span> {text}<span class="qed" aria-hidden="true">∎</span></div><p>'
            else:
                rep = f'</p><div class="thm-box thm-{base}"><strong>{lbl}.</strong> {text}</div><p>' if lbl else f'</p><div class="thm-box">{text}</div><p>'
        elif base in BLOCK_ENVS:
            text = body[k:] if title is not None else body
            text = re.sub(r'^\s*\{[^{}]*\}', '', text) if base in ('minipage', 'adjustwidth', 'multicols') else text
            cls = {'center': 'centered', 'quote': 'quote', 'quotation': 'quote'}.get(base, 'env-' + base)
            rep = f'</p><div class="{cls}">{text}</div><p>'
        else:
            unknown['env:' + base] = unknown.get('env:' + base, 0) + 1
            text = body[k:] if title is not None else body
            rep = f'</p><div class="thm-box"><strong>{base.capitalize()}.</strong> {text}</div><p>' if len(base) > 2 else f'</p><div>{text}</div><p>'
        s = s[:m.start()] + rep + s[m.end():]
    # stray \begin{x} / \end{x} left by broken conversion
    s = re.sub(r'\\(?:begin|end)\{[a-zA-Z*]+\}(?:\{[^{}]*\})?', '', s)
    return s

ACCENTS = {'"': '\u0308', "'": '\u0301', '`': '\u0300', '^': '\u0302', '~': '\u0303', 'c': '\u0327', 'v': '\u030c', 'u': '\u0306', '=': '\u0304', '.': '\u0307'}
def accents(s):
    import unicodedata
    def rep(m):
        return unicodedata.normalize('NFC', m.group(2) + ACCENTS[m.group(1)])
    s = re.sub(r'\\(["\'`^~=.])\{?([A-Za-z])\}?', rep, s)
    s = re.sub(r'\\([cvu])\{([A-Za-z])\}', rep, s)
    return s.replace('\\i ', 'ı').replace('\\ss ', 'ß')

def typography(s):
    s = re.sub(r'(?<![-!<])---(?!>)', '—', s)
    s = re.sub(r'(?<![-!<])--(?![->])', '–', s)
    s = s.replace('``', '“').replace("''", '”')
    s = re.sub(r'(?<![\\\w])~', '&nbsp;', s)
    return s

# ---------------------------------------------------------------- equations

def split_rows(body):
    rows, depth, last, i = [], 0, 0, 0
    while i < len(body):
        ch = body[i]
        if body.startswith('\\begin{', i): depth += 1
        elif body.startswith('\\end{', i): depth -= 1
        elif ch == '{': depth += 1
        elif ch == '}': depth -= 1
        if ch == '\\' and i + 1 < len(body):
            if body[i + 1] == '\\' and depth == 0:
                rows.append(body[last:i]); i += 2
                m = re.match(r'\*?\[[^\]]*\]', body[i:])
                if m: i += m.end()
                last = i; continue
            i += 2; continue
        i += 1
    rows.append(body[last:])
    return rows

def number_math(math, counter, labels):
    """Give numbered display maths explicit \\tag{n} and record labels. Returns new math string."""
    m = re.match(r'\\begin\{(' + MATH_ENVS + r')\}(.*)\\end\{\1\}\s*$', math, re.S)
    lab = re.compile(r'\\label\{([^}]*)\}')
    if not m:
        # a display that is one aligned/gathered block with \tag rows: use align*/gather*, where \tag is allowed
        inner = re.match(r'^(\$\$|\\\[)\s*\\begin\{(aligned|gathered)\}(.*)\\end\{\2\}\s*(\$\$|\\\])$', math, re.S)
        if inner and '\\tag' in inner.group(3) and '\\begin{aligned}' not in inner.group(3) and '\\begin{gathered}' not in inner.group(3):
            env = 'align*' if inner.group(2) == 'aligned' else 'gather*'
            math = f'\\begin{{{env}}}' + inner.group(3) + f'\\end{{{env}}}'
            return number_math(math, counter, labels)
        # \[ ... \] or $$ ... $$: numbered only through \tag or a \label
        tag = re.search(r'\\tag\*?\{([^}]*)\}', math)
        found = lab.findall(math)
        if found:
            if tag: num = tag.group(1)
            else:
                counter[0] += 1; num = str(counter[0])
                close = '\\]' if math.endswith('\\]') else '$$'
                math = math[:len(math) - len(close)] + f'\\tag{{{num}}}' + close
            for k in found: labels[k] = num
            math = lab.sub('', math)
        return math, bool(found)
    env, body = m.group(1), m.group(2)
    base = env.rstrip('*')
    starred = env.endswith('*') or base not in NUMBERED_ENVS
    rows = split_rows(body) if base in ('align', 'gather', 'eqnarray', 'alignat', 'flalign') else [body]
    if base == 'alignat':
        g, k = read_group(rows[0], 0)
        prefix = '{' + (g or '') + '}' if g is not None else ''
        rows[0] = rows[0][k:] if g is not None else rows[0]
    else:
        prefix = ''
    anchored = False
    for r_i, row in enumerate(rows):
        if not row.strip() and r_i == len(rows) - 1: continue
        found = lab.findall(row)
        tag = re.search(r'\\tag\*?\{([^}]*)\}', row)
        nonum = re.search(r'\\(nonumber|notag)\b', row)
        if tag: num = tag.group(1)
        elif starred or nonum:
            if found:
                counter[0] += 1; num = str(counter[0])
                row = re.sub(r'\\(nonumber|notag)\b', '', row) + f'\\tag{{{num}}}'
            else: num = None
        else:
            counter[0] += 1; num = str(counter[0]); row = row + f'\\tag{{{num}}}'
        for k in found:
            labels[k] = num or '?'; anchored = True
        rows[r_i] = lab.sub('', row)
    # MathJax: eqnarray rows are fine; use the starred form so it never adds numbers of its own
    newenv = base + '*' if base in NUMBERED_ENVS else env
    if base == 'eqnarray': newenv = 'align*'; rows = [r.replace('&', '', 1) if r.count('&') >= 2 else r for r in rows]
    if base == 'multline': newenv = 'multline*'
    return f'\\begin{{{newenv}}}{prefix}' + '\\\\'.join(rows) + f'\\end{{{newenv}}}', anchored

def missing_label(k, paren=True):
    """A reference whose label was lost: show a readable name instead of a number."""
    name = re.sub(r'^[A-Za-z]+:', '', k).replace('_', ' ').replace('-', ' ').strip()
    if re.fullmatch(r'[0-9.]+[a-z]?|[ivxlc]+', name, re.I) or len(name) <= 3:
        return f'({name})' if paren else name
    return f'({name})' if paren else name

def expand_macros(math, table, depth=0):
    """Expand note-specific shortcuts (\\norm{x}, \\R, …) into standard LaTeX."""
    if depth > 6 or '\\' not in math: return math
    out, i, n, changed = [], 0, len(math), False
    while i < n:
        if math[i] == '\\' and i + 1 < n:
            m = re.match(r'[a-zA-Z]+', math[i + 1:])
            if not m:
                out.append(math[i:i + 2]); i += 2; continue
            name = m.group(0); j = i + 1 + len(name)
            if name in table:
                body, nargs = table[name]
                args = []
                for _ in range(nargs):
                    j = skip_ws(math, j)
                    g, k = read_group(math, j)
                    if g is not None: args.append(g); j = k
                    elif j < n:
                        t = re.match(r'\\[a-zA-Z]+|\\.|.', math[j:], re.S).group(0)
                        args.append(t); j += len(t)
                rep = body
                for a_i, a in enumerate(args): rep = rep.replace('#' + str(a_i + 1), a)
                # keep a following letter from gluing onto a command name
                if rep and re.search(r'\\[a-zA-Z]+$', rep) and j < n and math[j].isalpha(): rep += ' '
                out.append(rep); i = j; changed = True; continue
            out.append(math[i:j]); i = j; continue
        out.append(math[i]); i += 1
    res = ''.join(out)
    return expand_macros(res, table, depth + 1) if changed else res

LOST = re.compile(r'@@MATH\d+@@')

# ---------------------------------------------------------------- whole note

PARA_FIX = [
    (re.compile(r'<p>\s*(<br>\s*)*</p>'), ''),
    (re.compile(r'<p>(\s*<(?:div|figure|table|ol|ul|dl|h[1-6]|pre|aside)\b)'), r'\1'),
    (re.compile(r'(</(?:div|figure|table|ol|ul|dl|h[1-6]|pre|aside)>\s*)</p>'), r'\1'),
    (re.compile(r'<p>\s*</p>'), ''),
    (re.compile(r'(<br>\s*){3,}'), '<br><br>'),
]

def clean_body(body, slug, stats, macros=None):
    """Clean one note body (HTML with LaTeX)."""
    # title blocks typed at the top of the first section
    body = re.sub(r'<p>(?:(?!</p>).){0,1200}?\\(?:Huge|huge|LARGE|scshape)(?:(?!</p>).)*?</p>', '', body, count=2, flags=re.S)
    body = re.sub(r'\\begin\{titlepage\}.*?\\end\{titlepage\}', '', body, flags=re.S)
    text, store = mask(body)
    # maths lost by an earlier conversion step
    lost = '<span class="lost-math" title="This formula was lost in conversion; the PDF has it">[formula in PDF]</span>'
    stats['lost'] = stats.get('lost', 0) + len(LOST.findall(text)) + sum(len(LOST.findall(v)) for k, v in store if k.startswith('math'))
    text = LOST.sub(lost, text)
    for idx, (kind, val) in enumerate(store):
        if kind.startswith('math'):
            val = LOST.sub(r'\\text{[formula in PDF]}', val)
            if macros: val = expand_macros(val, macros)
            val = re.sub(r'\\underset\{\\sim\}\{([^{}]*)\}', r'{\\underset{\\sim}{\1}}', val)
            store[idx] = (kind, val)
    # number equations and collect labels
    counter, labels = [0], {}
    for idx, (kind, val) in enumerate(store):
        if kind == 'mathD':
            new, anchored = number_math(val, counter, labels)
            if anchored:
                keys = re.findall(r'\\label\{([^}]*)\}', val)
                anchors = ''.join(f'<span class="eq-anchor" id="eq-{re.sub(r"[^A-Za-z0-9_-]", "-", k)}"></span>' for k in keys)
                new = anchors + new
            store[idx] = (kind, new)
    # section labels: \label{} in text right after a heading -> section number from the nearest sec-num
    for m in re.finditer(r'\\label\{([^}]*)\}', text):
        before = unmask(text[:m.start()], store, kinds={'tag'})
        nums = re.findall(r'<span class="sec-num">§([\d.]+)\.?</span>', before)
        if m.group(1) not in labels and nums: labels[m.group(1)] = '§' + nums[-1]
    def ref(m, paren):
        k = m.group(1)
        if k in labels:
            n = labels[k]
            anchor = re.sub(r'[^A-Za-z0-9_-]', '-', k)
            shown = f'({n})' if paren and not n.startswith('§') else n
            stats['refs_ok'] += 1
            return f'<a class="eqref" href="#eq-{anchor}">{shown}</a>' if not n.startswith('§') else shown
        stats['refs_missing'] += 1
        return f'<span class="eqref">{missing_label(k, paren)}</span>'
    text = re.sub(r'\\eqref\{([^}]*)\}', lambda m: ref(m, True), text)
    text = re.sub(r'\\(?:ref|cref|Cref|autoref)\{([^}]*)\}', lambda m: ref(m, False), text)
    # references inside maths
    for idx, (kind, val) in enumerate(store):
        if kind.startswith('math') and ('\\eqref' in val or '\\ref' in val):
            def mref(m, paren):
                k = m.group(1)
                if k in labels: return f'\\text{{({labels[k]})}}' if paren else f'\\text{{{labels[k]}}}'
                return '\\text{' + missing_label(k, paren) + '}'
            val = re.sub(r'\\eqref\{([^}]*)\}', lambda m: mref(m, True), val)
            val = re.sub(r'\\ref\{([^}]*)\}', lambda m: mref(m, False), val)
            store[idx] = (kind, val)
        if kind.startswith('math'):
            store[idx] = (kind, re.sub(r'\\label\{[^}]*\}', '', store[idx][1]))
    # text-mode environments and macros
    unknown, envs = stats['unknown'], stats['envs']
    text = accents(text)
    text = convert_envs(text, unknown, envs)
    text = convert_macros(text, unknown)
    text = typography(text)
    out = unmask(text, store)
    for rx, rep in PARA_FIX:
        out = rx.sub(rep, out)
    return out
