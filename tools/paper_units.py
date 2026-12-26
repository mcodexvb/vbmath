"""Map each past-paper question to the syllabus unit it was set for.

Labels first: a section label that names a subject ("Unit-II (Vector Calculus)") decides; otherwise the
paper's own title. Old B.Sc. CBCS papers combined subjects differently from NEP, so a label is matched to a
unit by the subject it names, never by the paper code. Where a paper (or one of its units) names no subject,
or names one that spans more than one NEP unit, each question is placed by its own topics, and only when all
its topics point to the same unit among that paper's candidates. Everything else stays unplaced.
Writes data/paper_units.json: {question id: [unit id, basis]} with basis 'label' or 'topic'.
"""
import json, os, re, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I = re.I
# (pattern, unit or tuple of candidate units, programme, code pattern or None). First match wins.
RULES = [
 # ---------------- M.Sc.
 (r'galois theory\s*-?\s*(ii|2)\b|algebraic topology', 'msc.mme41_pure', 'MSc', None),
 (r'electromagnetic|matlab', 'msc.mme41_applied', 'MSc', None),
 (r'galois theory', 'msc.mmc35.u1', 'MSc', None),
 (r'multivariable analysis', 'msc.mmc35.u2', 'MSc', None),
 (r'advance[d]? complex analysis\s*-?\s*(ii|2)\b', 'msc.mmo41_p1', 'MSc', None),
 (r'advance[d]? complex analysis', 'msc.mmo31_p1', 'MSc', None),
 (r'advance[d]? real analysis\s*-?\s*(ii|2)\b', 'msc.mmo41_p3', 'MSc', None),
 (r'advance[d]? real analysis', 'msc.mmo31_p3', 'MSc', None),
 (r'advance[d]? functional analysis\s*-?\s*(i|1)\b(?!i)', 'msc.mmo31_p2', 'MSc', None),
 (r'advance[d]? (functional analysis|topology)|theory of computation|biomathematics|meteorology|oceanography|plasma dynamics|lie group', None, 'MSc', None),
 (r'algebraic coding theory\s*-?\s*(ii|2)\b', 'msc.mmo41_p5', 'MSc', None),
 (r'algebraic coding', 'msc.mmo31_p5', 'MSc', None),
 (r'rings and modules\s*-?\s*(i|1)\b(?!i)', 'msc.mmo31_p10', 'MSc', None),
 (r'rings and modules', 'msc.mmo41_p9', 'MSc', r'MMO-41'),
 (r'computational fluid dynamics\s*-?\s*(ii|2)\b', 'msc.mmo41_a3', 'MSc', None),
 (r'computational fluid dynamics', 'msc.mmo31_a3', 'MSc', None),
 (r'magneto-?\s?hydrodynamics', 'msc.mmo41_a7', 'MSc', r'MMO-41'),
 (r'magneto-?\s?hydrodynamics', 'msc.mmo31_a8', 'MSc', r'MMO-31'),
 (r'mathematical pharmacology\s*-?\s*(ii|2)\b', 'msc.mmo41_a8', 'MSc', None),
 (r'mathematical pharmacology', 'msc.mmo31_a9', 'MSc', None),
 (r'ecological system\s*-?\s*(ii|2)\b', 'msc.mmo41_a5', 'MSc', None),
 (r'differential equations in ecology|ecological system', 'msc.mmo31_a4_a5', 'MSc', r'MMO-31'),
 (r'nonlinear differential equations?\s*-?\s*(ii|2)\b', 'msc.mmo41_a9', 'MSc', None),
 (r'nonlinear differential equations?\s*-?\s*(i|1)\b', 'msc.mmo31_a10', 'MSc', None),
 (r'critical point theory', 'msc.mmo41_a14', 'MSc', None),
 (r'value distribution', 'msc.mmo31_p12', 'MSc', None),
 (r'real analysis', 'msc.mmc11', 'MSc', None),
 (r'complex analysis', 'msc.mmc12', 'MSc', None),
 (r'linear algebra', 'msc.mmc13', 'MSc', None),
 (r'^algebra-?\s?i$|^analysis-?\s?ii$', ('msc.mmc13', 'msc.mmc23'), 'MSc', None),
 (r'abstract algebra|^algebra-?\s?ii$', 'msc.mmc23', 'MSc', None),
 (r'ordinary differential', 'msc.mmc14', 'MSc', None),
 (r'partial differential', 'msc.mmc15', 'MSc', None),
 (r'classical mechanics', ('msc.mmc24', 'msc.mmc15'), 'MSc', r'MMC-15'),
 (r'classical mechanics|lagrangian|moving coordinate', 'msc.mmc24', 'MSc', None),
 (r'methods of applied|integral transforms', 'msc.mmc16', 'MSc', None),
 (r'functional analysis', 'msc.mmc21', 'MSc', None),
 (r'topology', 'msc.mmc22', 'MSc', None),
 (r'solid mechanics|continuum mechanics', 'msc.mmc25.u1', 'MSc', None),
 (r'dynamical systems?\b', 'msc.mmc25.u2', 'MSc', None),
 (r'numerical analysis', 'msc.mmc26', 'MSc', None),
 (r'discrete mathemat', 'msc.mmc31', 'MSc', None),
 (r'mathematical statistics', 'msc.mmc32.u1', 'MSc', None),
 (r'theory of chaos|chaos', 'msc.mmc32.u2', 'MSc', None),
 (r'fluid mechanics', 'msc.mmc33', 'MSc', None),
 (r'calculus of variations|^of variations$', 'msc.mmc34.u1', 'MSc', None),
 (r'special functions|^functions$', 'msc.mmc34.u2', 'MSc', None),
 (r'differential geometry', 'msc.mmc41', 'MSc', None),
 (r'operations research', 'msc.mmc42', 'MSc', None),
 # ---------------- B.Sc.
 (r'lebesgue', 'nep.mjma17.u1', 'BSc', None),
 (r'complex analysis\s*-?\s*(ii|iii|2|3)\b', 'nep.mjma17.u2', 'BSc', None),
 (r'complex analysis', 'nep.mjma15.u1', 'BSc', None),
 (r'metric spaces?|^spaces$', 'nep.mjma15.u2', 'BSc', None),
 (r'algebra\s*-?\s*vi\b', 'nep.mjma18.u1', 'BSc', None),
 (r'functional analysis', 'nep.mjma18.u2', 'BSc', None),
 (r'hydrostatics|mechanics-?\s?iv', 'nep.mjama01.u2', 'BSc', None),
 (r'statics', 'nep.mjama01.u1', 'BSc', None),
 (r'rigid body', 'nep.mjma09.u2', 'BSc', None),
 (r'dynamics of a particle', 'nep.mjma06.u2', 'BSc', None),
 (r'ordinary differential', 'nep.mjma19.u1', 'BSc', r'MJMA-19'),
 (r'partial differential', 'nep.mjma19.u2', 'BSc', r'MJMA-19'),
 (r'differential equations\s*-?\s*(iii|3)\b', 'nep.mjma09.u1', 'BSc', None),
 (r'differential equations\s*-?\s*(ii|2)\b', 'nep.mjma06.u1', 'BSc', None),
 (r'differential equations\s*-?\s*(i|1)\b', 'nep.mjma04', 'BSc', None),
 (r'analysis\s*-?\s*v\b', 'nep.mjma12', 'BSc', None),
 (r'analysis\s*-?\s*iv\b', 'nep.mjma08', 'BSc', None),
 (r'analysis\s*-?\s*iii\b', 'nep.mjma05.u1', 'BSc', None),
 (r'analysis\s*-?\s*ii\b', 'nep.mjma03.u2', 'BSc', r'MJMA|SECMA-2'),
 (r'analysis\s*-?\s*i\b', 'nep.mjma01.u2', 'BSc', r'MJMA'),
 (r'linear algebra over', 'nep.mjma03.u1', 'BSc', None),
 (r'algebra\s*-?\s*iii\b', 'nep.mjma07', 'BSc', r'MJMA-3$|CC-6'),
 (r'^group theory$', 'nep.mjma07', 'BSc', r'CCMA-14'), (r'^ring theory$', ('nep.mjma07', 'nep.mjma14'), 'BSc', r'CCMA-14'),
 (r'^linear algebra$', 'nep.mjma11', 'BSc', None),
 (r'group theory', 'nep.mjma01.u1', 'BSc', r'MJMA-1$'),
 (r'group theory|ring theory', 'nep.mjma07', 'BSc', r'MJMA-3$'),
 (r'algebra\s*-?\s*i\b', 'nep.mjma01.u1', 'BSc', r'MJMA'),
 (r'(two|three) dimensional geometry|geometry', 'nep.mjma02.u1', 'BSc', r'^(?!GEC)'),
 (r'vector (tensor )?calcul|tensor calcul|^calculus$', 'nep.mjma02.u2', 'BSc', r'^(?!GEC)'),
 (r'tensor', 'nep.mjma02.u2', 'BSc', r'^(?!GEC)'),
 (r'probability|statistics', 'nep.mjma10.u1', 'BSc', r'^(?!GEC)'),
 (r'linear programming', 'nep.mjama03.u1', 'BSc', r'^(?!GEC)'),
 (r'mathematical model|physical system|biological system|^modelling$', 'nep.mjma13.u1', 'BSc', None),
 (r'number theory', 'nep.sec03', 'BSc', None),
 (r'programming in c|c programming', 'nep.sec01a_b', 'BSc', None),
 (r'artificial intelligence', 'nep.sec02a', 'BSc', None),
 (r'numerical (analysis|methods)', 'nep.mjma16', 'BSc', r'^(?!GEC)'),
]
RULES = [(re.compile(p, I), u, pr, re.compile(c) if c else None) for p, u, pr, c in RULES]
# Specific topic -> unit, for questions placed one by one. Only topics that belong to one unit.
TOPIC_UNIT = {
 'BSc': {
  'Analytical geometry 2D/3D': 'nep.mjma02.u1', 'Vector calculus': 'nep.mjma02.u2', 'Vector algebra': 'nep.mjma02.u2',
  'Tensors': 'nep.mjma02.u2', 'Particle dynamics': 'nep.mjma06.u2', 'Rigid-body dynamics': 'nep.mjma09.u2',
  'Statics': 'nep.mjama01.u1', 'Linear programming': 'nep.mjama03.u1', 'Transportation & assignment': 'nep.mjama03.u1',
  'Game theory & networks': 'nep.mjama03.u1', 'Number theory': 'nep.sec03', 'Probability basics': 'nep.mjma10.u1',
  'Random variables & distributions': 'nep.mjma10.u1', 'Limit theorems': 'nep.mjma10.u1', 'Estimation & inference': 'nep.mjma10.u1',
  'Descriptive statistics & regression': 'nep.mjma10.u1', 'PDE first order': 'nep.mjma09.u1',
  'PDE second order & classification': 'nep.mjma09.u1', 'Wave, heat & Laplace equations': 'nep.mjma09.u1',
  'First order ODE': 'nep.mjma04', 'Higher order linear ODE': 'nep.mjma04', 'Series solution & special functions': 'nep.mjma06.u1',
  'Metric spaces': 'nep.mjma15.u2', 'Compactness & connectedness': 'nep.mjma15.u2', 'Continuity in metric spaces': 'nep.mjma15.u2',
  'Complex numbers & functions': 'nep.mjma15.u1', 'Complex integration': 'nep.mjma15.u1',
  'Series, singularities & residues': 'nep.mjma15.u1', 'Real integrals via residues': 'nep.mjma15.u1',
  'Errors & root finding': 'nep.mjma16', 'Interpolation & differentiation': 'nep.mjma16', 'Numerical integration': 'nep.mjma16',
  'Linear systems numerics': 'nep.mjma16', 'Numerical ODE': 'nep.mjma16', 'Lebesgue measure & integration': 'nep.mjma17.u1',
  'Normed & Banach spaces': 'nep.mjma18.u2', 'Hilbert spaces': 'nep.mjma18.u2', 'Operators & fundamental theorems': 'nep.mjma18.u2',
  'Groups & subgroups': 'nep.mjma01.u1', 'Group homomorphisms & isomorphism theorems': 'nep.mjma07', 'Rings & ideals': 'nep.mjma07',
  'Polynomial rings, UFD/PID/ED': 'nep.mjma14', 'Vector spaces & subspaces': 'nep.mjma11', 'Linear transformations': 'nep.mjma11',
  'Matrices, rank & systems': 'nep.mjma03.u1', 'Riemann integration': 'nep.mjma05.u1', 'Uniform convergence & function series': 'nep.mjma08',
  'Multivariable limits & differentiation': 'nep.mjma08', 'Real numbers & completeness': 'nep.mjma01.u2',
  'Differential calculus (one variable)': 'nep.mjma01.u2', 'Group actions, Sylow & structure': 'nep.mjma20.u1',
  'Lagrangian & Hamiltonian': 'nep.mjma20.u2', 'Inner product spaces': 'nep.mjma18.u1'},
 'MSc': {
  'Vector spaces & subspaces': 'msc.mmc13', 'Linear transformations': 'msc.mmc13', 'Matrices, rank & systems': 'msc.mmc13',
  'Eigenvalues & diagonalization': 'msc.mmc13', 'Inner product spaces': 'msc.mmc13', 'Quadratic forms': 'msc.mmc13',
  'Bilinear forms & canonical forms': 'msc.mmc13', 'Groups & subgroups': 'msc.mmc23',
  'Group homomorphisms & isomorphism theorems': 'msc.mmc23', 'Group actions, Sylow & structure': 'msc.mmc23',
  'Rings & ideals': 'msc.mmc23', 'Polynomial rings, UFD/PID/ED': 'msc.mmc23', 'Fields & Galois theory': 'msc.mmc23',
  'Lagrangian & Hamiltonian': 'msc.mmc24', 'Rigid-body dynamics': 'msc.mmc24', 'Particle dynamics': 'msc.mmc24',
  'PDE first order': 'msc.mmc15', 'PDE second order & classification': 'msc.mmc15', 'Wave, heat & Laplace equations': 'msc.mmc15'},
}
# Papers whose label names no subject, checked one by one against their questions. A single unit means the
# whole paper (or that unlabelled part) is that course; a tuple means each question is placed by its topics,
# among those units only.
CURATED = [(pr, re.compile(c), re.compile(t, I), u) for pr, c, t, u in [
 ('MSc', r'^MMC-11$', r'', 'msc.mmc11'), ('MSc', r'^MMC-21$', r'', 'msc.mmc21'), ('MSc', r'^MMC-26$', r'', 'msc.mmc26'),
 ('MSc', r'^MMC-31$', r'', 'msc.mmc31'), ('MSc', r'^MMC-33$', r'', 'msc.mmc33'), ('MSc', r'^MMC-41$', r'', 'msc.mmc41'),
 ('MSc', r'^MMC-42$', r'new old', 'msc.mmc42'), ('MSc', r'^MMO-31$', r'^P-12$', 'msc.mmo31_p12'),
 ('MSc', r'^MMO-31$', r'^P-02$', 'msc.mmo31_p2'), ('MSc', r'^None$', r'^P-10$', 'msc.mmo31_p10'),
 ('MSc', r'^MMO-31\(A08\)$', r'new', 'msc.mmo31_a8'), ('MSc', r'^MMO-41$', r'^A-03$', 'msc.mmo41_a3'),
 ('MSc', r'^MMO-41\(A04\)$', r'new', 'msc.mmo41_a4'), ('MSc', r'^MMO-41\(A05\)$', r'new', 'msc.mmo41_a5'),
 ('MSc', r'^MMO-41\(A08\)$', r'new', 'msc.mmo41_a8'), ('MSc', r'^MMO-41\(A09\)$', r'new', 'msc.mmo41_a9'),
 ('MSc', r'^MMO-41\(P03\)$', r'new', 'msc.mmo41_p3'), ('MSc', r'^MMO-41\(P0?5\)$', r'^(new syllabus)?$', 'msc.mmo41_p5'),
 ('BSc', r'^CCMA-12$', r'', 'nep.mjma16'), ('BSc', r'^(CCMA|CC)-10$|^BMC-53$', r'', 'nep.mjma10.u1'),
 ('BSc', r'^CC-1$', r'', 'nep.mjma01.u2'), ('BSc', r'^(CC|CCMA)-5$', r'', 'nep.mjma05.u1'), ('BSc', r'^MJMA-7$', r'', 'nep.mjma11'),
 ('BSc', r'^CC-7$', r'', 'nep.mjma04'), ('BSc', r'^BMC-42$', r'', 'nep.mjama03.u1'), ('BSc', r'^MJMA-16$', r'^unit', 'nep.sec01a_b'),
 ('BSc', r'^BMC-22$', r'^honours$', 'nep.mjma02.u2'), ('BSc', r'', r'tensor', 'nep.mjma02.u2'),
 ('BSc', r'^MJMA-1$', r'', ('nep.mjma01.u1', 'nep.mjma01.u2')), ('BSc', r'^MJMA-2$', r'', ('nep.mjma02.u1', 'nep.mjma02.u2')),
 ('BSc', r'^MJMA-9$', r'', ('nep.mjma09.u1', 'nep.mjma09.u2')), ('BSc', r'^MJMA-15$', r'', ('nep.mjma15.u1', 'nep.mjma15.u2')),
 ('BSc', r'^MJMA-14$', r'', ('nep.mjma14', 'nep.mjma07')), ('BSc', r'^SECMA-2$', r'', ('nep.mjma02.u2', 'nep.mjma03.u2')),
 ('BSc', r'^BMC-41$', r'', ('nep.mjma05.u1', 'nep.mjma08')),
 ('BSc', r'^BMC-33$', r'', ('nep.mjma06.u2',)),
 ('BSc', r'^BMC-62$', r'', ('nep.mjma07', 'nep.mjma11')), ('BSc', r'^BMC-32$', r'', ('nep.mjma07', 'nep.mjma01.u1', 'nep.mjma11')),
 ('BSc', r'^CC-2$', r'', ('nep.mjma03.u1', 'nep.sec03')), ('BSc', r'^CC-6$', r'', ('nep.mjma07', 'nep.mjma11')),
 ('BSc', r'^CC-12$', r'', ('nep.mjma16',)), ('BSc', r'^CCMA-14$', r'', ('nep.mjma07', 'nep.mjma11', 'nep.mjma14')),
 ('BSc', r'^CCMA-2$', r'', ('nep.mjma03.u1',)),
]]
GENERIC = re.compile(r'^(honours|hons\.?|major|internal|theory|new|old|new old|old new|new syllabus|nep-?new|sem\s*-?\s*[ivx]+|unit\s*-?\s*[iv]+|paper.*|symbols and notations.*|b\d_.*|i\d\d_.*|ie_.*|)$', I)
def subject(sec):
    """The subject named in a section label, or '' when it names none."""
    s = re.sub(r'\s+', ' ', sec or '').strip()
    m = re.match(r'\(?\s*(?:unit|group)\s*[-:]?\s*(?:[ivx]+|[abc])\b\s*[:\-]?\s*(.*)$', s, I)
    if not m: m = re.match(r'\[([^\]]+)\]', s)
    if not m: return ''
    rest = re.sub(r'\(\s*(full )?marks[^()]*\)|\(\s*\+?\(?\d[^()]*\)', ' ', m.group(1), flags=I)
    groups = re.findall(r'[\(\[]\s*([^()\[\]]*?)\s*[\)\]]', rest)
    groups = [g for g in groups if g and not re.search(r'marks|^\+|^\d', g, I)]
    t = groups[0] if groups else re.sub(r'[\(\[][^()\[\]]*[\)\]]', ' ', rest)
    t = re.sub(r'\(?\s*(full )?marks.*$|question.*$|answer.*$|any .*$|handwritte.*$|\d.*$', '', t, flags=I).strip(' :-[]()')
    return '' if GENERIC.match(t) else t
def unit_no(sec):
    m = re.search(r'(?:unit|group)\s*[-:]?\s*\(?\s*([ivx]+|[abc])\b', sec or '', I)
    if not m: return None
    v = m.group(1).lower()
    return {'i': 0, 'ii': 1, 'iii': 2, 'a': 0, 'b': 1, 'c': 2}.get(v)
def match(text, prog, code):
    """All rules that match a label, in order, one unit per subject phrase."""
    out = []
    for rx, u, pr, cx in RULES:
        if pr != prog or (cx and not cx.search(code or '')): continue
        m = rx.search(text or '')
        if m: out.append((m.start(), u))
    return out
def first(text, prog, code):
    r = match(text, prog, code)
    return r[0][1] if r else False
STOP = set('mathematical and of its in a the integration integral equations manifold manifolds theory problem problems lpp game magnetized magnetised plasma plasmas application applications i ii iii iv v vi'.split())
SAME_COURSE = re.compile(r'^(integral equations|manifold theory|magneti[sz]ed plasmas?.*|game theory|its applications?|theory|problems?|lpp|ii|i)$', I)
def title_units(title, prog, code):
    """Units a paper title names, in the order they appear; '?' for a subject this table does not know."""
    t = (title or '').strip()
    if not t or GENERIC.match(t): return []
    taken, found = [], []
    for rx, u, pr, cx in RULES:
        if pr != prog or (cx and not cx.search(code or '')): continue
        for m in rx.finditer(t):
            if any(m.start() < b and a < m.end() for a, b in taken): continue
            e = m.end()
            while e < len(t) and t[e].isalnum(): e += 1
            taken.append((m.start(), e)); found.append((m.start(), u))
    left = list(t)
    for a, b in taken: left[a:b] = [' '] * (b - a)
    pos = 0
    for chunk in re.split(r'(\band\b|&|,)', ''.join(left), flags=I):
        ws = [w for w in re.findall(r'[A-Za-z]+', chunk) if w.lower() not in STOP]
        if ws: found.append((pos, '?'))
        pos += len(chunk)
    out = []
    for _, u in sorted(found, key=lambda x: x[0]):
        if u is None: u = None
        if u not in out or u == '?': out.append(u)
    return out
def place(q, tu):
    """A question's unit from its own topics, among the candidates, or None."""
    m = TOPIC_UNIT[q['prog']]
    us = {m.get(t['specific']) for t in q['topics'] if t.get('specific')}
    if not us or None in us or len(us) != 1: return None
    u = us.pop()
    return u if (tu is None or u in tu) else None
def main():
    Q = [json.loads(l) for l in open(os.path.join(ROOT, 'data/questions.jsonl'), encoding='utf-8')]
    units = {u['id'] for u in json.load(open(os.path.join(ROOT, 'data/syllabus.json'), encoding='utf-8'))['units']}
    out, why = {}, collections.Counter()
    for q in Q:
        prog = 'MSc' if q['programme'].startswith('MSc') else 'BSc'
        q['prog'] = prog
        code, title, sec = str(q.get('paper_code') or ''), (q.get('paper_title') or '').strip(), q.get('section') or ''
        if prog == 'BSc' and code.startswith('GEC'): why['generic elective, left out'] += 1; continue
        if re.match(r'\s*(answer|attempt)\b', q['text'], I) and len(q['text']) < 120: why['instruction line'] += 1; continue
        subj = subject(sec)
        u = first(subj, prog, code) if subj else False
        if u is False:
            tu = title_units(title, prog, code)
            k = unit_no(sec)
            if subj and len(tu) > 1 and k is None: k = -1          # a subject this table does not know
            if len(tu) == 1: u = tu[0]
            elif len(tu) > 1 and k is not None and 0 <= k < len(tu): u = tu[k]
            elif len(tu) > 1 and all(isinstance(x, str) and x != '?' for x in tu): u = ('topic', tuple(tu))
            else: u = ('topic', None)
            if u == '?': u = ('topic', None)
        if u == ('topic', None):
            for pr, cx, tx, cu in CURATED:
                if pr == prog and cx.search(code) and tx.search(title):
                    u = cu if isinstance(cu, str) else ('topic', cu); break
        if isinstance(u, tuple) and u and u[0] != 'topic': u = ('topic', u)
        if u is None: why['subject with no unit'] += 1; continue
        if isinstance(u, tuple):
            pu = place(q, set(u[1])) if u[1] else None
            if pu: out[q['id']] = [pu, 'topic']; why['by topic'] += 1
            else: why['unplaced'] += 1
            continue
        assert u in units, u
        out[q['id']] = [u, 'label']; why['by label'] += 1
    # A question whose topics all lie outside what its unit's papers usually ask is a stray (a mixed internal
    # paper, a mislabelled section): leave it out rather than list it under the wrong course.
    QI = {q['id']: q for q in Q}
    bro = collections.defaultdict(collections.Counter)
    for i, (u, b) in out.items():
        for t in {t['broad'] for t in QI[i]['topics']}: bro[u][t] += 1
    for i, (u, b) in list(out.items()):
        bs = {t['broad'] for t in QI[i]['topics']}
        tot = sum(bro[u].values()) or 1
        if bs and not any(bro[u][t] >= max(3, .08 * tot) for t in bs):
            del out[i]; why['stray, left out'] += 1; why['by ' + b] -= 1
    json.dump(out, open(os.path.join(ROOT, 'data/paper_units.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    print(dict(why), len(out))
if __name__ == '__main__': main()
