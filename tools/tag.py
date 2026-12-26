"""Topic tagger for the question bank.

    python3 tools/tag.py data/questions.jsonl data/questions.jsonl

Tags come from key words in the question itself, checked against what its paper and section say
the question is about (for example "Unit-II (Vector Calculus)"). A tag from another area is kept only
when the question's own words point to it strongly. Parts with no key words of their own borrow the
most common tag of their sibling parts only when it fits the section. Tags set by hand ('manual',
'reviewed') are kept as they are."""
import json, re, sys, collections, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from topics import T
PAT = {(b, s): re.compile(r'(?<![A-Za-z])(?:' + p + ')', re.I) for b, d in T.items() for s, p in d.items()}

# what the paper title or section heading says the questions are about
CTX = [
    (r'linear algebra|matri(x|ces)|vector space', 'Linear Algebra'),
    (r'(?<!linear )algebra(?! ii: linear)|group theory|ring theory|galois|field theory|module|number theory', 'Abstract Algebra'),
    (r'differential equation|\bode\b|\bpde\b|ordinary differential|partial differential', 'Differential Equations'),
    (r'complex', 'Complex Analysis'),
    (r'metric|topolog', 'Metric Spaces & Topology'),
    (r'functional analysis', 'Functional Analysis'),
    (r'(?<!complex )(?<!functional )(?<!numerical )(?<!multivariable )analysis|lebesgue|measure theory|differential calculus|integral calculus', 'Real Analysis'),
    (r'multivariable', 'Real Analysis'),
    (r'geometr|vector(?! space)|differential calculus|integral calculus', 'Calculus & Geometry'),
    (r'tensor|differential geometry|manifold', 'Differential Geometry & Tensors'),
    (r'mechanic|dynamics of|statics|hydrostatic|rigid body|fluid|electromagnetic|moving coordinate|lagrangian|hamiltonian|plasma|magnetohydro|relativity|calculus of variations', 'Mechanics & Mathematical Physics'),
    (r'numerical|programming|computer|matlab|\bc\+\+|python|fortran', 'Numerical Analysis'),
    (r'probab|statist', 'Probability & Statistics'),
    (r'operations research|linear programming|\blpp\b|game theory|optimi', 'Optimization & Operations Research'),
    (r'graph theory|discrete|combinator|coding theory|boolean', 'Discrete Mathematics & Graph Theory'),
    (r'transform|integral equation|special function|methods of applied|calculus of variations', 'Mathematical Methods & Transforms'),
    (r'modell?ing|biolog|biomath|physical system|chaos|dynamical system|ecolog|pharmacolog|artificial intelligence|machine learning|matlab', 'Mathematical Modelling & Others'),
]
CTX = [(re.compile(p, re.I), b) for p, b in CTX]
KEEP = ('manual', 'reviewed')

def context(r):
    ti = ' '.join(x for x in (r.get('paper_title'), r.get('section')) if x)
    return {b for p, b in CTX if p.search(ti)}

def hits(r):
    txt = r['text'] + ' ' + r['latex']
    out = []
    for (b, s), p in PAT.items():
        n = len(p.findall(txt))
        if n: out.append((n, b, s))
    out.sort(key=lambda x: -x[0])
    return out

def tag(r, ctx):
    h = hits(r)
    if not h: return []
    top = h[0]
    if ctx:
        fit = [x for x in h if x[1] in ctx]
        if fit:
            keep = fit[:2]
            # a tag outside the paper's area stays only when it is clearly the strongest signal
            if top[1] not in ctx and top[0] >= 3 and top[0] >= 2 * fit[0][0]: keep = [top] + fit[:1]
        else:
            keep = [top] if top[0] >= 2 else []
    else:
        keep = [top] + [x for x in h[1:3] if x[1] == top[1] or x[0] >= 2][:1]
    return [(b, s) for n, b, s in keep]

def main(inp, out):
    R = [json.loads(l) for l in open(inp, encoding='utf-8')]
    byq = collections.defaultdict(list)
    for r in R:
        r['_ctx'] = context(r)
        byq[(r['source_file'], r['paper_index'], r.get('section'), r['qno'])].append(r)
        if r.get('topic_basis') in KEEP: continue
        r['topics'] = [{'broad': b, 'specific': s} for b, s in tag(r, r['_ctx'])]
        r['topic_basis'] = 'text' if r['topics'] else None
    for g in byq.values():
        cnt = collections.Counter((t['broad'], t['specific']) for r in g if r['topic_basis'] == 'text' for t in r['topics'][:1])
        for r in g:
            if r['topics'] or r.get('topic_basis') in KEEP: continue
            fit = [k for k, n in cnt.most_common() if not r['_ctx'] or k[0] in r['_ctx']]
            if fit:
                r['topics'] = [{'broad': fit[0][0], 'specific': fit[0][1]}]; r['topic_basis'] = 'sibling-part'
    for r in R:
        if not r['topics'] and r['_ctx']:
            b = next(b for p, b in CTX if b in r['_ctx'])
            r['topics'] = [{'broad': b, 'specific': None}]; r['topic_basis'] = 'paper-title'
        if r.get('topic_basis') not in KEEP:
            r['needs_topic_review'] = r['topic_basis'] in (None, 'paper-title')
        del r['_ctx']
    with open(out, 'w', encoding='utf-8') as f:
        for r in R: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(len(R), collections.Counter(r['topic_basis'] for r in R))
    print(collections.Counter(len(r['topics']) for r in R))

if __name__ == '__main__': main(*sys.argv[1:3])
