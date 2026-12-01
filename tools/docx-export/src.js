/* Word (.docx) export for the question maker.
   Text becomes ordinary Word runs; every $...$, \(...\), $$...$$, \[...\] and display environment
   becomes a native Word equation (Office Math, OMML), so it stays editable in Word.
   LaTeX → MathML uses Temml (MIT); MathML → OMML is done here. The package is written without a zip library.
   Build: npx esbuild src.js --bundle --minify --format=iife --outfile=docx-export.js
   Exposes window.VBDocx. */
import temml from "temml";

const MACROS = {
  "\\R": "\\mathbb{R}", "\\C": "\\mathbb{C}", "\\N": "\\mathbb{N}", "\\Z": "\\mathbb{Z}", "\\Q": "\\mathbb{Q}",
  "\\F": "\\mathbb{F}", "\\T": "\\mathbb{T}", "\\M": "\\mathcal{M}", "\\K": "\\mathbb{K}",
  "\\RePart": "\\operatorname{Re}", "\\ImPart": "\\operatorname{Im}", "\\Ker": "\\operatorname{Ker}",
  "\\tr": "\\operatorname{tr}", "\\Tr": "\\operatorname{Tr}", "\\rank": "\\operatorname{rank}", "\\sgn": "\\operatorname{sgn}",
  "\\Span": "\\operatorname{span}", "\\diag": "\\operatorname{diag}", "\\lcm": "\\operatorname{lcm}", "\\Aut": "\\operatorname{Aut}",
  "\\Hom": "\\operatorname{Hom}", "\\id": "\\operatorname{id}", "\\Var": "\\operatorname{Var}", "\\Cov": "\\operatorname{Cov}",
  "\\E": "\\mathbb{E}", "\\P": "\\mathbb{P}", "\\eps": "\\varepsilon", "\\printedmarks": "", "\\hfill": "",
};

/* ---------------- plain-text LaTeX (outside maths) ---------------- */
const SYM = {
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", varepsilon: "ε", theta: "θ", lambda: "λ", mu: "μ", pi: "π",
  sigma: "σ", phi: "φ", omega: "ω", Delta: "Δ", Omega: "Ω", Sigma: "Σ", Gamma: "Γ",
  dots: "…", ldots: "…", cdots: "⋯", textbackslash: "\\", S: "§", copyright: "©", pounds: "£", euro: "€",
  quad: " ", qquad: "  ", enspace: " ", ",": " ", ";": " ", ":": " ", "!": "", " ": " ", "/": "",
  "{": "{", "}": "}", "%": "%", "&": "&", "$": "$", "_": "_", "#": "#",
  R: "ℝ", Z: "ℤ", N: "ℕ", Q: "ℚ", C: "ℂ", LaTeX: "LaTeX", TeX: "TeX", today: "",
};
const BOLD_CMDS = /^(textbf|bf|bfseries)$/;
const ITAL_CMDS = /^(textit|emph|it|itshape|textsl|sl)$/;
const KEEP_CMDS = /^(text|textrm|textsf|texttt|textup|textnormal|mbox|underline|textsc|uline)$/;

function textRuns(src, flags) {
  flags = flags || {};
  const s = String(src || "");
  const out = [];
  const push = (t, f) => { if (t) out.push(Object.assign({ t }, flags, f || {})); };
  let i = 0;
  const group = () => {
    let depth = 0; const start = i;
    for (; i < s.length; i++) {
      if (s[i] === "\\") { i++; continue; }
      if (s[i] === "{") depth++;
      else if (s[i] === "}") { depth--; if (depth === 0) { i++; return s.slice(start + 1, i - 1); } }
    }
    return s.slice(start + 1);
  };
  const readArg = () => {
    while (s[i] === " ") i++;
    if (s[i] === "{") return group();
    if (s[i] === "[") { const e = s.indexOf("]", i); const v = s.slice(i + 1, e); i = e + 1; return v; }
    return s[i++] || "";
  };
  while (i < s.length) {
    const c = s[i];
    if (c === "\\") {
      const m = s.slice(i).match(/^\\([a-zA-Z]+\*?|[^a-zA-Z\s])/);
      if (!m) { push(" "); i++; continue; }
      const name = m[1].replace(/\*$/, "");
      i += m[0].length;
      if (BOLD_CMDS.test(name)) { if (s[i] === "{" || s[i] === " ") out.push(...textRuns(readArg(), Object.assign({}, flags, { b: true }))); else flags = Object.assign({}, flags, { b: true }); }
      else if (ITAL_CMDS.test(name)) { if (s[i] === "{" || s[i] === " ") out.push(...textRuns(readArg(), Object.assign({}, flags, { i: true }))); else flags = Object.assign({}, flags, { i: true }); }
      else if (KEEP_CMDS.test(name)) out.push(...textRuns(readArg(), flags));
      else if (/^(label|ref|cite|vspace|hspace|printedmarks|includegraphics|phantom|setlength|renewcommand)$/.test(name)) { if (s[i] === "[") readArg(); readArg(); }
      else if (name === "rule") { readArg(); readArg(); push("________"); }
      else if (name === "unreadable") { out.push(...textRuns(readArg(), flags)); }
      else if (name === "gapmark") { readArg(); push("…"); }
      else if (name === "missingglyph") push("□");
      else if (name === "\\" || name === "newline" || name === "par") push(" ");
      else if (name in SYM) push(SYM[name]);
      else if (!/^[a-zA-Z]+$/.test(name)) push(name);
      continue;
    }
    if (c === "{" || c === "}") { i++; continue; }
    if (c === "~") { push(" "); i++; continue; }
    if (c === "`" && s[i + 1] === "`") { push("“"); i += 2; continue; }
    if (c === "'" && s[i + 1] === "'") { push("”"); i += 2; continue; }
    if (c === "`") { push("‘"); i++; continue; }
    if (c === "-" && s[i + 1] === "-" && s[i + 2] === "-") { push("—"); i += 3; continue; }
    if (c === "-" && s[i + 1] === "-") { push("–"); i += 2; continue; }
    let j = i;
    while (j < s.length && !"\\{}~`".includes(s[j]) && !(s[j] === "-" && s[j + 1] === "-")) j++;
    push(s.slice(i, j).replace(/\s+/g, " "));
    i = j === i ? i + 1 : j;
  }
  return out;
}

/* ---------------- MathML → OMML ---------------- */
const xesc = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const NARY = new Set(["∑", "∏", "∐", "∫", "∬", "∭", "∮", "∯", "∰", "⋃", "⋂", "⋁", "⋀", "⨁", "⨂", "⨆"]);
const INTEGRALS = new Set(["∫", "∬", "∭", "∮", "∯", "∰"]);
const LIMFN = /^(lim|liminf|limsup|lim inf|lim sup|max|min|sup|inf|arg max|arg min|argmax|argmin|det|gcd|Pr)$/;
const ACCENT = { "ˆ": "̂", "^": "̂", "ˇ": "̌", "˙": "̇", "¨": "̈", "~": "̃", "˜": "̃", "→": "⃗", "⃗": "⃗", "´": "́", "`": "̀", "˘": "̆", "‾": "̅", "¯": "̅", "_": "̲" };
const STOP_NARY = new Set(["=", "<", ">", "≤", "≥", "≠", "≈", "≡", "→", "⇒", "⇔", "↦", ",", ";", "∈", "⊂", "⊆", "∼", "≅", "+", "−", "-", "|", "∣"]);

const kids = (el) => Array.from((el && el.children) || []);
const tag = (el) => ((el && (el.localName || el.nodeName)) || "").toLowerCase();
const txt = (el) => ((el && el.textContent) || "");
function mr(text, opts) {
  opts = opts || {};
  if (!text) return "";
  const pr = [];
  if (opts.nor) pr.push("<m:nor/>");
  if (opts.sty) pr.push(`<m:sty m:val="${opts.sty}"/>`);
  if (opts.scr) pr.push(`<m:scr m:val="${opts.scr}"/>`);
  const rPr = pr.length ? `<m:rPr>${pr.join("")}</m:rPr>` : "";
  const wPr = opts.nor ? '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>' : "";
  return `<m:r>${rPr}${wPr}<m:t xml:space="preserve">${xesc(text)}</m:t></m:r>`;
}
const wrap = (name, inner) => `<m:${name}>${inner}</m:${name}>`;
// a script that is a lone operator (ℤ₊, 0⁺) is kept as a plain symbol
const arg = (name, el) => wrap(name, !el ? "" : tag(el) === "mo" && /^[+\-−±∓*×·]$/.test(opText(el)) ? mr(opText(el), { nor: true }) : omml(el));

function variantOpts(el, text) {
  const v = el.getAttribute && el.getAttribute("mathvariant");
  if (v === "double-struck") return { scr: "double-struck", sty: "p" };
  if (v === "script") return { scr: "script" };
  if (v === "fraktur") return { scr: "fraktur" };
  if (v === "bold") return { sty: "b" };
  if (v === "bold-italic") return { sty: "bi" };
  if (v === "normal") return { sty: "p" };
  if (tag(el) === "mi" && [...text].length > 1) return { sty: "p", nor: true };
  return {};
}

const isOp = (el) => el && tag(el) === "mo";
const naryChar = (el) => { const t = el && tag(el) === "mo" ? txt(el).trim() : ""; return NARY.has(t) ? t : ""; };
const opText = (el) => (el && tag(el) === "mo" ? txt(el).trim() : "");

// Sequence of sibling nodes: large operators take what follows them as their operand.
const barOf = (el) => { const t = /^m[io]$/.test(tag(el)) ? txt(el).trim() : ""; return (t === "|" || t === "‖" || t === "∥") && !(el.getAttribute && el.getAttribute("lspace")) ? (t === "∥" ? "‖" : t) : ""; };
function seq(nodes) {
  nodes = Array.from(nodes);
  // |x| and ‖x‖ written with plain bars: make them real delimiters (Word's own form for absolute values)
  for (let k = 0; k < nodes.length; k++) {
    const b = barOf(nodes[k]);
    if (!b) continue;
    let j = k + 1;
    while (j < nodes.length && barOf(nodes[j]) !== b) j++;
    if (j < nodes.length && j > k + 1) {
      const inner = nodes.slice(k + 1, j);
      nodes.splice(k, j - k + 1, { __d: `<m:d><m:dPr><m:begChr m:val="${b}"/><m:endChr m:val="${b}"/></m:dPr>${wrap("e", seq(inner))}</m:d>` });
    }
  }
  // loose brackets, e.g. a half-open interval (0,1]: pair them into one delimiter
  const stack = [];
  for (let k = 0; k < nodes.length; k++) {
    const o = nodes[k].__d ? "" : opText(nodes[k]);
    if (o === "(" || o === "[") stack.push(k);
    else if ((o === ")" || o === "]") && stack.length) {
      const i0 = stack.pop();
      const beg = opText(nodes[i0]);
      const inner = nodes.slice(i0 + 1, k);
      nodes.splice(i0, k - i0 + 1, { __d: `<m:d><m:dPr><m:begChr m:val="${beg}"/><m:endChr m:val="${o}"/></m:dPr>${wrap("e", seq(inner))}</m:d>` });
      k = i0;
    }
  }
  // French-style open intervals ]a, b[
  for (let k = 0; k < nodes.length; k++) {
    if (nodes[k].__d || opText(nodes[k]) !== "]") continue;
    let j = k + 1;
    while (j < nodes.length && !nodes[j].__d && !/^[\[\]()]$/.test(opText(nodes[j]))) j++;
    if (j < nodes.length && j > k + 1 && !nodes[j].__d && opText(nodes[j]) === "[") {
      const inner = nodes.slice(k + 1, j);
      nodes.splice(k, j - k + 1, { __d: `<m:d><m:dPr><m:begChr m:val="]"/><m:endChr m:val="["/></m:dPr>${wrap("e", seq(inner))}</m:d>` });
    }
  }
  let out = "";
  for (let k = 0; k < nodes.length; k++) {
    const el = nodes[k];
    if (el.__d) { out += el.__d; continue; }
    const t = tag(el);
    const scripted = /^(msub|msup|msubsup|munder|mover|munderover)$/.test(t) ? kids(el)[0] : null;
    const chr = naryChar(scripted) || naryChar(el);
    if (chr) {
      const operand = [];
      let j = k + 1;
      // skip thin spaces right after the operator
      while (j < nodes.length && tag(nodes[j]) === "mspace") j++;
      for (; j < nodes.length; j++) {
        const o = opText(nodes[j]);
        if (o && STOP_NARY.has(o) && operand.length) break;
        if (naryChar(nodes[j]) || naryChar(kids(nodes[j])[0])) break;
        operand.push(nodes[j]);
      }
      out += nary(el, chr, operand);
      k = j - 1;
      continue;
    }
    // an operator with nothing after it, as in (ℚ, +): keep it as a plain symbol
    const o = opText(el);
    if (o && /^[+\-−×·±∓∘*\/=<>≤≥]$/.test(o)) {
      const next = nodes[k + 1];
      if (!next || /^[,;.)\]}]$/.test(opText(next)) || (k === 0 && nodes.length === 1)) { out += mr(o, { nor: true }); continue; }
    }
    out += omml(el);
  }
  return out;
}

function nary(el, chr, operand) {
  const t = tag(el), c = kids(el);
  let sub = null, sup = null, under = false;
  if (t === "msub" || t === "munder") sub = c[1];
  if (t === "msup" || t === "mover") sup = c[1];
  if (t === "msubsup" || t === "munderover") { sub = c[1]; sup = c[2]; }
  if (/^mu/.test(t)) under = true;
  if (!INTEGRALS.has(chr) && /^ms/.test(t) && el.getAttribute && el.getAttribute("movablelimits") !== "false") under = true;
  if (!INTEGRALS.has(chr) && !/^ms/.test(t)) under = true;
  if (!INTEGRALS.has(chr)) under = true; // Σ, Π, ⋃ … read best with limits above and below
  const pr = [`<m:chr m:val="${xesc(chr)}"/>`, `<m:limLoc m:val="${under ? "undOvr" : "subSup"}"/>`, "<m:grow m:val=\"1\"/>"];
  if (!sub) pr.push('<m:subHide m:val="1"/>');
  if (!sup) pr.push('<m:supHide m:val="1"/>');
  return `<m:nary><m:naryPr>${pr.join("")}</m:naryPr>${arg("sub", sub)}${arg("sup", sup)}${wrap("e", seq(operand))}</m:nary>`;
}

function fenced(c) {
  const first = c[0], last = c[c.length - 1];
  if (c.length < 2 || !isOp(first) || !isOp(last)) return null;
  if (first.getAttribute("fence") !== "true" || last.getAttribute("fence") !== "true") return null;
  if (first.getAttribute("form") === "postfix" || last.getAttribute("form") === "prefix") return null;
  const beg = txt(first).trim(), end = txt(last).trim();
  return `<m:d><m:dPr><m:begChr m:val="${xesc(beg)}"/><m:endChr m:val="${xesc(end)}"/><m:grow m:val="1"/></m:dPr>${wrap("e", seq(c.slice(1, -1)))}</m:d>`;
}

function omml(el) {
  if (!el) return "";
  const t = tag(el), c = kids(el);
  switch (t) {
    case "math": case "mrow": case "mstyle": case "mpadded": case "mtd": case "merror": {
      if (t === "mrow") { const f = fenced(c); if (f) return f; }
      return seq(c);
    }
    case "semantics": return omml(c[0]);
    case "annotation": case "annotation-xml": case "mphantom": case "none": return "";
    case "mi": case "mn": { const s = txt(el).replace(/^\|$/, "\u2223"); return mr(s, variantOpts(el, s)); }
    case "mo": {
      const s = txt(el).replace(/[\u2061-\u2064]/g, "").replace(/^\|$/, "\u2223");
      return mr(s);
    }
    case "mtext": case "ms": return mr(txt(el), { nor: true });
    case "mspace": {
      const w = parseFloat(el.getAttribute("width") || "0");
      const unit = (el.getAttribute("width") || "").replace(/[-\d.]/g, "");
      const em = unit === "pt" ? w / 10 : unit === "em" ? w : 0;
      return em >= 0.25 ? mr(em >= 1.5 ? "  " : em >= 0.9 ? " " : " ") : em > 0.1 ? mr(" ") : "";
    }
    case "mfrac": {
      const lt = el.getAttribute("linethickness");
      const pr = lt && parseFloat(lt) === 0 ? '<m:fPr><m:type m:val="noBar"/></m:fPr>' : "";
      return `<m:f>${pr}${arg("num", c[0])}${arg("den", c[1])}</m:f>`;
    }
    case "msqrt": return `<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/>${wrap("e", seq(c))}</m:rad>`;
    case "mroot": return `<m:rad>${arg("deg", c[1])}${arg("e", c[0])}</m:rad>`;
    case "msup": {
      if (naryChar(c[0])) return nary(el, naryChar(c[0]), []);
      return `<m:sSup>${arg("e", c[0])}${arg("sup", c[1])}</m:sSup>`;
    }
    case "msub": {
      if (naryChar(c[0])) return nary(el, naryChar(c[0]), []);
      if (tag(c[0]) === "mi" && LIMFN.test(txt(c[0]).trim())) return `<m:limLow>${arg("e", c[0])}${arg("lim", c[1])}</m:limLow>`;
      return `<m:sSub>${arg("e", c[0])}${arg("sub", c[1])}</m:sSub>`;
    }
    case "msubsup": {
      if (naryChar(c[0])) return nary(el, naryChar(c[0]), []);
      return `<m:sSubSup>${arg("e", c[0])}${arg("sub", c[1])}${arg("sup", c[2])}</m:sSubSup>`;
    }
    case "mover": {
      if (naryChar(c[0])) return nary(el, naryChar(c[0]), []);
      const a = opText(c[1]);
      if (a === "‾" || a === "¯" || a === "_") return `<m:bar><m:barPr><m:pos m:val="top"/></m:barPr>${arg("e", c[0])}</m:bar>`;
      if (a === "⏞") return `<m:groupChr><m:groupChrPr><m:chr m:val="⏞"/><m:pos m:val="top"/></m:groupChrPr>${arg("e", c[0])}</m:groupChr>`;
      if (ACCENT[a] && el.getAttribute("accent") !== "false") return `<m:acc><m:accPr><m:chr m:val="${ACCENT[a]}"/></m:accPr>${arg("e", c[0])}</m:acc>`;
      return `<m:limUpp>${arg("e", c[0])}${arg("lim", c[1])}</m:limUpp>`;
    }
    case "munder": {
      if (naryChar(c[0])) return nary(el, naryChar(c[0]), []);
      const a = opText(c[1]);
      if (a === "⏟") return `<m:groupChr><m:groupChrPr><m:chr m:val="⏟"/><m:pos m:val="bot"/></m:groupChrPr>${arg("e", c[0])}</m:groupChr>`;
      if (a === "_" || a === "‾") return `<m:bar><m:barPr><m:pos m:val="bot"/></m:barPr>${arg("e", c[0])}</m:bar>`;
      if (tag(c[0]) === "mi" && LIMFN.test(txt(c[0]).trim())) return `<m:limLow>${arg("e", c[0])}${arg("lim", c[1])}</m:limLow>`;
      return `<m:limLow>${arg("e", c[0])}${arg("lim", c[1])}</m:limLow>`;
    }
    case "munderover": {
      if (naryChar(c[0])) return nary(el, naryChar(c[0]), []);
      return `<m:limUpp><m:e><m:limLow>${arg("e", c[0])}${arg("lim", c[1])}</m:limLow></m:e>${arg("lim", c[2])}</m:limUpp>`;
    }
    case "menclose": {
      const n = el.getAttribute("notation") || "";
      if (/top/.test(n)) return `<m:bar><m:barPr><m:pos m:val="top"/></m:barPr>${wrap("e", seq(c))}</m:bar>`;
      if (/bottom/.test(n)) return `<m:bar><m:barPr><m:pos m:val="bot"/></m:barPr>${wrap("e", seq(c))}</m:bar>`;
      if (/box|roundedbox/.test(n)) return `<m:borderBox>${wrap("e", seq(c))}</m:borderBox>`;
      return seq(c);
    }
    case "mtable": {
      const rows = c.filter((r) => /^m(labeled)?tr$/.test(tag(r)));
      const cols = Math.max(1, ...rows.map((r) => kids(r).filter((d) => tag(d) === "mtd").length));
      const left = rows.some((r) => kids(r).some((d) => /tml-left/.test(d.getAttribute("class") || "")));
      const right = rows.some((r) => kids(r).some((d) => /tml-right/.test(d.getAttribute("class") || "")));
      // align*-style tables (right, left pairs) read better as stacked equations
      if (left && right && cols === 2) {
        return `<m:eqArr>${rows.map((r) => { const d = kids(r).filter((x) => tag(x) === "mtd"); return wrap("e", omml(d[0]) + omml(d[1])); }).join("")}</m:eqArr>`;
      }
      const jc = left ? "left" : "center";
      const mPr = `<m:mPr><m:mcs><m:mc><m:mcPr><m:count m:val="${cols}"/><m:mcJc m:val="${jc}"/></m:mcPr></m:mc></m:mcs></m:mPr>`;
      return `<m:m>${mPr}${rows.map((r) => {
        const d = kids(r).filter((x) => tag(x) === "mtd");
        while (d.length < cols) d.push(null);
        return wrap("mr", d.map((x) => wrap("e", x ? omml(x) : "")).join(""));
      }).join("")}</m:m>`;
    }
    case "mfenced": {
      const beg = el.getAttribute("open") ?? "(", end = el.getAttribute("close") ?? ")";
      return `<m:d><m:dPr><m:begChr m:val="${xesc(beg)}"/><m:endChr m:val="${xesc(end)}"/></m:dPr>${wrap("e", seq(c))}</m:d>`;
    }
    case "mmultiscripts": return seq(c.filter((x) => tag(x) !== "mprescripts"));
    default: return seq(c);
  }
}

const parseXml = (xml) => new DOMParser().parseFromString(xml, "application/xml");

// LaTeX maths → OMML string (an <m:oMath> or <m:oMathPara>), or null when it cannot be read.
function mathToOmml(tex, display) {
  let src = String(tex || "").replace(/\\printedmarks\{[^{}]*\}/g, "").replace(/\\hfill\b/g, "").replace(/\\(?:unreadable)\{([^{}]*)\}/g, "$1")
    .replace(/\\missingglyph\b/g, "\\square").replace(/\\gapmark\{[^{}]*\}/g, "\\dots").trim();
  if (!src) return null;
  let mathml;
  try { mathml = temml.renderToString(src, { xml: true, displayMode: !!display, throwOnError: true, macros: Object.assign({}, MACROS), trust: false }); }
  catch (e) {
    // second try: unknown commands are dropped rather than failing the whole formula
    try { mathml = temml.renderToString(src.replace(/\\(?!begin|end|left|right)([a-zA-Z]+)/g, (m, n) => (tryCmd(n) ? m : "")), { xml: true, displayMode: !!display, throwOnError: true, macros: Object.assign({}, MACROS) }); }
    catch (e2) { return null; }
  }
  const dom = parseXml(mathml);
  if (dom.getElementsByTagName("parsererror").length) return null;
  const body = omml(dom.documentElement);
  if (!body) return null;
  return display ? `<m:oMathPara><m:oMathParaPr><m:jc m:val="center"/></m:oMathParaPr><m:oMath>${body}</m:oMath></m:oMathPara>` : `<m:oMath>${body}</m:oMath>`;
}
const cmdCache = new Map();
function tryCmd(n) {
  if (cmdCache.has(n)) return cmdCache.get(n);
  let ok = true;
  try { temml.renderToString("\\" + n + "{x}{y}", { throwOnError: true, macros: Object.assign({}, MACROS) }); } catch (e) { ok = !/Undefined control sequence|Unsupported function name|Unknown/i.test(e.message); }
  cmdCache.set(n, ok);
  return ok;
}

/* ---------------- text with maths → runs ---------------- */
const MATH_RE = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\begin\{(equation|align|gather|multline|eqnarray|displaymath)(\*?)\}([\s\S]*?)\\end\{\3\4\}|\\\(([\s\S]+?)\\\)|(?<!\\)\$((?:\\\$|[^$])+?)\$/g;
function texRuns(src, flags) {
  const s = String(src || "").replace(/(^|[^\\])%[^\n]*/g, "$1")
    .replace(/\\(?:begin|end)\{(?:center|flushleft|flushright|enumerate|itemize|romanparts|quote|minipage)\}(\[[^\]]*\])?(\{[^{}]*\})?/g, " ")
    .replace(/\\item\b\s*(\[[^\]]*\])?/g, " ").replace(/\\hfill\b/g, " ").replace(/\\printedmarks\{[^{}]*\}/g, " ");
  const out = [];
  let last = 0, m;
  MATH_RE.lastIndex = 0;
  while ((m = MATH_RE.exec(s))) {
    out.push(...textRuns(s.slice(last, m.index), flags));
    let tex, display;
    if (m[1] !== undefined) { tex = m[1]; display = true; }
    else if (m[2] !== undefined) { tex = m[2]; display = true; }
    else if (m[3] !== undefined) {
      const env = m[3];
      tex = env === "equation" || env === "displaymath" ? m[5] : `\\begin{${env === "eqnarray" ? "align" : env}*}${m[5]}\\end{${env === "eqnarray" ? "align" : env}*}`;
      display = true;
    } else if (m[6] !== undefined) { tex = m[6]; display = false; }
    else { tex = m[7]; display = false; }
    const x = mathToOmml(tex, display);
    if (x) out.push({ math: x, display });
    else out.push(...fallbackRuns(tex, flags));
    last = MATH_RE.lastIndex;
  }
  out.push(...textRuns(s.slice(last), flags));
  return out;
}
// last resort for maths Temml cannot read: show the LaTeX source in italics so nothing is lost
function fallbackRuns(tex, flags) { return [Object.assign({ t: tex.trim() }, flags, { i: true })]; }

function mergeRuns(runs) {
  const res = [];
  for (const r of runs) {
    if (r.math) { res.push(r); continue; }
    if (!r.t) continue;
    const last = res[res.length - 1];
    const same = last && !last.math && !!last.b === !!r.b && !!last.i === !!r.i && last.size === r.size;
    if (same) last.t += r.t; else res.push(Object.assign({}, r));
  }
  res.forEach((r) => { if (!r.math) r.t = r.t.replace(/ {2,}/g, " ").replace(/ *\t */g, "\t"); });
  const first = res[0], lastR = res[res.length - 1];
  if (first && !first.math) first.t = first.t.replace(/^ +/, "");
  if (lastR && !lastR.math) lastR.t = lastR.t.replace(/ +$/, "");
  return res.filter((r) => r.math || r.t);
}

/* ---------------- WordprocessingML ---------------- */
function runXml(r) {
  if (r.math) return r.math;
  const rp = [];
  if (r.b) rp.push("<w:b/><w:bCs/>");
  if (r.i) rp.push("<w:i/><w:iCs/>");
  if (r.size) rp.push(`<w:sz w:val="${r.size}"/><w:szCs w:val="${r.size}"/>`);
  const pr = rp.length ? `<w:rPr>${rp.join("")}</w:rPr>` : "";
  return `<w:r>${pr}${String(r.t).split("\t").map((seg) => (seg ? `<w:t xml:space="preserve">${xesc(seg)}</w:t>` : "")).join("<w:tab/>")}</w:r>`;
}
function paraXml(p) {
  const ppr = [];
  if (p.keepNext) ppr.push("<w:keepNext/>");
  if (p.keepLines) ppr.push("<w:keepLines/>");
  if (p.tabRight) ppr.push(`<w:tabs><w:tab w:val="right" w:pos="${p.tabRight}"/></w:tabs>`);
  ppr.push(`<w:spacing w:before="${p.before ?? 0}" w:after="${p.after ?? 120}" w:line="${p.line ?? 264}" w:lineRule="auto"/>`);
  if (p.left || p.hang) ppr.push(`<w:ind w:left="${p.left || 0}"${p.hang ? ` w:hanging="${p.hang}"` : ""}/>`);
  if (p.align) ppr.push(`<w:jc w:val="${p.align}"/>`);
  return `<w:p><w:pPr>${ppr.join("")}</w:pPr>${(p.runs || []).map(runXml).join("")}</w:p>`;
}
function tableXml(t) {
  const cols = Math.max(...t.rows.map((r) => r.length));
  const width = Math.min(9638 - (t.left || 0), cols * 1600);
  const cw = Math.floor(width / cols);
  const b = '<w:top w:val="single" w:sz="4" w:color="000000"/><w:left w:val="single" w:sz="4" w:color="000000"/><w:bottom w:val="single" w:sz="4" w:color="000000"/><w:right w:val="single" w:sz="4" w:color="000000"/><w:insideH w:val="single" w:sz="4" w:color="000000"/><w:insideV w:val="single" w:sz="4" w:color="000000"/>';
  return `<w:tbl><w:tblPr><w:tblW w:w="${width}" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>${b}</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>${'<w:gridCol w:w="' + cw + '"/>'.repeat(cols)}</w:tblGrid>${t.rows.map((r) => `<w:tr>${Array.from({ length: cols }, (_, k) => `<w:tc><w:tcPr><w:tcW w:w="${cw}" w:type="dxa"/></w:tcPr>${paraXml({ runs: mergeRuns(texRuns(r[k] || "")), align: "center", after: 0 })}</w:tc>`).join("")}</w:tr>`).join("")}</w:tbl>${paraXml({ runs: [], after: 60 })}`;
}

/* ---------------- zip (stored) ---------------- */
const CRC_TABLE = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
const crc32 = (bytes) => { let c = 0xffffffff; for (let i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
function zip(files) {
  const enc = new TextEncoder(), chunks = [], central = [];
  let offset = 0;
  const u16 = (v) => [v & 0xff, (v >>> 8) & 0xff], u32 = (v) => [v & 0xff, (v >>> 8) & 0xff, (v >>> 16) & 0xff, (v >>> 24) & 0xff];
  const d = new Date(), tm = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1), dt = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
  for (const [name, text] of files) {
    const nb = enc.encode(name), data = enc.encode(text), crc = crc32(data);
    const local = [...u32(0x04034b50), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(tm), ...u16(dt), ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(nb.length), ...u16(0)];
    chunks.push(new Uint8Array(local), nb, data);
    central.push([new Uint8Array([...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(tm), ...u16(dt), ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(nb.length), ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(0), ...u32(offset)]), nb]);
    offset += local.length + nb.length + data.length;
  }
  let size = 0;
  for (const [h, nb] of central) { chunks.push(h, nb); size += h.length + nb.length; }
  chunks.push(new Uint8Array([...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(central.length), ...u16(central.length), ...u32(size), ...u32(offset), ...u16(0)]));
  return new Blob(chunks, { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
}

const NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"';
const STYLES = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles ${NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style><w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:tblPr><w:tblCellMar><w:left w:w="108" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style></w:styles>`;
const SETTINGS = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings ${NS}><w:defaultTabStop w:val="567"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat><m:mathPr><m:mathFont m:val="Cambria Math"/><m:brkBin m:val="before"/><m:smallFrac m:val="0"/><m:dispDef/><m:lMargin m:val="0"/><m:rMargin m:val="0"/><m:defJc m:val="centerGroup"/><m:intLim m:val="subSup"/><m:naryLim m:val="undOvr"/></m:mathPr></w:settings>`;
const CONTENT_TYPES = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>`;
const ROOT_RELS = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>`;
const DOC_RELS = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/></Relationships>`;

const flat = (list) => list.flatMap((p) => (p && p.group ? flat(p.group) : [p]));
function documentXml(paragraphs) {
  const body = flat(paragraphs).map((p) => {
    if (p.rule) return '<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="000000"/></w:pBdr><w:spacing w:before="0" w:after="160"/></w:pPr></w:p>';
    if (p.table) return tableXml(p);
    return paraXml(p);
  }).join("");
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ${NS}><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>`;
}
function build(paragraphs, title) {
  const now = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
  const core = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>${xesc(title || "Question paper")}</dc:title><dcterms:created xsi:type="dcterms:W3CDTF">${now}</dcterms:created></cp:coreProperties>`;
  return zip([["[Content_Types].xml", CONTENT_TYPES], ["_rels/.rels", ROOT_RELS], ["word/document.xml", documentXml(paragraphs)], ["word/styles.xml", STYLES], ["word/settings.xml", SETTINGS], ["word/_rels/document.xml.rels", DOC_RELS], ["docProps/core.xml", core]]);
}

/* ---------------- question helpers ---------------- */
// Splits text at its first list: lead text, the \item texts, and the label option.
function splitParts(src) {
  const s = String(src || "");
  const m = s.match(/\\begin\{(enumerate|itemize|romanparts)\}(\[[^\]]*\])?/);
  if (!m) return { lead: s, items: [], label: "" };
  let depth = 1, k = m.index + m[0].length;
  const re = /\\(begin|end)\{(enumerate|itemize|romanparts)\}/g;
  re.lastIndex = k;
  let e, endAt = s.length, endLen = 0;
  while ((e = re.exec(s))) { depth += e[1] === "begin" ? 1 : -1; if (!depth) { endAt = e.index; endLen = e[0].length; break; } }
  const body = s.slice(k, endAt);
  // split on top-level \item only
  const items = []; let cur = "", d = 0, idx = 0;
  const tok = /\\(begin|end)\{(?:enumerate|itemize|romanparts)\}|\\item\b\s*(?:\[[^\]]*\])?/g; let t;
  while ((t = tok.exec(body))) {
    if (t[1] === "begin") d++; else if (t[1] === "end") d--;
    else if (d === 0) { cur += body.slice(idx, t.index); items.push(cur); cur = ""; idx = tok.lastIndex; continue; }
  }
  cur += body.slice(idx); items.push(cur);
  const parts = items.slice(1).map((x) => x.trim()).filter(Boolean);
  const tail = s.slice(endAt + endLen);
  return { lead: s.slice(0, m.index).trim(), items: parts, tail: tail.trim(), label: m[2] || "", kind: m[1] };
}
const ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"];
function labelFor(spec, k, depth) {
  const sp = spec || "";
  if (/\\Alph|\(A\)|^\[A/.test(sp)) return "(" + String.fromCharCode(65 + k) + ")";
  if (/\\roman|\(i\)|^\[i/.test(sp)) return "(" + ROMAN[k] + ")";
  if (/\\Roman|\(I\)/.test(sp)) return "(" + ROMAN[k].toUpperCase() + ")";
  if (/\\arabic|^\[1/.test(sp)) return (k + 1) + ".";
  if (/\\alph|\(a\)|^\[a/.test(sp)) return "(" + String.fromCharCode(97 + k) + ")";
  return depth ? "(" + ROMAN[k] + ")" : "(" + String.fromCharCode(97 + k) + ")";
}
// Lines with |...| become a table (the bank's plain-text tables).
function splitTables(tex) {
  const out = []; let buf = [], tab = [];
  const flushTab = () => { if (tab.length) { out.push({ table: tab.filter((r) => !/^\s*\|[-| :]+\|\s*$/.test(r)).map((r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim())) }); tab = []; } };
  const flushBuf = () => { if (buf.length) { out.push({ text: buf.join("\n") }); buf = []; } };
  String(tex || "").split("\n").forEach((l) => { if (/^\s*\|.*\|\s*$/.test(l)) { flushBuf(); tab.push(l); } else { flushTab(); buf.push(l); } });
  flushBuf(); flushTab();
  return out;
}

const TAB = 9638;
const P = {
  // A numbered line: label, text (with maths), marks at the right margin.
  // One paragraph, or a group of them when the text has displayed equations (each on its own centred line).
  item(label, text, o) {
    o = o || {};
    const left = o.left ?? 567, hang = o.hang ?? 567;
    const hasMarks = o.marks !== undefined && o.marks !== null && o.marks !== "";
    const chunks = [[]];
    texRuns(text).forEach((r) => { if (r.math && r.display) { chunks.push({ display: r }); chunks.push([]); } else chunks[chunks.length - 1].push(r); });
    const hasText = (c) => Array.isArray(c) && mergeRuns(c).length > 0;
    let lastText = 0; chunks.forEach((c, k) => { if (hasText(c)) lastText = k; });
    const paras = [];
    chunks.forEach((c, k) => {
      if (!Array.isArray(c)) { paras.push({ runs: [c.display], left, after: 80, keepNext: true }); return; }
      if (k > 0 && !hasText(c)) return;
      const runs = (k === 0 ? [{ t: label ? label + "\t" : "" }] : []).concat(c);
      if (hasMarks && k === lastText) runs.push({ t: "\t[" + o.marks + "]" });
      paras.push({ runs: mergeRuns(runs), left, hang: k === 0 && label ? hang : 0, tabRight: TAB, after: 80, keepNext: true });
    });
    const lastP = paras[paras.length - 1];
    lastP.after = o.after ?? 160; lastP.keepNext = !!o.keepNext;
    return paras.length === 1 ? paras[0] : { group: paras };
  },
  text(text, o) { return Object.assign({ runs: mergeRuns(texRuns(text)), after: 120 }, o || {}); },
};
// A whole question: its text, tables, and nested lettered parts, each part on its own line.
P.question = function (label, tex, o, depth) {
  o = o || {}; depth = depth || 0;
  const left = o.left ?? 567 * (depth + 1);
  const out = [];
  const sp = splitParts(tex);
  const leadBlocks = splitTables(sp.lead);
  const leadText = leadBlocks.filter((b) => b.text != null).map((b) => b.text).join(" ");
  const noParts = !sp.items.length;
  out.push(P.item(label, noParts ? (leadBlocks.length > 1 ? leadText : sp.lead) : leadText, { marks: noParts ? o.marks : o.leadMarks, left, hang: 567, after: noParts ? 60 : 60, keepNext: !noParts }));
  leadBlocks.filter((b) => b.table).forEach((b) => out.push({ table: true, rows: b.table, left }));
  sp.items.forEach((it, k) => {
    out.push(...P.question(labelFor(sp.label, k, depth), it, { marks: o.partMarks ? o.partMarks[k] : null, left: left + 567 }, depth + 1));
  });
  if (sp.tail) out.push(...P.question("", sp.tail, { left }, depth));
  const res = flat(out);
  if (depth === 0) { const lastP = res.filter((p) => !p.table).pop(); if (lastP) { lastP.after = o.after ?? 200; lastP.keepNext = false; } }
  return res;
};

window.VBDocx = { flat, texRuns, mergeRuns, build, P, zip, splitParts, mathToOmml, documentXml };
