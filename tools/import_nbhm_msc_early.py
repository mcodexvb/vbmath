"""Import the typed NBHM M.Sc. scholarship papers for 2005-2015 into data/scholarship.jsonl.

Usage: python3 tools/import_nbhm_msc_early.py   (needs data/sources/nbhm-msc-2005-2019.tex)
2016-2019 come from import_scholarship.py; this script only adds 2005-2015 and leaves other lines untouched.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from import_competitive import label_choices, question

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "sources/nbhm-msc-2005-2019.tex"
HEAD = re.compile(r"\\examheader\{NBHM M\.Sc\.\\ (\d{4})\}\{([^}]*)\}\{[^}]*\}\{[^}]*\}")
NUM = re.compile(r"^[\d.()]+$")


def norm(no):
    return no.strip().strip("()").rstrip(".").strip()


def sec_name(title):
    return re.sub(r"^Section\s+\d+:\s*", "", title).strip()


def parse_key(key):
    """Answers keyed by (section, number). Numbers restart in each section, so the section is needed."""
    answers, section, current = {}, "", None
    for raw in key.splitlines():
        line = raw.strip()
        if not line or line.startswith(("\\end", "\\begin", "\\examsec")):
            continue
        head = re.match(r"^\\textbf\{([^}]+)\}\\\\$", line)
        item = re.match(r"^\\textbf\{([^}]+)\}\s*(.*)$", line)
        if head and not NUM.match(head[1]):
            section, current = sec_name(head[1]), None
        elif item and NUM.match(item[1]):
            current = (section, norm(item[1]))
            answers[current] = item[2].rstrip("\\").strip()
        elif current:
            answers[current] = (answers[current] + " " + line.rstrip("\\").strip()).strip()
    return {k: v for k, v in answers.items() if v}


def clean(tex):
    tex = re.sub(r"(?m)^%.*$", "", tex)
    tex = re.sub(r"\\(?:medskip|bigskip|smallskip)\b", "", tex)
    return tex.strip()


def rows_for(path):
    s = open(path, encoding="utf-8").read()
    rows = []
    heads = list(HEAD.finditer(s))
    for h, nxt in zip(heads, heads[1:] + [None]):
        year = int(h[1])
        if not 2005 <= year <= 2015:
            continue
        base, stop = h.end(), nxt.start() if nxt else len(s)
        k = s.find("\\examsec{Answer Key", base, stop)
        paper, key = s[base:k], s[k:stop]
        answers = parse_key(key)
        section, qs = "", []
        for m in re.finditer(r"\\examsec\{([^}]*)\}|\\qitem\{([^}]*)\}", paper):
            if m[1]:
                section = sec_name(m[1])
            else:
                qs.append((m.start(), m.end(), norm(m[2]), section))
        for j, (a, b, no, sec) in enumerate(qs):
            end = qs[j + 1][0] if j + 1 < len(qs) else len(paper)
            nxt_sec = re.search(r"\\examsec\{", paper[b:end])
            tex = clean(paper[b:b + nxt_sec.start()] if nxt_sec else paper[b:end])
            line = s.count("\n", 0, base + b) + 1
            key_ = f"nbhm-msc-{year}"
            slug = re.sub(r"[^A-Z0-9]", "", sec.upper())
            row = question("NBHM", key_, year, f"{year} · M.Sc. scholarship", no, sec, None,
                           label_choices(tex, r"\alph"), os.path.basename(SRC), line, None)
            row.update(paper_key=key_, paper_title=f"{year} · M.Sc. scholarship", id=f"{key_.upper()}-{slug}-Q{no}",
                       source_file="nbhm_msc_2005_to_2019.tex", source_scan=None)
            ans = answers.get((sec, no))
            if ans:
                row["answer"] = ans
                row["answer_origin"] = "supplied compilation"
            else:
                row["review_notes"] = ["No answer in the typed key."]
            row["full_marks"] = None
            rows.append(row)
    return rows


def main():
    rows = rows_for(os.path.join(ROOT, "data", SRC))
    for r in rows:
        if not r.get("review_notes"):
            r.pop("review_notes", None)
    keys = {r["paper_key"] for r in rows}
    path = os.path.join(ROOT, "data/scholarship.jsonl")
    kept = [l for l in open(path, encoding="utf-8").read().splitlines() if l.strip() and json.loads(l)["paper_key"] not in keys]
    with open(path, "w", encoding="utf-8") as f:
        for l in kept:
            f.write(l + "\n")
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(len(rows), "rows,", len(keys), "papers")


if __name__ == "__main__":
    main()
