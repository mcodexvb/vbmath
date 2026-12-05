"""Make the share images (Open Graph cards, 1200×630) in site/assets/og/.

Needs: playwright with Chromium, the site served locally (python3 -m http.server 8771 in site/),
the fonts from npm (@fontsource/fraunces, inter, jetbrains-mono, stix-two-text) in OG_FONTS, and MathJax 3 (es5 folder) in MJ.
    python3 tools/og/make_og.py [--base http://127.0.0.1:8771] [name ...]
Each card shows something from its own page (PANEL); the gallery card shows a live exhibit.
"""
import json, os, sys, urllib.parse
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'site/assets/og')
FONTS = os.environ.get('OG_FONTS', '/tmp/og/node_modules/@fontsource')
args = sys.argv[1:]
BASE = 'http://127.0.0.1:8771'
if '--base' in args:
    i = args.index('--base'); BASE = args[i + 1]; del args[i:i + 2]

# name: (kicker, title, subtitle, footer, exhibit, parameters)
CARDS = {
    'home':      ('Visva-Bharati · Mathematics', 'Question papers, typed and searchable', 'B.Sc. and M.Sc. papers from 2016 to 2026, written in LaTeX and linked to the original scans.', '7,700+ questions', 'portrait', {'n': 60}),
    'papers':    ('Question papers', 'Every paper, by semester and year', 'B.Sc. Semesters I–VIII and M.Sc. Semesters I–IV, each paper typed with its original scan.', '450+ papers', 'roots', {'n': 8}),
    'search':    ('Search', 'Find any question in seconds', 'Search by words, topic, semester, year, paper code or marks. Spelling slips are forgiven.', '7,700+ questions', 'newton', {}),
    'topics':    ('Topics and trends', 'What gets asked, year by year', 'How often each area of mathematics appears in Visva-Bharati papers.', 'Topics and trends', 'logistic', {}),
    'scans':     ('Original scans', 'The papers as they were printed', 'Scanned Visva-Bharati mathematics question papers from 2004 onwards.', 'Scanned papers', 'sierpinski', {}),
    'exams':     ('Competitive exams', 'JAM, NET, GATE, NBHM and TIFR', 'Previous papers for the national examinations, typed and searchable alongside the university papers.', 'Competitive papers', 'rocket', {}),
    'syllabus':  ('Syllabus', 'What each semester covers', 'B.Sc. and M.Sc. Mathematics syllabi: NEP 2025, CBCS 2020 and 2017; NET and JAM syllabi.', 'Syllabi', 'bezier', {}),
    'notes':     ('Notes', 'Class notes from former students', 'Notes from the Department of Mathematics, Visva-Bharati, shared to help everyone revise.', 'Class notes', 'eddy', {}),
    'learn':     ('Books and videos', 'Where to read and watch next', 'Recommended textbooks, video courses and useful websites for mathematics students.', 'Resources', 'spiro', {'k': 7, 'd': .6}),
    'people':    ('People', 'Department of Mathematics', 'Faculty of the Department of Mathematics, Visva-Bharati, Santiniketan.', 'People', 'epicycloid', {'k': 5}),
    'guides':    ('Guides', 'Guides for students', 'Scholarships, admission, reaching Santiniketan, LaTeX and Ph.D. thesis submission.', 'Guides', 'satellite', {}),
    'contribute':('Contribute', 'Help the archive grow', 'Send question papers, type questions, fix topic tags or share solutions.', 'Student-run', 'square', {'N': 7}),
    'about':     ('About', 'A student-run archive', 'VBMath collects Visva-Bharati mathematics question papers so that every student can find them.', 'About VBMath', 'pendulum', {}),
    'tools':     ('Tools', 'CLab and tools for mathematics', 'Write and run C in the browser, plus free tools for computing, LaTeX and research.', 'Tools', 'vanderpol', {'mu': 2}),
    'gallery':   ('VBMath Lab', 'Mathematics you can play with', 'Live simulations, each with its equation, a short explanation and controls to change it.', '25 live exhibits', 'clifford', {}),
    'maker':     ('Question Maker', 'Build a question paper', 'Collect questions, arrange them by drag and drop, set marks, and download an A4 paper or its LaTeX.', 'Question Maker', 'lissajous', {'a': 5, 'b': 4}),
}


# ---- what each card shows on the right: something from that page, not a gallery still (only the gallery card keeps one)
import collections, html
E = html.escape
D = lambda n: json.load(open(os.path.join(ROOT, 'site/data', n), encoding='utf-8'))
PAP = D('papers.json'); QS = D('questions.json'); CONTENT = D('content.json')
NP, NQ = len(PAP['papers']), sum(1 for q in QS if not q[12])
NC = len(D('competitive-catalog.json'))
def sheet(head, title, qs):
    return (f'<div class="sheet"><div class="hd">{E(head)}</div><div class="tt">{E(title)}</div><div class="rl"></div>'
            + ''.join(f'<div class="q"><b>{E(n)}</b><span>{t}</span><i class="m">{E(m)}</i></div>' for n, t, m in qs) + '</div>')
PS = {'BSc': 'B.Sc.', 'MSc': 'M.Sc.'}
ROM = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII']
def real(key, k):
    # the opening questions of a real paper
    i = next(i for i, p in enumerate(PAP['papers']) if p['key'] == key)
    qs = [x for x in QS if x[0] == i and not x[12]][:k]
    return [(x[2] + (f'({x[3]})' if x[3] else ''), x[6], f'{x[4]:g}' if x[4] else '') for x in qs]
def found(word, k):
    # real search results for a word, newest first, short questions only
    P = PAP['papers']; out = []
    for x in sorted(QS, key=lambda x: -P[x[0]]['year']):
        p = P[x[0]]
        if word in x[6].lower().replace(' ', '-') and len(x[6]) < 130 and '\\begin' not in x[6] and p['code'] not in [o[0] for o in out]:
            out.append((p['code'], f"{PS[p['prog']]} Sem {ROM[p['sem']]} · {p['year']}" + (f" · asked {len(x[11])} times" if len(x[11]) > 1 else ''), x[6]))
        if len(out) == k: break
    return ''.join(f'<div class="hit"><div class="src"><b>{E(c)}</b> · {E(m)}</div>{t}</div>' for c, m, t in out)
def heat():
    P, TL, BR = PAP['papers'], PAP['topics'], PAP['broad']
    c = collections.Counter(); per = collections.Counter()
    for x in QS:
        y = P[x[0]]['year']
        if y < 2018 or y > 2025: continue
        per[y] += 1
        for t in x[7]: c[(TL[t][0], y)] += 1
        for b in x[8]: c[(BR[b], y)] += 1
    tot = collections.Counter()
    for (b, y), n in c.items(): tot[b] += n
    areas = [b for b, _ in tot.most_common(7)]; ys = list(range(2018, 2026))
    v = {(b, y): c[(b, y)] / per[y] for b in areas for y in ys if per[y]}; mx = max(v.values())
    short = {'Mechanics & Mathematical Physics': 'Mechanics', 'Metric Spaces & Topology': 'Topology', 'Calculus & Geometry': 'Calculus', 'Discrete Mathematics & Graph Theory': 'Discrete maths', 'Differential Equations': 'Differential eqns'}
    return ('<table class="hm"><thead><tr><th></th>' + ''.join(f'<th>{str(y)[2:]}</th>' for y in ys) + '</tr></thead><tbody>'
            + ''.join(f'<tr><th>{E(short.get(b, b))}</th>' + ''.join(f'<td style="--v:{v.get((b, y), 0) / mx:.2f}"></td>' for y in ys) + '</tr>' for b in areas) + '</tbody></table>')
PANEL = {
  'home': '<div class="pn"><h4>From the archive</h4>' + sheet('Visva-Bharati · Mathematics', 'MJMA-3 Algebra III · 2025', real('bsc-2-2025-s-1', 3)) +
      f'<div class="tiles"><div class="tile"><b>{NP}</b><span>papers</span></div><div class="tile"><b>{NQ:,}</b><span>questions</span></div><div class="tile g"><b>{NC}</b><span>exam papers</span></div><div class="tile g"><b>2004</b><span>scans from</span></div></div></div>',
  'papers': '<div class="pn"><h4>B.Sc. · four-year programme</h4><div class="tiles">' + ''.join(f'<div class="tile"><b>{r}</b><span>Semester</span></div>' for r in 'I II III IV V VI VII VIII'.split()) +
      '</div><h4>M.Sc.</h4><div class="tiles">' + ''.join(f'<div class="tile g"><b>{r}</b><span>Semester</span></div>' for r in 'I II III IV'.split()) + '</div>'
      '<div class="chips2"><span>End-semester</span><span>Internal tests</span><span>2016 – 2026</span><span>With the original scan</span></div></div>',
  'search': '<div class="pn"><div class="sbox">Cayley theorem<em>Search</em></div><div class="chips2"><span>B.Sc.</span><span>M.Sc.</span><span>Algebra</span><span>Any year</span><span>Any marks</span></div>'
      + found('cayley', 3) + '</div>',
  'topics': '<div class="pn"><h4>Share of each year\'s questions</h4>' + heat() + '<div class="chips2"><span>Brighter = asked more</span><span>B.Sc. and M.Sc.</span></div></div>',
  'scans': '<div class="pn"><h4>Original printed papers</h4><div class="scan"><div style="text-align:center;font-weight:600">VISVA-BHARATI</div><div style="text-align:center;font-size:13px">B.Sc. (Honours) Examination · Mathematics</div>'
      + ''.join('<div class="ln" style="width:%d%%"></div>' % w for w in (92, 80, 96, 70, 88, 94, 60, 85, 90, 75)) + '<div class="stamp">SCANNED</div></div>'
      '<div class="chips2"><span>2004 onwards</span><span>Every semester</span><span>Google Drive</span></div></div>',
  'exams': '<div class="pn"><h4>National examinations</h4><div class="badges">' + ''.join(f'<div class="badge"><b>{a}</b><span>{b}</span></div>' for a, b in [
      ('IIT JAM', 'M.Sc. admission'), ('CSIR-UGC NET', 'JRF and lectureship'), ('GATE', 'Mathematics (MA)'), ('NBHM', 'M.Sc. and Ph.D. scholarships'), ('TIFR', 'Graduate School'), ('VB M.Sc.', 'Admission test')]) +
      f'</div><div class="chips2"><span>{NC} papers</span><span>Typed in LaTeX</span><span>Searchable with the university papers</span></div></div>',
  'syllabus': '<div class="pn"><h4>Syllabi</h4><div class="rows">' + ''.join(f'<div class="row"><i>{a}</i>{E(b)}<small>{c}</small></div>' for a, b, c in [
      ('UG', 'B.Sc. NEP 2020', 'from 2025–26'), ('UG', 'B.Sc. CBCS', '2020–21'), ('UG', 'B.Sc. CBCS', '2017'), ('PG', 'M.Sc. Mathematics', 'CBCS'), ('NET', 'CSIR-UGC NET', 'Mathematical Sciences'), ('JAM', 'IIT JAM', 'Mathematics')]) + '</div></div>',
  'notes': '<div class="pn"><h4>Class notes</h4><div class="note">Theorem. Every bounded sequence in $\\mathbb R$ has a convergent subsequence.<br>Proof. Let $(x_n)$ be bounded, say $|x_n|\\le M$. Bisect $[-M,M]$ …<br>Cor. A closed bounded set in $\\mathbb R$ is compact.</div>'
      '<div class="chips2"><span>Shared by former students</span><span>NEP and CBCS</span><span>Free to read</span></div></div>',
  'learn': '<div class="pn"><h4>Read and watch</h4><div class="spines">' + ''.join(f'<div class="spine" style="background:{c};height:{h}%">{E(t)}</div>' for t, c, h in [
      ('Linear Algebra', '#7fe0d2', 92), ('Real Analysis', '#f5c451', 100), ('Topology', '#c4b5fd', 80), ('Abstract Algebra', '#9bf2e4', 96), ('Complex Analysis', '#f9a8d4', 86), ('ODE', '#fcd34d', 70), ('Numerical Methods', '#86efac', 90), ('NPTEL', '#fca5a5', 76)]) +
      '</div><div class="chips2"><span>Textbooks by subject</span><span>Video courses</span><span>Useful websites</span></div></div>',
  'people': '<div class="pn"><h4>Department of Mathematics</h4><div class="rows">' + ''.join(f'<div class="row"><i>{i}</i>{E(t)}</div>' for i, t in [
      ('∂', 'Fluid dynamics and numerical analysis'), ('∿', 'Nonlinear dynamics and plasma'), ('∫', 'Analysis and functional analysis'), ('G', 'Algebra and graph theory'), ('Σ', 'Mathematical biology and modelling')]) +
      f'</div><div class="chips2"><span>{len(CONTENT["faculty"])} faculty</span><span>Retired faculty</span><span>Research scholars</span><span>Alumni</span></div></div>',
  'guides': '<div class="pn"><h4>Guides</h4><div class="rows">' + ''.join(f'<div class="row"><i>✓</i>{E(t)}<small>{E(s)}</small></div>' for t, s in [
      ('Scholarships', 'INSPIRE, CSIR, NBHM …'), ('Admission', 'B.Sc., M.Sc., Ph.D.'), ('Reaching Santiniketan', 'train, bus, stay'), ('LaTeX', 'start writing maths'), ('Ph.D. thesis submission', 'step by step')]) + '</div></div>',
  'contribute': '<div class="pn"><h4>How a paper gets here</h4><div class="steps">' + ''.join(f'<div class="step"><b>{n}</b><div>{t}<span>{s}</span></div></div>' for n, t, s in [
      (1, 'Send a paper', 'a clear photo or scan is enough'), (2, 'Type the questions', 'in LaTeX, a few at a time'), (3, 'Fix topics, add solutions', 'anyone can help'), (4, 'Reviewed and published', 'checked against the scan')]) + '</div></div>',
  'about': '<div class="pn"><h4>Run by students, for students</h4>' + f'<div class="tiles"><div class="tile"><b>{NP}</b><span>papers</span></div><div class="tile"><b>{NQ:,}</b><span>questions</span></div><div class="tile g"><b>{NC}</b><span>exam papers</span></div><div class="tile g"><b>0 ₹</b><span>to use</span></div></div>'
      '<div class="rows"><div class="row"><i>1</i>Typed from the original papers</div><div class="row"><i>2</i>Searchable by topic and year</div><div class="row"><i>3</i>Every paper linked to its scan</div><div class="row"><i>4</i>Open to corrections from anyone</div></div></div>',
  'tools': '<div class="pn"><h4>CLab · C in the browser</h4><div class="code"><span class="k">#include</span> <span class="s">&lt;stdio.h&gt;</span>\n<span class="k">int</span> main(<span class="k">void</span>) {\n  <span class="k">double</span> x = 1;            <span class="c">/* Newton: sqrt 2 */</span>\n  <span class="k">for</span> (<span class="k">int</span> i = 0; i &lt; 5; i++)\n    x = (x + 2 / x) / 2;\n  printf(<span class="s">"%.10f\\n"</span>, x);\n}</div><div class="out">$ ./a.out\n1.4142135624</div>'
      '<div class="chips2"><span>Runs on your device</span><span>LaTeX</span><span>Computing</span><span>Research tools</span></div></div>',
  'maker': '<div class="pn"><h4>Your paper, your way</h4><div class="sheet"><div class="hd">Practice paper</div><div class="tt">Real Analysis · Test 1</div><div class="rl"></div>'
      + ''.join(f'<div class="drag">{t}<i>{m}</i></div>' for t, m in [('Show that $\\sqrt 2$ is irrational.', '4'), ('Prove that every Cauchy sequence converges.', '6'), ('Test $\\sum 1/n^p$ for convergence.', '5'), ('Find $\\lim_{x\\to 0} \\frac{\\sin x}{x}$.', '3')]) +
      '</div><div class="chips2"><span>Drag to arrange</span><span>Set marks</span><span>A4 PDF</span><span>LaTeX</span></div></div>',
}

# some exhibits need longer to draw their full shape
WAIT = {'portrait': 9000, 'lorenz': 9000, 'clifford': 4000, 'eddy': 7000, 'heat': 3000, 'logistic': 5000, 'spiro': 8000, 'epicycloid': 8000, 'satellite': 5000, 'rocket': 7000, 'vanderpol': 7000, 'pendulum': 9000}
os.makedirs(OUT, exist_ok=True)
template = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'card.html'), encoding='utf-8').read()
names = args or list(CARDS)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'))
    page = browser.new_page(viewport={'width': 1200, 'height': 630}, device_scale_factor=1)
    page.route('**/__og/card.html*', lambda r: r.fulfill(status=200, content_type='text/html', body=template))
    def font(route):
        name = route.request.url.rsplit('/', 1)[1]
        family = name.split('-latin')[0]
        route.fulfill(status=200, content_type='font/woff2', body=open(f'{FONTS}/{family}/files/{name}', 'rb').read())
    page.route('**/__fonts/*', font)
    MJ = os.environ.get('MJ', '/tmp/mj/node_modules/mathjax/es5')
    page.route('**/__mj/**', lambda r: r.fulfill(status=200, content_type='application/javascript', body=open(os.path.join(MJ, r.request.url.split('/__mj/')[1].split('?')[0]), 'rb').read()))
    for name in names:
        kicker, title, sub, foot, ex, par = CARDS[name]
        q = dict(kicker=kicker, title=title, sub=sub, foot=foot, ex=ex, par=par, wait=WAIT.get(ex, 3500), panel=PANEL.get(name))
        page.goto(BASE + '/__og/card.html?q=' + urllib.parse.quote(json.dumps(q), safe=''))
        page.wait_for_selector('body[data-ready="1"]', timeout=20000)
        page.screenshot(path=os.path.join(OUT, name + '.jpg'), type='jpeg', quality=85)
        print('made', name)
    browser.close()
