#!/usr/bin/env python3
"""Module dependency graph for architecture reviews.

Builds a package-level import graph for Python, JavaScript/TypeScript, Java/Kotlin and Go,
then reports:
  * dependency cycles between packages (Acyclic Dependencies Principle)
  * per-package fan-in, fan-out, instability I = out/(in+out), abstractness A, distance D = |A+I-1|
  * violations of layer rules you declare, e.g.  --rule "domain->web" --rule "domain->infra"
    (each rule means: the left package must NOT depend on the right package)

Packages are directory prefixes relative to the root, cut to --depth path segments.
Imports are parsed with regexes (Python uses ast); results are a starting point for reading, not proof.

Usage:
  python3 dep_graph.py <root> [--depth 2] [--rule "domain->infrastructure"] [--json] [--dot out.dot]
"""
import argparse, ast, json, os, re, sys
from collections import defaultdict

SKIP = {".git", "node_modules", "vendor", "dist", "build", "out", "target", ".venv", "venv", "env",
        "__pycache__", ".next", "coverage", ".gradle", ".idea", ".tox"}
JS_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
JS_IMPORT = re.compile(r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|require\s*\(\s*|export\s[^'"]*?from\s*|import\s+)['"]([^'"]+)['"]""")
JAVA_PKG = re.compile(r"^\s*package\s+([\w.]+)", re.M)
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)", re.M)
GO_IMPORT_BLOCK = re.compile(r"import\s*\((.*?)\)", re.S)
GO_IMPORT_ONE = re.compile(r'import\s+(?:\w+\s+)?"([^"]+)"')
ABSTRACT_PATTERNS = {
    "py": re.compile(r"class\s+\w+\s*\([^)]*\b(ABC|Protocol|ABCMeta)\b|@abstractmethod"),
    "js": re.compile(r"^\s*(export\s+)?(interface|abstract\s+class|type\s+\w+\s*=\s*\{)", re.M),
    "java": re.compile(r"\b(interface|abstract\s+class)\s+\w+"),
    "go": re.compile(r"type\s+\w+\s+interface\s*\{"),
}
CONCRETE_PATTERNS = {
    "py": re.compile(r"^\s*class\s+\w+", re.M),
    "js": re.compile(r"^\s*(export\s+)?(default\s+)?(abstract\s+)?(class|interface)\s+\w+|^\s*(export\s+)?type\s+\w+\s*=\s*\{", re.M),
    "java": re.compile(r"\b(class|interface|enum|record)\s+\w+"),
    "go": re.compile(r"type\s+\w+\s+(struct|interface)\s*\{"),
}


def pkg_of(rel_path, depth):
    parts = rel_path.replace("\\", "/").split("/")[:-1]
    return "/".join(parts[:depth]) if parts else "(root)"


def collect(root):
    files = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP and not x.startswith(".")]
        for f in fs:
            p = os.path.join(d, f)
            if f.endswith(".py"):
                files.append((p, "py"))
            elif f.endswith(JS_EXT) and not f.endswith(".d.ts"):
                files.append((p, "js"))
            elif f.endswith((".java", ".kt")):
                files.append((p, "java"))
            elif f.endswith(".go") and not f.endswith("_test.go"):
                files.append((p, "go"))
    return files


def python_targets(path, text, root, module_index):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    rel_dir = os.path.relpath(os.path.dirname(path), root)
    out = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = [] if rel_dir == "." else rel_dir.split(os.sep)
                parts = parts[:len(parts) - (node.level - 1)] if node.level > 1 else parts
                base = ".".join(parts + ([base] if base else []))
            names = [base] + [f"{base}.{a.name}" for a in node.names]
        for n in names:
            hit = resolve_py(n, module_index)
            if hit:
                out.append(hit)
    return out


def resolve_py(dotted, module_index):
    parts = dotted.split(".")
    for k in range(len(parts), 0, -1):
        key = ".".join(parts[:k])
        if key in module_index:
            return module_index[key]
    return None


def js_targets(path, text, root, file_set):
    out = []
    for spec in JS_IMPORT.findall(text):
        if spec.startswith("."):
            base = os.path.normpath(os.path.join(os.path.dirname(path), spec))
        elif spec.startswith(("@/", "~/", "src/")):
            base = os.path.normpath(os.path.join(root, spec.split("/", 1)[1] if spec[0] in "@~" else spec))
            if not any(base + e in file_set for e in ("",) + JS_EXT):
                base = os.path.normpath(os.path.join(root, "src", spec.split("/", 1)[1]))
        else:
            continue
        for cand in [base] + [base + e for e in JS_EXT] + [os.path.join(base, "index" + e) for e in JS_EXT]:
            if cand in file_set:
                out.append(cand)
                break
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("--depth", type=int, default=2, help="path segments that define a package (default 2)")
    ap.add_argument("--rule", action="append", default=[], help='forbidden dependency "from->to" (substring match on package names)')
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dot", help="write Graphviz dot file of the package graph")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    files = collect(root)
    file_set = {p for p, _ in files}
    texts = {}
    for p, _ in files:
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                texts[p] = fh.read()
        except OSError:
            texts[p] = ""

    # indexes
    py_index = {}
    for p, lang in files:
        if lang == "py":
            rel = os.path.relpath(p, root)[:-3].replace(os.sep, ".")
            if rel.endswith(".__init__"):
                rel = rel[:-9]
            py_index[rel] = p
            # also index without a leading src. segment, and with the root folder's own name as prefix
            if rel.startswith("src."):
                py_index[rel[4:]] = p
            base = os.path.basename(root)
            py_index.setdefault(f"{base}.{rel}" if rel else base, p)
    java_pkg_files = defaultdict(list)
    for p, lang in files:
        if lang == "java":
            m = JAVA_PKG.search(texts[p])
            if m:
                java_pkg_files[m.group(1)].append(p)
    go_module = None
    gomod = os.path.join(root, "go.mod")
    if os.path.exists(gomod):
        m = re.search(r"^module\s+(\S+)", open(gomod).read(), re.M)
        go_module = m.group(1) if m else None

    file_edges = defaultdict(set)
    for p, lang in files:
        t = texts[p]
        targets = []
        if lang == "py":
            targets = python_targets(p, t, root, py_index)
        elif lang == "js":
            targets = js_targets(p, t, root, file_set)
        elif lang == "java":
            for imp in JAVA_IMPORT.findall(t):
                pkg = imp
                while pkg and pkg not in java_pkg_files:
                    pkg = pkg.rsplit(".", 1)[0] if "." in pkg else ""
                if pkg:
                    targets.append(java_pkg_files[pkg][0])
        elif lang == "go" and go_module:
            imps = GO_IMPORT_ONE.findall(t)
            for blk in GO_IMPORT_BLOCK.findall(t):
                imps += re.findall(r'"([^"]+)"', blk)
            for imp in imps:
                if imp.startswith(go_module + "/"):
                    d = os.path.join(root, imp[len(go_module) + 1:])
                    if os.path.isdir(d):
                        for f in os.listdir(d):
                            if f.endswith(".go"):
                                targets.append(os.path.join(d, f))
                                break
        for tgt in targets:
            if tgt != p:
                file_edges[p].add(tgt)

    pkg_of_file = {p: pkg_of(os.path.relpath(p, root), args.depth) for p, _ in files}
    lang_of = dict(files)
    edges = defaultdict(lambda: defaultdict(list))   # a -> b -> [example file pairs]
    for a, tg in file_edges.items():
        for b in tg:
            pa, pb = pkg_of_file[a], pkg_of_file[b]
            if pa != pb:
                edges[pa][pb].append((os.path.relpath(a, root), os.path.relpath(b, root)))
    pkgs = sorted(set(pkg_of_file.values()))

    # Tarjan SCC
    index, low, onstack, stack, sccs, counter = {}, {}, set(), [], [], [0]
    sys.setrecursionlimit(10000)

    def strong(v):
        index[v] = low[v] = counter[0]; counter[0] += 1
        stack.append(v); onstack.add(v)
        for w in edges.get(v, {}):
            if w not in index:
                strong(w); low[v] = min(low[v], low[w])
            elif w in onstack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop(); onstack.discard(w); comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                sccs.append(sorted(comp))
    for v in pkgs:
        if v not in index:
            strong(v)

    fan_in = defaultdict(int)
    for a in edges:
        for b in edges[a]:
            fan_in[b] += 1
    metrics = []
    for pk in pkgs:
        fo = len(edges.get(pk, {}))
        fi = fan_in[pk]
        inst = fo / (fi + fo) if (fi + fo) else 0.0
        na = nc = 0
        for p, pkg in pkg_of_file.items():
            if pkg != pk:
                continue
            lang = lang_of[p]
            nc += len(CONCRETE_PATTERNS[lang].findall(texts[p]))
            na += len(ABSTRACT_PATTERNS[lang].findall(texts[p]))
        absn = min(na / nc, 1.0) if nc else 0.0
        metrics.append({"package": pk, "fan_in": fi, "fan_out": fo, "I": round(inst, 2),
                        "A": round(absn, 2), "D": round(abs(absn + inst - 1), 2), "classes": nc})

    violations = []
    for rule in args.rule:
        if "->" not in rule:
            continue
        frm, to = [x.strip() for x in rule.split("->", 1)]
        for a in edges:
            for b in edges[a]:
                if frm in a and to in b:
                    violations.append({"rule": rule, "from": a, "to": b, "examples": edges[a][b][:3]})

    # SDP violations: depending on a less stable package
    by_pkg = {m["package"]: m for m in metrics}
    sdp = []
    for a in edges:
        for b in edges[a]:
            if by_pkg[b]["I"] > by_pkg[a]["I"] + 0.25:
                sdp.append({"from": a, "I_from": by_pkg[a]["I"], "to": b, "I_to": by_pkg[b]["I"]})

    result = {"root": root, "files": len(files), "packages": len(pkgs), "cycles": sccs,
              "cycle_examples": {"|".join(c): [(a, b, edges[a][b][0]) for a in c for b in edges.get(a, {}) if b in c]
                                 for c in sccs},
              "metrics": metrics, "rule_violations": violations, "stable_dependencies_violations": sdp,
              "edges": {a: {b: len(v) for b, v in bs.items()} for a, bs in edges.items()}}
    if args.dot:
        with open(args.dot, "w") as fh:
            fh.write("digraph deps {\n  rankdir=LR; node [shape=box];\n")
            cyc = {p for c in sccs for p in c}
            for pk in pkgs:
                fh.write(f'  "{pk}"{" [color=red]" if pk in cyc else ""};\n')
            for a, bs in edges.items():
                for b, v in bs.items():
                    fh.write(f'  "{a}" -> "{b}" [label="{len(v)}"];\n')
            fh.write("}\n")
    if args.json:
        print(json.dumps(result, indent=2))
        return

    print(f"# Dependency graph: {root}\n")
    print(f"{len(files)} source files, {len(pkgs)} packages (depth {args.depth}).\n")
    print("## Package dependencies")
    for a in sorted(edges):
        print(f"- {a} → " + ", ".join(f"{b} ({len(v)})" for b, v in sorted(edges[a].items())))
    print("\n## Cycles (Acyclic Dependencies Principle)")
    if not sccs:
        print("_none_")
    for c in sccs:
        print(f"- CYCLE: {' ⇄ '.join(c)}")
        for a, b, ex in result["cycle_examples"]["|".join(c)]:
            print(f"  - {a} → {b}: e.g. {ex[0]} imports {ex[1]}")
    print("\n## Rule violations")
    if not args.rule:
        print('_no rules given (use --rule "domain->web" to forbid domain depending on web)_')
    elif not violations:
        print("_none_")
    for v in violations:
        print(f"- {v['rule']}: {v['from']} → {v['to']} e.g. " + "; ".join(f"{a} imports {b}" for a, b in v["examples"]))
    print("\n## Stability metrics (I = fan-out/(fan-in+fan-out), A = abstract/total types, D = |A+I-1|)")
    print("| package | fan-in | fan-out | I | A | D | types |")
    print("|---|---|---|---|---|---|---|")
    for m in sorted(metrics, key=lambda m: -m["D"]):
        if m["fan_in"] + m["fan_out"] == 0:
            continue    # isolated package: metrics meaningless
        a = m["A"] if m["classes"] else "n/a"
        print(f"| {m['package']} | {m['fan_in']} | {m['fan_out']} | {m['I']} | {a} | {m['D']} | {m['classes']} |")
    print("\n(Packages with no internal dependencies in either direction are omitted. A is n/a when no types were found.)")
    print("\nHigh D with low I and low A = 'zone of pain' (stable, concrete, hard to change).")
    print("High D with high I and high A = 'zone of uselessness' (abstract, nobody depends on it).")
    print("\n## Stable-dependencies warnings (depending on a clearly less stable package)")
    if not sdp:
        print("_none_")
    for s in sdp:
        print(f"- {s['from']} (I={s['I_from']}) → {s['to']} (I={s['I_to']})")


if __name__ == "__main__":
    main()
