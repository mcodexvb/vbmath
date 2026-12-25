#!/usr/bin/env python3
"""Import a typed-notes bundle (notes/<slug>/index.html, notes/svg/, data/*.json) into VBMath.

    python3 tools/import_notes.py PATH/TO/UNPACKED/BUNDLE

Writes
  data/notes/<slug>.html     cleaned note body, one <section> per heading
  data/notes/notes.json      one record per note (title, programme, semester, sections, …)
  data/syllabus.json         syllabus units and topics, each topic matched to note sections
  site/notes/svg/*.svg       figures used by the notes
Then run tools/build_site.py to write the pages.

Topic → note matching is done here, not taken from the bundle: each topic is matched (BM25)
against the sections of the notes listed for its course, and only kept when enough of the
topic's own words appear in that section.
"""
import os, re, sys, json, math, shutil, html as H, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notes_tex import clean_body

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)
ROMAN = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8}
TEACHERS = {'TB', 'KH', 'DB', 'JC', 'SB', 'NP', 'PC', 'PKM', 'APM', 'TRM', 'LNG', 'AKB', 'SRay', 'MMP'}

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
    """Checked slip corrections (tools/notes_corrections.json): put the corrected value in the text and
    turn the transcription box into a small 'corrected' marker that shows what the original had."""
    news, todo = [], []
    for it in items:          # every edit is located in the uncorrected text, then applied from the end
        for e in it.get('edits', []):
            if body.count(e['find']) != 1:
                stats['edit_failed'] += 1; continue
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
        if n >= len(spans): stats['box_missing'] += 1; continue
        it, (a, b) = by_n[n], spans[n]
        v = it.get('verdict')
        if v in ('fixed', 'fixed_already'):
            end = b
            # a box that holds only a label ("Clerical Note (p. 6):") has its text after it
            if re.search(r'Note[^<]*\):\s*</span>\s*</span>$', body[a:b]):
                m = re.search(r'</(?:p|div|li|td)>', body[b:b + 1500])
                if m: end = b + m.start()
            body = body[:a] + marker(it.get('was', '')) + body[end:]; stats['markers'] += 1
        elif v == 'box_wrong' and it.get('remove_box'):
            body = body[:a] + body[b:]; stats['removed'] += 1
    for k, was in enumerate(news):
        body = body.replace('{{CORR%d}}' % k, marker(was), 1); stats['new'] += 1
    return body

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
        num, t = (hm.group(1), hm.group(2)) if hm else ('', sid)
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
    CORR = json.load(open(os.path.join(ROOT, 'tools/notes_corrections.json'), encoding='utf-8')) if os.path.exists(os.path.join(ROOT, 'tools/notes_corrections.json')) else {}
    cst = collections.Counter()
    for rec in notes_idx:
        meta = meta_for(rec)
        page = open(os.path.join(SRC, 'notes', rec['slug'], 'index.html'), encoding='utf-8').read()
        table = dict(MAC['global']); table.update(MAC['notes'].get(rec['slug'], {}))
        body = clean_body(extract_body(page), rec['slug'], stats, table)
        body = tidy_html(restructure(body, rec['slug'], meta['title']))
        if rec['slug'] in CORR: body = apply_corrections(body, CORR[rec['slug']], cst)
        svgs.update(re.findall(r'src="/notes/svg/([^"]+)"', body))
        secs = sections_of(body)
        open(os.path.join(out_dir, rec['slug'] + '.html'), 'w', encoding='utf-8').write(body.strip() + '\n')
        meta['subject'] = subject(meta['title'] + ' ' + rec['title'])
        meta['sections'] = [[s['id'], s['num'], s['title'], s['lvl']] for s in secs]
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
    # figures
    sd = os.path.join(ROOT, 'site/notes/svg'); os.makedirs(sd, exist_ok=True)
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
