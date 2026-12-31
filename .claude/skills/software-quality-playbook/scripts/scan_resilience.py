#!/usr/bin/env python3
"""Scan a codebase for common production-stability gaps (Release It! style).

Flags candidates such as: outbound calls without timeouts, unbounded result sets, unbounded
caches/queues/thread pools, swallowed exceptions, fixed-delay retries, per-request HTTP clients,
hard-coded secrets and endpoints, and missing health checks.

Every hit is a CANDIDATE: open the file and confirm before reporting it.

Usage: python3 scan_resilience.py <path> [--json] [--max-per-rule 15]
"""
import argparse, json, os, re
from collections import defaultdict

SKIP = {".git", "node_modules", "vendor", "dist", "build", "out", "target", ".venv", "venv", "env",
        "__pycache__", ".next", "coverage", ".gradle", ".idea", ".tox", "test", "tests", "__tests__",
        "spec", "fixtures", "mocks"}
LANG = {".py": "py", ".js": "js", ".jsx": "js", ".ts": "js", ".tsx": "js", ".mjs": "js", ".java": "java",
        ".kt": "java", ".go": "go", ".cs": "cs", ".rb": "rb", ".php": "php"}


def call_text(text, start, limit=1200):
    """Return text from start through the matching close paren of the first '(' after start."""
    i = text.find("(", start)
    if i == -1 or i - start > 200:
        return text[start:start + 200]
    depth = 0
    for j in range(i, min(len(text), i + limit)):
        c = text[j]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start:j + 1]
    return text[start:start + limit]


def lacks(word_re):
    rx = re.compile(word_re)
    return lambda text, m: not rx.search(call_text(text, m.start()))


def file_lacks(word_re):
    rx = re.compile(word_re)
    return lambda text, m: not rx.search(text)


def sql_unbounded(text, m):
    s = m.group(0).upper()
    if "LIMIT" in s or "TOP " in s or "FETCH FIRST" in s or "COUNT(" in s or "OFFSET" in s:
        return False
    return " WHERE " not in s or "ORDER BY" in s


def fixed_sleep_retry(text, m):
    window = text[max(0, m.start() - 400): m.end() + 400].lower()
    return "retr" in window and not re.search(r"backoff|jitter|\*\s*2|\*\*|exponential|random", window)


# (rule_id, category, languages or None=all, regex, extra_check or None, message)
RULES = [
    ("http-no-timeout", "Timeouts", {"py"}, r"\brequests\.(get|post|put|delete|patch|head|request)\s*\(", lacks(r"timeout\s*="),
     "requests call without timeout= (requests waits forever by default)"),
    ("http-no-timeout", "Timeouts", {"py"}, r"\burlopen\s*\(", lacks(r"timeout"), "urlopen without timeout"),
    ("http-no-timeout", "Timeouts", {"js"}, r"\bfetch\s*\(", lacks(r"signal|timeout"),
     "fetch without AbortSignal/timeout (fetch has no default timeout)"),
    ("http-no-timeout", "Timeouts", {"js"}, r"\baxios(\.(get|post|put|delete|patch|request|create))?\s*\(", lacks(r"timeout"),
     "axios call without timeout (default is no timeout)"),
    ("http-no-timeout", "Timeouts", {"go"}, r"\bhttp\.(Get|Post|PostForm|Head)\s*\(|http\.DefaultClient|&http\.Client\s*\{\s*\}", None,
     "Go default http client has no timeout"),
    ("http-no-timeout", "Timeouts", {"java"}, r"HttpClient\.newHttpClient\s*\(\s*\)|new\s+RestTemplate\s*\(\s*\)", None,
     "Java HTTP client created without connect/read timeouts"),
    ("http-no-timeout", "Timeouts", {"java"}, r"\.openConnection\s*\(", file_lacks(r"setReadTimeout"),
     "URLConnection without setConnectTimeout/setReadTimeout in this file"),
    ("http-client-per-call", "Resource pools", {"cs"}, r"new\s+HttpClient\s*\(", None,
     "new HttpClient() per call risks socket exhaustion; use IHttpClientFactory or a shared client and set Timeout"),
    ("db-no-timeout", "Timeouts", {"py"}, r"\b(psycopg2|pymysql|mysql\.connector)\.connect\s*\(", lacks(r"timeout"),
     "DB connect without connect/statement timeout"),
    ("unbounded-query", "Unbounded result sets", None,
     r"(?i)[\"'`]\s*SELECT\s+[^\"'`]{0,300}?\bFROM\b[^\"'`]{0,300}[\"'`]", sql_unbounded,
     "SELECT with no LIMIT (no WHERE, or a listing query with ORDER BY) may return an unbounded result set"),
    ("unbounded-query", "Unbounded result sets", {"py"}, r"\.objects\.all\(\)|\.query\([^)]*\)\.all\(\)|\.fetchall\(\)", None,
     "loads all rows; confirm the table is small or add limits/pagination"),
    ("unbounded-query", "Unbounded result sets", {"java"}, r"\.findAll\s*\(\s*\)", None, "findAll() without paging"),
    ("unbounded-query", "Unbounded result sets", {"js"}, r"\.find\s*\(\s*\{\s*\}\s*\)|\.findAll\s*\(\s*\)|\.findMany\s*\(\s*\)", None,
     "query with no filter/limit"),
    ("unbounded-cache", "Steady state", {"py"}, r"lru_cache\s*\(\s*maxsize\s*=\s*None|@cache\b|@functools\.cache\b", None,
     "unbounded memoization cache"),
    ("unbounded-cache", "Steady state", {"py"}, r"(?im)^[A-Za-z_]*cache[A-Za-z_]*\s*(:\s*[^=]+)?=\s*(\{\}|dict\(\))", None,
     "module-level dict cache with no size bound or expiry"),
    ("unbounded-cache", "Steady state", {"js"}, r"(?im)^(export\s+)?(const|let|var)\s+\w*cache\w*\s*=\s*(new\s+Map\(\)|\{\})", None,
     "module-level cache with no size bound or expiry"),
    ("unbounded-queue", "Back pressure", {"py"}, r"\bqueue\.Queue\(\s*\)|asyncio\.Queue\(\s*\)", None,
     "unbounded queue: no back pressure"),
    ("unbounded-queue", "Back pressure", {"java"}, r"newCachedThreadPool\s*\(|newFixedThreadPool\s*\(|new\s+LinkedBlockingQueue\s*<[^>]*>\s*\(\s*\)", None,
     "unbounded threads or unbounded work queue"),
    ("swallowed-error", "Transparency", {"py"}, r"except(\s+\w+(\s+as\s+\w+)?)?\s*:\s*\n?\s*pass\b", None,
     "exception swallowed silently"),
    ("swallowed-error", "Transparency", {"js", "java", "cs"}, r"catch\s*(\([^)]*\))?\s*\{\s*\}", None, "empty catch block"),
    ("fixed-retry", "Retries", None, r"(?i)\b(time\.sleep|Thread\.sleep|sleep|setTimeout|Task\.Delay)\s*\(", fixed_sleep_retry,
     "retry with fixed delay and no backoff/jitter (dogpile risk)"),
    ("sql-injection", "Security", None,
     r"(?i)(\bf[\"']\s*(SELECT|INSERT|UPDATE|DELETE)\b[^\"']*\{|[\"']\s*(SELECT|INSERT|UPDATE|DELETE)\b[^\"']*[\"']\s*(%|\+|\.format\()|`\s*(SELECT|INSERT|UPDATE|DELETE)\b[^`]*\$\{)",
     None, "SQL built by string formatting/concatenation: injection risk (OWASP); use parameters"),
    ("hardcoded-secret", "Security", None,
     r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token)\w*\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']", None,
     "credential literal in source; load from a secret store"),
    ("hardcoded-endpoint", "Configuration", None, r"[\"'`]https?://(?!localhost|127\.0\.0\.1|example\.|schemas?\.|www\.w3\.org)[^\"'`\s]+",
     None, "hard-coded endpoint; move to configuration"),
]
COMPILED = [(rid, cat, langs, re.compile(rx), chk, msg) for rid, cat, langs, rx, chk, msg in RULES]
HEALTH = re.compile(r"/(health|healthz|healthcheck|readyz?|readiness|livez?|liveness)\b|[\"'`]/status[\"'`]|HealthCheck|health_check|actuator", re.I)
BREAKER = re.compile(r"(?i)circuit.?breaker|pybreaker|opossum|resilience4j|hystrix|polly|gobreaker|tenacity|backoff\.|retrying")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-per-rule", type=int, default=15)
    args = ap.parse_args()
    root = os.path.abspath(args.path)
    hits = defaultdict(list)
    has_health = has_breaker = False
    nfiles = 0
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP and not x.startswith(".")]
        for f in fs:
            ext = os.path.splitext(f)[1].lower()
            lang = LANG.get(ext)
            if not lang or re.search(r"\.min\.js$|\.d\.ts$|(_test|\.test|\.spec|Test)\.\w+$", f):
                continue
            p = os.path.join(d, f)
            try:
                text = open(p, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            nfiles += 1
            rel = os.path.relpath(p, root)
            has_health = has_health or bool(HEALTH.search(text))
            has_breaker = has_breaker or bool(BREAKER.search(text))
            for rid, cat, langs, rx, chk, msg in COMPILED:
                if langs and lang not in langs:
                    continue
                for m in rx.finditer(text):
                    if chk and not chk(text, m):
                        continue
                    line = text.count("\n", 0, m.start()) + 1
                    snippet = text.splitlines()[line - 1].strip()[:140] if text else ""
                    hits[(cat, rid, msg)].append({"file": rel, "line": line, "code": snippet})
    project = []
    if not has_health:
        project.append("No health/readiness endpoint found (searched for /health, /ready, /live, /status).")
    if not has_breaker:
        project.append("No circuit breaker or retry/backoff library found; check how integration-point failures are contained.")
    if args.json:
        print(json.dumps({"files": nfiles, "project_findings": project,
                          "hits": [{"category": c, "rule": r, "message": m, "locations": v} for (c, r, m), v in hits.items()]},
                         indent=2))
        return
    print(f"# Resilience scan: {root}\n\n{nfiles} source files scanned (tests excluded). Every hit is a candidate to confirm.\n")
    if project:
        print("## Project-level")
        for p in project:
            print(f"- {p}")
        print()
    order = ["Timeouts", "Resource pools", "Unbounded result sets", "Steady state", "Back pressure", "Retries",
             "Transparency", "Security", "Configuration"]
    for cat in order:
        keys = [k for k in hits if k[0] == cat]
        if not keys:
            continue
        print(f"## {cat}")
        for k in keys:
            locs = hits[k]
            print(f"### {k[2]} ({len(locs)})")
            for h in locs[:args.max_per_rule]:
                print(f"- {h['file']}:{h['line']}  `{h['code']}`")
            if len(locs) > args.max_per_rule:
                print(f"- … {len(locs) - args.max_per_rule} more")
        print()
    if not hits:
        print("_No candidates found._")


if __name__ == "__main__":
    main()
