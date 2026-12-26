"""Link VBMath questions and papers to the same items on MathQP (mathqp.pages.dev).

    python3 tools/sync_mathqp.py PATH/TO/mathqp

MathQP keeps every Visva-Bharati paper in data/papers/vb/*.json, and each part carries the VBMath
question id as `ref`. This writes data/mathqp_links.json:
  {"papers": {MathQP paper id: VBMath id of its first part},
   "q": {VBMath question id: "paper id#part id"},
   "sol": [VBMath question ids whose part on MathQP has a worked solution]}
Run it again whenever MathQP adds solutions, then rebuild the site."""
import json, glob, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)
q, sol, papers = {}, [], {}
for f in sorted(glob.glob(os.path.join(src, 'data/papers/vb/*.json'))):
    d = json.load(open(f, encoding='utf-8'))
    def walk(items, inherited=False):
        for it in items:
            has = inherited or ((it.get('answer') or {}).get('kind') == 'solution')
            if it.get('ref'):
                q[it['ref']] = d['id'] + '#i-' + it['id']
                papers.setdefault(d['id'], it['ref'])
                if has: sol.append(it['ref'])
            walk(it.get('parts', []), has)
    walk(d['questions'])
json.dump(dict(papers=papers, q=q, sol=sorted(set(sol))), open(os.path.join(ROOT, 'data/mathqp_links.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, separators=(',', ':'))
print(len(q), 'questions on MathQP,', len(set(sol)), 'with worked solutions,', len(papers), 'papers')
