#!/usr/bin/env python3
"""Import a typed-notes bundle (notes/<slug>/index.html, notes/svg/, data/*.json) into VBMath.

    python3 tools/import_notes.py PATH/TO/UNPACKED/BUNDLE

Writes
  data/notes/<slug>.html     cleaned note body, one <section> per heading
  data/notes/notes.json      one record per note (title, programme, semester, sections, …)
  data/syllabus.json         syllabus units and topics, each topic matched to note sections
  data/notes/svg/*.svg       figures used by the notes (bundled per note by build_notes.py)
Then run tools/build_site.py to write the pages.

Topic → note matching is done here, not taken from the bundle: each topic is matched (BM25)
against the sections of the notes listed for its course, and only kept when enough of the
topic's own words appear in that section.
"""
import os, re, sys, json, math, shutil, html as H, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notes_tex import clean_body

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else (sys.exit(__doc__) if __name__ == '__main__' else '')
ROMAN = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8}
TEACHERS = {'TB', 'KH', 'DB', 'JC', 'SB', 'NP', 'PC', 'PKM', 'APM', 'TRM', 'LNG', 'AKB', 'SRay', 'MMP'}


# ------------------------------------------------------------------ reader-facing titles
JUNK_HEAD = re.compile(r'^\s*(?:text)?colou?r-[a-z0-9-]+\s*$', re.I)
def words(t):
    return set(re.findall(r'[a-z0-9]+', re.sub(r'<[^>]+>|\$[^$]*\$', ' ', t).lower()))

def clean_section_titles(body, names, new_title, stats):
    """Section headings lose page ranges, lecture dates and 'Page n:' prefixes, which belong to the scan,
    not the topic. A heading that only repeats the file name, or is empty or a style label, takes the
    note's own title."""
    def fix(m):
        head, text, tail = m.group(1), m.group(3), m.group(4)
        t = text
        t = re.sub(r'\s*[\(\[]\s*(?:source\s+)?(?:pp?\.|pages?)\s*[\d\s,–\-]+[\)\]]', '', t, flags=re.I)
        t = re.sub(r'\s*\(([^()]*?),?\s*(?:np\s+)?pp?\.\s*[\d\s,–\-]+\)', lambda m: f' ({m.group(1)})' if m.group(1).strip() and not re.match(r'(?i)\s*(np|source)?\s*$', m.group(1)) else '', t, flags=re.I)
        t = re.sub(r'\s*\[\s*source[^\]]*\]', '', t, flags=re.I)
        t = re.sub(r'\s*\((?:np\s+)?pp?\.[^()]*\)', '', t, flags=re.I)
        t = re.sub(r'\s+(?:pp?\.|pages?)\s*\d+(?:\s*[–-]\s*\d+)?\s*$', '', t, flags=re.I)
        t = re.sub(r'^\s*(?:pages?|pp?\.)\s*\d+(?:\s*[–-]\s*\d+)?\s*(?::|—|–|-)\s*(?=\S)', '', t, flags=re.I)
        t = re.sub(r'\s*[\(\[]\s*\d{1,2}[./]\d{1,2}[./]\d{2,4}(?:\s*[–-]\s*\d{1,2}[./]\d{1,2}[./]\d{2,4})?\s*[\)\]]?', '', t)
        t = re.sub(r'\s*(?:date\s*:\s*)?\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b', '', t, flags=re.I)
        t = re.sub(r'\s+', ' ', t).strip(' :;,—–-')
        plain_t = re.sub(r'<[^>]+>', '', t).strip()
        if not plain_t or JUNK_HEAD.match(plain_t) or (words(t) and words(t) <= names):
            t = H.escape(new_title, quote=False)
        if t != text: stats['section titles tidied'] += 1
        return head + t + tail
    return re.sub(r'(<h([23]) class="note-h"><span class="sec-num">[^<]*</span> <span class="sec-title">)(.*?)(</span>)', fix, body, flags=re.S)

# ------------------------------------------------------------------ metadata from file names
def meta_for(rec):
    slug, title, folder = rec['slug'], rec['title'], rec['folder']
    prog = 'MSc' if 'msc' in slug.split('-') or folder.startswith('MSc') else 'BSc'
    scheme = 'NEP' if re.search(r'\bnep\b', slug.replace('-', ' ')) or folder.endswith('NEP') or slug.startswith('sec02a') else ('CBCS' if prog == 'BSc' else 'CBCS')
    if slug.startswith('tensor-lecture-notes'): scheme = 'CBCS'
    m = re.search(r'sem-(i{1,3}|iv|v|vi{0,3})(?:-|$)', slug)
    sem = ROMAN.get(m.group(1)) if m else None
    if slug.startswith('sec02a'): sem = 2
    codes = sorted(set(c.upper() for c in re.findall(r'\b(mm[ceo]\d{2}|sec\d{2}a?)\b', slug.replace('-', ' '))))
    title_ = re.sub(r'\b(?:NEP\s+)?SEM\s+[IVX]+\b', '', title).strip()
    words = title_.split()
    by = [w for w in words if w in TEACHERS]
    clean = [w for w in words if w not in TEACHERS and not re.fullmatch(r'(MM[CEO]\d{2}|A\d{1,2}|A0\d|NEP|SEM|Sem|CBCS|Sir|DGMT\d|BP\d|LNG\d)', w)]
    t = ' '.join(clean)
    t = re.sub(r'\bSEM I+V?\b|\bSEM I\b', '', t).strip()
    t = re.sub(r'\b(I|II|III|IV|V|VI|VII|VIII)\s*$', lambda m: m.group(1), t)
    fixes = {'2D geometry': '2D Geometry', '3D geometry': '3D Geometry', 'Func of Several Variables': 'Functions of Several Variables',
             'Numerical Sol System of Linear Equations': 'Numerical Solution of Linear Systems', 'IVP': 'Initial Value Problems',
             'LPP': 'Linear Programming', 'Ex VB Ghosh Chakraborty': 'Exercise V-B (Ghosh & Chakraborty)', 'Ex XI RM Khan': 'Exercise XI (R. M. Khan)',
             'SB Special': 'Special Paper Notes', 'Special Paper KH Parts 1 2': 'Special Paper, Parts 1–2', 'Program': 'Programs',
             'Upto Th50': 'up to Theorem 50', 'MME41 EMT and MATLAB': 'Electromagnetic Theory and MATLAB', 'Analysis Taylors Theorem': 'Analysis: Taylor’s Theorem',
             'EX IV Short': 'Exercise IV (short questions)', 'EX IV Vector': 'Exercise IV: Vectors', 'Mathematical Modeling Student Copy': 'Mathematical Modelling',
             'Tensor Lecture Notes 1 2023 24': 'Tensor Lecture Notes 1 (2023–24)', 'Tensor Lecture Notes 2 2023 24': 'Tensor Lecture Notes 2 (2023–24)',
             'SEC02A Note1 Intro to AI': 'Introduction to AI (Note 1)', 'SEC02A Note2A Intro to ML': 'Introduction to Machine Learning (Note 2A)',
             'SEC02A Note2B ML Concepts and Algorithms': 'ML Concepts and Algorithms (Note 2B)', 'SEC02A Note3 Clustering DimRed Metrics': 'Clustering, Dimension Reduction and Metrics (Note 3)',
             'SEC02A Note4 Real World ML Apps': 'Real-World ML Applications (Note 4)', 'SEC02A Note5 Glossary': 'Glossary of AI and ML (Note 5)',
             'Vector Calculus': 'Vector Calculus'}
    for a, b in fixes.items(): t = t.replace(a, b)
    t = re.sub(r'\s+', ' ', t).strip(' -')
    low = title.lower()
    kind = ('Problems' if re.search(r'problem|exercise|\bex\b|sheet|solution|assignment', low) else
            'Lab' if re.search(r'lab manual|program|fortran|matlab', low) else 'Notes')
    return dict(slug=slug, title=t, file_title=title, prog=prog, scheme=scheme, sem=sem, codes=codes, by=by, kind=kind, pdf=rec.get('pdf_url'))

SUBJECTS = [  # first match wins
    ('Programming', r'fortran|program|c programming|matlab|python|\bai\b|machine learning|\bml\b|clustering|glossary'),
    ('Probability & statistics', r'probab|statist|expectation|estimation|hypothesis|distribution'),
    ('Numerical analysis', r'numerical|interpolation|ivp|gauss jordan'),
    ('Discrete maths & operations research', r'operations research|lpp|linear programming|queu|inventory|discrete mathematics|graph theory'),
    ('Complex analysis', r'complex|entire|value distribution'),
    ('Functional analysis', r'functional analysis|inner product'),
    ('Topology & metric spaces', r'topolog|metric space'),
    ('Linear algebra', r'linear algebra|linear transformation|vector space|diagonali|system of linear|linear equations'),
    ('Algebra', r'algebra|group|ring|ideal|coset|field|galois|module|number theory|homomorph|automorph|coding|boolean|flip flop'),
    ('Integral equations & transforms', r'integral equation|integral transform'),
    ('Real analysis', r'analysis|continuity|series|integral|integration|riemann|bounded variation|several variables|jacobian|fourier|measure|taylor|function'),
    ('Differential equations', r'differential equation|\bode\b|\bpde\b|\bivp\b|neumann|wronskian|dynamical|chaos|bifurcation'),
    ('Mechanics', r'mechanic|dynamics|orbit|motion|force|virtual work|hydrostatic|shm|resisting|rigid|plasma|magnetohydro|electromagnet|fluid'),
    ('Geometry, vectors & tensors', r'geometry|exercise iv|exercise v-b|exercise xi|vector|tensor|curvature|envelope|area|manifold'),
    ('Modelling & biology', r'model|biolog|ecolog|pharmacolog|lcr|physical'),
    ('Calculus of variations & special functions', r'variations|special'),
]
def subject(t):
    low = t.lower()
    for name, rx in SUBJECTS:
        if re.search(rx, low): return name
    return 'Other'

# ------------------------------------------------------------------ body handling
def extract_body(page):
    m = re.search(r'<div class="note-body">(.*)</div>\s*</article>', page, re.S)
    return m.group(1) if m else ''

HEAD_RX = re.compile(r'(<h([23]) class="note-h"><span class="sec-num">[^<]*</span> <span class="sec-title">)(.*?)(</span><a class="sec-link"[^>]*>#</a></h\2>)(\s*)(<p>(.*?)</p>)?', re.S)

def unbalanced(t):
    t = re.sub(r'\\\$', '', t)
    return t.count('$') % 2 == 1 or t.count('{') != t.count('}')

def group_end(s, i):
    """s[i] == '{': index just past its matching '}' (or len(s))."""
    d = 0
    for j in range(i, len(s)):
        c = s[j]
        if c == '\\': continue
        if c == '{' and (j == 0 or s[j - 1] != '\\'): d += 1
        elif c == '}' and (j == 0 or s[j - 1] != '\\'):
            d -= 1
            if d == 0: return j + 1
    return len(s)

def fix_math(body, stats):
    """Small TeX repairs MathJax would otherwise show as errors."""
    n0 = len(body)
    # a display equation typed twice: \[ \[ … \] \]
    body, k = re.subn(r'\\\[\s*\\\[', r'\\[', body); stats['math_fix'] += k
    body, k = re.subn(r'\\\]\s*\\\]', r'\\]', body); stats['math_fix'] += k
    # sol^{\text{n}} written inside \text{…}
    body, k = re.subn(r'\\text\{(\w+)\^\{\\text\{(\w+)\}\}', r'\\text{\1}^{\\text{\2}}\\text{', body); stats['math_fix'] += k
    body, k = re.subn(r'\\text\{([^{}$]*?)(\w+)\^\{(\w+)\}', r'\\text{\1\2}^{\\text{\3}}\\text{', body); stats['math_fix'] += k
    body, k = re.subn(r'\\hfill\s*', r'\\qquad ', body); stats['math_fix'] += k
    # \text{ … \text{…} … }: the inner \text is already text
    out, i = [], 0
    while True:
        j = body.find('\\text{', i)
        if j < 0: out.append(body[i:]); break
        e = group_end(body, j + 5)
        inner = body[j + 6:e - 1]
        if '\\text{' in inner:
            while True:
                k2 = inner.find('\\text{')
                if k2 < 0: break
                e2 = group_end(inner, k2 + 5)
                inner = inner[:k2] + inner[k2 + 6:e2 - 1] + inner[e2:]
                stats['math_fix'] += 1
        if '\\&amp;' in inner:                       # \& is not a text-mode command in MathJax
            inner = inner.replace('\\&amp;', '}\\&amp;\\text{'); stats['math_fix'] += 1
        out.append(body[i:j] + '\\text{' + inner + '}'); i = e
    body, k = re.subn(r'\\text\{([^{}$]*?)(\w+)\^\{(\w+)\}', r'\\text{\1\2}^{\\text{\3}}\\text{', ''.join(out)); stats['math_fix'] += k
    return body

def hand_fixes(body, items, stats):
    """tools/notes_fixes.json: hand repairs of passages the typing left garbled."""
    for find, rep in items:
        if body.count(find) != 1:
            stats['fix_failed'] += 1; print('fix failed', repr(find[:70]), file=sys.stderr); continue
        a = body.find(find); b = a + len(find)
        if rep.startswith('@@CUT-TO-BOX-END@@'):          # replace up to the end of the enclosing box
            rep = rep[len('@@CUT-TO-BOX-END@@'):]
            m = re.search(r'</div>', body[b:])
            b = b + m.start() if m else b
        body = body[:a] + rep + body[b:]; stats['hand_fixes'] += 1
    return body

def tidy_text(body, stats):
    """Leftovers of LaTeX layout commands and doubled labels from the typing."""
    body, k = re.subn(r'<p>\s*(?:height|width)\s*[\d.]+pt\s*</p>\s*', '', body); stats['tidy'] += k
    body, k = re.subn(r'(?<![\\\w])(?:height|width)\s*[\d.]+pt\b\s*', '', body); stats['tidy'] += k
    body, k = re.subn(r'(?<![\\\w])sep\d+pt\b\s*', '', body); stats['tidy'] += k
    body, k = re.subn(r'(<h4 class="prob-h">)Problem\s+Problem\b', r'\1Problem', body); stats['tidy'] += k
    body, k = re.subn(r'\s*<span class="muted">·\s*(?:Source pp?\.\s*[\d–\-, ]+)?\s*</span>', '', body); stats['tidy'] += k
    body, k = re.subn(r'<span class="muted">·\s*([^<]*?);\s*Source pp?\.\s*[\d–\-, ]+</span>', r'<span class="muted">· \1</span>', body); stats['tidy'] += k
    return body

def fix_headings(body):
    """Tidy section titles: underline tags, stray asterisks and colons go; a title that was cut inside
    its maths (an unclosed { or $) gets a short label, and its full words open the section instead."""
    def fix(m):
        pre, lvl, t, post, gap, para, ptext = m.groups()
        t = re.sub(r'</?u>', '', t).strip()
        t = re.sub(r'^[*•]\s*', '', t).strip()
        t = re.sub(r'\s*:\s*$', '', t)
        if t in ('Q.', 'Q'): t = 'Question'
        if unbalanced(t) and ptext is not None:
            q = re.sub(r'\\\$', '', t)
            close = '}' * max(0, q.count('{') - q.count('}'))
            full = (t + close + ptext).strip()
            if unbalanced(full): return pre + t + post + gap + para
            lab = re.match(r'^\(?(\d+[a-z]?)\)\s*', full)
            short = f'Problem {lab.group(1)}' if lab else re.split(r'\$', t, 1)[0].strip(' ,:;') or 'Problem'
            stmt = full[lab.end():] if lab else full
            return pre + short + post + gap + f'<p class="prob-stmt">{stmt}</p>'
        return pre + t + post + gap + (para or '')
    return HEAD_RX.sub(fix, body)

def restructure(body, slug, title):
    # section headings: keep ids, replace the visible "#slug" text with a small link
    def head(m):
        lvl, num, text, sid = m.group(1), m.group(2), m.group(3).strip(), m.group(4)
        return (f'<h{lvl} class="note-h"><span class="sec-num">{num}</span> <span class="sec-title">{text}</span>'
                f'<a class="sec-link" href="#{sid}" aria-label="Link to this section">#</a></h{lvl}>')
    body = re.sub(r'<div class="sec-head">\s*<h([23]) class="serif"><span class="sec-num">§([\d.]+?)\.?</span>(.*?)</h\1>\s*<a href="#([^"]+)"[^>]*>[^<]*</a>\s*</div>', head, body, flags=re.S)
    n = [0]
    def fig(m):
        img, cap = m.group(1), (m.group(2) or '').strip()
        src = re.search(r'src="\.\./svg/([^"]+)"', img)
        if not src: return m.group(0)
        name = src.group(1)
        w = h = None
        p = os.path.join(SRC, 'notes/svg', name)
        if os.path.exists(p):
            head_ = open(p, encoding='utf-8', errors='replace').read(600)
            mw = re.search(r"width='([\d.]+)pt'", head_); mh = re.search(r"height='([\d.]+)pt'", head_)
            if mw and mh: w, h = round(float(mw.group(1)) * 4 / 3), round(float(mh.group(1)) * 4 / 3)
        n[0] += 1
        plain = re.sub(r'<[^>]+>|\$|\\[a-zA-Z]+', '', cap).strip()
        alt = H.escape(plain[:160] if plain else f'Figure {n[0]} in {title}', quote=True)
        size = f' width="{w}" height="{h}"' if w else ''
        figcap = f'<figcaption>{cap}</figcaption>' if cap else ''
        return f'<figure class="note-fig"><img src="/notes/svg/{name}" alt="{alt}"{size} loading="lazy" decoding="async">{figcap}</figure>'
    body = re.sub(r'<figure class="tikz-fig">(<img[^>]*>)</figure>\s*(?:<div class="fig-cap">(.*?)</div>)?', fig, body, flags=re.S)
    body = re.sub(r'<div class="tikz-fallback">\[?([^<\]]*)\]?</div>', r'<p class="fig-missing">Figure not available here; it is in the PDF.</p>', body)
    body = body.replace('class="ednote-hoisted"', 'class="ednote ednote-block"')
    body = re.sub(r'<span class="qed"></span>|<span class="qed">\s*</span>', '<span class="qed" aria-hidden="true">∎</span>', body)
    return body

def tidy_html(body):
    """Re-serialise through an HTML parser so every tag is closed and nested correctly."""
    import lxml.html
    frags = lxml.html.fragments_fromstring(body)
    out = []
    for f in frags:
        if isinstance(f, str): out.append(H.escape(f, quote=False))
        else: out.append(lxml.html.tostring(f, encoding='unicode', method='html'))
    html = ''.join(out)
    html = re.sub(r'<p>\s*</p>', '', html)
    return html

BOX = re.compile(r'<span class="(ednote(?: ednote-block)?|ed-fix)"[^>]*>')
def box_spans(s):
    out = []
    for m in BOX.finditer(s):
        i, d = m.end(), 1
        while d and i < len(s):
            o, c = s.find('<span', i), s.find('</span>', i)
            if c == -1: i = len(s); break
            if o != -1 and o < c: d += 1; i = o + 5
            else: d -= 1; i = c + 7
        out.append((m.start(), i))
    return out

def marker(was):
    return (f'<span class="corr" tabindex="0" role="note"><span class="corr-lbl">corrected</span>'
            f'<span class="corr-was">The original has {was.strip()}</span></span>')

def apply_corrections(body, items, stats):
    """Checked slip corrections (notes_corrections.json in the private review folder): put the corrected value in the text and
    turn the transcription box into a small 'corrected' marker that shows what the original had."""
    news, todo = [], []
    for it in items:          # every edit is located in the uncorrected text, then applied from the end
        for e in it.get('edits', []):
            if body.count(e['find']) != 1:
                stats['edit_failed'] += 1; print('edit failed', it['id'], repr(e['find'][:80]), file=sys.stderr); continue
            rep = e['replace']
            if it['id'] == 'new' and '{{CORR}}' in rep:
                news.append(it.get('was', '')); rep = rep.replace('{{CORR}}', '{{CORR%d}}' % (len(news) - 1))
            todo.append((body.find(e['find']), len(e['find']), rep))
    todo.sort(reverse=True); last = len(body) + 1
    for a, n, rep in todo:
        if a + n > last: stats['edit_overlap'] += 1; continue
        body = body[:a] + rep + body[a + n:]; last = a; stats['edits'] += 1
    spans = box_spans(body)
    by_n = {int(it['id'].rsplit('#', 1)[1]): it for it in items if it['id'] != 'new'}
    for n in sorted(by_n, reverse=True):
        spans = box_spans(body)       # recomputed: a box can sit inside another one
        if n >= len(spans): stats['box_missing'] += 1; continue
        it, (a, b) = by_n[n], spans[n]
        v = it.get('verdict')
        if v in ('fixed', 'fixed_already'):
            end = b
            # a box that holds only a label ("Clerical Note (p. 6):") has its text after it
            if re.search(r'Note[^<]*\):\s*</span>\s*</span>$', body[a:b]) or \
               re.fullmatch(r'<span class="ednote[^"]*"><span class="ednote-lbl">Note:</span>\s*[^<]{0,70}\)\s*</span>', body[a:b]):
                m = re.search(r'</(?:p|div|li|td)>', body[b:b + 1500])
                if m: end = b + m.start()
            body = body[:a] + marker(it.get('was', '')) + body[end:]; stats['markers'] += 1
        elif v == 'box_wrong' and it.get('remove_box'):
            body = body[:a] + body[b:]; stats['removed'] += 1
    for k, was in enumerate(news):
        body = body.replace('{{CORR%d}}' % k, marker(was), 1); stats['new'] += 1
    return body

MARK = re.compile(r'<span class="corr" tabindex="0" role="note"><span class="corr-lbl">corrected</span><span class="corr-was">(.*?)</span></span>', re.S)
KEEP_LBL = re.compile(r'^<span class="ednote(?: ednote-block)?"[^>]*><span class="ednote-lbl">(Margin note, translated|Side note from original page):</span>\s*', re.S)

INL_HEAD = re.compile(r'[\[(]\s*(?:<[^>]+>\s*|\$[^$]{0,12}\$\s*|\*\s*)*(Editorial (?:note|remark|correction|completion)|Clerical (?:remark|corrections?|notes?|fix(?:es)?|slips?)|sic|Ed\.|Editor\'?s? note|Note|NB|Clerical (?:fix|note|correction|slip)|'
                      r'Transcription note|Transcriber\'?s? note|Correction|Corrected|Source note|Remark|Typo|Original|Source)\b[^:\])]{0,40}:', re.I)
INL_ALWAYS = re.compile(r'editor|clerical|transcri|correct|typo', re.I)
INL_SRC = re.compile(r'handwritten|manuscript|\boriginal|source|\bMS\b|scan|student|transcri|\bPDF\b|clerical|typo|misprint|'
                     r'written as|\bwrites?\b|\bwrote\b|\bslip|the notes (?:write|have|give|show|use|draw|state|read)|in the notes|is drawn|illegible|unclear', re.I)

INL_STRONG = re.compile(r'handwritten (?:notes?|sheet|original|page|text)|manuscript|original (?:notes?|handout|page|pdf|sheet)|'
                        r'^[\[(]\s*handwritten\b|\bMS\.? ?pp?\.|\bsource (?:pdf|page|p\.)|the notes (?:write|wrote|have|give)|transcri(?!tical)|clerical', re.I)
SENT_NOTE = re.compile(r'(?:(?<=[.>:;\s])|^)\*?(?:<(?:em|strong|b|i)>)?\s*(Editorial (?:remark|note|correction|completion|comment)s?|Transcription notes?|Transcriber\'?s? notes?|'
                       r'Clerical (?:remark|note|fix|slip|correction)s?|Remark \(clerical[^)]*\)|Note|Notes)\s*(?:</(?:em|strong|b|i)>)?\s*[:.]', re.I)

SENT_SRC = re.compile(r'(?:(?<=[.>:;\]\s])|^)(?:Remark:\s*)?(?:The|In the) (?:handwritten (?:notes?|sheet|text|page)|manuscript|original (?:notes?|handout|page|sheet))\b')

def end_of_sentence(s, i):
    inm = False; j = i
    while j < len(s):
        ch = s[j]
        if ch == '$': inm = not inm
        elif ch == '<':
            if re.match(r'</(?:p|li|div|td)>|<br', s[j:j + 6]): return j
            j = s.find('>', j); continue
        elif ch == '\\' and s[j:j + 2] in ('\\[', '\\(') : inm = True
        elif ch == '\\' and s[j:j + 2] in ('\\]', '\\)'): inm = False
        elif ch == '.' and not inm and (j + 1 == len(s) or s[j + 1] in ' \n<'): return j + 1
        j += 1
    return j

def strip_source_sentences(body, review, sec_at):
    cuts = []
    for m in SENT_SRC.finditer(body):
        a = m.start()
        if body.rfind('<', 0, a) > body.rfind('>', 0, a): continue
        if cuts and a < cuts[-1][1]: continue
        b = end_of_sentence(body, m.end())
        if b - a > 1500 or '<section' in body[a:b]: continue
        cuts.append((a, b))
    for a, b in reversed(cuts):
        review.append(dict(kind='note', sec=sec_at(a), text=body[a:b]))
        body = cut(body, a, b)
    return body

def strip_sentence_notes(body, review, sec_at):
    """'Editorial remark: …' or 'Note: the handwritten notes write …' typed mid-paragraph: cut to the block's end."""
    cuts = []
    for m in SENT_NOTE.finditer(body):
        a = m.start()
        if body.rfind('<', 0, a) > body.rfind('>', 0, a): continue
        if cuts and a < cuts[-1][1]: continue
        e = re.search(r'</(?:p|li|div|td)>|<br\s*/?>', body[m.end():])
        if not e: continue
        b = m.end() + e.start()
        t = body[a:b]
        if '<section' in t or '<h2' in t or '<h3' in t: continue
        strong = INL_STRONG.search(t[:300])
        if (m.group(1).lower().startswith('note') and not strong) or (not strong and not re.match(r'(?i)editorial|transcri|clerical|remark \(cler', m.group(1))): continue
        cuts.append((a, b))
    for a, b in reversed(cuts):
        review.append(dict(kind='note', sec=sec_at(a), text=body[a:b]))
        body = cut(body, a, b)
    return body

def bracket_end(s, a):
    op = s[a]; cl = ']' if op == '[' else ')'
    i, d, inm = a + 1, 1, False
    while i < len(s) and i - a < 4000:
        ch = s[i]
        if ch == '$': inm = not inm
        elif ch == '<' and not inm: i = s.find('>', i); continue
        elif not inm:
            if ch == op: d += 1
            elif ch == cl:
                d -= 1
                if d == 0: return i + 1
        i += 1
    return None

def strip_inline_notes(body, review, sec_at):
    """Bracketed transcription remarks typed into the text, e.g. "[Editorial note: …]" or
    "(Note: the handwritten notes write … )"; a note of the original's own author stays."""
    cuts = []
    heads = [(m.start(), m.group(1)) for m in INL_HEAD.finditer(body)]
    heads += [(m.start(), '') for m in re.finditer(r'[\[(]', body)
              if INL_STRONG.search(body[m.start():m.start() + 160]) and not INL_HEAD.match(body, m.start())]
    heads.sort()
    for a, kind in heads:
        if body.rfind('<', 0, a) > body.rfind('>', 0, a): continue      # inside a tag attribute
        if cuts and a < cuts[-1][1]: continue
        b = bracket_end(body, a)
        if not b: continue
        t = body[a:b]
        if kind == '' and not (INL_STRONG.search(t[:160]) and len(t) < 2500 and t.count('\n\n') < 2): continue
        if (kind and INL_ALWAYS.search(kind)) or INL_SRC.search(t): cuts.append((a, b))
    for a, b in reversed(cuts):
        review.append(dict(kind='note', sec=sec_at(a), text=body[a:b]))
        body = cut(body, a, b)
    return body

BLK_ALWAYS = re.compile(r'^\W*(?:Editorial|Editor\'?s? note|Clerical|Summary of (?:the )?clerical|Transcription|Transcriber|'
                        r'Notes? \((?:clerical|editorial|transcription)|Notes? on (?:the )?transcription|Scope of (?:the )?transcription|'
                        r'Source note|Correction note|Typo|Scope\\b|About this transcription)', re.I)
BLK_NOTE = re.compile(r'^\W*(?:Notes?|Remark|NB)\b', re.I)
BLK_SRC = re.compile(r'handwritten|manuscript|original (?:handout|notes|page|pdf|scan)|\bMS\.? ?p|\bsource (?:pdf|page|file|writes|has)|'
                     r'transcri|the notes (?:write|have|give|state|read)|duplicate (?:scan|page)|scanned', re.I)
BLK_META = re.compile(r'page-by-page|transcri(?!tical)|clerical (?:slips?|typos?)|margin notes? (?:are|is|appear)|redrawn natively|'
                      r'native (?:LaTeX|TikZ)|in TikZ|silently (?:normali|correct)', re.I)
LINE_DROP = re.compile(r'transcri|\b\d+[ -]pages?\)?$', re.I)

def strip_blocks(body, review, sec_at):
    """Whole paragraphs, list items and boxes that are only about the typing-up, and the
    'faithful transcription of … (8 pages)' lines on title blocks."""
    import lxml.html
    root = lxml.html.fragment_fromstring(body, create_parent='div')
    def sec_of(el):
        for a in el.iterancestors('section'): return a.get('id', '')
        return ''
    for el in list(root.iter('p', 'li', 'div')):
        if el.getparent() is None: continue
        if el.tag == 'div' and 'thm-box' not in (el.get('class') or ''): continue
        t = re.sub(r'\s+', ' ', el.text_content()).strip()
        if not t: continue
        meta = len(t) < 1200 and BLK_META.search(t) and not el.xpath('.//section|.//h2|.//h3')
        if BLK_ALWAYS.match(t) or (BLK_NOTE.match(t) and BLK_SRC.search(t[:260])) or meta:
            review.append(dict(kind='note', sec=sec_of(el), text=lxml.html.tostring(el, encoding='unicode', method='html', with_tail=False)))
            tail = el.tail; par = el.getparent(); prev = el.getprevious()
            if tail:
                if prev is not None: prev.tail = (prev.tail or '') + tail
                else: par.text = (par.text or '') + tail
            par.remove(el)
    for el in list(root.iter('p')):
        if el.find('br') is None: continue
        inner = (el.text or '') + ''.join(lxml.html.tostring(c, encoding='unicode', method='html') for c in el)
        parts = re.split(r'<br\s*/?>', inner)
        keep = [x for x in parts if not (re.search(r'transcri', re.sub(r'<[^>]+>', '', x), re.I))]
        if len(keep) == len(parts): continue
        for x in parts:
            if x not in keep: review.append(dict(kind='note', sec=sec_of(el), text=x.strip()))
        new = lxml.html.fragment_fromstring('<p>' + '<br>'.join(keep) + '</p>')
        new.tail = el.tail
        for k, v in el.attrib.items(): new.set(k, v)
        el.getparent().replace(el, new)
    out = (root.text or '') + ''.join(lxml.html.tostring(c, encoding='unicode', method='html') for c in root)
    return out

def cut(body, a, b, rep=''):
    """Remove body[a:b] and tidy only around the cut: an emptied () or [], a doubled space, a space before punctuation."""
    left, right = body[:a] + rep, body[b:]
    ml = re.search(r'[ \t]*[(\[][ \t]*$', left); mr = re.match(r'[ \t]*[)\]]', right)
    if ml and mr and not rep: left, right = left[:ml.start()], right[mr.end():]
    if left.endswith((' ', '\t')) and (right[:1] in (' ', '\t', ',', '.', ';', ':', ')') ): left = left.rstrip(' \t')
    return left + right

def strip_editorial(body, review):
    """Readers see no transcription notes: the corrected text stays, every box and 'corrected' marker
    goes, and what they said is kept in `review` (written outside the public site for the admin).
    Margin notes that belong to the original keep their words as a plain aside."""
    def sec_at(i):
        m = None
        for m in re.finditer(r'<section id="([^"]+)"', body[:i]): pass
        return m.group(1) if m else ''
    for m in reversed(list(MARK.finditer(body))):
        review.append(dict(kind='correction', sec=sec_at(m.start()), text=m.group(1)))
        body = cut(body, m.start(), m.end())
    while True:
        sp = box_spans(body)
        if not sp: break
        a, b = sp[-1]
        box = body[a:b]
        if box.startswith('<span class="ed-fix"'):
            body = body[:a] + re.sub(r'^<span[^>]*>|</span>$', '', box) + body[b:]; continue
        k = KEEP_LBL.match(box)
        if k:
            inner = box[k.end():-len('</span>')]
            body = body[:a] + f'<span class="margin-note"><em>Margin note:</em> {inner}</span>' + body[b:]; continue
        end = b
        if re.search(r'Note[^<]*\):\s*</span>\s*</span>$', box) or \
           re.fullmatch(r'<span class="ednote[^"]*"><span class="ednote-lbl">Note:</span>\s*[^<]{0,70}\)\s*</span>', box):
            m = re.search(r'</(?:p|div|li|td)>', body[b:b + 1500])
            if m: end = b + m.start()
        review.append(dict(kind='note', sec=sec_at(a), text=body[a:end]))
        body = cut(body, a, end)
    body = strip_inline_notes(body, review, sec_at)
    body = strip_sentence_notes(body, review, sec_at)
    body = strip_source_sentences(body, review, sec_at)
    body = strip_blocks(body, review, sec_at)
    body = re.sub(r'/\*\s*(?:Clerical|Editorial|Transcri)[^*]*\*/', '', body)
    for m in reversed(list(re.finditer(r'<section id="[^"]*" class="note-(?:sec|subsec)">\s*<h[23][^>]*>(?:(?!</h[23]>).)*(?:Editorial Notes|Clerical|Handwritten Slips)(?:(?!</h[23]>).)*</h[23]>.*?</section>', body, re.S))):
        review.append(dict(kind='note', sec='', text=m.group(0))); body = body[:m.start()] + body[m.end():]
    for pat in (r'Fully transcribed (?:handwritten|typed) ', r'\s*Problems are transcribed in the exact order they appear in the manuscript\.',
                r'\s*Figure faithfully recreated from handwritten sketch on PDF p\.\s*\d+\.'):
        body = re.sub(pat, '', body)
    body = body.replace('>Editorial Index of Programs<', '>Index of Programs<')
    body = re.sub(r'<(p|div)( class="[^"]*")?>\s*</\1>', '', body)
    return body

def write_review(d, review):
    """Admin-only review page of everything taken out of the public notes."""
    os.makedirs(d, exist_ok=True)
    n_c = sum(1 for _, it in review.values() for r in it if r['kind'] == 'correction')
    n_n = sum(1 for _, it in review.values() for r in it if r['kind'] == 'note')
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta name="robots" content="noindex"><title>VBMath notes: editor review (private)</title>',
           '<script>MathJax={tex:{inlineMath:[["$","$"],["\\\\(","\\\\)"]]}}</script>',
           '<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-svg.js"></script>',
           '<style>body{font:16px/1.55 system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#222}'
           'h2{margin-top:2em;font-size:19px}h2 a{font-weight:400;font-size:14px;margin-left:8px}'
           'li{margin:8px 0}.k{display:inline-block;font-size:12px;font-weight:600;border-radius:9px;padding:0 7px;margin-right:6px}'
           '.correction .k{background:#dcf3e2;color:#145c2c}.note .k{background:#fdf0c8;color:#7a5600}.s{color:#777;font-size:13px}</style></head><body>',
           f'<h1>Editor review: typed notes</h1><p>Private. Readers of VBMath do not see any of this. {n_c} corrections were made in the text (each line says what the original had) and {n_n} transcription notes were taken out.</p>']
    for slug in sorted(review, key=lambda k: review[k][0]):
        title, items = review[slug]
        if not items: continue
        out.append(f'<h2>{H.escape(title)} <a href="https://vbmath.pages.dev/notes/{slug}/">open note</a></h2><ul>')
        for r in reversed(items):
            lbl = 'corrected' if r['kind'] == 'correction' else 'note'
            sec = f' <span class="s">§ {H.escape(r["sec"])}</span>' if r['sec'] else ''
            out.append(f'<li class="{r["kind"]}"><span class="k">{lbl}</span>{r["text"]}{sec}</li>')
        out.append('</ul>')
    out.append('</body></html>')
    open(os.path.join(d, 'notes-review.html'), 'w', encoding='utf-8').write('\n'.join(out))
    json.dump({k: dict(title=t, items=list(reversed(i))) for k, (t, i) in review.items() if i},
              open(os.path.join(d, 'notes-review.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

def plain(s):
    s = re.sub(r'<[^>]+>', ' ', s)
    s = re.sub(r'\\[a-zA-Z]+', ' ', s)
    s = H.unescape(s)
    return re.sub(r'\s+', ' ', s).strip()

def sections_of(body):
    out = []
    for m in re.finditer(r'<section id="([^"]+)" class="note-(sec|subsec)">(.*?)</section>', body, re.S):
        sid, lvl, inner = m.groups()
        hm = re.search(r'<span class="sec-num">([\d.]+)</span> <span class="sec-title">(.*?)</span>', inner, re.S)
        num, t = (hm.group(1), hm.group(2)) if hm else ('', '')
        out.append(dict(id=sid, num=num, title=t.strip(), lvl=2 if lvl == 'sec' else 3, text=plain(inner)))
    return out

# ------------------------------------------------------------------ matching
STOP = set('''a an the and or of in on to for with by as at from into its it is are be this that these those their his her
 via using use used upon over under between among about such some any all each other only also than then there where when which
 who whose how what why not no yes can may must will shall should would could one two three first second third i ii iii iv v vi
 definition definitions example examples property properties theorem theorems statement statements proof proofs only concept concepts
 introduction elementary basic simple results result related application applications method methods problem problems type types
 general various different standard idea ideas notion notions form forms find finding case cases including include etc e g ie
 without simple some study note notes unit part parts chapter section brief discussion illustration illustrations given state'''.split())
def stem(w):
    if len(w) > 5 and w.endswith('ies'): return w[:-3] + 'y'
    if len(w) > 4 and w.endswith('es') and w[-3] in 'sxz': return w[:-2]
    if len(w) > 3 and w.endswith('s') and not w.endswith(('ss', 'us', 'is')): return w[:-1]
    return w
def toks(s):
    s = s.lower().replace('’', "'")
    return [stem(w) for w in re.findall(r"[a-z][a-z'-]+", s) if len(w) > 2 and w not in STOP and stem(w) not in STOP]

class Index:
    def __init__(self, docs):
        self.docs = docs  # list of (key, title_tokens, body_tokens)
        self.tf = []; self.len = []
        df = collections.Counter()
        for _, tt, bt in docs:
            c = collections.Counter(bt);
            for w in tt: c[w] += 3
            self.tf.append(c); self.len.append(sum(c.values())); df.update(c.keys())
        self.N = len(docs); self.avg = (sum(self.len) / self.N) if self.N else 1
        self.idf = {w: math.log(1 + (self.N - d + .5) / (d + .5)) for w, d in df.items()}
    def score(self, q, i, k1=1.4, b=.6):
        s, tf, L = 0.0, self.tf[i], self.len[i]
        for w in set(q):
            f = tf.get(w, 0)
            if f: s += self.idf.get(w, 0) * f * (k1 + 1) / (f + k1 * (1 - b + b * L / self.avg))
        return s

# topic texts whose maths was lost when the syllabus PDF was read
TOPIC_FIXES = {
    'nep.mjma01.u1.t04': 'The groups of all integers modulo n and of all units modulo n',
    'nep.mjma01.u2.t10': 'Expansion of functions: Taylor’s and Maclaurin’s theorems with different forms of remainder, Maclaurin’s series of e^x, sin x, cos x, log (1 + x); Maxima and Minima',
}

def main():
    notes_idx = json.load(open(os.path.join(SRC, 'data/notes_index.json'), encoding='utf-8'))['notes']
    out_dir = os.path.join(ROOT, 'data/notes'); os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if f.endswith('.html'): os.remove(os.path.join(out_dir, f))
    stats = dict(refs_ok=0, refs_missing=0, unknown=collections.Counter(), envs=collections.Counter())
    records, svgs, docs, doc_note = [], set(), [], []
    MAC = json.load(open(os.path.join(ROOT, 'tools/notes_macros.json'), encoding='utf-8'))
    # admin-only material (checked corrections and the transcription notes) lives outside the public repo
    PRIV = os.environ.get('VBMATH_REVIEW_DIR', '/mnt/project-files/vbmath-review')
    cp = os.path.join(PRIV, 'notes_corrections.json')
    CORR = json.load(open(cp, encoding='utf-8')) if os.path.exists(cp) else {}
    REVIEW = {}
    fp = os.path.join(ROOT, 'tools/notes_fixes.json')
    FIX = json.load(open(fp, encoding='utf-8')) if os.path.exists(fp) else {}
    cst = collections.Counter()
    TITLES = json.load(open(os.path.join(ROOT, 'tools/note_titles.json'), encoding='utf-8'))
    for rec in notes_idx:
        meta = meta_for(rec)
        old_names = words(meta['title'] + ' ' + meta['file_title'] + ' ' + rec['title'] + ' ' + rec['slug'].replace('-', ' ')) | {'note', 'notes', 'msc', 'bsc', 'sem', 'cbcs', 'nep'}
        meta['short_title'] = meta['title']
        if rec['slug'] in TITLES:
            meta['title'] = TITLES[rec['slug']][0]
        page = open(os.path.join(SRC, 'notes', rec['slug'], 'index.html'), encoding='utf-8').read()
        table = dict(MAC['global']); table.update(MAC['notes'].get(rec['slug'], {}))
        body = clean_body(extract_body(page), rec['slug'], stats, table)
        body = tidy_html(restructure(body, rec['slug'], meta['title']))
        if rec['slug'] in CORR: body = apply_corrections(body, CORR[rec['slug']], cst)
        body = fix_headings(body)
        body = fix_math(body, cst)
        REVIEW[rec['slug']] = (meta['title'], []); body = strip_editorial(body, REVIEW[rec['slug']][1])
        body = hand_fixes(body, FIX.get(rec['slug'], []), cst)
        body = tidy_text(body, cst)
        body = clean_section_titles(body, old_names, 'Worked problems' if meta['kind'] == 'Problems' else meta['title'], cst)
        for k, jid in enumerate(dict.fromkeys(re.findall(r'<section id="((?:text)?colou?r-[a-z0-9-]+)"', body))):
            nid = 'main' if k == 0 else f'main-{k + 1}'
            body = body.replace(f'id="{jid}"', f'id="{nid}"').replace(f'href="#{jid}"', f'href="#{nid}"')
        svgs.update(re.findall(r'src="/notes/svg/([^"]+)"', body))
        secs = sections_of(body)
        open(os.path.join(out_dir, rec['slug'] + '.html'), 'w', encoding='utf-8').write(body.strip() + '\n')
        meta['subject'] = subject(meta.pop('short_title') + ' ' + rec['title'])
        if len(TITLES.get(rec['slug'], [])) > 1: meta['subject'] = TITLES[rec['slug']][1]
        meta['sections'] = [[s['id'], s['num'], s['title'] or meta['title'], s['lvl']] for s in secs]
        meta['figures'] = len(re.findall(r'<figure class="note-fig"', body))
        meta['words'] = sum(len(s['text'].split()) for s in secs)
        records.append(meta)
        for s in secs:
            docs.append(((rec['slug'], s['id']), toks(plain(s['title'])), toks(s['text'])))
    idx = Index(docs)
    by_note = collections.defaultdict(list)
    for i, d in enumerate(docs): by_note[d[0][0]].append(i)
    titles = {r['slug']: r for r in records}
    sec_title = {d[0]: plain(next(s[2] for s in titles[d[0][0]]['sections'] if s[0] == d[0][1])) for d in docs}

    # ---------------- syllabus
    syl = json.load(open(os.path.join(SRC, 'data/syllabus.json'), encoding='utf-8'))['courses']
    books = json.load(open(os.path.join(SRC, 'data/books.json'), encoding='utf-8'))
    units, kept, linked_strong, linked_rel, total = [], 0, 0, 0, 0
    for c in syl:
        course_notes = []
        for nref in c.get('notes', []):
            m = re.search(r'/notes/([^/#]+)/', nref.get('web_url') or '')
            if m and m.group(1) in titles and m.group(1) not in course_notes: course_notes.append(m.group(1))
        cand = [i for s in course_notes for i in by_note[s]]
        topics = []
        for t in c['topics']:
            total += 1
            q = toks(t['text'])
            best, bi = 0.0, None
            for i in cand:
                sc = idx.score(q, i)
                if sc > best: best, bi = sc, i
            link, strength = None, None
            if bi is not None and q:
                _, tt, bt = docs[bi]
                have = set(tt) | set(bt)
                qset = set(q)
                wsum = sum(idx.idf.get(w, 1) for w in qset)
                cover = sum(idx.idf.get(w, 1) for w in qset if w in have) / wsum if wsum else 0
                in_title = len(qset & set(tt))
                # strong only when the section's own heading shares a word with the topic:
                # long sections contain most words, so a body-only match is shown as related
                if cover >= .6 and in_title: strength = 'strong'
                elif cover >= .45 and best >= 4: strength = 'related'
                if strength:
                    link = dict(note=docs[bi][0][0], sec=docs[bi][0][1], title=sec_title[docs[bi][0]])
                    if strength == 'strong': linked_strong += 1
                    else: linked_rel += 1
            text = TOPIC_FIXES.get(t['id'], t['text']).strip()
            text = re.sub(r'([a-z])- ([a-z])', r'\1\2', text)          # words broken across lines in the PDF
            text = text.replace('gcdand', 'gcd and').replace('criterionon', 'criterion on')
            text = re.sub(r'([a-z])\.([a-z])', r'\1. \2', text) if not re.search(r'\b[a-z]\.[a-z]\.', text) else text
            text = re.sub(r'\s*;\s*,', ';', re.sub(r'\s+,', ',', re.sub(r',\s*,', ',', text)))
            topics.append(dict(id=t['id'], text=text, link=link, strength=strength))
        prog = 'BSc' if c['programme'] == 'bsc_nep' else 'MSc'
        sem_txt = c['semester'].replace('Sem ', '')
        sems = [ROMAN[x.lower()] for x in re.findall(r'[IVX]+', sem_txt) if x.lower() in ROMAN]
        code = c['code']
        base = re.match(r'([A-Z]+)(\d+)', code)
        unit = re.search(r'\(([^)]*)\)', code)
        units.append(dict(id=c['id'], prog=prog, scheme='NEP 2025' if prog == 'BSc' else 'CBCS 2023', sem=sems[0] if sems else None, sem_label=c['semester'],
                          code=code, base=(base.group(1) + '-' + str(int(base.group(2)))) if base else code, unit=unit.group(1) if unit else '',
                          category=c.get('category') or '', title=c['title'], credits=c.get('credits'), marks=c.get('marks'),
                          notes=course_notes, volumes=[dict(title=v['title'], pages=v.get('pages'), url=v['pdf_url']) for v in c.get('volumes', [])],
                          books=[dict(title=b['title'], author=b['author'], role=b.get('role', ''), why=b.get('why', ''), free=b.get('free_url')) for b in c.get('books', [])],
                          topics=topics))
    # notes: which syllabus units point at them
    used_by = collections.defaultdict(list)
    for u in units:
        for s in u['notes']: used_by[s].append(u['id'])
    for r in records: r['units'] = used_by.get(r['slug'], [])
    json.dump(dict(units=units), open(os.path.join(ROOT, 'data/syllabus.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(dict(notes=records), open(os.path.join(out_dir, 'notes.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    write_review(PRIV, REVIEW)
    # figures
    sd = os.path.join(ROOT, 'data/notes/svg'); os.makedirs(sd, exist_ok=True)   # build_notes.py bundles them per note
    for f in os.listdir(sd):
        if f not in svgs: os.remove(os.path.join(sd, f))
    for f in svgs:
        p = os.path.join(SRC, 'notes/svg', f)
        if os.path.exists(p): shutil.copyfile(p, os.path.join(sd, f))
    print(f'{len(records)} notes, {len(svgs)} figures, {len(units)} syllabus units')
    print(f'topics {total}: strong {linked_strong}, related {linked_rel}, none {total - linked_strong - linked_rel}')
    print('refs ok', stats['refs_ok'], 'missing', stats['refs_missing'], 'lost formulas', stats.get('lost'))
    print('corrections', dict(cst))
    print('unknown macros', stats['unknown'].most_common(40))
    print('envs', stats['envs'].most_common(40))

if __name__ == '__main__':
    main()
