"""Write the notes pages, the syllabus data and their entries in the sitemap.

Called from build_site.py:  build_notes.build(page, urls)
Reads data/notes/notes.json, data/notes/<slug>.html and data/syllabus.json (made by import_notes.py).
"""
import os, re, json, html as H

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://vbmath.pages.dev'
ROMAN = ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII']
PS = {'BSc': 'B.Sc.', 'MSc': 'M.Sc.'}
PROG = {'BSc': 'B.Sc. Mathematics', 'MSc': 'M.Sc. Mathematics'}
GH_ISSUE = 'https://github.com/mcodexvb/vbmath/issues/new?template=3-report-mistake.yml'

def keep_math(s):
    """Strip tags but keep $…$ maths for MathJax."""
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', '', s))).strip()

def plain(s):
    s = re.sub(r'<[^>]+>', '', s)
    s = re.sub(r'\$([^$]*)\$', r'\1', s)
    s = re.sub(r'\\[a-zA-Z]+\s*', '', s).replace('{', '').replace('}', '')
    return re.sub(r'\s+', ' ', H.unescape(s)).strip()

def where(n):
    bits = [PS[n['prog']] + (' ' + n['scheme'] if n['prog'] == 'BSc' else '')]
    if n.get('sem'): bits.append('Semester ' + ROMAN[n['sem']])
    return ' · '.join(bits)

def norm_code(code):
    """MJMA01 (Unit I) -> MJMA1, MMO31 (P10) -> MMO31P10, SEC01A/B -> SEC1A; same rule as app.js normCode."""
    c = re.sub(r'\((?:Unit|Units)[^)]*\)', '', code)
    c = c.split('/')[0]
    c = re.sub(r'[^A-Za-z0-9]', '', c).upper()
    return re.sub(r'(?<=[A-Z])0+(?=\d)', '', c)

def svg_for_page(svg, n):
    """One dvisvgm figure made ready to sit inline in a page: no XML header or comments,
    ids made unique per figure, size left to CSS (the viewBox keeps the shape)."""
    svg = re.sub(r'<\?xml[^>]*\?>|<!--.*?-->', '', svg, flags=re.S).strip()
    pre = f'f{n}-'
    svg = re.sub(r"\bid='([^']+)'", lambda m: f"id='{pre}{m.group(1)}'", svg)
    svg = re.sub(r"href='#([^']+)'", lambda m: f"href='#{pre}{m.group(1)}'", svg)
    svg = re.sub(r"url\(#([^)]+)\)", lambda m: f"url(#{pre}{m.group(1)})", svg)
    svg = re.sub(r"(<svg[^>]*?)\s(?:width|height)='[^']*'", r'\1', svg, count=1)
    svg = re.sub(r"(<svg[^>]*?)\s(?:width|height)='[^']*'", r'\1', svg, count=1)
    svg = svg.replace('<svg ', '<svg aria-hidden="true" focusable="false" ', 1)
    return re.sub(r'>\s+<', '><', svg)

def bundle_figures(slug, body, svg_dir, out_dir):
    """Figures are not separate files on the site: each note's figures go into one
    /notes/<slug>/figs.json, which the page loads when a figure comes near the screen."""
    figs, k = {}, [0]
    def ph(m):
        name, alt = m.group(1), m.group(2)
        w = re.search(r'width="(\d+)"', m.group(0)); h = re.search(r'height="(\d+)"', m.group(0))
        p = os.path.join(svg_dir, name)
        if not os.path.exists(p): return m.group(0)
        k[0] += 1
        key = re.sub(r'\.svg$', '', name)
        figs[key] = svg_for_page(open(p, encoding='utf-8', errors='replace').read(), k[0])
        style = f' style="max-width:{w.group(1)}px;aspect-ratio:{w.group(1)}/{h.group(1)}"' if w and h else ''
        return f'<div class="fig-svg" data-fig="{key}" role="img" aria-label="{alt}"{style}></div>'
    body = re.sub(r'<img src="/notes/svg/([^"]+)" alt="([^"]*)"[^>]*>', ph, body)
    if figs:
        os.makedirs(out_dir, exist_ok=True)
        json.dump(figs, open(os.path.join(out_dir, 'figs.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    return body, len(figs)

def add_exam_blocks(body, secs):
    """After each section's own text (before its first subsection), a collapsed list of the past exam
    questions matched to it; app.js fills it with question cards when it is opened."""
    if not secs: return body, 0
    total = 0
    def blk(ids):
        return (f'<details class="sec-exams" data-qids="{",".join(ids)}"><summary><span class="sx-lbl">Asked in exams</span>'
                f'<span class="sx-n">{len(ids)} question{"s" if len(ids) != 1 else ""}</span></summary><div class="sx-list" aria-live="polite"></div></details>')
    for sid, ids in secs.items():
        m = re.search(rf'<section id="{re.escape(sid)}" class="note-(?:sec|subsec)">', body)
        if not m: continue
        nxt = re.compile(r'<section id="|</section>').search(body, m.end())
        at = nxt.start() if nxt else len(body)
        body = body[:at] + blk(ids) + '\n' + body[at:]
        total += len(ids)
    return body, total

KIND = {'s': 'Semester exam', 'i': 'Internal test'}
def past_papers(n, units_by_id, UPP):
    """A section after the note: for each syllabus unit the note covers, the past papers that set questions for
    that unit, each folding open to those questions (filled in by app.js, like the per-section exam lists)."""
    blocks = []
    for uid in n.get('units', []):
        u, papers = units_by_id.get(uid), UPP.get(uid, [])
        if not u or not papers: continue
        nq = sum(len(p[4]) for p in papers)
        def row(p):
            key, year, code, kind, qs = p
            lbl = f'{year} · {H.escape(code)} · {KIND.get(kind[0], "Paper")}' if code else f'{year} · {KIND.get(kind[0], "Paper")}'
            return (f'<details class="sec-exams pp-paper" data-qids="{",".join(qs)}"><summary><span class="sx-lbl">{lbl}</span>'
                    f'<span class="sx-n">{len(qs)} question{"s" if len(qs) != 1 else ""}</span></summary>'
                    f'<div class="sx-list" aria-live="polite"></div><p class="pp-open"><a href="/paper/{key}/">Open the whole paper</a></p></details>')
        rows = ''.join(row(p) for p in papers[:8])
        if len(papers) > 8:
            rows += f'<details class="pp-more"><summary>{len(papers) - 8} older paper{"s" if len(papers) - 8 != 1 else ""}</summary>{"".join(row(p) for p in papers[8:])}</details>'
        blocks.append(f'<div class="pp-unit"><h3><span class="pp-code">{H.escape(u["code"])}</span> {H.escape(u["title"])}'
                      f'<span class="pp-n">{nq} question{"s" if nq != 1 else ""} · {len(papers)} paper{"s" if len(papers) != 1 else ""}</span></h3>{rows}</div>')
    if not blocks: return ''
    return ('<section class="note-pp" id="past-papers" aria-labelledby="pp-h"><h2 id="pp-h">Past papers for this course</h2>'
            '<p class="pp-intro">Questions from past Visva-Bharati papers that were set for this course. Older CBCS papers combined courses '
            'differently, so from those only the questions set for this course are listed.</p>' + ''.join(blocks) + '</section>')

def note_page(n, body, units_by_id, nq=0, pp=''):
    secs = n['sections']
    toc = []
    for sid, num, title, lvl in secs:
        toc.append(f'<li class="toc-l{lvl}"><a href="#{sid}"><span class="toc-num">{num}</span><span>{title}</span></a></li>')
    units = [units_by_id[u] for u in n.get('units', []) if u in units_by_id]
    syl = ''.join(f'<a class="chip" href="/syllabus/?prog={u["prog"]}&amp;sem={u["sem"] or ""}#{u["id"]}">{H.escape(u["code"])} · {H.escape(u["title"])}</a>' for u in units[:6])
    meta = ([n['kind'] if n['kind'] != 'Lab' else 'Lab and programs'] if n['kind'] != 'Notes' else []) + [f'{len(secs)} sections' if len(secs) != 1 else '1 section']
    if n.get('figures'): meta.append(f'{n["figures"]} figures' if n['figures'] != 1 else '1 figure')
    if n.get('words'): meta.append(f'about {max(1, round(n["words"] / 220))} min read')
    if nq: meta.append(f'<a href="#" data-open-exams>{nq} exam question{"s" if nq != 1 else ""}</a>')
    if pp: meta.append('<a href="#past-papers">Past papers</a>')
    if n.get('by'): meta.append('Source: ' + ', '.join(n['by']))
    pdf = f'<a class="btn btn-ghost btn-sm" href="{H.escape(n["pdf"])}" target="_blank" rel="noopener">Original PDF</a>' if n.get('pdf') else ''
    sem_link = f'/notes/?prog={n["prog"]}' + (f'&amp;sem={n["sem"]}' if n.get('sem') else '')
    return f'''<div class="wrap note-wrap" data-note="{n['slug']}">
<nav class="crumbs"><a href="/">Home</a> / <a href="/notes/">Notes</a> / <a href="{sem_link}">{where(n)}</a></nav>
<div class="note-layout">
<aside class="note-toc" aria-label="Contents"><details open><summary>Contents <span class="muted">({len(secs)})</span></summary><ol>{''.join(toc)}</ol></details></aside>
<article class="note-doc">
<header class="note-head">
<div class="eyebrow">{where(n)} · {H.escape(n['subject'])}</div>
<h1>{H.escape(n['title'])}</h1>
<p class="note-meta">{' · '.join(meta)}</p>
<div class="note-tools">{pdf}<button class="btn btn-ghost btn-sm" type="button" data-note-print>Print or save as PDF</button><a class="btn btn-ghost btn-sm" href="{GH_ISSUE}" target="_blank" rel="noopener">Report a mistake</a></div>
{f'<div class="note-syl"><span class="flabel">On the syllabus</span><div class="row">{syl}</div></div>' if syl else ''}
</header>
<div class="note-body">
{body}
</div>
{pp}
<aside class="mqp-band" aria-label="MathQP"><div><b>Worked solutions and practice papers</b><span>MathQP has these Visva-Bharati questions with step-by-step solutions, plus papers from other universities, NET, GATE and JAM.</span></div><a class="btn btn-ghost btn-sm" href="https://mathqp.pages.dev/" target="_blank" rel="noopener">Open MathQP</a></aside>
<footer class="note-foot"><p>Typed from class notes shared by students and teachers of the Department of Mathematics, Visva-Bharati. Pages marked <span class="src-page">p.&nbsp;n</span> refer to the original. If something looks wrong, check the original PDF and <a href="{GH_ISSUE}" target="_blank" rel="noopener">tell us</a>.</p></footer>
</article>
</div>
</div>'''

def build(page, urls):
    nj = os.path.join(ROOT, 'data/notes/notes.json')
    sj = os.path.join(ROOT, 'data/syllabus.json')
    if not os.path.exists(nj) or not os.path.exists(sj):
        return
    notes = json.load(open(nj, encoding='utf-8'))['notes']
    units = json.load(open(sj, encoding='utf-8'))['units']
    by_id = {u['id']: u for u in units}
    titles = {n['slug']: n['title'] for n in notes}
    ej = os.path.join(ROOT, 'data/notes/exam_links.json')
    EX = json.load(open(ej, encoding='utf-8')) if os.path.exists(ej) else {'notes': {}, 'questions': {}}
    mj = os.path.join(ROOT, 'data/mathqp_links.json')
    MQ = json.load(open(mj, encoding='utf-8')) if os.path.exists(mj) else {'q': {}, 'sol': []}
    uj = os.path.join(ROOT, 'data/notes/unit_papers.json')
    UPP = json.load(open(uj, encoding='utf-8')) if os.path.exists(uj) else {}
    ni = {n['slug']: i for i, n in enumerate(notes)}
    secs_of = {n['slug']: {x[0] for x in n['sections']} for n in notes}
    ql = dict(n=[[n['slug'], n['title']] for n in notes],
              q={q: [ni[s], sid] for q, (s, sid) in EX['questions'].items() if s in ni and sid in secs_of[s]},
              mq={q: MQ['q'][q] for q in MQ['sol'] if q in MQ['q']},
              mp={ref: pid for pid, ref in MQ.get('papers', {}).items()},
              ul=[[uid, by_id[uid]['code'], by_id[uid]['title']] for uid in sorted(UPP) if uid in by_id], u={})
    for i, (uid, _, _) in enumerate(ql['ul']):
        for p in UPP[uid]:
            for q in p[4]: ql['u'][q] = i
    json.dump(ql, open(os.path.join(ROOT, 'site/data/qlinks.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # ---- site data for the app
    site_notes = [dict(s=n['slug'], t=n['title'], p=n['prog'], sc=n['scheme'], m=n.get('sem'), sub=n['subject'], k=n['kind'],
                       f=n.get('figures', 0), w=n.get('words', 0), by=n.get('by', []), pdf=n.get('pdf'),
                       u=n.get('units', []), x=[[sid, num, keep_math(t)] for sid, num, t, lvl in n['sections']]) for n in notes]
    site_units = []
    for u in units:
        site_units.append(dict(id=u['id'], p=u['prog'], sch=u['scheme'], m=u['sem'], ml=u['sem_label'], c=u['code'], k=norm_code(u['code']),
                               pp=[[p[0], len(p[4])] for p in UPP.get(u['id'], [])],
                               cat=u['category'], t=u['title'], cr=u.get('credits'), mk=u.get('marks'), n=u['notes'],
                               v=[[v['title'], v.get('pages'), v['url']] for v in u['volumes']],
                               b=[[b['title'], b['author'], b.get('role', ''), b.get('free')] for b in u['books']],
                               tp=[[t['id'], t['text'], (t['link'] or {}).get('note'), (t['link'] or {}).get('sec'), keep_math((t['link'] or {}).get('title', '')), {'strong': 2, 'related': 1}.get(t['strength'], 0),
                                    len(EX['notes'].get((t['link'] or {}).get('note'), {}).get((t['link'] or {}).get('sec'), [])) if t['strength'] == 'strong' else 0] for t in u['topics']]))
    os.makedirs(os.path.join(ROOT, 'site/data'), exist_ok=True)
    json.dump(dict(notes=site_notes), open(os.path.join(ROOT, 'site/data/notes.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(dict(units=site_units), open(os.path.join(ROOT, 'site/data/syllabus.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # ---- one page per note
    keep = set()
    for n in notes:
        body = open(os.path.join(ROOT, 'data/notes', n['slug'] + '.html'), encoding='utf-8').read()
        path = f'/notes/{n["slug"]}/'
        title = f'{n["title"]} · {PS[n["prog"]]} Mathematics notes · VBMath'
        secs = ', '.join(plain(s[2]) for s in n['sections'][:6])
        desc = f'{n["title"]}: typed {n["kind"].lower()} for Visva-Bharati {where(n)}, with maths and figures. Covers {secs}.'[:300]
        ld = {'@context': 'https://schema.org', '@type': 'LearningResource', 'name': n['title'], 'url': SITE + path, 'learningResourceType': 'Lecture notes',
              'educationalLevel': 'Undergraduate' if n['prog'] == 'BSc' else 'Postgraduate', 'inLanguage': 'en', 'isAccessibleForFree': True,
              'about': n['subject'], 'provider': {'@type': 'Organization', 'name': 'VBMath'}}
        body, _ = bundle_figures(n['slug'], body, os.path.join(ROOT, 'data/notes/svg'), os.path.join(ROOT, 'site/notes', n['slug']))
        body, nq = add_exam_blocks(body, EX['notes'].get(n['slug'], {}))
        page(path, title, desc, note_page(n, body, by_id, nq, past_papers(n, by_id, UPP)), ld)
        urls.append((path, '0.6'))
        keep.add(n['slug'])
    nd = os.path.join(ROOT, 'site/notes')
    for d in os.listdir(nd):
        if os.path.isdir(os.path.join(nd, d)) and d not in keep:
            import shutil; shutil.rmtree(os.path.join(nd, d))
    # ---- crawlable lists on /notes/ and /syllabus/
    groups = {}
    for n in notes: groups.setdefault((n['prog'], n.get('sem') or 0), []).append(n)
    lst = ''
    for (pg, s) in sorted(groups, key=lambda k: (k[0], k[1])):
        lst += f'<h2>{PS[pg]} {"Semester " + ROMAN[s] if s else "other"}</h2><ul>' + ''.join(f'<li><a href="/notes/{n["slug"]}/">{H.escape(n["title"])}</a></li>' for n in sorted(groups[(pg, s)], key=lambda n: n['title'])) + '</ul>'
    page('/notes/', 'Notes · VBMath', f'{len(notes)} typed class notes for Visva-Bharati B.Sc. and M.Sc. Mathematics, with maths, figures and links to the syllabus.',
         f'<div class="wrap"><h1>Notes</h1><p class="lede">{len(notes)} typed class notes for Visva-Bharati B.Sc. and M.Sc. Mathematics.</p>{lst}</div>')
    lst = ''
    for u in units:
        topics = ''.join(f'<li>{H.escape(t["text"])}' + (f' — <a href="/notes/{t["link"]["note"]}/#{t["link"]["sec"]}">{H.escape(titles[t["link"]["note"]])}</a>' if t['link'] and t['strength'] == 'strong' else '') + '</li>' for t in u['topics'])
        lst += f'<h2 id="{u["id"]}">{PS[u["prog"]]} Semester {u["sem_label"].replace("Sem ", "")} · {H.escape(u["code"])} {H.escape(u["title"])}</h2><ul>{topics}</ul>'
    page('/syllabus/', 'Syllabus · VBMath', 'Visva-Bharati B.Sc. (NEP 2025) and M.Sc. Mathematics syllabus, unit by unit, linked to typed notes and past questions; official syllabus PDFs.',
         f'<div class="wrap"><h1>Syllabus</h1><p class="lede">B.Sc. (NEP 2025) and M.Sc. Mathematics syllabus, unit by unit, with notes for each topic.</p>{lst}</div>')
    print(len(notes), 'note pages,', len(units), 'syllabus units')
