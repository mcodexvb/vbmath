"""Relate past exam questions to the note sections that teach them.

    python3 tools/link_exams.py

Reads data/questions.jsonl and data/notes/*.html; writes data/notes/exam_links.json:
  {"notes": {slug: {section_id: [question ids, newest first]}}, "questions": {question id: [slug, section_id]}}
A question is linked only when its own key words are found in one section clearly better than anywhere else
among the notes of its programme and subject; most questions about routine computation stay unlinked."""
import json, math, os, re, sys, collections, html as H
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from import_notes import toks
from tag import PAT

def sec_topics(text):
    """The few specific topics a section is mostly about, from the same key words that tag questions."""
    h = sorted(((len(p.findall(text)), s) for (b, s), p in PAT.items()), reverse=True)
    h = [(n, s) for n, s in h if n]
    return {s for n, s in h[:3] if n >= 2 or n == h[0][0]} if h else set()

SUBJ = {
    'Real Analysis': ['Real analysis', 'Topology & metric spaces'],
    'Linear Algebra': ['Linear algebra', 'Algebra'],
    'Abstract Algebra': ['Algebra'],
    'Differential Equations': ['Differential equations', 'Integral equations & transforms'],
    'Calculus & Geometry': ['Geometry, vectors & tensors', 'Real analysis'],
    'Mechanics & Mathematical Physics': ['Mechanics', 'Geometry, vectors & tensors'],
    'Metric Spaces & Topology': ['Topology & metric spaces', 'Real analysis'],
    'Numerical Analysis': ['Numerical analysis', 'Programming'],
    'Probability & Statistics': ['Probability & statistics'],
    'Discrete Mathematics & Graph Theory': ['Discrete maths & operations research', 'Algebra'],
    'Mathematical Modelling & Others': ['Modelling & biology', 'Programming', 'Differential equations'],
    'Complex Analysis': ['Complex analysis'],
    'Mathematical Methods & Transforms': ['Integral equations & transforms', 'Calculus of variations & special functions', 'Differential equations'],
    'Differential Geometry & Tensors': ['Geometry, vectors & tensors'],
    'Functional Analysis': ['Functional analysis'],
    'Optimization & Operations Research': ['Discrete maths & operations research'],
}
# words that say what a question asks for but not what it is about
QSTOP = set('''prove show find state define deduce hence obtain determine evaluate verify explain discuss write give derive
 establish compute calculate solve suppose let consider using use given following example examples true false justify answer
 mark marks either whether also every each any some all two three four five value values result results method''' .split())

def leaf_sections(body):
    """Section text without the text of its own subsections, so a question lands on the most specific heading."""
    out = []
    for m in re.finditer(r'<section id="([^"]+)" class="note-(sec|subsec)">(.*?)(?=<section id="|</section>\s*</section>|$)', body, re.S):
        sid, lvl, inner = m.groups()
        hm = re.search(r'<span class="sec-title">(.*?)</span>', inner, re.S)
        title = re.sub(r'<[^>]+>', ' ', hm.group(1)) if hm else ''
        text = H.unescape(re.sub(r'<[^>]+>', ' ', inner))
        out.append((sid, title, text))
    return out

def main():
    notes = json.load(open(os.path.join(ROOT, 'data/notes/notes.json'), encoding='utf-8'))['notes']
    Q = [json.loads(l) for l in open(os.path.join(ROOT, 'data/questions.jsonl'), encoding='utf-8')]
    docs = []                       # (slug, sid, title tokens, counter)
    for n in notes:
        body = open(os.path.join(ROOT, 'data/notes', n['slug'] + '.html'), encoding='utf-8').read()
        for sid, title, text in leaf_sections(body):
            tt = toks(title) + toks(n['title']); bt = toks(text)
            if len(bt) < 25: continue
            c = collections.Counter(bt)
            for w in tt: c[w] += 4
            docs.append((n, sid, set(tt), c, sum(c.values()), sec_topics(title + ' ' + text)))
    df = collections.Counter(w for d in docs for w in d[3])
    N = len(docs); avg = sum(d[4] for d in docs) / N
    idf = {w: math.log(1 + (N - k + .5) / (k + .5)) for w, k in df.items()}
    by_prog = collections.defaultdict(list)
    for i, d in enumerate(docs): by_prog[d[0]['prog']].append(i)

    def score(q, i, k1=1.2, b=.75):
        _, _, tt, c, L, _ = docs[i]; s = 0.0
        for w in q:
            f = c.get(w, 0)
            if f: s += idf[w] * f * (k1 + 1) / (f + k1 * (1 - b + b * L / avg))
        return s

    links = collections.defaultdict(lambda: collections.defaultdict(list)); qmap = {}; stat = collections.Counter()
    for r in Q:
        prog = 'MSc' if r['programme'].startswith('MSc') else 'BSc'
        subj = {s for t in r['topics'] for s in SUBJ.get(t['broad'], [])}
        q = [w for w in dict.fromkeys(toks(r['text'] + ' ' + re.sub(r'\\[a-zA-Z]+|[^A-Za-z ]', ' ', r['latex']))) if w not in QSTOP and idf.get(w, 0) > 1.5]
        if len(q) < 3: stat['short'] += 1; continue
        cand = [i for i in by_prog[prog] if not subj or docs[i][0]['subject'] in subj]
        if not cand: stat['nocand'] += 1; continue
        sem = r.get('semester')
        sc = sorted(((score(q, i) * (1.3 if docs[i][0].get('sem') == sem else 1.0), i) for i in cand), reverse=True)
        best, bi = sc[0]
        found = [w for w in q if w in docs[bi][3]]
        idq = sum(idf[w] for w in q); cover = sum(idf[w] for w in found) / idq
        title_hit = any(idf.get(w, 0) > 2 for w in set(q) & docs[bi][2])
        other = next((s for s, i in sc[1:] if docs[i][0]['slug'] != docs[bi][0]['slug']), 0)
        qspec = {t['specific'] for t in r['topics'] if t['specific'] and r.get('topic_basis') in ('text', 'manual', 'reviewed')}
        stopics = docs[bi][5]
        if qspec and stopics:
            # the question and the section must be about the same thing, not just share words
            ok = bool(qspec & stopics) and title_hit and cover >= .7 and best >= 10 and best >= 1.25 * other
        else:
            ok = cover >= .85 and best >= 13 and title_hit and best >= 1.5 * other
        if not ok and cover >= .6 and best >= 9 and qspec and stopics and not (qspec & stopics): stat['topic-mismatch'] += 1
        stat['linked' if ok else 'weak'] += 1
        if ok:
            links[docs[bi][0]['slug']][docs[bi][1]].append(r['id']); qmap[r['id']] = [docs[bi][0]['slug'], docs[bi][1]]
    # only links that were checked by hand are published; anything new is listed for checking
    chk = json.load(open(os.path.join(ROOT, 'tools/exam_links_checked.json'), encoding='utf-8'))['checked']
    rej = set(json.load(open(os.path.join(ROOT, 'tools/exam_links_rejected.json'), encoding='utf-8'))['rejected'])
    new = {q: v for q, v in qmap.items() if q not in rej and chk.get(q) != v}
    if new:
        print(len(new), 'new candidate links not yet checked (not published):')
        for q, v in sorted(new.items()): print('  ', q, '->', *v)
    links = collections.defaultdict(lambda: collections.defaultdict(list)); qmap = {}
    for q, (slug, sid) in chk.items():
        links[slug][sid].append(q); qmap[q] = [slug, sid]
    stat['published'] = len(qmap)
    yr = {r['id']: (r['year'], r['id']) for r in Q}
    out = {s: {sid: sorted(v, key=lambda x: yr[x], reverse=True) for sid, v in secs.items()} for s, secs in links.items()}
    json.dump(dict(notes=out, questions=qmap), open(os.path.join(ROOT, 'data/notes/exam_links.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    print(dict(stat), len(out), 'notes with exam questions')

if __name__ == '__main__': main()
