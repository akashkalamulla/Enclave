#!/usr/bin/env python3
"""Find code hotspots worth reviewing first.

Language-aware for Python (via ast) and heuristic for brace languages
(JS/TS, Java, C#, Go, Kotlin, Swift, Rust, C/C++, PHP, Scala, Dart).

Reports: long functions, long parameter lists, deep nesting, large files,
duplicated blocks, TODO/FIXME markers, commented-out code, and (inside a git
repo) change-frequency x size hotspots.

Everything reported is a *candidate*: read the code before calling it a problem.

Usage:
  python3 scan_hotspots.py <path> [--top 20] [--json]
         [--max-func-lines 40] [--max-params 4] [--max-nesting 3]
         [--max-file-lines 400] [--dup-window 5] [--since "12 months ago"] [--no-git]
"""
import argparse, ast, hashlib, json, os, re, subprocess, sys
from bisect import bisect_right
from collections import defaultdict

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "vendor", "dist", "build", "out", "target",
             "bin", "obj", ".venv", "venv", "env", "__pycache__", ".next", ".nuxt", "coverage",
             ".idea", ".vscode", ".gradle", ".mypy_cache", ".pytest_cache", ".tox", "Pods",
             "third_party", "external", "generated", ".terraform"}
BRACE_EXT = {".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".tsx": "js",
             ".java": "java", ".cs": "cs", ".go": "go", ".kt": "kt", ".kts": "kt", ".swift": "swift",
             ".rs": "rs", ".c": "c", ".h": "c", ".cc": "c", ".cpp": "c", ".cxx": "c", ".hpp": "c",
             ".php": "php", ".scala": "scala", ".dart": "dart", ".groovy": "java"}
PY_EXT = {".py"}
OTHER_CODE_EXT = {".rb", ".ex", ".exs", ".clj", ".hs", ".lua", ".pl", ".sh", ".sql", ".vue", ".svelte"}

CONTROL = {"if", "for", "while", "switch", "catch", "else", "do", "try", "finally", "return", "new",
           "synchronized", "using", "foreach", "lock", "when", "match", "loop", "unsafe", "defer",
           "go", "select", "case", "with", "elif", "until", "guard", "repeat", "sizeof", "typeof",
           "await", "yield", "throw", "in", "of", "fixed", "checked", "unchecked", "assert", "and",
           "or", "not", "void", "delete", "instanceof", "is", "as", "constructor_call"}
TYPE_DECL = re.compile(r"\b(class|interface|struct|enum|namespace|impl|trait|object|record|module|extension|protocol|union)\b")
KW_FUNC = re.compile(
    r"\b(?:func|fn|fun|function|def)\b\s*(?:\([^)]*\)\s*)?(?:<[^>]*>\s*)?([A-Za-z_$][\w$]*)?\s*(?:<[^()]*>|\[[^\]]*\])?\s*\(([^)]*(?:\([^)]*\)[^)]*)*)\)")
GENERIC_FUNC = re.compile(
    r"([A-Za-z_$][\w$]*)\s*(?:<[^()]*>)?\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*([^(){};=]*)$")
TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b")
CODEY_COMMENT = re.compile(
    r"^\s*(?://|#)\s*(?:(?:if|for|while|return|var|let|const|def|import|from|print|console\.|self\.|this\.|elif|else|try|except|catch|public|private|func|fn)\b.*|.*(?:;|\{|\}|\)\s*:?)\s*$|\w+\s*=\s*[\w\"'\[\(].*)$")


def line_index(text):
    starts = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            starts.append(i + 1)
    return starts


def lineno(starts, pos):
    return bisect_right(starts, pos)


def strip_code(text, lang):
    """Blank out comments and string contents, keeping newlines so line numbers survive."""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            j = text.find("\n", i)
            j = n if j == -1 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        elif c == "/" and nxt == "*":
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif c == "#" and lang == "php":
            j = text.find("\n", i)
            j = n if j == -1 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        elif c in "\"'`":
            if c == "'" and lang == "rs":
                m = re.match(r"'(\\.|[^\\'])'", text[i:i + 6])
                if not m:          # lifetime like 'a
                    i += 1
                    continue
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == c:
                    break
                if text[j] == "\n" and c != "`":
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j + 1
        else:
            i += 1
    return "".join(out)


def count_params(params):
    params = params.strip()
    if not params:
        return 0
    depth, parts, cur = 0, [], ""
    for ch in params:
        if ch in "<[({":
            depth += 1
        elif ch in ">])}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    parts = [p.strip() for p in parts if p.strip()]
    parts = [p for p in parts if p not in ("self", "&self", "&mut self", "mut self", "this", "cls")]
    return len(parts)


def analyze_brace(path, text, lang):
    clean = strip_code(text, lang)
    starts = line_index(clean)
    funcs, stack = [], []   # stack entries: dict(pos, func(bool), name, params, start_line, maxdepth)
    last_boundary = -1
    for pos, ch in enumerate(clean):
        if ch == "{":
            header = clean[last_boundary + 1:pos]
            hs = header.strip()
            info = None
            if hs and not TYPE_DECL.search(hs.split("(")[0]):
                hs1 = " ".join(hs.split())
                if hs1.endswith("=>") or hs1.endswith("->"):
                    m = re.search(r"([A-Za-z_$][\w$]*)\s*[:=]\s*(?:async\s*)?(?:\([^()]*\)|[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+)?\s*=>$", hs1)
                    pm = re.search(r"\(([^()]*)\)\s*(?::\s*[^=]+)?\s*[=-]>$", hs1)
                    info = (m.group(1) if m else "<lambda>", count_params(pm.group(1)) if pm else 1)
                else:
                    m = KW_FUNC.search(hs1)
                    if m:
                        info = (m.group(1) or "<anonymous>", count_params(m.group(2)))
                    else:
                        m = GENERIC_FUNC.search(hs1)
                        if m:
                            name = m.group(1)
                            before = hs1[:m.start(1)].rstrip()
                            if name not in CONTROL and not before.endswith("new") and not before.endswith("."):
                                info = (name, count_params(m.group(2)))
                            elif before.endswith(".") and name not in CONTROL and lang in ("c",):
                                info = (name, count_params(m.group(2)))
            anchor = last_boundary + 1 + (len(header) - len(header.lstrip()))
            if info and not info[0].startswith("<"):
                last = None
                for last in re.finditer(r"\b" + re.escape(info[0]) + r"\s*(?:<[^()]*>)?\s*[\(\[:=]", header):
                    pass
                if last:
                    anchor = last_boundary + 1 + last.start()
            entry = {"func": info is not None, "name": info[0] if info else None,
                     "params": info[1] if info else 0,
                     "start": lineno(starts, anchor), "maxdepth": 0, "idx": len(stack)}
            # update nesting for enclosing functions
            for e in stack:
                if e["func"]:
                    d = len(stack) - e["idx"]
                    if d > e["maxdepth"]:
                        e["maxdepth"] = d
            stack.append(entry)
            last_boundary = pos
        elif ch == "}":
            if stack:
                e = stack.pop()
                if e["func"]:
                    end = lineno(starts, pos)
                    funcs.append({"file": path, "name": e["name"], "line": e["start"],
                                  "lines": end - e["start"] + 1, "params": e["params"],
                                  "nesting": e["maxdepth"]})
            last_boundary = pos
        elif ch == ";":
            last_boundary = pos
    return funcs


NEST_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)
if hasattr(ast, "Match"):
    NEST_NODES = NEST_NODES + (ast.Match,)
if hasattr(ast, "TryStar"):
    NEST_NODES = NEST_NODES + (ast.TryStar,)


def py_nesting(node, depth=0):
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(child, NEST_NODES):
            # elif chains appear as nested If in orelse; don't count them as deeper
            best = max(best, py_nesting(child, depth + 1))
        else:
            best = max(best, py_nesting(child, depth))
    return best


def analyze_python(path, text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return [], []
    funcs, classes = [], []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            names = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
            if a.vararg:
                names.append("*" + a.vararg.arg)
            if a.kwarg:
                names.append("**" + a.kwarg.arg)
            names = [x for x in names if x not in ("self", "cls")]
            end = getattr(node, "end_lineno", node.lineno)
            funcs.append({"file": path, "name": node.name, "line": node.lineno,
                          "lines": end - node.lineno + 1, "params": len(names),
                          "nesting": py_nesting(node)})
        elif isinstance(node, ast.ClassDef):
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            end = getattr(node, "end_lineno", node.lineno)
            classes.append({"file": path, "name": node.name, "line": node.lineno,
                            "lines": end - node.lineno + 1, "methods": len(methods)})
    return funcs, classes


def norm_lines(text):
    out = []
    for i, raw in enumerate(text.splitlines(), 1):
        s = " ".join(raw.strip().split())
        if not s or re.fullmatch(r"[{}()\[\];,]*", s):
            continue
        if s.startswith(("//", "#", "*", "/*", "import ", "from ", "using ", "package ", "#include", "require(")):
            continue
        out.append((s, i))
    return out


def find_duplicates(file_lines, window):
    buckets = defaultdict(list)
    for path, lines in file_lines.items():
        for k in range(len(lines) - window + 1):
            chunk = "\n".join(l for l, _ in lines[k:k + window])
            if len(chunk) < window * 12:      # skip trivially short lines
                continue
            h = hashlib.md5(chunk.encode()).hexdigest()
            buckets[h].append((path, k))
    pairs = defaultdict(list)
    for occ in buckets.values():
        if len(occ) < 2 or len(occ) > 20:
            continue
        a = occ[0]
        for b in occ[1:]:
            if a[0] == b[0] and abs(a[1] - b[1]) < window:
                continue
            pairs[(a[0], b[0])].append((a[1], b[1]))
    blocks = []
    for (fa, fb), idx in pairs.items():
        idx.sort()
        run_start, prev = idx[0], idx[0]
        for cur in idx[1:] + [None]:
            if cur is not None and cur[0] == prev[0] + 1 and cur[1] == prev[1] + 1:
                prev = cur
                continue
            n = prev[0] - run_start[0] + window
            la, lb = file_lines[fa], file_lines[fb]
            blocks.append({"a": fa, "a_lines": f"{la[run_start[0]][1]}-{la[prev[0] + window - 1][1]}",
                           "b": fb, "b_lines": f"{lb[run_start[1]][1]}-{lb[prev[1] + window - 1][1]}",
                           "size": n})
            if cur is not None:
                run_start, prev = cur, cur
    blocks.sort(key=lambda x: -x["size"])
    return blocks


def git_churn(root, since):
    try:
        top = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=20)
        if top.returncode != 0:
            return None
        top = top.stdout.strip()
        log = subprocess.run(["git", "-C", root, "log", f"--since={since}", "--name-only", "--pretty=format:"],
                             capture_output=True, text=True, timeout=120)
        counts = defaultdict(int)
        for line in log.stdout.splitlines():
            line = line.strip()
            if line:
                counts[os.path.normpath(os.path.join(top, line))] += 1
        return counts
    except (OSError, subprocess.SubprocessError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-func-lines", type=int, default=40)
    ap.add_argument("--max-params", type=int, default=4)
    ap.add_argument("--max-nesting", type=int, default=3)
    ap.add_argument("--max-file-lines", type=int, default=400)
    ap.add_argument("--dup-window", type=int, default=5)
    ap.add_argument("--since", default="12 months ago")
    ap.add_argument("--no-git", action="store_true")
    args = ap.parse_args()
    root = os.path.abspath(args.path)

    funcs, classes, files, markers, commented = [], [], [], [], []
    norm = {}
    langs = defaultdict(int)
    paths = []
    if os.path.isfile(root):
        paths = [root]
        root_dir = os.path.dirname(root)
    else:
        root_dir = root
        for d, dirs, fs in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
            for f in fs:
                paths.append(os.path.join(d, f))
    for p in paths:
        ext = os.path.splitext(p)[1].lower()
        if ext not in PY_EXT and ext not in BRACE_EXT and ext not in OTHER_CODE_EXT:
            continue
        if re.search(r"\.min\.(js|css)$|\.d\.ts$|_pb2\.py$|\.pb\.go$|\.generated\.", p):
            continue
        try:
            if os.path.getsize(p) > 1_500_000:
                continue
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        lines = text.splitlines()
        if lines and sum(len(l) for l in lines) / len(lines) > 250:
            continue    # minified / generated
        rel = os.path.relpath(p, root_dir)
        code_lines = sum(1 for l in lines if l.strip())
        lang = "py" if ext in PY_EXT else BRACE_EXT.get(ext, ext.lstrip("."))
        langs[lang] += 1
        if ext in PY_EXT:
            f, c = analyze_python(rel, text)
            funcs += f
            classes += c
        elif ext in BRACE_EXT:
            funcs += analyze_brace(rel, text, BRACE_EXT[ext])
        files.append({"file": rel, "abs": p, "lines": len(lines), "code_lines": code_lines})
        t = len(TODO_RE.findall(text))
        if t:
            markers.append({"file": rel, "count": t})
        cc = sum(1 for l in lines if CODEY_COMMENT.match(l) and not l.lstrip().startswith(("#!", "# -*-", "#include", "#define", "#pragma", "#region", "#endregion")))
        if cc >= 3:
            commented.append({"file": rel, "count": cc})
        norm[rel] = norm_lines(text)

    long_funcs = sorted([f for f in funcs if f["lines"] > args.max_func_lines], key=lambda f: -f["lines"])
    many_params = sorted([f for f in funcs if f["params"] > args.max_params], key=lambda f: -f["params"])
    deep = sorted([f for f in funcs if f["nesting"] > args.max_nesting], key=lambda f: -f["nesting"])
    big_files = sorted([f for f in files if f["lines"] > args.max_file_lines], key=lambda f: -f["lines"])
    big_classes = sorted([c for c in classes if c["methods"] > 20 or c["lines"] > 500], key=lambda c: -c["lines"])
    dups = find_duplicates(norm, args.dup_window)
    hotspots = []
    churn = None if args.no_git else git_churn(root_dir, args.since)
    if churn:
        longest = defaultdict(int)
        for f in funcs:
            longest[f["file"]] = max(longest[f["file"]], f["lines"])
        for f in files:
            c = churn.get(os.path.normpath(f["abs"]), 0)
            if c and f["code_lines"] > 0:
                hotspots.append({"file": f["file"], "commits": c, "code_lines": f["code_lines"],
                                 "longest_function": longest.get(f["file"], 0), "score": c * f["code_lines"]})
        hotspots.sort(key=lambda h: -h["score"])

    result = {"root": root, "files_scanned": len(files), "functions_found": len(funcs), "languages": dict(langs),
              "thresholds": {"func_lines": args.max_func_lines, "params": args.max_params,
                             "nesting": args.max_nesting, "file_lines": args.max_file_lines},
              "hotspots": hotspots[:args.top], "long_functions": long_funcs[:args.top],
              "many_params": many_params[:args.top], "deep_nesting": deep[:args.top],
              "large_files": [{k: v for k, v in f.items() if k != "abs"} for f in big_files[:args.top]],
              "large_classes": big_classes[:args.top], "duplicates": dups[:args.top],
              "todo_markers": sorted(markers, key=lambda m: -m["count"])[:args.top],
              "commented_out_code": sorted(commented, key=lambda m: -m["count"])[:args.top],
              "git": churn is not None}
    if args.json:
        print(json.dumps(result, indent=2))
        return

    P = print
    P(f"# Hotspot scan: {root}\n")
    P(f"Scanned {len(files)} files, {len(funcs)} functions. Languages: " +
      ", ".join(f"{k}={v}" for k, v in sorted(langs.items(), key=lambda x: -x[1])))
    P("Brace-language results are heuristic. Treat every row as a candidate to read, not a verdict.\n")

    def table(title, rows, cols, note=""):
        P(f"## {title} ({len(rows)} shown)")
        if note:
            P(note)
        if not rows:
            P("_none_\n")
            return
        P("| " + " | ".join(c for c, _ in cols) + " |")
        P("|" + "---|" * len(cols))
        for r in rows:
            P("| " + " | ".join(str(fn(r)) for _, fn in cols) + " |")
        P("")

    if churn is not None:
        table("Change hotspots (commits x code lines)", hotspots[:args.top],
              [("file", lambda r: r["file"]), ("commits", lambda r: r["commits"]),
               ("code lines", lambda r: r["code_lines"]), ("longest fn", lambda r: r["longest_function"])],
              f"Files changed often AND large: review these first. Window: since {args.since}.")
    else:
        P("_Not a git repo (or --no-git): change-frequency hotspots skipped._\n")
    loc = lambda r: f"{r['file']}:{r['line']}"
    table(f"Long functions (> {args.max_func_lines} lines)", long_funcs[:args.top],
          [("location", loc), ("name", lambda r: r["name"]), ("lines", lambda r: r["lines"]),
           ("params", lambda r: r["params"]), ("nesting", lambda r: r["nesting"])])
    table(f"Long parameter lists (> {args.max_params})", many_params[:args.top],
          [("location", loc), ("name", lambda r: r["name"]), ("params", lambda r: r["params"])])
    table(f"Deep nesting (> {args.max_nesting} levels)", deep[:args.top],
          [("location", loc), ("name", lambda r: r["name"]), ("nesting", lambda r: r["nesting"]),
           ("lines", lambda r: r["lines"])])
    table(f"Large files (> {args.max_file_lines} lines)", result["large_files"],
          [("file", lambda r: r["file"]), ("lines", lambda r: r["lines"])])
    if classes:
        table("Large Python classes (> 20 methods or > 500 lines)", big_classes[:args.top],
              [("location", loc), ("class", lambda r: r["name"]), ("methods", lambda r: r["methods"]),
               ("lines", lambda r: r["lines"])])
    table(f"Duplicated blocks (>= {args.dup_window} matching normalized lines)", dups[:args.top],
          [("first", lambda r: f"{r['a']}:{r['a_lines']}"), ("second", lambda r: f"{r['b']}:{r['b_lines']}"),
           ("size", lambda r: r["size"])])
    table("TODO/FIXME/HACK/XXX markers", result["todo_markers"],
          [("file", lambda r: r["file"]), ("count", lambda r: r["count"])])
    table("Likely commented-out code (>= 3 lines)", result["commented_out_code"],
          [("file", lambda r: r["file"]), ("lines", lambda r: r["count"])])


if __name__ == "__main__":
    main()
