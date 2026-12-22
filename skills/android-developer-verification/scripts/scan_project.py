#!/usr/bin/env python3
"""Find every Android package name (applicationId) an app repo would ship, plus its signing setup.

For Android developer verification you register each package name that users install, with
the SHA-256 fingerprint of the key that signs it. This scanner reads the repo and lists:

  * package names per module and per build variant (product flavors x build types), resolving
    applicationId, applicationIdSuffix, namespace, simple variables and gradle.properties values.
    Anything it cannot resolve is reported as unresolved, never guessed;
  * React Native / Expo (app.json, app.config.*), Flutter, Capacitor and Cordova package ids;
  * signing configs: keystore paths and key aliases, where passwords come from, and a warning
    when a password is committed in plain text (the value is never printed);
  * whether Google Play App Signing is likely, and which distribution channels the repo hints at
    (Google Play, F-Droid, GitHub releases, other stores, tester tools).

Gradle is not executed. Python 3.9+ standard library only. Reads files; never changes the repo.

Examples:
  python3 scan_project.py /path/to/app
  python3 scan_project.py /path/to/app --json > scan.json
"""
import argparse
import datetime
import itertools
import json
import os
import re
import shlex
import stat
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", "build", ".gradle", ".idea", "Pods", ".dart_tool", ".cxx", "dist",
             "out", ".expo", "intermediates", ".pub-cache", "__pycache__", ".venv", "venv", "DerivedData"}
KEYSTORE_EXTS = (".jks", ".keystore", ".ks", ".p12", ".pfx", ".bks")
GRADLE_EXTS = (".gradle", ".gradle.kts")
SECRET_KEY_RE = re.compile(r"(?i)(pass(word)?|pwd|secret)")
UNRESOLVED = None
MAX_FILE = 2 * 1024 * 1024
MAX_ALTERNATIVES = 32
# Build logic (convention plugins) is not an app module even when it applies the application plugin.
BUILD_LOGIC_DIRS = {"buildSrc", "build-logic", "build-plugin", "build-plugins", "buildlogic", "build-conventions",
                    "convention-plugins", "gradle-plugins"}
BUILD_LOGIC_PATH = re.compile(r"(^|/)src/main/(kotlin|groovy|java)/")


# ---------------------------------------------------------------- Gradle lexing

def strip_comments(text):
    """Remove // and /* */ comments, keeping strings and newlines (so line numbers stay right)."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            j = text.find("\n", i)
            i = n if j == -1 else j
            continue
        if two == "/*":
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append("\n" * text.count("\n", i, j))
            i = j
            continue
        if c in "\"'":
            j = _string_end(text, i)
            out.append(text[i:j])
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _string_end(text, i):
    """Index just past the string literal starting at i (handles triple quotes and ${...})."""
    n = len(text)
    q = text[i]
    if text[i:i + 3] == q * 3:
        j = text.find(q * 3, i + 3)
        return n if j == -1 else j + 3
    j = i + 1
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "$" and q == '"' and text[j + 1:j + 2] == "{":
            depth, j = 1, j + 2
            while j < n and depth:
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            continue
        if c == q or c == "\n":
            return j + 1
        j += 1
    return n


class Node:
    def __init__(self, header, line, parent=None):
        self.header = header
        self.line = line
        self.parent = parent
        self.statements = []  # (line, text)
        self.children = []
        self.name = parse_header(header)

    def child(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def __repr__(self):
        return "Node(%r)" % self.header


HEADER_CALL = re.compile(r"""^(?:create|register|getByName|maybeCreate|named|getting|creating)\s*\(\s*["']([^"']+)["']""")
HEADER_DELEGATE = re.compile(r"""^va[lr]\s+(\w+)\s+by\s+(?:creating|getting)""")
HEADER_PLAIN = re.compile(r"""^["']?([A-Za-z_][\w]*)["']?\s*(\(.*\))?\s*(?:\w+\s*->)?$""")
_EXT_TYPES = r"(?:[\w.]+\.)?(?:ApplicationExtension|BaseAppModuleExtension|AppExtension)"
# configure<ApplicationExtension> { }, extensions.configure<...> { }, extensions.getByType<...>().apply { },
# the<...>().apply { }, configure(ApplicationExtension::class.java) { }, android.apply { }, with(android) { }
HEADER_ANDROID = re.compile(
    r"^(?:(?:project\.)?extensions\.)?(?:configure|getByType|findByType|the)\s*<\s*" + _EXT_TYPES +
    r"\s*>\s*(?:\(\s*\))?\s*(?:\??\.\s*(?:apply|run|also)\s*)?(?:\w+\s*->)?$"
    r"|^(?:(?:project\.)?extensions\.)?(?:configure|getByType)\s*\(\s*" + _EXT_TYPES +
    r"(?:::class(?:\.java)?)?\s*\)\s*(?:\.\s*(?:apply|run|also)\s*)?(?:\w+\s*->)?$"
    r"|^android\s*\.\s*(?:apply|run|also)\s*$|^with\s*\(\s*android\s*\)\s*$")


def parse_header(header):
    h = header.strip()
    if HEADER_ANDROID.match(h):
        return "android"
    for rx in (HEADER_CALL, HEADER_DELEGATE):
        m = rx.match(h)
        if m:
            return m.group(1)
    m = HEADER_PLAIN.match(h)
    if m and m.group(1) not in ("if", "else", "when", "try", "for", "while", "apply", "run", "also", "with"):
        return m.group(1)
    return None


def parse_blocks(text):
    """Parse comment-free Gradle text into a tree of brace blocks with their own statements."""
    root = Node("<root>", 1)
    cur, line, start_line = [], 1, 1
    node = root
    i, n = 0, len(text)

    def flush():
        s = "".join(cur).strip()
        if s:
            node.statements.append((start_line, s))
        cur.clear()

    while i < n:
        c = text[i]
        if c in "\"'":
            j = _string_end(text, i)
            if not "".join(cur).strip():
                start_line = line
            cur.append(text[i:j])
            line += text.count("\n", i, j)
            i = j
            continue
        if c == "\n" or c == ";":
            # keep multi-line expressions together while inside (), [] or after a trailing operator
            pending = "".join(cur)
            if c == "\n" and (_unbalanced(pending) or pending.rstrip().endswith((",", "+", "=", "(", "["))):
                cur.append(" ")
            else:
                flush()
            if c == "\n":
                line += 1
            i += 1
            continue
        if c == "{":
            header = "".join(cur).strip()
            cur.clear()
            child = Node(header, start_line if header else line, node)
            node.children.append(child)
            node = child
            i += 1
            continue
        if c == "}":
            flush()
            if node.parent is not None:
                node = node.parent
            i += 1
            continue
        if not "".join(cur).strip() and not c.isspace():
            start_line = line
        cur.append(c)
        i += 1
    flush()
    return root


def _unbalanced(s):
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c in "\"'":
            i = _string_end(s, i)
            continue
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        i += 1
    return depth > 0


TRANSPARENT = re.compile(r"^(if\b|else\b|when\b|try\b|\}?\s*else\b|with\s*\(|run\b|apply\b|also\b)")
CONDITIONAL = re.compile(r"^(if\b|when\b|\}?\s*else\b)")


def _balanced_paren(text, start):
    """Index just past the ')' matching the '(' at start, or -1."""
    depth, i = 0, start
    while i < len(text):
        c = text[i]
        if c in "\"'":
            i = _string_end(text, i)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def _and(cond, more):
    return more if cond is None else "%s and %s" % (cond, more)


def iter_statements(node, cond=None):
    """Own statements plus those inside if/else/when/apply blocks.

    Yields (line, text, condition). condition is None when the statement always runs, otherwise the text of
    the if/else/when header(s) it depends on. apply/run/with/also/try blocks are not conditions.
    """
    for line, text in node.statements:
        m = re.match(r"^if\s*\(", text)
        if m:  # one-line `if (x) applicationIdSuffix = ".y"`
            end = _balanced_paren(text, m.end() - 1)
            if end > 0 and text[end:].strip():
                yield line, text[end:].strip(), _and(cond, re.sub(r"\s+", " ", text[:end])[:100])
                continue
        yield line, text, cond
    for c in node.children:
        h = (c.header or "").strip()
        if c.name is None and TRANSPARENT.match(h):
            sub = cond
            if CONDITIONAL.match(h):
                sub = _and(cond, re.sub(r"\s+", " ", h.lstrip("}").strip())[:100])
            for item in iter_statements(c, sub):
                yield item


def find_nodes(node, name):
    out = []
    for c in node.children:
        if c.name == name:
            out.append(c)
        elif c.name is None and TRANSPARENT.match(c.header or ""):
            out.extend(find_nodes(c, name))
    return out


ASSIGN = re.compile(r"^(?:it\.|this\.)?([A-Za-z_][\w]*)\s*(\+?=)\s*(.+)$")
CALL = re.compile(r"^(?:it\.|this\.)?([A-Za-z_][\w]*)\s*\((.*)\)\s*$")
SPACE = re.compile(r"^(?:it\.|this\.)?([A-Za-z_][\w]*)\s+([^=+].*)$")


def split_statement(text):
    """'applicationId "x"', 'applicationId = "x"', 'applicationId("x")' -> ('applicationId', '"x"')."""
    for rx in (ASSIGN, CALL, SPACE):
        m = rx.match(text)
        if m:
            return m.group(1), m.group(m.lastindex).strip()
    return None, None


SETTER_ALIASES = {"setApplicationId": "applicationId", "setApplicationIdSuffix": "applicationIdSuffix",
                  "setNamespace": "namespace", "setSigningConfig": "signingConfig", "setDebuggable": "debuggable"}


def props(node):
    """{key: (value, line, condition, entries)}; the first three describe the first assignment found and
    entries lists every assignment as (value, line, condition) in source order."""
    out = {}
    for line, text, cond in sorted(iter_statements(node), key=lambda t: t[0]):
        key, val = split_statement(text)
        key = SETTER_ALIASES.get(key, key)
        if not key:
            continue
        if key not in out:
            out[key] = (val, line, cond, [])
        out[key][3].append((val, line, cond))
    return out


def alternatives(entries):
    """Possible outcomes of a sequence of (value, line, condition) assignments.

    Returns a list of (value, line, condition) where value None means "not set here". An unconditional
    assignment replaces everything before it; a conditional one adds an alternative; a plain `else` branch
    removes the "neither branch ran" alternative of its if-chain.
    """
    cands = [(None, None, None)]
    chain_base = None
    for raw, line, cond in entries:
        if cond is None:
            cands = [(raw, line, None)]
            chain_base = None
            continue
        last = cond.split(" and ")[-1]
        if re.match(r"^else\b(?!\s*if)", last) and chain_base is not None:
            cands = cands[chain_base:] + [(raw, line, cond)]
            chain_base = None
            continue
        if last.startswith("if"):
            chain_base = len(cands)
        cands = cands + [(raw, line, cond)]
    return cands


# ---------------------------------------------------------------- Expression evaluation

class Ctx:
    def __init__(self, variables, properties, path):
        self.vars = variables      # name -> raw expression
        self.props = properties    # gradle.properties
        self.path = path
        self._busy = set()

    def var(self, name):
        if name not in self.vars and name in self.props and not self.path.endswith(".kts"):
            return self.props[name]  # Groovy resolves bare names to Gradle properties
        if name in self._busy or name not in self.vars:
            return UNRESOLVED
        self._busy.add(name)
        try:
            return evaluate(self.vars[name], self)
        finally:
            self._busy.discard(name)


PROP_CALL = re.compile(
    r"""^(?:project\.|rootProject\.)?(?:property|findProperty|providers\.gradleProperty)\s*\(\s*["']([\w.\-]+)["']\s*\)"""
    r"""(?:\.get\(\)|\.getOrElse\(\s*["']([^"']*)["']\s*\)|\.orNull|\.orElse\(\s*["']([^"']*)["']\s*\)\.get\(\))?"""
    r"""(?:\s*\?:\s*["']([^"']*)["'])?(?:\s+as\s+String\??)?$""")
PROP_INDEX = re.compile(r"""^(?:project\.|rootProject\.)?(?:properties|getProperties\(\))\s*(?:\[\s*["']([\w.\-]+)["']\s*\]|\.getOrDefault\(\s*["']([\w.\-]+)["']\s*,\s*["']([^"']*)["']\s*\)|\.get\(\s*["']([\w.\-]+)["']\s*\))(?:\s+as\s+String\??)?$""")
EXT_REF = re.compile(r"""^(?:(?:rootProject|project)\.)?(?:ext\.|extra\[\s*["'](\w+)["']\s*\]|extra\.get\(\s*["'](\w+)["']\s*\))?(\w+)?$""")


def _split_plus(expr):
    parts, depth, i, start = [], 0, 0, 0
    while i < len(expr):
        c = expr[i]
        if c in "\"'":
            i = _string_end(expr, i)
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "+" and depth == 0:
            parts.append(expr[start:i])
            start = i + 1
        i += 1
    parts.append(expr[start:])
    return [p.strip() for p in parts]


def evaluate(expr, ctx):
    """Evaluate a small Groovy/Kotlin string expression. Returns a str, or None if unresolvable."""
    if expr is None:
        return UNRESOLVED
    e = expr.strip().rstrip(";").strip()
    e = re.sub(r"\.toString\(\)$", "", e)
    e = re.sub(r"\s+as\s+String\??$", "", e)
    while e.startswith("(") and e.endswith(")") and not _unbalanced(e[1:-1]) and e.count("(") == e.count(")"):
        e = e[1:-1].strip()
    if not e:
        return UNRESOLVED
    parts = _split_plus(e)
    if len(parts) > 1:
        vals = [evaluate(p, ctx) for p in parts]
        return UNRESOLVED if any(v is None for v in vals) else "".join(vals)
    if e[0] in "\"'" and _string_end(e, 0) == len(e):
        q3 = e[:3] in ('"""', "'''")
        body = e[3:-3] if q3 else e[1:-1]
        if e[0] == "'":
            return body
        return _interpolate(body, ctx)
    m = PROP_CALL.match(e)
    if m:
        key = m.group(1)
        if key in ctx.props:
            return ctx.props[key]
        default = m.group(2) or m.group(3) or m.group(4)
        return default if default is not None else UNRESOLVED
    m = PROP_INDEX.match(e)
    if m:
        key = m.group(1) or m.group(2) or m.group(4)
        if key in ctx.props:
            return ctx.props[key]
        return m.group(3) if m.group(3) is not None else UNRESOLVED
    if re.match(r"^[\w.\[\]\"' ()]+$", e) and "(" not in e.replace('extra.get(', ''):
        m = EXT_REF.match(e)
        if m:
            name = m.group(1) or m.group(2) or m.group(3)
            if name:
                return ctx.var(name)
    return UNRESOLVED


def _interpolate(body, ctx):
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            out.append(body[i + 1])
            i += 2
            continue
        if c == "$":
            if body[i + 1:i + 2] == "{":
                j = body.find("}", i)
                if j < 0:
                    return UNRESOLVED  # unclosed ${: never loop
                inner = body[i + 2:j]
                val = evaluate(inner, ctx)
                if val is None:
                    return UNRESOLVED
                out.append(val)
                i = j + 1
                continue
            m = re.match(r"\$([A-Za-z_]\w*)", body[i:])
            if m:
                val = ctx.var(m.group(1))
                if val is None:
                    return UNRESOLVED
                out.append(val)
                i += len(m.group(0))
                continue
        out.append(c)
        i += 1
    return "".join(out)


VAR_DEF = re.compile(r"""^(?:(?:final|static|private|internal|public|const|def|val|var|String)\s+)+([A-Za-z_]\w*)\s*(?::\s*String\??)?\s*=\s*(.+)$""")
VAR_BY_PROJECT = re.compile(r"""^(?:(?:private|internal)\s+)?va[lr]\s+([A-Za-z_]\w*)\s*(?::\s*String\??)?\s+by\s+project\b""")
EXT_SET = re.compile(r"""^(?:(?:rootProject|project)\.)?(?:ext\.(\w+)|extra\[\s*["'](\w+)["']\s*\]|ext\[\s*["'](\w+)["']\s*\])\s*=\s*(.+)$""")
EXTRA_SET = re.compile(r"""^(?:(?:rootProject|project)\.)?extra\.set\(\s*["'](\w+)["']\s*,\s*(.+)\)$""")


def collect_vars(root):
    out = {}

    def visit(node, in_ext):
        for line, text in node.statements:
            m = VAR_BY_PROJECT.match(text)
            if m:
                out.setdefault(m.group(1), 'property("%s")' % m.group(1))
                continue
            m = VAR_DEF.match(text)
            if m and m.group(1) not in out:
                out[m.group(1)] = m.group(2)
                continue
            m = EXT_SET.match(text)
            if m:
                out.setdefault(m.group(1) or m.group(2) or m.group(3), m.group(4))
                continue
            m = EXTRA_SET.match(text)
            if m:
                out.setdefault(m.group(1), m.group(2))
                continue
            if in_ext:
                key, val = split_statement(text)
                if key and "=" in text:
                    out.setdefault(key, val)
        for c in node.children:
            visit(c, in_ext or c.name in ("ext", "extra"))

    visit(root, False)
    return out


def read_properties(path):
    out = {}
    for line in read(path).splitlines():
        s = line.strip()
        if not s or s[0] in "#!":
            continue
        m = re.match(r"^([^=:\s]+)\s*[=:]\s*(.*)$", s)
        if m:
            out[m.group(1)] = m.group(2)
    return out


# ---------------------------------------------------------------- Repo walking

APPLY_FALSE = re.compile(r"\bapply\s*\(?\s*false")
# Code that reacts to a plugin applied elsewhere (root allprojects/subprojects blocks); it does not apply it.
PLUGIN_REACTION = re.compile(r"""\b(?:withId|withPlugin|hasPlugin|findPlugin|getPlugin)\s*\(\s*["'][^"']*["']\s*\)""")


def plugin_text(text):
    """Build-file text without 'apply false' plugin declarations (root build files declare but do not apply)
    and without plugins.withId(...)/pluginManager.withPlugin(...) references."""
    text = re.sub(r"\n\s*(?=\.?\s*apply\s*\(?\s*false)", " ", text)  # `alias(x)\n    .apply(false)`
    text = PLUGIN_REACTION.sub("", text)
    return "\n".join(line for line in text.splitlines() if not APPLY_FALSE.search(line))


def declares_app_plugin_apply_false(text):
    """True when the file declares the application plugin only with `apply false` (a root build file)."""
    joined = re.sub(r"\n\s*(?=\.?\s*apply\s*\(?\s*false)", " ", text)
    return any(APP_PLUGIN.search(line) and APPLY_FALSE.search(line) for line in joined.splitlines())


# Files the scan declined to open (symlinks, FIFOs, devices, paths outside the repo). Reset by scan().
SKIPPED = []
_ROOT = [None, None]  # real path and absolute path of the repo being scanned


def _inside(repo, path):
    """True when path (after resolving symlinks) is inside repo."""
    root = os.path.realpath(repo)
    real = os.path.realpath(path)
    return real == root or real.startswith(root.rstrip(os.sep) + os.sep)


def _is_regular(path):
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _skip(path, why):
    if _ROOT[1] and os.path.isabs(path):
        path = rel(_ROOT[1], path)
    if not any(e.startswith(path + " (") for e in SKIPPED):
        SKIPPED.append("%s (%s)" % (path, why))


def walk(repo):
    """Regular files under repo. Symlinks, FIFOs, sockets and devices are never yielded or opened."""
    for dirpath, dirnames, filenames in os.walk(repo):  # followlinks=False: symlinked dirs are not entered
        keep = []
        for d in dirnames:
            if d in SKIP_DIRS or (d.startswith(".") and d != ".github"):
                continue
            if os.path.islink(os.path.join(dirpath, d)):
                _skip(rel(repo, os.path.join(dirpath, d)), "symlinked directory not followed")
                continue
            keep.append(d)
        dirnames[:] = sorted(keep)
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode):
                _skip(rel(repo, path), "symlink not followed")
                continue
            if not stat.S_ISREG(st.st_mode):
                _skip(rel(repo, path), "not a regular file")
                continue
            yield path


def read(path):
    """Text of a regular file inside the scanned repo, or "" (never follows a final symlink, never opens
    FIFOs or devices, never reads outside the repo)."""
    if _ROOT[0] and not _inside(_ROOT[0], path):
        _skip(path, "outside the repository")
        return ""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return ""
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_FILE:
            return ""
        with os.fdopen(fd, "rb") as f:
            fd = None
            return f.read(MAX_FILE).decode("utf-8", "replace")
    except OSError:
        return ""
    finally:
        if fd is not None:
            os.close(fd)


def rel(repo, path):
    return os.path.relpath(path, repo).replace(os.sep, "/")


GIT_SAFE_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_TERMINAL_PROMPT": "0"}
GIT_SAFE_ARGS = ["-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-c",
                 "core.hooksPath=" + os.devnull, "--no-optional-locks"]


def git_command(repo, *args):
    """The git command line used to list tracked files. Repo-controlled settings that can run programs
    (core.fsmonitor, hooks) are overridden on the command line, and system/global config is ignored."""
    return ["git", "-C", repo] + GIT_SAFE_ARGS + list(args)


def git_tracked(repo):
    """Paths (relative to `repo`) that git tracks, or None if `repo` is not inside a git work tree. Works for a
    subfolder of a repo and for a worktree, where .git is a file or in a parent folder."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_SAFE_ENV)
    try:
        out = subprocess.run(git_command(repo, "ls-files", "-z"), capture_output=True, timeout=20, check=True,
                             env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return set(p for p in out.stdout.decode("utf-8", "replace").split("\0") if p)


# ---------------------------------------------------------------- Android Gradle modules

APP_PLUGIN = re.compile(r"""com\.android\.application|plugins\.android\.application|plugins\.androidApplication|plugins\.android\.app\b""")
LIB_PLUGIN = re.compile(r"""com\.android\.(?:library|dynamic-feature|test)|plugins\.android\.(?:library|dynamic\.feature|test)|plugins\.androidLibrary""")
APPLY_FROM = re.compile(r"""apply\s*\(?\s*from\s*[:=]\s*(?:file\(\s*)?["']([^"']+)["']""")


def load_gradle(path):
    text = strip_comments(read(path))
    return text, parse_blocks(text)


def resolve_apply_path(spec, module_dir, repo):
    """(path, None) for a readable script inside the repo, else (None, reason)."""
    spec = spec.replace("${rootDir}", repo).replace("$rootDir", repo).replace("${rootProject.projectDir}", repo)
    spec = spec.replace("${projectDir}", module_dir).replace("$projectDir", module_dir)
    if spec.startswith(("http:", "https:")):
        return None, "is remote"
    p = os.path.normpath(spec if os.path.isabs(spec) else os.path.join(module_dir, spec))
    if not _inside(repo, p):
        return None, "is outside the repository (not opened)"
    if os.path.islink(p):
        return None, "is a symlink (not followed)"
    if not _is_regular(p):
        return None, "was not found"
    return p, None


class Module:
    def __init__(self, repo, path):
        self.repo = repo
        self.path = path
        self.dir = os.path.dirname(path)
        self.warnings = []
        self.applied = []


def gradle_properties(repo, module_dir):
    """gradle.properties from the repo root down to the module (android/gradle.properties in Flutter and
    React Native projects sits between them); the nearer file wins."""
    chain, d = [], os.path.abspath(module_dir)
    top = os.path.abspath(repo)
    while True:
        chain.append(d)
        if d == top or os.path.dirname(d) == d or not _inside(top, d):
            break
        d = os.path.dirname(d)
    if top not in chain:
        chain.append(top)
    props = {}
    for d in reversed(chain):
        props.update(read_properties(os.path.join(d, "gradle.properties")))
    return props


DYNAMIC_APP_ID = re.compile(
    r"\bapplicationId\s*\.\s*set\s*\("                       # androidComponents onVariants { applicationId.set(...) }
    r"|\bmergedFlavor\s*\.\s*(?:applicationId|setApplicationId)\b"
    r"|\b(?!defaultConfig\b|android\b|this\b|it\b)\w+\s*\.\s*(?:applicationId\s*=(?!=)|setApplicationId\s*\()")


def dynamic_app_id_sites(text):
    """Places where build logic changes applicationId per variant at configuration time."""
    sites = []
    for m in DYNAMIC_APP_ID.finditer(text):
        sites.append(text.count("\n", 0, m.start()) + 1)
    for m in re.finditer(r"\bapplicationVariants\b", text):
        brace = text.find("{", m.end())
        if brace == -1:
            continue
        depth, i = 0, brace
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if re.search(r"\bapplicationId\b", text[brace:i]):
            sites.append(text.count("\n", 0, m.start()) + 1)
    return sorted(set(sites))


def analyze_module(repo, path, root_vars, warnings_out):
    mod = Module(repo, path)
    text, tree = load_gradle(path)
    # applied scripts first (in order), then the module's own file
    trees = []
    texts = []
    for spec in APPLY_FROM.findall(text):
        p, why = resolve_apply_path(spec, mod.dir, repo)
        if p:
            t2, tr2 = load_gradle(p)
            trees.append((p, tr2))
            texts.append((p, t2))
            mod.applied.append(rel(repo, p))
        else:
            mod.warnings.append("Applied script `%s` %s; settings in it were not read." % (spec, why))
    trees.append((path, tree))
    texts.append((path, text))
    variables = dict(root_vars)
    for p, tr in trees:
        variables.update(collect_vars(tr))
    ctx = Ctx(variables, gradle_properties(repo, mod.dir), path)

    namespace = None
    default = {"applicationId": None, "applicationIdSuffix": None}
    dims = []
    flavors = {}       # name -> dict
    build_types = {"debug": {"name": "debug", "debuggable": True, "suffix": None, "signingConfig": "debug",
                             "declared": False, "line": None},
                   "release": {"name": "release", "debuggable": False, "suffix": None, "signingConfig": None,
                               "declared": False, "line": None}}
    signing = {}
    conditional = []
    signing_conditional = []
    variant_filter = False

    def val(raw, line, file, cond=None):
        return {"value": evaluate(raw, ctx), "raw": raw, "file": rel(repo, file), "line": line,
                "conditional": False}

    def pick(entry, file, what):
        """Value dict for a props() entry; conditional assignments become candidates, never a resolved value."""
        alts = alternatives(entry[3])
        if len(alts) == 1 and alts[0][2] is None:
            return val(alts[0][0], alts[0][1], file)
        cands = []
        for raw, line, cond in alts:
            if raw is None:
                cands.append({"value": None, "unset": True, "when": "no branch sets it", "raw": None})
            else:
                cands.append({"value": evaluate(raw, ctx), "unset": False, "raw": raw,
                              "when": cond or "always", "line": line})
        first = next(x for x in alts if x[2] is not None)
        conditional.append("%s at %s:%s depends on `%s`" % (what, rel(repo, file), first[1], first[2]))
        return {"value": None, "raw": first[0], "file": rel(repo, file), "line": first[1], "conditional": True,
                "condition": first[2], "candidates": cands}

    for file, tr in trees:
        for android in find_nodes(tr, "android"):
            p = props(android)
            if "namespace" in p:
                namespace = pick(p["namespace"], file, "namespace")
            for line, stmt, cond in iter_statements(android):
                if stmt.startswith("flavorDimensions"):
                    for d in re.findall(r"""["']([^"']+)["']""", stmt):
                        if d not in dims:
                            dims.append(d)
                m = re.match(r"^defaultConfig\.(applicationId|applicationIdSuffix)\s*=?\s*(.+)$", stmt)
                if m:
                    default[m.group(1)] = pick((m.group(2), line, cond, [(m.group(2), line, cond)]), file,
                                               "defaultConfig." + m.group(1))
                if re.search(r"\bvariantFilter\b|\bbeforeVariants\b|\.enable\s*=\s*false|\bignore\s*=\s*true", stmt):
                    variant_filter = True
            for dc in find_nodes(android, "defaultConfig"):
                dp = props(dc)
                for k in ("applicationId", "applicationIdSuffix"):
                    if k in dp:
                        default[k] = pick(dp[k], file, "defaultConfig." + k)
            for pf in find_nodes(android, "productFlavors"):
                for fl in pf.children:
                    if not fl.name:
                        continue
                    fp = props(fl)
                    f = flavors.setdefault(fl.name, {"name": fl.name, "dimension": None, "applicationId": None,
                                                     "suffix": None, "signingConfig": None, "line": fl.line,
                                                     "file": rel(repo, file)})
                    if "dimension" in fp:
                        f["dimension"] = evaluate(fp["dimension"][0], ctx) or fp["dimension"][0]
                    if "applicationId" in fp:
                        f["applicationId"] = pick(fp["applicationId"], file, "flavor %s applicationId" % fl.name)
                    if "applicationIdSuffix" in fp:
                        f["suffix"] = pick(fp["applicationIdSuffix"], file, "flavor %s applicationIdSuffix" % fl.name)
                    if "signingConfig" in fp:
                        f["signingConfig"], f["signing_options"] = signing_choice(
                            fp["signingConfig"], rel(repo, file), None, "flavor %s signingConfig" % fl.name,
                            signing_conditional)
                for line, stmt, cond in iter_statements(pf):  # create("x") / register("x") without a body
                    m = HEADER_CALL.match(stmt)
                    if m:
                        flavors.setdefault(m.group(1), {"name": m.group(1), "dimension": None, "applicationId": None,
                                                        "suffix": None, "signingConfig": None, "line": line,
                                                        "file": rel(repo, file)})
            for bt_block in find_nodes(android, "buildTypes"):
                for bt in bt_block.children:
                    if not bt.name:
                        continue
                    bp = props(bt)
                    b = build_types.setdefault(bt.name, {"name": bt.name, "debuggable": False, "suffix": None,
                                                         "signingConfig": None, "declared": True, "line": bt.line})
                    b["declared"], b["line"], b["file"] = True, bt.line, rel(repo, file)
                    if "initWith" in bp:
                        base = re.sub(r"""^(?:buildTypes\.)?(?:getByName\(\s*["'])?(\w+).*$""", r"\1", bp["initWith"][0])
                        if base in build_types and base != bt.name:
                            src = build_types[base]
                            b["debuggable"] = src["debuggable"]
                            b["suffix"] = b["suffix"] or src["suffix"]
                            if not b["signingConfig"]:
                                b["signingConfig"] = src["signingConfig"]
                                b["signing_options"] = src.get("signing_options")
                    for k in ("debuggable", "isDebuggable"):
                        if k in bp:
                            b["debuggable"] = bp[k][0].strip() == "true"
                    if "applicationIdSuffix" in bp:
                        b["suffix"] = pick(bp["applicationIdSuffix"], file,
                                           "build type %s applicationIdSuffix" % bt.name)
                    if "signingConfig" in bp:
                        b["signingConfig"], b["signing_options"] = signing_choice(
                            bp["signingConfig"], rel(repo, file), b["signingConfig"],
                            "build type %s signingConfig" % bt.name, signing_conditional)
            for sc_block in find_nodes(android, "signingConfigs"):
                for sc in sc_block.children:
                    if sc.name:
                        signing[sc.name] = signing_config(repo, file, sc, ctx)
    if conditional:
        mod.warnings.append(
            "Some package-name values are set inside if/else/when blocks (%s). The affected variants are listed "
            "as unresolved with every possible package name; check which branch your release build takes."
            % "; ".join(conditional[:5]))
    if signing_conditional:
        mod.warnings.append(
            "The signing config is chosen at build time (%s). The affected variants list the signing config as "
            "unresolved; check which key signs the build you ship (read it from the APK with cert_fingerprint.py)."
            % "; ".join(signing_conditional[:5]))
    if variant_filter:
        mod.warnings.append("Variant filters are present; some flavor and build-type combinations may be "
                            "disabled and never built.")
    mod.dynamic = []
    for file, t in texts:
        for line in dynamic_app_id_sites(t):
            mod.dynamic.append("%s:%s" % (rel(repo, file), line))
    if mod.dynamic:
        mod.warnings.append(
            "Build logic changes applicationId per variant at configuration time (%s: androidComponents "
            "applicationId.set, applicationVariants or mergedFlavor). The values below are the static ones and "
            "are marked unresolved; read the real package name from a built APK." % ", ".join(mod.dynamic[:5]))

    # applicationId fallback chain: defaultConfig.applicationId -> namespace -> manifest package
    fallback = None
    if namespace is not None and not namespace.get("conditional"):
        fallback = dict(namespace, source="namespace")
    if fallback is None:
        manifest = os.path.join(mod.dir, "src", "main", "AndroidManifest.xml")
        m = re.search(r"""<manifest[^>]*\spackage\s*=\s*["']([^"']+)["']""", read(manifest), re.S)
        if m:
            fallback = {"value": m.group(1), "raw": m.group(1), "file": rel(repo, manifest), "line": None,
                        "conditional": False, "source": "manifest"}
    base = default["applicationId"]
    if base is None and fallback is not None:
        base = fallback
        if fallback["source"] == "namespace":
            mod.warnings.append("No applicationId; the namespace is used as the package name (Android Gradle "
                                "plugin default).")
    mod.fallback = fallback
    mod.namespace = namespace
    mod.default = default
    mod.base = base
    mod.dims = dims
    mod.flavors = flavors
    mod.build_types = build_types
    mod.signing = signing
    mod.variants = compute_variants(mod)
    warnings_out.extend("%s: %s" % (rel(repo, path), w) for w in mod.warnings)
    return mod


SIGNING_REF = re.compile(
    r"""signingConfigs\s*(?:\.\s*(?:getByName|named|findByName|maybeCreate)\(\s*["'](\w+)["']\s*\)"""
    r"""|\[\s*["'](\w+)["']\s*\]|\.\s*(\w+)\b(?!\s*[(<])(?!\s*\.\s*\w+\s*\())""")


def _signing_ref(raw):
    """Name of the signing config a build type or flavor uses, or 'unresolved: <expr>'."""
    m = SIGNING_REF.search(raw)
    if m:
        name = m.group(1) or m.group(2) or m.group(3)
        if name not in ("getByType", "getByName", "named", "findByName", "maybeCreate", "get", "getAt"):
            return name
    if raw.strip() in ("null",):
        return None
    return "unresolved: %s" % re.sub(r"\s+", " ", raw.strip())[:80]


def _signing_refs(raw):
    """Every signing config name an expression names, in order (a ternary or if-expression names several)."""
    names = []
    for m in SIGNING_REF.finditer(raw):
        name = m.group(1) or m.group(2) or m.group(3)
        if name and name not in ("getByType", "getByName", "named", "findByName", "maybeCreate", "get", "getAt") \
                and name not in names:
            names.append(name)
    return names


def signing_choice(entry, file, inherited, what, conditional):
    """(signing config, options) for a props() entry of signingConfig.

    The value is a config name, None, or 'unresolved: a or b (...)' when if/else/when blocks or a ternary choose
    between configs; options lists every config name it can be (None for "not set")."""
    alts = alternatives(entry[3])
    options, conds = [], []
    for raw, line, cond in alts:
        if raw is None:
            opts = [inherited]
        else:
            refs = _signing_refs(raw)
            opts = refs if len(refs) > 1 else [_signing_ref(raw)]
            if len(refs) > 1:
                conds.append("an if/else or ternary expression at %s:%s" % (file, line))
        if cond is not None:
            conds.append("`%s` at %s:%s" % (cond, file, line))
        for o in opts:
            if o not in options:
                options.append(o)
    if len(options) == 1:
        return options[0], options
    shown = " or ".join(o if o else "none" for o in options)
    where = conds[0] if conds else "%s:%s" % (file, entry[1])
    conditional.append("%s chooses between %s (%s)" % (what, shown, where))
    return "unresolved: %s (chosen by %s)" % (shown, where), options


def _join_suffix(a, b):
    """AGP joins applicationIdSuffix parts with '.'."""
    if not b:
        return a
    if not a:
        return b if b.startswith(".") else "." + b
    return a + (b if b.startswith(".") else "." + b)


def _choices(v, unset_value):
    """[(value or None if unresolvable, raw, description)] for a value dict that may be conditional."""
    if v is None:
        return [(unset_value, None, None)]
    if not v.get("conditional"):
        return [(v["value"], v["raw"], None)]
    out = []
    for c in v["candidates"]:
        if c["unset"]:
            out.append((unset_value, None, "not set"))
        else:
            out.append((c["value"], c["raw"], c["when"]))
    return out


# Build types and modules that exist to measure or test the app, not to ship it (AGP's baseline-profile plugin
# adds nonMinifiedRelease and benchmarkRelease; test-harness apps are installed by instrumentation tests).
NON_SHIPPING_BUILD_TYPE = re.compile(r"(?i)benchmark|nonminified|baselineprofile|harness|screenshot|^(?:android)?tests?$"
                                     r"|^instrumentation$|^e2e$")
NON_SHIPPING_MODULE = re.compile(r"(?i)benchmark|baselineprofile|harness|screenshot|^(?:android)?tests?$|^test-?app$"
                                 r"|^e2e$|^instrumentation$")


def not_shipped_reason(bt, mod):
    """Why a variant does not ship to users (None when it may ship)."""
    if bt["debuggable"] or "debug" in bt["name"].lower():
        return "debug build type"
    if NON_SHIPPING_BUILD_TYPE.search(bt["name"]):
        return "benchmark or test build type"
    module = os.path.basename(mod.dir) if mod.dir != mod.repo else ""
    if module and NON_SHIPPING_MODULE.search(module):
        return "benchmark or test module"
    return None


def compute_variants(mod):
    flavors = list(mod.flavors.values())
    dims = list(mod.dims)
    if flavors:
        for f in flavors:
            if f["dimension"] is None:
                if len(dims) == 1:
                    f["dimension"] = dims[0]
                elif not dims:
                    f["dimension"] = "<default>"
            if f["dimension"] not in dims:
                dims.append(f["dimension"])
        groups = [[f for f in flavors if f["dimension"] == d] for d in dims]
        groups = [g for g in groups if g]
        combos = list(itertools.product(*groups))
    else:
        combos = [()]
    fallback = getattr(mod, "fallback", None)
    variants = []
    for combo in combos:
        for bt in mod.build_types.values():
            unresolved = []
            app = None
            app_src = None
            for f in combo:  # first dimension has the highest priority
                if f["applicationId"] is not None:
                    app, app_src = f["applicationId"], "flavor %s" % f["name"]
                    break
            if app is None:
                app, app_src = mod.base, (mod.base or {}).get("source", "defaultConfig")
            if app is None:
                unresolved.append("no applicationId, namespace or manifest package found")
            elif app.get("conditional"):
                unresolved.append("applicationId is set only when `%s` (%s:%s)" % (app["condition"], app["file"],
                                                                                  app["line"]))
            elif app["value"] is None:
                unresolved.append("applicationId = %s (%s:%s)" % (app["raw"], app["file"], app["line"]))
            fb = (fallback or {}).get("value")
            sources = [mod.default.get("applicationIdSuffix")] + [f["suffix"] for f in reversed(combo)] + [bt["suffix"]]
            for s in sources:
                if s is None:
                    continue
                if s.get("conditional"):
                    unresolved.append("applicationIdSuffix %s is set only when `%s` (%s:%s)"
                                      % (s["raw"], s["condition"], s["file"], s["line"]))
                elif s["value"] is None:
                    unresolved.append("applicationIdSuffix = %s (%s:%s)" % (s["raw"], s["file"], s["line"]))
            # every combination of alternatives, with unresolvable pieces shown as <expression>
            alt_lists = [_choices(app, fb)] + [_choices(s, "") for s in sources if s is not None]
            candidates = []
            for combo_alt in itertools.islice(itertools.product(*alt_lists), MAX_ALTERNATIVES):
                base_v, base_raw = combo_alt[0][0], combo_alt[0][1]
                text = base_v if base_v is not None else ("<%s>" % base_raw if base_raw else "<none>")
                for v, raw, _ in combo_alt[1:]:
                    text = _join_suffix(text, v if v is not None else "<%s>" % raw)
                if text not in candidates:
                    candidates.append(text)
            if mod.dynamic:
                unresolved.append("applicationId is changed by build logic at %s" % ", ".join(mod.dynamic[:3]))
            package = None if unresolved else candidates[0]
            pattern = candidates[0] if len(candidates) == 1 else " or ".join(candidates)
            name = "".join([combo[0]["name"]] + [f["name"][:1].upper() + f["name"][1:] for f in combo[1:]]) if combo else ""
            name = name + (bt["name"][:1].upper() + bt["name"][1:] if name else bt["name"])
            sc = bt["signingConfig"]
            sc_options = bt.get("signing_options") or [sc]
            if sc is None:
                for f in combo:
                    if f["signingConfig"]:
                        sc = f["signingConfig"]
                        sc_options = f.get("signing_options") or [sc]
                        break
            not_shipped = not_shipped_reason(bt, mod)
            multi_suffix = len([f for f in combo if f["suffix"]]) > 1
            variants.append({
                "variant": name,
                "flavors": [f["name"] for f in combo],
                "build_type": bt["name"],
                "package": package,
                "pattern": pattern,
                "candidates": [c for c in candidates if "<" not in c] if (package is None and len(candidates) > 1
                                                                         or mod.dynamic) else [],
                "application_id_from": app_src,
                "unresolved": unresolved,
                "debuggable": bt["debuggable"],
                "ships": not_shipped is None,
                "not_shipped_reason": not_shipped,
                "signing_config": sc,
                "signing_config_options": [o for o in sc_options if o],
                "note": "Several flavor suffixes are combined; confirm the order with a built APK." if multi_suffix else None,
            })
    return variants


def signing_config(repo, file, node, ctx):
    p = props(node)
    out = {"name": node.name, "file": rel(repo, file), "line": node.line, "store_file": None,
           "store_file_resolved": None, "key_alias": None, "passwords": {}, "warnings": []}
    literal_values = set()
    for key in ("storePassword", "keyPassword"):
        if key in p:
            v = evaluate(p[key][0], ctx) if secret_kind(p[key][0].strip(), ctx) == "literal" else None
            if v:
                literal_values.add(v)
    if "storeFile" in p:
        raw = p["storeFile"][0]
        out["store_file"] = re.sub(r"\s+", " ", raw)[:160]
        m = re.match(r"""^(?:rootProject\.|project\.)?file\(\s*(.+?)\s*\)$""", raw.strip())
        inner = m.group(1) if m else raw
        v = evaluate(inner, ctx)
        if v is None:
            out["store_file_source"] = _value_source(raw.strip())
        if v is not None:
            base = repo if raw.strip().startswith("rootProject.") else os.path.dirname(os.path.join(repo, out["file"]))
            path = v if os.path.isabs(v) else os.path.normpath(os.path.join(base, v))
            if _inside(repo, path):
                out["store_file_resolved"] = rel(repo, path)
                out["store_file_exists"] = _is_regular(path)
            else:
                out["store_file_resolved"] = v
                out["store_file_outside_repo"] = True
                out["warnings"].append("storeFile points outside the repository (`%s`); it was not opened or "
                                       "checked." % v)
    if "keyAlias" in p:
        alias = evaluate(p["keyAlias"][0], ctx)
        if alias is not None and alias in literal_values:
            alias = None
            out["key_alias_hidden"] = True
            out["warnings"].append("keyAlias has the same value as a committed password; it is not shown.")
        elif alias is None:
            out["key_alias_source"] = _value_source(p["keyAlias"][0].strip())
        out["key_alias"] = alias
    out["_refs"] = set()  # names the password expressions read (never values); removed before output
    out["_literal_at"] = []
    for key in ("storePassword", "keyPassword"):
        if key not in p:
            continue
        raw = p[key][0].strip()
        kind = secret_kind(raw, ctx)
        out["passwords"][key] = kind
        if kind != "literal":
            body = LITERAL_DEFAULT.split(raw)[0]  # never collect a literal default
            out["_refs"].update(re.findall(r"""(?:getOrDefault|getenv)\(\s*["']([\w.\-]+)["']""", raw))
            out["_refs"].update(re.findall(r"""["']([\w.\-]+)["']""", body))
            out["_refs"].update(re.findall(r"\b([A-Za-z_][\w.]*)\b", re.sub(r"""(["']).*?\1""", "", body)))
        else:
            out["_literal_at"].append("%s:%s" % (out["file"], p[key][1]))
        if kind == "literal":
            out["warnings"].append(
                "%s is a plain-text literal committed in %s:%s (value not shown). Move it to an environment "
                "variable or an untracked properties file, and treat the key as exposed if this repo is public."
                % (key, out["file"], p[key][1]))
        elif kind in ("property with literal default", "environment variable with literal default"):
            out["warnings"].append(
                "%s falls back to a literal default committed in %s:%s (value not shown). Fine for CI "
                "placeholders; make sure a real password is never the default." % (key, out["file"], p[key][1]))
    # The standard Android debug keystore password is public ("android"); remember only whether every committed
    # password is that well-known value, never the values themselves.
    out["standard_debug_password"] = bool(literal_values) and literal_values == {"android"}
    if node.name == "debug" and out["store_file"] is None:
        out["warnings"] = []
    return out


def _value_source(raw):
    """Where an unresolved storeFile or keyAlias value comes from, for display (never the raw expression)."""
    kind = classify_secret_source(raw)
    return {"expression": "build-script code", "literal": "a literal"}.get(kind, kind)


LITERAL_DEFAULT = re.compile(r"""getOrDefault\(\s*["'][^"']+["']\s*,\s*["']|\?:\s*["']|getOrElse\(\s*["']"""
                             r"""|orElse\(\s*["']|getenv\(\s*["'][^"']+["']\s*,\s*["']""")


def secret_kind(raw, ctx, depth=0):
    """classify_secret_source, following a bare variable to the value it was given (def pw = "x"; storePassword pw)."""
    if depth < 5 and re.fullmatch(r"[A-Za-z_]\w*", raw) and raw in getattr(ctx, "vars", {}):
        return secret_kind(ctx.vars[raw].strip(), ctx, depth + 1)
    return classify_secret_source(raw)


def classify_secret_source(raw):
    if re.match(r"""^["'].*["']$""", raw):
        return "literal"
    env = "getenv" in raw or "System.env" in raw or "providers.environmentVariable" in raw
    if LITERAL_DEFAULT.search(raw):  # before the env check: getenv("X") ?: "literal" still commits a literal
        return "environment variable with literal default" if env else "property with literal default"
    if env:
        return "environment variable"
    if re.search(r"[Pp]ropert|\[\s*[\"']", raw):
        return "properties file or Gradle property"
    return "expression"


# ---------------------------------------------------------------- Cross-platform configs

def scan_cross_platform(repo, files):
    found, frameworks = [], set()
    for path in files:
        fn = os.path.basename(path)
        r = rel(repo, path)
        if fn == "pubspec.yaml" and "flutter:" in read(path):
            frameworks.add("Flutter")
        elif fn == "package.json":
            t = read(path)
            if '"react-native"' in t:
                frameworks.add("React Native")
            if '"expo"' in t:
                frameworks.add("Expo")
            if '"@capacitor/android"' in t:
                frameworks.add("Capacitor")
            if '"cordova-android"' in t:
                frameworks.add("Cordova")
        elif fn == "app.json":
            try:
                data = json.loads(read(path))
            except ValueError:
                continue
            exp = data.get("expo", data) if isinstance(data, dict) else {}
            android = exp.get("android") if isinstance(exp, dict) else None
            if isinstance(android, dict) and android.get("package"):
                found.append({"source": "Expo app.json android.package", "package": android["package"], "file": r})
                frameworks.add("Expo")
        elif re.match(r"app\.config\.(js|ts|mjs|cjs)$", fn):
            t = strip_comments(read(path))
            frameworks.add("Expo")
            for m in re.finditer(r"""\bpackage\s*:\s*([^,\n}]+)""", t):
                expr = m.group(1).strip()
                lit = re.match(r"""^(["'`])([\w.]+)\1$""", expr)
                line = t.count("\n", 0, m.start()) + 1
                if lit:
                    found.append({"source": "Expo app.config android.package", "package": lit.group(2),
                                  "file": r, "line": line})
                else:
                    found.append({"source": "Expo app.config android.package", "package": None,
                                  "unresolved": expr[:120], "file": r, "line": line})
        elif fn == "capacitor.config.json":
            try:
                data = json.loads(read(path))
                if data.get("appId"):
                    found.append({"source": "Capacitor appId", "package": data["appId"], "file": r})
                    frameworks.add("Capacitor")
            except (ValueError, AttributeError):
                pass
        elif re.match(r"capacitor\.config\.(ts|js)$", fn):
            m = re.search(r"""appId\s*:\s*["']([\w.]+)["']""", read(path))
            if m:
                found.append({"source": "Capacitor appId", "package": m.group(1), "file": r})
                frameworks.add("Capacitor")
        elif fn == "config.xml":
            t = read(path)
            m = re.search(r"<widget\b([^>]*)>", t, re.S)
            if m and "cordova" in t.lower() or (m and "xmlns:cdv" in m.group(1)):
                pkg = re.search(r"""android-packageName\s*=\s*["']([^"']+)["']""", m.group(1))
                wid = re.search(r"""\bid\s*=\s*["']([^"']+)["']""", m.group(1))
                val = (pkg or wid).group(1) if (pkg or wid) else None
                if val:
                    found.append({"source": "Cordova config.xml %s" % ("android-packageName" if pkg else "widget id"),
                                  "package": val, "file": r})
                    frameworks.add("Cordova")
    return found, sorted(frameworks)


# ---------------------------------------------------------------- Secrets, channels, Play signing

DEBUG_KEYSTORE = re.compile(r"(?i)^debug(?:[-_.][\w.-]*)?\.(?:keystore|jks)$")
PROPS_SECRET_FILES = re.compile(r"^(key|keystore|signing|release|upload|local|gradle|secrets?)[\w.-]*\.properties$")


def scan_secrets(repo, files, tracked):
    out = []
    for path in files:
        fn = os.path.basename(path)
        if not PROPS_SECRET_FILES.match(fn):
            continue
        for i, line in enumerate(read(path).splitlines(), 1):
            m = re.match(r"^\s*([\w.\-]+)\s*[=:]\s*(\S.*)$", line)
            if m and SECRET_KEY_RE.search(m.group(1)):
                r = rel(repo, path)
                out.append({"file": r, "line": i, "key": m.group(1), "value": "(present, not shown)",
                            "tracked_in_git": (r in tracked) if tracked is not None else None})
    return out


def scan_keystores(repo, files, tracked):
    out = []
    for path in files:
        if path.lower().endswith(KEYSTORE_EXTS):
            r = rel(repo, path)
            out.append({"file": r, "tracked_in_git": (r in tracked) if tracked is not None else None,
                        "is_debug_keystore": bool(DEBUG_KEYSTORE.match(os.path.basename(path))),
                        "command": "keytool -list -v -keystore %s" % shlex.quote(r)})
    return out


CHANNEL_RULES = [
    ("Google Play", "plugin", re.compile(r"com\.github\.triplet\.play|triplet\.play|gradle-play-publisher")),
    ("Google Play", "fastlane supply", re.compile(r"upload_to_play_store|\bsupply\s*\(|json_key_file")),
    ("Google Play", "CI upload action", re.compile(r"r0adkll/upload-google-play|upload-google-play|publishBundle|publishReleaseBundle|publishApps")),
    ("Google Play", "store link", re.compile(r"play\.google\.com/store/apps/details")),
    ("Google Play", "EAS submit", re.compile(r'"submit"\s*:\s*\{[^}]*"android"', re.S)),
    ("F-Droid", "store link", re.compile(r"f-droid\.org/(?:[\w-]+/)?(?:packages|app)/"
                                         r"|f-droid\.org/(?:[\w-]+/)?repository/browse/?\?[^\s)\]\"'>]*\bfdid=")),
    ("F-Droid", "metadata", re.compile(r"^\.fdroid\.yml$")),
    ("IzzyOnDroid", "store link", re.compile(r"apt\.izzysoft\.de|izzyondroid", re.I)),
    ("GitHub releases (APK)", "CI release upload", re.compile(r"softprops/action-gh-release|ncipollo/release-action|gh release (?:create|upload)|upload-release-asset")),
    ("GitHub releases (APK)", "link to GitHub releases", re.compile(r"github\.com/[\w.-]+/[\w.-]+/releases")),
    ("Obtainium", "mention", re.compile(r"obtainium", re.I)),
    ("Accrescent", "mention", re.compile(r"accrescent", re.I)),
    ("Samsung Galaxy Store", "store link", re.compile(r"galaxystore\.samsung\.com|galaxy\.store/")),
    ("Huawei AppGallery", "SDK or link", re.compile(r"agconnect|appgallery\.huawei\.com")),
    ("Amazon Appstore", "SDK or link", re.compile(r"amazon\.com/[^\s)]*/dp/|com\.amazon\.device")),
    ("Firebase App Distribution (testers)", "plugin or action", re.compile(r"firebase\.appdistribution|appDistributionUpload|Firebase-Distribution-Github-Action")),
    # The other participating stores in the 2026 rollout (hints only; check with the developer)
    ("Xiaomi GetApps", "SDK or link", re.compile(r"app\.mi\.com/|global\.app\.mi\.com|com\.xiaomi\.market|dev\.mi\.com|\bGetApps\b|xiaomi[- ]?(?:app ?store|market)", re.I)),
    ("OPPO App Market", "SDK or link", re.compile(r"oppomobile\.com|heytapmobi|heytap\.com|com\.heytap\.market|com\.oppo\.market|oppo[- ]?(?:app ?market|store)", re.I)),
    ("vivo V-Appstore", "SDK or link", re.compile(r"dev\.vivo\.com\.cn|com\.bbk\.appstore|v-appstore|vivo[- ]?(?:app ?store|app store)", re.I)),
    ("HONOR App Market", "SDK or link", re.compile(r"developer\.honor\.com|appmarket\.honor|com\.hihonor\.appmarket|honor[- ]?app ?market", re.I)),
    ("Transsion Palm Store", "SDK or link", re.compile(r"palmstore|com\.transsion\.phoenix|transsion", re.I)),
]
# fastlane/metadata/android is read by both F-Droid and Google Play (supply); on its own it says nothing about
# where the app ships.
AMBIGUOUS_CHANNEL = "fastlane store listing (F-Droid or Google Play: ask)"
AAB_SIGNAL = re.compile(r"bundleRelease|bundle\w*Release|\.aab\b|publishBundle|aab\s*:")
PLAY_LIB = re.compile(r"com\.android\.billingclient|com\.google\.android\.play:(?:review|app-update|integrity|asset-delivery|feature-delivery|core)")


def scan_channels(repo, files, modules):
    hits = {}
    aab = []
    play_libs = []

    def add(channel, how, r):
        hits.setdefault(channel, [])
        if any(e.startswith(how + " (") for e in hits[channel]):
            return  # one example file per kind of evidence
        hits[channel].append("%s (%s)" % (how, r))

    for path in files:
        r = rel(repo, path)
        fn = os.path.basename(path)
        low = r.lower()
        interesting = (fn.lower().startswith("readme") or low.startswith(".github/") or "fastlane" in low
                       or fn.endswith(GRADLE_EXTS) or fn in (".gitlab-ci.yml", "eas.json", "package.json",
                                                              "codemagic.yaml", "bitrise.yml", ".fdroid.yml",
                                                              "Jenkinsfile", "libs.versions.toml"))
        if fn == ".fdroid.yml":
            add("F-Droid", "metadata", r)
        if re.search(r"(^|/)fastlane/metadata/android/", low) and fn in ("full_description.txt", "title.txt"):
            add(AMBIGUOUS_CHANNEL, "fastlane/metadata/android store listing", r)
        if re.search(r"(^|/)src/\w+/play/", low) and fn in ("default-language.txt", "contact-email.txt"):
            add("Google Play", "Gradle Play Publisher listing folder", r)
        if not interesting:
            continue
        text = read(path)
        for channel, how, rx in CHANNEL_RULES:
            if how == "metadata":
                continue
            if rx.search(text):
                add(channel, how, r)
        if (low.startswith(".github/") or "fastlane" in low or fn in (".gitlab-ci.yml", "codemagic.yaml",
                                                                       "bitrise.yml", "Jenkinsfile")
                or fn.endswith(GRADLE_EXTS)) and AAB_SIGNAL.search(text):
            aab.append(r)
        if fn.endswith(GRADLE_EXTS) or fn == "libs.versions.toml":
            m = PLAY_LIB.search(text)
            if m:
                play_libs.append("%s (%s)" % (m.group(0), r))
    for m in modules:
        for f in m.flavors.values():
            name = f["name"].lower()
            for key, channel in (("fdroid", "F-Droid"), ("foss", "F-Droid"), ("play", "Google Play"),
                                 ("gplay", "Google Play"), ("google", "Google Play"), ("amazon", "Amazon Appstore"),
                                 ("huawei", "Huawei AppGallery"), ("galaxy", "Samsung Galaxy Store"),
                                 ("samsung", "Samsung Galaxy Store"), ("github", "GitHub releases (APK)"),
                                 ("xiaomi", "Xiaomi GetApps"), ("getapps", "Xiaomi GetApps"),
                                 ("oppo", "OPPO App Market"), ("heytap", "OPPO App Market"),
                                 ("vivo", "vivo V-Appstore"), ("honor", "HONOR App Market"),
                                 ("transsion", "Transsion Palm Store"), ("palm", "Transsion Palm Store")):
                if key in name:
                    add(channel, "product flavor `%s`" % f["name"], rel(repo, m.path))
    if AMBIGUOUS_CHANNEL in hits and len(hits) > 1:
        del hits[AMBIGUOUS_CHANNEL]  # another hint already says where it ships
    return hits, sorted(set(aab))[:10], sorted(set(play_libs))[:10]


def play_signing_assessment(channels, aab, play_libs):
    on_play = "Google Play" in channels
    if on_play and aab:
        level = "likely"
        why = ("Google Play publishing and app bundle builds were found. With Play App Signing, users get APKs "
               "signed by the app signing key Google holds, not by your upload key.")
    elif on_play:
        level = "probable"
        why = ("Google Play publishing was found. Play App Signing is required for apps created on Play since "
               "August 2021; older apps may still upload self-signed APKs.")
    elif play_libs:
        level = "possible"
        why = "Play libraries are used, but no Play publishing step was found in the repo."
    else:
        level = "not indicated"
        why = "No sign of Google Play publishing in the repo."
    return {"level": level, "why": why, "aab_evidence": aab, "play_library_evidence": play_libs,
            "action": ("Copy the SHA-256 of the app signing key (and the upload key) from Play Console's App "
                       "integrity / Play app signing page (menu names unverified: reportedly 'Test and release > "
                       "App integrity' now, 'Release > Setup > App signing' in older layouts). Play "
                       "auto-registers most Play apps; register any other key that signs APKs you ship outside "
                       "Play.") if level in ("likely", "probable") else
            "Register the SHA-256 of the key that signs the APKs you ship (run cert_fingerprint.py on a release APK)."}


# ---------------------------------------------------------------- Main scan

def scan(repo):
    repo = os.path.abspath(repo)
    del SKIPPED[:]
    _ROOT[0], _ROOT[1] = os.path.realpath(repo), repo
    try:
        return _scan(repo)
    finally:
        _ROOT[0] = _ROOT[1] = None


def is_build_logic(relpath):
    parts = relpath.split("/")
    return any(p in BUILD_LOGIC_DIRS for p in parts[:-1]) or bool(BUILD_LOGIC_PATH.search(relpath))


def _scan(repo):
    files = list(walk(repo))
    tracked = git_tracked(repo)
    warnings = []
    gradle_files = [f for f in files if f.endswith(GRADLE_EXTS) and not os.path.basename(f).startswith("settings.")]
    logic = [f for f in gradle_files if is_build_logic(rel(repo, f))]
    gradle_files = [f for f in gradle_files if f not in logic]
    # Convention plugins written as Kotlin/Java/Groovy classes (build-logic/, buildSrc/) can add flavors
    # and suffixes too (for example nowinandroid's demo/prod flavors in NiaFlavor.kt).
    logic_src = [f for f in files if f.endswith((".kt", ".java", ".groovy"))
                 and any(p in BUILD_LOGIC_DIRS for p in rel(repo, f).split("/")[:-1])]
    logic_app_id = [rel(repo, f) for f in logic + logic_src
                    if re.search(r"\bapplicationId(?:Suffix)?\b", strip_comments(read(f)))]
    if logic_app_id:
        warnings.append("Build-logic scripts (convention plugins) set applicationId or applicationIdSuffix: %s. "
                        "They were not treated as app modules and their values are not applied to the modules "
                        "that use them; confirm package names from a built APK." % ", ".join(logic_app_id[:5]))
    logic_flavors = [rel(repo, f) for f in logic + logic_src if rel(repo, f) not in logic_app_id
                     and re.search(r"\b(productFlavors|flavorDimensions)\b", strip_comments(read(f)))]
    if logic_flavors:
        warnings.append("Build-logic code adds product flavors: %s. Flavors (and any applicationIdSuffix they "
                        "set) defined there are not in the variant table, so there may be more package names "
                        "than listed; read those files or confirm from a built APK." % ", ".join(logic_flavors[:5]))
    root_vars = {}
    for name in ("build.gradle", "build.gradle.kts"):
        p = os.path.join(repo, name)
        if _is_regular(p):
            root_vars.update(collect_vars(load_gradle(p)[1]))
    # Flutter/RN keep the Android project under android/
    for name in ("android/build.gradle", "android/build.gradle.kts"):
        p = os.path.join(repo, name)
        if _is_regular(p):
            root_vars.update(collect_vars(load_gradle(p)[1]))

    applied = set()
    candidates = []
    guessed = set()
    for f in gradle_files:
        text = strip_comments(read(f))
        for spec in APPLY_FROM.findall(text):
            p, _ = resolve_apply_path(spec, os.path.dirname(f), repo)
            if p:
                applied.add(p)
        ptext = plugin_text(text)
        is_app = bool(APP_PLUGIN.search(ptext)) and not LIB_PLUGIN.search(ptext)
        # A file that declares the application plugin with `apply false` is a root build file: never guess
        # that it is an app module from other hints.
        declared_only = not is_app and declares_app_plugin_apply_false(text)
        if (not is_app and not declared_only and not LIB_PLUGIN.search(ptext)
                and re.search(r"\bapplicationId\b", text) and "android" in text):
            is_app = True
        if (not is_app and not declared_only and not LIB_PLUGIN.search(ptext)
                and os.path.basename(os.path.dirname(f)) == "app" and re.search(r"(?m)^\s*android\s*\{", text)):
            is_app = True
            guessed.add(f)
        if is_app:
            candidates.append(f)
    modules = [analyze_module(repo, f, root_vars, warnings) for f in candidates if f not in applied]
    for m in modules:
        if m.path in guessed:
            note = ("No Android application plugin is declared in this file; it was treated as the app module "
                    "because it sits in an `app/` folder. Confirm it builds an app, not a library.")
            m.warnings.insert(0, note)
            warnings.append("%s: %s" % (rel(repo, m.path), note))

    cross, frameworks = scan_cross_platform(repo, files)
    secrets = scan_secrets(repo, files, tracked)
    keystores = scan_keystores(repo, files, tracked)
    channels, aab, play_libs = scan_channels(repo, files, modules)
    play = play_signing_assessment(channels, aab, play_libs)

    packages = {}
    for m in modules:
        for v in m.variants:
            key = v["package"] or v["pattern"]
            entry = packages.setdefault(key, {"package": v["package"], "pattern": v["pattern"], "modules": [],
                                              "variants": [], "shipping_variants": [], "not_shipped_variants": [],
                                              "ships": False, "unresolved": [], "signing_configs": [],
                                              "candidates": list(v.get("candidates", []))})
            mod_rel = rel(repo, m.path)
            if mod_rel not in entry["modules"]:
                entry["modules"].append(mod_rel)
            label = v["variant"] if len(modules) == 1 else "%s:%s" % (
                rel(repo, m.dir) if m.dir != repo else "root", v["variant"])
            entry["variants"].append(label)
            if v["ships"]:
                entry["shipping_variants"].append(label)
            else:
                entry["not_shipped_variants"].append("%s (%s)" % (label, v["not_shipped_reason"]))
            entry["ships"] = entry["ships"] or v["ships"]
            for u in v["unresolved"]:
                if u not in entry["unresolved"]:
                    entry["unresolved"].append(u)
            if v["ships"] and v["signing_config"] and v["signing_config"] not in entry["signing_configs"]:
                entry["signing_configs"].append(v["signing_config"])
    gradle_pkgs = {p["package"] for p in packages.values() if p["package"]}
    for c in cross:
        if c.get("package") and c["package"] not in gradle_pkgs:
            base_variants = ["(from %s)" % c["source"]]
            packages.setdefault(c["package"], {"package": c["package"], "pattern": c["package"],
                                               "modules": [c["file"]], "variants": base_variants, "ships": True,
                                               "unresolved": [], "signing_configs": []})
            if modules:
                warnings.append("%s declares `%s`, which no Gradle variant produces. Check that the native "
                                "Android project and the cross-platform config agree." % (c["file"], c["package"]))
        elif c.get("unresolved"):
            warnings.append("%s:%s sets android.package from an expression (`%s`); its value depends on the "
                            "build environment and was not guessed." % (c["file"], c.get("line"), c["unresolved"]))
    for p in packages.values():
        name = p["package"] or ""
        if name.startswith(("com.example", "com.android.", "android.")) or name == "com.example":
            p.setdefault("warnings", []).append(
                "`%s` uses a reserved or template prefix. Pick a unique package name you own before registering."
                % name)

    sc_list = []
    for m in modules:
        for sc in m.signing.values():
            sc = dict(sc, module=rel(repo, m.path), warnings=list(sc["warnings"]))
            refs = sc.pop("_refs", set())
            committed_at = list(sc.pop("_literal_at", []))
            for s in secrets:  # properties-file passwords this config reads
                if s["key"] in refs and s["tracked_in_git"]:
                    committed_at.append("%s:%s `%s`" % (s["file"], s["line"], s["key"]))
            sc["password_committed"] = bool(committed_at)
            sc["password_committed_at"] = committed_at
            users = [v for v in m.variants if sc["name"] in v.get("signing_config_options", [])]
            sc["used_by"] = [v["variant"] for v in users]
            sc["used_by_shipping"] = [v["variant"] for v in users if v["ships"]]
            sc["used_by_shipping_conditionally"] = [v["variant"] for v in users if v["ships"]
                                                    and len(v.get("signing_config_options", [])) > 1]
            sc["shipping_packages"] = []
            for v in users:
                if v["ships"] and (v["package"] or v["pattern"]) not in sc["shipping_packages"]:
                    sc["shipping_packages"].append(v["package"] or v["pattern"])
            ks = sc.get("store_file_resolved") or ""
            sc["debug_only_standard"] = bool(
                DEBUG_KEYSTORE.match(os.path.basename(ks)) and not sc["used_by_shipping"]
                and (not committed_at or sc.get("standard_debug_password")))
            if sc["debug_only_standard"]:
                sc["warnings"] = []  # the public debug password on a debug-only keystore exposes nothing
            if sc.get("store_file_resolved") and not sc.get("store_file_outside_repo"):
                tr = None if tracked is None else sc["store_file_resolved"] in tracked
                sc["store_file_tracked_in_git"] = tr
                sc["keytool_command"] = "keytool -list -v -keystore %s%s" % (
                    shlex.quote(sc["store_file_resolved"]),
                    " -alias %s" % shlex.quote(sc["key_alias"]) if sc.get("key_alias") else "")
                if tr and sc["debug_only_standard"]:
                    pass  # listed with the debug keystores below
                elif tr and committed_at:
                    sc["key_exposed"] = True
                    sc["warnings"].append(
                        "KEY EXPOSED: the keystore `%s` is committed to git and its password is committed too (%s; "
                        "values not shown). Anyone with this repo can sign APKs with this key. Do not register it "
                        "for an app you ship; sign with a new key kept out of the repo and register that one."
                        % (sc["store_file_resolved"], ", ".join(committed_at)))
                elif tr:
                    sc["warnings"].append("The keystore `%s` is committed to git. Anyone with the repo has the "
                                          "encrypted private key; keep its passwords out of the repo (treat the key "
                                          "as exposed if they were ever committed)." % sc["store_file_resolved"])
            sc_list.append(sc)
    for s in secrets:
        if s["tracked_in_git"] or (s["tracked_in_git"] is None and os.path.basename(s["file"]) not in ("local.properties",)):
            warnings.append("%s:%s has a password-like key `%s` with a value%s (value not shown)." % (
                s["file"], s["line"], s["key"],
                " and is committed to git" if s["tracked_in_git"] else ""))
    shipped_keystores = {sc.get("store_file_resolved") for sc in sc_list if sc["used_by_shipping"]}
    debug_committed = []
    for k in keystores:
        if k["is_debug_keystore"] and k["file"] in shipped_keystores:
            k["is_debug_keystore"] = False  # a shipped build uses it: it is a release key, whatever its name
        if k["tracked_in_git"] and not k["is_debug_keystore"]:
            warnings.append("Keystore `%s` is committed to git." % k["file"])
        elif k["tracked_in_git"]:
            debug_committed.append(k["file"])
    if debug_committed:
        warnings.append("Debug keystores committed to git: %s. Normal for debug builds installed with ADB; never "
                        "register their keys." % ", ".join("`%s`" % f for f in debug_committed))

    if not modules and not cross:
        warnings.append("No Android application module or cross-platform app config was found.")
    if AMBIGUOUS_CHANNEL in channels:
        warnings.append("The only distribution hint is a fastlane/metadata/android store listing, which both "
                        "F-Droid and Google Play read. Ask the developer where users get the app.")
    if SKIPPED:
        warnings.append("Not opened (symlinks, special files or paths outside the repo): %s%s" % (
            ", ".join("`%s`" % x for x in SKIPPED[:10]), " and %d more" % (len(SKIPPED) - 10) if len(SKIPPED) > 10 else ""))

    return {
        "tool": "scan_project.py",
        "repo": repo,
        "scanned": datetime.date.today().isoformat(),
        "frameworks": frameworks,
        "modules": [{
            "file": rel(repo, m.path),
            "applied_scripts": m.applied,
            "namespace": (m.namespace or {}).get("value"),
            "application_id": (m.base or {}).get("value"),
            "application_id_raw": (m.base or {}).get("raw"),
            "flavor_dimensions": m.dims,
            "flavors": sorted(m.flavors),
            "build_types": sorted(m.build_types),
            "variants": m.variants,
            "warnings": m.warnings,
        } for m in modules],
        "cross_platform": cross,
        "packages": sorted(packages.values(), key=lambda p: (not p["ships"], p["pattern"])),
        "signing_configs": sc_list,
        "secrets": secrets,
        "keystores": keystores,
        "channels": channels,
        "play_app_signing": play,
        "warnings": warnings,
    }


# ---------------------------------------------------------------- Output

def signing_value(sc, what):
    """Markdown for a signing config's storeFile or keyAlias: the resolved value, or where it comes from."""
    if what == "store_file":
        if sc.get("store_file_resolved"):
            return "`%s`" % sc["store_file_resolved"]
        if sc.get("store_file") is None:
            return "not set"
        return "unresolved (from %s)" % sc.get("store_file_source", "build-script code")
    if sc.get("key_alias"):
        return "`%s`" % sc["key_alias"]
    if sc.get("key_alias_hidden"):
        return "not shown"
    if sc.get("key_alias_source"):
        return "unresolved (from %s)" % sc["key_alias_source"]
    return "not set"


def render_markdown(r):
    L = ["# Android developer verification scan: `%s`" % os.path.basename(r["repo"]), "",
         "Scanned %s. Gradle was not run; values come from reading the build files." % r["scanned"], ""]
    if r["frameworks"]:
        L += ["Frameworks: %s" % ", ".join(r["frameworks"]), ""]
    ships = [p for p in r["packages"] if p["ships"]]
    dev = [p for p in r["packages"] if not p["ships"]]
    L += ["## Package names to register", ""]
    if ships:
        L += ["| Package name | Variants | Module | Signing config |", "|---|---|---|---|"]
        for p in ships:
            name = "`%s`" % p["package"] if p["package"] else "**unresolved:** `%s`" % p["pattern"]
            L.append("| %s | %s | %s | %s |" % (name, ", ".join(p.get("shipping_variants") or p["variants"]),
                                                 ", ".join(p["modules"]), ", ".join(p["signing_configs"]) or "none set"))
    else:
        L.append("No release package names found.")
    not_shipped = [p for p in r["packages"] if p.get("not_shipped_variants")]
    if not_shipped:
        L += ["", "Debug, benchmark and test variants (not shipped to users; ADB and Android Studio installs need no "
                  "registration; register them only if you share these builds another way, e.g. a tester app):", ""]
        for p in not_shipped:
            L.append("- `%s`: %s" % (p["package"] or p["pattern"], ", ".join(p["not_shipped_variants"])))
    elif dev:
        L += ["", "Debug-only package names (installed with ADB or Android Studio, which needs no registration; "
                  "register them only if you share these builds another way, e.g. a tester app):", ""]
        for p in dev:
            L.append("- `%s` (%s)" % (p["package"] or p["pattern"], ", ".join(p["variants"])))
    unresolved = [p for p in r["packages"] if p["unresolved"]]
    if unresolved:
        L += ["", "### Not resolved (not guessed)", ""]
        for p in unresolved:
            for u in p["unresolved"]:
                L.append("- `%s`: %s" % (p["pattern"], u))
            if p.get("candidates"):
                L.append("  - Possible package names (none confirmed): %s" % ", ".join("`%s`" % c for c in p["candidates"]))
        L.append("")
        L.append("Run `./gradlew :app:assembleRelease` (or the variant you ship) and read the package name from the "
                 "APK with `cert_fingerprint.py`.")
    pkg_warnings = [w for p in r["packages"] for w in p.get("warnings", [])]
    if pkg_warnings:
        L += ["", "### Package name warnings", ""] + ["- %s" % w for w in pkg_warnings]

    for m in r["modules"]:
        L += ["", "## Module `%s`" % m["file"], ""]
        if m["application_id"]:
            L.append("- applicationId: `%s`" % m["application_id"])
        elif m["application_id_raw"]:
            L.append("- applicationId: `%s` (unresolved)" % m["application_id_raw"])
        else:
            L.append("- applicationId: not found (no applicationId, namespace or manifest package)")
        if m["namespace"]:
            L.append("- namespace: `%s`" % m["namespace"])
        if m["applied_scripts"]:
            L.append("- Also read: %s" % ", ".join("`%s`" % a for a in m["applied_scripts"]))
        if m["flavors"]:
            L.append("- Flavor dimensions: %s; flavors: %s" % (", ".join(m["flavor_dimensions"]) or "(one)",
                                                              ", ".join(m["flavors"])))
        L += ["", "| Variant | Package name | Ships? | Signing config |", "|---|---|---|---|"]
        for v in m["variants"]:
            L.append("| %s | `%s` | %s | %s |" % (v["variant"], v["package"] or v["pattern"],
                                                 "yes" if v["ships"] else (
                                                     "debug (ADB)" if v.get("not_shipped_reason", "debug").startswith(
                                                         "debug") else "no (%s)" % v["not_shipped_reason"]),
                                                 v["signing_config"] or "none set"))
        for w in m["warnings"]:
            L.append("\n- Note: %s" % w)

    L += ["", "## Signing", ""]
    if r["signing_configs"]:
        for sc in r["signing_configs"]:
            L.append("- `%s` in `%s:%s`: keystore %s%s, alias %s" % (
                sc["name"], sc["file"], sc["line"], signing_value(sc, "store_file"),
                "" if sc.get("store_file_exists") is None else (" (in repo)" if sc.get("store_file_exists") else " (not in repo)"),
                signing_value(sc, "key_alias")))
            if sc.get("used_by"):
                L.append("  - Used by: %s" % ", ".join(sc["used_by"]))
            if sc["passwords"]:
                L.append("  - Passwords come from: %s" % ", ".join("%s: %s" % kv for kv in sc["passwords"].items()))
            if sc.get("keytool_command"):
                L.append("  - Fingerprint: `%s` (keytool asks for the password)" % sc["keytool_command"])
            for w in sc["warnings"]:
                L.append("  - **Warning:** %s" % w)
    else:
        L.append("No signingConfigs found in Gradle. Release builds may be signed in CI, by a store, or by hand.")
    if r["keystores"]:
        L += ["", "Keystore files in the repo:", ""]
        for k in r["keystores"]:
            L.append("- `%s`%s: `%s`" % (k["file"], " (committed)" if k["tracked_in_git"] else "", k["command"]))
    if r["secrets"]:
        L += ["", "Password-like keys in properties files (values never shown):", ""]
        for s in r["secrets"]:
            L.append("- `%s:%s` `%s`%s" % (s["file"], s["line"], s["key"],
                                         " **committed to git**" if s["tracked_in_git"] else
                                         (" (not tracked by git)" if s["tracked_in_git"] is False else "")))

    pas = r["play_app_signing"]
    L += ["", "## Google Play App Signing: %s" % pas["level"], "", pas["why"], "", pas["action"]]
    if pas["aab_evidence"]:
        L.append("\nApp bundle evidence: %s" % ", ".join("`%s`" % a for a in pas["aab_evidence"]))
    L += ["", "## Distribution channels hinted", ""]
    if r["channels"]:
        for ch, ev in sorted(r["channels"].items()):
            L.append("- **%s**: %s" % (ch, "; ".join(ev)))
    else:
        L.append("None found. Ask the developer where users get the app.")
    if r["warnings"]:
        L += ["", "## Warnings", ""] + ["- %s" % w for w in r["warnings"]]
    L += ["", "## Next steps", "",
          "1. Build each release variant and run `cert_fingerprint.py` on the APKs users actually install "
          "(for Play, download the signed universal APK from App bundle explorer, or read the app signing key in "
          "Play Console).",
          "2. Save this scan as JSON (`scan_project.py <repo> --json > scan.json`) and feed it and the fingerprints "
          "to `checklist.py --scan scan.json`; it does not read this markdown report."]
    return "\n".join(L) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(
        description="List the Android package names (applicationId per flavor and build type) and signing setup "
                    "in an app repo, for Android developer verification package name registration. Never prints "
                    "passwords.")
    p.add_argument("repo", help="Path to the app repository")
    p.add_argument("--json", action="store_true", help="Output JSON instead of markdown")
    p.add_argument("--format", choices=("markdown", "json"), help="Same as --json when set to json")
    args = p.parse_args(argv)
    if not os.path.isdir(args.repo):
        p.error("not a directory: %s" % args.repo)
    result = scan(args.repo)
    if args.json or args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(render_markdown(result))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
