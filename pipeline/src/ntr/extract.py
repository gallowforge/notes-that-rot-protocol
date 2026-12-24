"""Deterministic claim extraction (see GRAMMAR.md for the rules and their versions).

Input: the text of one instruction file. Output: typed, checkable claims with
the source line, the exact text span, the type and the normalised target.
Nothing here looks at the repository: extraction depends on the text alone.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from urllib.parse import unquote

GRAMMAR_VERSION = "1.1"

# --------------------------------------------------------------------------- data


@dataclass
class Claim:
    file: str  # instruction file the claim was found in
    line: int  # 1-based line of the first mention
    span: str  # exact text span the claim was read from
    ctype: str  # path | cmd_make | cmd_pkg_script | cmd_just | cmd_task | cmd_cargo_alias | cmd_cargo_pkg | cmd_go | cmd_script
    target: str  # normalised target (path, make target, script name, ...)
    subtype: str = ""  # path: inline|bare|link|import|cmdarg ; pkg_script: strict|lenient ; cmd_script: explicit|interp|head
    attrs: dict = field(default_factory=dict)
    n_mentions: int = 1
    ltext: str = ""  # the full source line of the first mention (whitespace-normalised)

    @property
    def key(self) -> tuple:
        a = self.attrs
        return (self.ctype, self.target, a.get("cwd") or "", a.get("filter") or "", a.get("file_arg") or "")


# --------------------------------------------------------------------------- vocab

KNOWN_EXT = frozenset(
    """md mdx mdc txt rst adoc json jsonc json5 yaml yml toml ini cfg conf lock js jsx ts tsx mjs cjs mts cts
    py pyi pyx rb go rs java kt kts swift c h cc cpp cxx hpp hh cs fs php sh bash zsh fish ps1 bat cmd sql html htm
    css scss sass less vue svelte astro xml gradle proto graphql gql tf tfvars hcl nix lua ex exs erl hs ml mli scala
    clj cljs dart r jl zig m mm ipynb csv tsv mk cmake svg png jpg jpeg gif webp ico pdf sln csproj fsproj
    vbproj props targets plist properties gemspec tpl tmpl j2 jinja hbs ejs erb prisma sol sv vhd pl pm tex bib
    dockerfile containerfile wasm wat glsl wgsl vim patch diff log xcconfig entitlements storyboard xib
    pbxproj podspec resx razor cshtml editorconfig gitignore dockerignore npmrc nvmrc""".split()
)
KNOWN_FILENAMES = frozenset(
    """Makefile makefile GNUmakefile Dockerfile Containerfile Justfile justfile Taskfile Gemfile Rakefile Procfile
    Brewfile Vagrantfile Jenkinsfile Caddyfile Tiltfile Earthfile Pipfile Podfile Cartfile Fastfile Appfile
    LICENSE LICENCE README CHANGELOG CONTRIBUTING CODEOWNERS NOTICE AUTHORS VERSION BUILD WORKSPACE gradlew mvnw
    configure""".split()
)
# Library and product names that look like file names.
LIB_DENY = frozenset(
    """node.js next.js vue.js nuxt.js three.js d3.js express.js react.js chart.js alpine.js ember.js backbone.js
    knockout.js p5.js moment.js day.js discord.js nest.js solid.js socket.io asp.net ado.net vb.net node.ts
    deno.js bun.js pixi.js phaser.js electron.js ember.js meteor.js sails.js koa.js hapi.js next.ts ml.net
    paper.js plotly.js video.js pdf.js highlight.js prism.js math.js lit.dev web3.js ethers.js bun.sh""".split()
)
MIME_HEADS = frozenset("application text image audio video multipart font model message".split())
SLASH_WORDS = frozenset(
    """and/or i/o ci/cd tcp/ip n/a client/server async/await try/catch input/output read/write stdin/stdout
    stdout/stderr true/false yes/no on/off get/post get/set getter/setter pass/fail start/stop open/close
    request/response req/res key/value pub/sub dev/prod up/down left/right before/after add/remove
    create/update import/export encode/decode enable/disable either/or he/she his/her s/he w/o w/ a/b
    light/dark dark/light success/failure success/error ok/error in/out push/pull load/save show/hide
    red/green master/main main/master os/arch frontend/backend backend/frontend unit/integration
    try/except try/finally build/test lint/format format/lint test/lint source/target src/dest""".split()
)
BRANCH_HEADS = frozenset(
    """origin upstream feature features feat fix bugfix hotfix release releases chore refs heads remotes
    dependabot renovate codex claude copilot cursor docs/update user users""".split()
)
_DOMAIN = re.compile(
    r"^[a-z0-9\-]+(\.[a-z0-9\-]+)*\.(com|org|net|io|dev|sh|ai|app|co|in|gg|me|cloud|xyz|tech|so|to|ly|us|uk|de|edu|gov|local|internal)$",
    re.I,
)
# member accesses that look like file names (`console.log`, `math.log`)
_CODE_IDENT = re.compile(r"^(console|logger|log|math|Math|np|numpy|torch|tf|window|this|self)\.(log|go|r|m|c|h|d|pl|rs|ps1|sh|map|ex)$")
_TOKEN_OK = re.compile(r"^[\w.\-/@+~$<>{}\[\]()*?,=]+$")
_NUMERIC = re.compile(r"^[vV]?\d+([./\-]\d+)*[a-z]?$")
_WIN_PATH = re.compile(r"^(?:\.{1,2}\\)?[\w.\-]+(?:\\[\w.\-]+)+\.(?:" + "|".join(sorted(KNOWN_EXT, key=len, reverse=True)) + r")$", re.I)
_LINE_SUFFIX = re.compile(r"(:\d+(?:[-:,]\d+)*|#L\d+(?:-L?\d+)?)$")

HEDGE = re.compile(
    r"\be\.g\.|\beg[:.]|\b(for example|for instance|such as|examples?|placeholder|hypothetical|to be created|will be created|"
    r"will create|not yet|planned|todo|future|if it exists|if present|if exists|create a new|add a new|"
    r"creating a new|adding a new|new file|would be|imagine|suppose)\b"
    r"|例如|比如|例：|例:|例えば|たとえば|예:|예를 들어|например|\bz\.\s?B\.|\b(por ejemplo|p\. ?ej\.|par exemple|por exemplo|zum Beispiel|ad esempio)\b",
    re.I,
)
SCRIPT_EXT = frozenset("sh bash zsh ps1".split())  # single-token `./x.sh` mentions that are commands, not references
SCRIPT_NAMES = frozenset(["gradlew", "mvnw", "configure", "manage.py"])

# grammar 1.1: standard tools whose name is also a common directory name ("python -m build" is not the repository's build/)
PY_TOOLS = frozenset("build venv pip http json site".split())

SHELL_LANGS = frozenset(["", "bash", "sh", "shell", "zsh", "console", "terminal", "shellscript", "shell-session", "fish", "cmd", "text", "txt", "plaintext"])
TREE_CHARS = ("├", "└", "│", "|--", "+--", "`--")


# --------------------------------------------------------------------------- path tokens


def clean_token(tok: str) -> str:
    tok = tok.strip()
    tok = tok.strip("\"'")
    while tok and tok[-1] in ".,;:!?":
        tok = tok[:-1]
    if tok.startswith("(") and tok.endswith(")") and "/" in tok and tok.count("(") == 1:
        tok = tok[1:-1]
    tok = tok.split("::")[0]  # pytest node ids
    tok = _LINE_SUFFIX.sub("", tok)
    if "#" in tok:
        head, _, _frag = tok.partition("#")
        if "/" in head or "." in head:
            tok = head
    return tok


def normalise_path(tok: str) -> str:
    while tok.startswith("./"):
        tok = tok[2:]
    tok = re.sub(r"/+", "/", tok)
    return tok.rstrip("/")


def path_token(raw: str) -> dict | None:
    """Decide whether a single token is a repository-path mention.

    Returns None when it is not path-like at all, else a dict with
    target, dir_hint, bare, and pre_nc (a reason the claim can never be
    checked from the text alone, or None).
    """
    if "\\" in raw and _WIN_PATH.match(raw):  # grammar 1.1: a Windows path to a file, `tools\build.ps1`
        raw = raw.replace("\\", "/")
    tok = clean_token(raw)
    if not tok or len(tok) > 200 or "://" in tok or tok.startswith(("http:", "https:", "mailto:", "www.", "-", "#")):
        return None
    if not _TOKEN_OK.match(tok) or _NUMERIC.match(tok):
        return None
    if "=" in tok or "," in tok:
        return None
    low = tok.lower()
    if "/" not in tok:
        if any(c in tok for c in "*?<>{}[]()$@~+"):
            return None
        if tok in KNOWN_FILENAMES or re.match(r"^(?:Dockerfile|Containerfile)\.[\w.\-]+$", tok):  # 1.1: Dockerfile.dev
            return {"target": tok, "dir_hint": False, "bare": True, "pre_nc": None}
        if low in LIB_DENY:
            return None
        if tok.startswith("."):
            rest = tok[1:]
            if not re.match(r"^[a-z][\w.\-]+$", rest) or (rest.lower() in KNOWN_EXT and rest not in ("env", "editorconfig", "gitignore", "dockerignore", "npmrc", "nvmrc")):
                return None
            return {"target": tok, "dir_hint": False, "bare": True, "pre_nc": None}
        if _CODE_IDENT.match(tok):
            return None
        m = re.match(r"^[\w\-][\w.\-]*\.([A-Za-z][A-Za-z0-9]{0,11})$", tok)
        if m and m.group(1).lower() in KNOWN_EXT:
            return {"target": tok, "dir_hint": False, "bare": True, "pre_nc": None}
        return None

    # ---- contains a slash
    if tok.startswith("//") or tok in ("/", "./", "../", "..", "."):
        return None
    if "%" in tok:
        return None
    if low in SLASH_WORDS:
        return None
    dir_hint = tok.endswith("/")
    segs = [s for s in tok.strip("/").split("/")]
    if any(s == "" for s in segs):
        return None
    last = segs[-1]
    ext = last.rsplit(".", 1)[-1].lower() if "." in last.strip(".") else ""
    has_ext = ext in KNOWN_EXT
    first = segs[0]
    if len(segs) == 2 and first.lower() in MIME_HEADS and not has_ext and not tok.startswith(("./", "/")):
        return None
    if first.lower() in BRANCH_HEADS and not has_ext and not dir_hint:
        return None
    if all(re.match(r"^\d+$", s) for s in segs):
        return None
    pre_nc = None
    if tok.startswith("@/") or tok.startswith("#/"):
        pre_nc = "alias"
    elif tok.startswith("@"):
        if len(segs) == 2 and not has_ext:
            return None  # npm scoped package name
        pre_nc = "external"
    elif tok.startswith("~"):
        pre_nc = "home"
    elif tok.startswith("/"):
        pre_nc = "absolute"
    elif "$" in tok or "<" in tok or ">" in tok or "..." in tok:
        pre_nc = "placeholder"
    elif "*" in tok or "?" in tok:
        pre_nc = "glob"
    elif _DOMAIN.match(first):
        pre_nc = "external"
    target = normalise_path(tok)
    if not target:
        return None
    return {"target": target, "dir_hint": dir_hint, "bare": False, "pre_nc": pre_nc}


# --------------------------------------------------------------------------- commands

_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
_WRAPPERS = {"sudo", "time", "exec", "env", "nice", "nohup", "command"}
_RUN_WRAPPERS = {("uv", "run"), ("poetry", "run"), ("pdm", "run"), ("pipenv", "run"), ("hatch", "run"), ("rye", "run"), ("bundle", "exec")}
_INTERPRETERS = {"bash", "sh", "zsh", "source", ".", "python", "python3", "node", "tsx", "ts-node", "ruby", "perl", "php", "pwsh", "Rscript", "lua", "deno"}
_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:\-/+]*$")

PNPM_BUILTINS = frozenset(
    """add install i remove rm uninstall un update up upgrade exec dlx create init publish pack store why list ls ll la
    outdated audit prune rebuild rb link ln unlink import patch patch-commit patch-remove config c env setup fetch
    dedupe deploy approve-builds self-update licenses doctor root bin help login logout adduser server cat-file cat-index
    find-hash start stop restart recursive multi m run run-script install-test it ci clean-install view info search
    version set get whoami""".split()
)
YARN_BUILTINS = frozenset(
    """add install remove up upgrade upgrade-interactive dlx exec init link unlink pack publish npm config cache set plugin
    info why dedupe rebuild constraints patch patch-commit explain version versions global create outdated audit bin check
    import licenses list login logout node owner policies self-update tag team unplug workspaces workspace run start stop
    help generate-lock-entry autoclean stage search""".split()
)
BUN_BUILTINS = frozenset(
    """install i add remove rm update x test build init create link unlink pm upgrade run exec repl outdated publish patch
    audit info why c completions discord help start""".split()
)
COMPOSER_BUILTINS = frozenset(
    """install i update u upgrade require remove dump-autoload dumpautoload dump create-project init validate show
    outdated global self-update selfupdate config search status diagnose audit fund licenses archive browse home
    check-platform-reqs clear-cache clearcache exec prohibits depends why why-not reinstall suggests bump about help
    list run run-script""".split()
)
CARGO_BUILTINS = frozenset(
    """build b check c clean doc d new init add remove run r test t bench update search publish install uninstall
    fetch fix fmt clippy tree vendor verify-project version login logout owner package pkgid metadata locate-project
    generate-lockfile rustc rustdoc report yank help miri config info""".split()
)
CARGO_PKG_SUBS = frozenset("build b check c run r test t bench clippy doc d fmt nextest rustc fix".split())
_OUTPUT_FLAGS = {">", ">>", "2>", "&>", "-o", "--output", "--out", "--outfile", "--outdir", "--out-dir", "--output-dir", "--output-file", "--dest", "--destination"}


def _split_commands(line: str) -> list[str]:
    """Split on && || ; | outside quotes (v0.3: a pipe inside a quoted grep pattern is not a pipeline)."""
    parts, cur, quote, i = [], [], "", 0
    while i < len(line):
        ch = line[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(line):
                cur.append(line[i + 1])
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
            cur.append(ch)
        elif line.startswith(("&&", "||"), i):
            parts.append("".join(cur))
            cur = []
            i += 1
        elif ch in ";|":
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _tokens(cmd: str) -> list[str]:
    try:
        return shlex.split(cmd, posix=True)
    except ValueError:
        return cmd.split()


def _simple_dir(tok: str) -> str | None:
    """A relative directory usable as cwd context, or None when it cannot be resolved."""
    if not tok or tok.startswith(("/", "~", "$", "-")) or ".." in tok.split("/") or any(c in tok for c in "<>*{}"):
        return None
    return normalise_path(tok) or ""


def parse_command(line: str, cwd: str | None = "") -> tuple[list[dict], str | None]:
    """Parse one shell-ish line. Returns (claim dicts, cwd after the line).

    cwd is "" for "the default place", a relative directory after `cd dir`,
    or None when the working directory can no longer be known.
    """
    line = line.strip()
    line = re.sub(r"^(?:\$|>|%|❯|➜)\s+", "", line)
    if not line or line.startswith("#"):
        return [], cwd
    line = re.sub(r"\s+#\s.*$", "", line)  # trailing comment
    out: list[dict] = []
    for part in _split_commands(line):
        toks = _tokens(part)
        # strip env assignments and wrappers
        while toks:
            if _ENV_ASSIGN.match(toks[0]) or toks[0] in _WRAPPERS:
                toks = toks[1:]
            elif len(toks) >= 2 and (toks[0], toks[1]) in _RUN_WRAPPERS:
                toks = toks[2:]
                while toks and toks[0].startswith("-"):
                    toks = toks[1:]
            else:
                break
        if not toks:
            continue
        head, args = toks[0], toks[1:]
        if head == "cd":
            if args:
                if cwd is not None and (d := _simple_dir(args[0])) is not None:
                    newcwd = normalise_path(f"{cwd}/{d}") if cwd else d
                    pt = path_token(args[0])
                    if pt and not pt["bare"]:
                        out.append(_c("path", pt["target"], "cmdarg", cwd=cwd, dir_hint=True, pre_nc=pt["pre_nc"]))
                    elif re.match(r"^[\w.\-]+$", args[0]):
                        out.append(_c("path", args[0], "cmdarg", cwd=cwd, dir_hint=True, pre_nc=None))
                    cwd = newcwd
                else:
                    cwd = None
            continue
        out += _dispatch(head, args, cwd)
    return out, cwd


def _c(ctype: str, target: str, subtype: str = "", **attrs) -> dict:
    return {"ctype": ctype, "target": target, "subtype": subtype, "attrs": {k: v for k, v in attrs.items() if v not in (None, False) or k == "cwd"}}


def _flag_value(args: list[str], names: tuple[str, ...]) -> tuple[str | None, list[str]]:
    """Pop `--name value`, `--name=value` (and short forms) from args."""
    val, rest, i = None, [], 0
    while i < len(args):
        a = args[i]
        if a in names and i + 1 < len(args):
            val = args[i + 1]
            i += 2
            continue
        hit = next((n for n in names if n.startswith("--") and a.startswith(n + "=")), None)
        if hit:
            val = a[len(hit) + 1 :]
            i += 1
            continue
        rest.append(a)
        i += 1
    return val, rest


def _join(cwd: str | None, d: str | None) -> str | None:
    if d is None:
        return cwd
    sd = _simple_dir(d)
    if cwd is None or sd is None:
        return None
    return normalise_path(f"{cwd}/{sd}") if cwd else sd


def _path_args(args: list[str], cwd: str | None, out: list[dict]) -> None:
    """Path arguments of any command: tokens with a slash and a known file extension."""
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        if a in _OUTPUT_FLAGS:
            skip = True
            continue
        if a.startswith("-"):
            if "=" in a:
                a = a.split("=", 1)[1]
            else:
                continue
        if "/" not in a:
            continue
        pt = path_token(a)
        if not pt or pt["bare"]:
            continue
        last = pt["target"].rsplit("/", 1)[-1]
        if ("." in last and last.rsplit(".", 1)[-1].lower() in KNOWN_EXT) or last in KNOWN_FILENAMES:
            if out and out[-1]["ctype"] == "cmd_script" and out[-1]["target"] == pt["target"]:
                continue
            out.append(_c("path", pt["target"], "cmdarg", cwd=cwd, pre_nc=pt["pre_nc"], dir_hint=pt["dir_hint"]))


def _dispatch(head: str, args: list[str], cwd: str | None) -> list[dict]:
    out = _command(head, args, cwd)
    if head in ("npm", "pnpm", "yarn", "bun", "composer", "just", "task") or (head == "deno" and args[:1] == ["task"]):  # grammar 1.1: "pnpm test -- src/a.test.ts"
        _path_args(args, cwd, out)
    return out


def _command(head: str, args: list[str], cwd: str | None) -> list[dict]:
    out: list[dict] = []
    base = head.rsplit("/", 1)[-1] if not head.startswith((".", "/")) else head

    if base in ("make", "gmake"):
        d, args = _flag_value(args, ("-C", "--directory"))
        f, args = _flag_value(args, ("-f", "--file", "--makefile"))
        _, args = _flag_value(args, ("-j", "--jobs", "-l", "-I", "-o", "-W"))
        c2 = _join(cwd, d)
        for a in args:
            if a == "--":
                continue
            if a.startswith("-") or "=" in a:
                continue
            if not re.match(r"^[A-Za-z0-9_.\-/%+:]+$", a):
                break
            out.append(_c("cmd_make", a, cwd=c2, file_arg=f))
        return out

    if base in ("npm", "pnpm", "yarn", "bun"):
        return _pkg_script(base, args, cwd)

    if base == "composer":
        d, args = _flag_value(args, ("-d", "--working-dir"))
        pos = [a for a in args if not a.startswith("-")]
        if not pos:
            return out
        if pos[0] in ("run", "run-script") and len(pos) >= 2:
            name, sub = pos[1], "strict"
        elif pos[0] in COMPOSER_BUILTINS:
            return out
        else:
            name, sub = pos[0], "lenient"
        if re.match(r"^[A-Za-z0-9_][\w:.\-]*$", name):
            out.append(_c("cmd_composer_script", name, sub, cwd=_join(cwd, d)))
        return out

    if base == "deno" and args and args[0] == "task":
        name = next((a for a in args[1:] if not a.startswith("-")), None)
        if name and re.match(r"^[A-Za-z0-9_][\w:.\-]*$", name):
            out.append(_c("cmd_deno_task", name, cwd=cwd))
        return out

    if base == "just":
        f, args = _flag_value(args, ("-f", "--justfile"))
        d, args = _flag_value(args, ("-d", "--working-directory"))
        if any(a in ("-l", "--list", "--summary", "--choose", "--fmt", "--evaluate", "--init", "--dump", "--version", "--help", "-h", "--show", "-s", "--edit", "-e", "--completions") for a in args):
            return out
        for a in args:
            if a.startswith("-") or "=" in a:
                continue
            if re.match(r"^[A-Za-z_][\w\-]*(::[A-Za-z_][\w\-]*)*$", a):
                out.append(_c("cmd_just", a, cwd=_join(cwd, d), file_arg=f))
            break
        return out

    if base in ("task", "go-task"):
        f, args = _flag_value(args, ("-t", "--taskfile"))
        d, args = _flag_value(args, ("-d", "--dir"))
        if any(a in ("-l", "--list", "-a", "--list-all", "--version", "--help", "-h", "--init", "-i", "--summary", "--status") for a in args):
            return out
        for a in args:
            if a == "--":
                break
            if a.startswith("-") or "=" in a:
                continue
            if re.match(r"^[A-Za-z0-9_][\w:.\-]*$", a):
                out.append(_c("cmd_task", a, cwd=_join(cwd, d), file_arg=f))
            break
        return out

    if base == "cargo":
        args = [a for a in args if not a.startswith("+")]
        mp, args = _flag_value(args, ("--manifest-path",))
        if mp:
            pt = path_token(mp)
            if pt and not pt["bare"]:
                out.append(_c("path", pt["target"], "cmdarg", cwd=cwd, pre_nc=pt["pre_nc"]))
        sub = next((a for a in args if not a.startswith("-")), None)
        if sub is None or not re.match(r"^[a-z][a-z0-9\-_]*$", sub):
            return out
        if sub not in CARGO_BUILTINS:
            out.append(_c("cmd_cargo_alias", sub, cwd=cwd))
        if sub in CARGO_PKG_SUBS:
            rest = args[args.index(sub) + 1 :]
            i = 0
            while i < len(rest):
                a = rest[i]
                if a == "--":
                    break
                pkg = None
                if a in ("-p", "--package") and i + 1 < len(rest):
                    pkg = rest[i + 1]
                    i += 1
                elif a.startswith("--package="):
                    pkg = a.split("=", 1)[1]
                elif a.startswith("-p") and len(a) > 2 and not a.startswith("--"):
                    pkg = a[2:]
                if pkg and re.match(r"^[A-Za-z0-9_][\w\-]*(@[\w.]+)?$", pkg):
                    out.append(_c("cmd_cargo_pkg", pkg.split("@")[0], cwd=cwd))
                i += 1
        return out

    if base == "go" and args and args[0] in ("run", "build", "test", "vet", "install", "generate", "list"):
        for a in args[1:]:
            if a == "--":
                break
            if a.startswith("./") and a not in ("./...", "./"):
                p = a[2:]
                p = re.sub(r"/?\.\.\.$", "", p)
                if p and re.match(r"^[\w.\-/@+]+$", p):
                    out.append(_c("cmd_go", normalise_path(p), cwd=cwd, dir_hint=not p.endswith(".go")))
        return out

    # ---- script paths
    if head.startswith(("./", "../")):
        pt = path_token(head)
        if pt:
            out.append(_c("cmd_script", normalise_path(clean_token(head)), "explicit", cwd=cwd, pre_nc=pt["pre_nc"]))
        elif re.match(r"^\./[\w.\-]+$", head):
            out.append(_c("cmd_script", head[2:], "explicit", cwd=cwd))
    elif (base in ("python", "python3", "py") or re.match(r"^python3\.\d+$", base)) and "-m" in args[:3]:
        k = args.index("-m")
        if k + 1 < len(args) and re.match(r"^[A-Za-z_][\w]*(\.[A-Za-z_][\w]*)*$", args[k + 1]) and args[k + 1].split(".")[0] not in PY_TOOLS:
            out.append(_c("cmd_pymodule", args[k + 1], cwd=cwd))
    elif base in _INTERPRETERS or re.match(r"^python3\.\d+$", base):
        rest = args
        if base == "deno":
            rest = args[1:] if args and args[0] in ("run", "test", "task") and args[0] != "task" else ([] if args and args[0] == "task" else args)
        for a in rest:
            if a in ("-m", "-c", "-e", "--eval", "-p", "--print", "-"):
                break
            if a.startswith("-"):
                continue
            pt = path_token(a)
            if pt and (not pt["bare"] or "." in a):
                out.append(_c("cmd_script", pt["target"], "interp", cwd=cwd, pre_nc=pt["pre_nc"], bare=pt["bare"]))
            break
    elif "/" in head.rstrip("/") and not head.endswith("/") and not head.startswith(("/", "~", "$", "@")):
        pt = path_token(head)
        if pt and not pt["bare"] and pt["pre_nc"] is None:
            out.append(_c("cmd_script", pt["target"], "head", cwd=cwd))

    _path_args(args, cwd, out)
    return out


def _pkg_script(mgr: str, args: list[str], cwd: str | None) -> list[dict]:
    if "--" in args:  # v0.3: what follows "--" is passed to the script, not to the package manager
        args = args[: args.index("--")]
    d, args = _flag_value(args, ("--prefix", "-C", "--dir", "--cwd"))
    filt, args = _flag_value(args, ("--filter", "-F", "--workspace", "-w") if mgr != "pnpm" else ("--filter", "-F"))
    recursive = any(a in ("-r", "--recursive", "-ws", "--workspaces", "--workspace-root", "-w") for a in args) if mgr == "pnpm" else any(
        a in ("-ws", "--workspaces") for a in args
    )
    if_present = "--if-present" in args
    pos = []
    for a in args:
        if a == "--":
            break
        if a.startswith("-"):
            continue
        pos.append(a)
    if not pos:
        return []
    if mgr == "yarn" and pos[0] == "workspace" and len(pos) >= 3:
        filt, pos = pos[1], pos[2:]
    if mgr == "yarn" and pos[0] == "workspaces":
        if "run" in pos:
            pos, recursive = pos[pos.index("run") :], True
        else:
            return []
    script, strict = None, False
    if pos[0] in ("run", "run-script") and len(pos) >= 2:
        script = pos[1]
        strict = mgr in ("npm", "pnpm")
        if mgr == "bun" and ("/" in script or re.search(r"\.(ts|tsx|js|mjs|cjs|jsx)$", script)):
            pt = path_token(script)
            if pt:
                return [_c("cmd_script", pt["target"], "interp", cwd=_join(cwd, d), pre_nc=pt["pre_nc"], bare=pt["bare"])]
            return []
    elif pos[0] in ("test", "t") and mgr in ("npm", "pnpm", "yarn"):
        script, strict = "test", mgr == "npm"
    elif pos[0] == "start" and len(pos) == 1:  # grammar 1.1; lenient: without the script npm runs server.js
        script = "start"
    elif mgr == "npm":
        return []
    else:
        builtins = {"pnpm": PNPM_BUILTINS, "yarn": YARN_BUILTINS, "bun": BUN_BUILTINS}[mgr]
        if pos[0] in builtins:
            return []
        script = pos[0]
    if not script or not re.match(r"^[A-Za-z0-9_][\w:.\-/]*$", script) or "/" in script and "." in script.rsplit("/", 1)[-1]:
        return []
    return [
        _c(
            "cmd_pkg_script",
            script,
            "strict" if strict else "lenient",
            cwd=_join(cwd, d),
            filter=filt,
            recursive=recursive,
            if_present=if_present,
            manager=mgr,
        )
    ]


# --------------------------------------------------------------------------- versions stated in prose (grammar 1.0)

# display name (lower case) -> (kind, manifest key). kind decides which manifests can confirm the claim (GRAMMAR.md section 4).
VERSION_VOCAB = {
    "node": ("node", "node"), "node.js": ("node", "node"), "nodejs": ("node", "node"),
    "python": ("python", "python"), "go": ("go", "go"), "golang": ("go", "go"), "php": ("php", "php"),
    "rust": ("rust", "rust"), "ruby": ("ruby", "ruby"), "java": ("java", "java"), "jdk": ("java", "java"), "openjdk": ("java", "java"),
    "terraform": ("terraform", "terraform"), ".net": ("dotnet", "dotnet"), "dotnet": ("dotnet", "dotnet"), ".net sdk": ("dotnet", "dotnet"),
    "swift": ("swift", "swift"), "dart": ("dart", "dart"), "flutter": ("flutter", "flutter"),
    "pnpm": ("pm", "pnpm"), "yarn": ("pm", "yarn"), "bun": ("pm", "bun"), "npm": ("pm", "npm"),
    "react": ("npm", "react"), "next.js": ("npm", "next"), "nextjs": ("npm", "next"), "next": ("npm", "next"),
    "vue": ("npm", "vue"), "vue.js": ("npm", "vue"), "nuxt": ("npm", "nuxt"), "svelte": ("npm", "svelte"),
    "sveltekit": ("npm", "@sveltejs/kit"), "angular": ("npm", "@angular/core"), "typescript": ("npm", "typescript"),
    "tailwind": ("npm", "tailwindcss"), "tailwind css": ("npm", "tailwindcss"), "tailwindcss": ("npm", "tailwindcss"),
    "vite": ("npm", "vite"), "vitest": ("npm", "vitest"), "jest": ("npm", "jest"), "express": ("npm", "express"),
    "electron": ("npm", "electron"), "astro": ("npm", "astro"), "expo": ("npm", "expo"), "eslint": ("npm", "eslint"),
    "prisma": ("npm", "prisma"), "zod": ("npm", "zod"), "react native": ("npm", "react-native"), "webpack": ("npm", "webpack"),
    "storybook": ("npm", "storybook"), "playwright": ("npm", "@playwright/test"), "nestjs": ("npm", "@nestjs/core"),
    "laravel": ("composer", "laravel/framework"), "symfony": ("composer", "symfony/framework-bundle"),
    "phpunit": ("composer", "phpunit/phpunit"), "livewire": ("composer", "livewire/livewire"), "pest": ("composer", "pestphp/pest"),
    "django": ("pypi", "django"), "fastapi": ("pypi", "fastapi"), "flask": ("pypi", "flask"), "pydantic": ("pypi", "pydantic"),
    "asp.net core": ("dotnet", "dotnet"), "bootstrap": ("npm", "bootstrap"),
    "sqlalchemy": ("pypi", "sqlalchemy"), "pytest": ("pypi", "pytest"), "rails": ("gem", "rails"), "ruby on rails": ("gem", "rails"),
}
# plausible major versions per toolchain: a number outside the range is not that tool's version ("PHP v3.10.70" of a product called "... PHP")
_SANE_MAJOR = {"node": (8, 99), "python": (2, 3), "go": (1, 1), "php": (5, 9), "rust": (1, 1), "ruby": (1, 4), "java": (6, 40), "terraform": (0, 2),
               "dotnet": (2, 20), "swift": (3, 9), "dart": (1, 4), "flutter": (1, 4)}
_VNUM = r"v?(\d{1,4}(?:\.\d{1,3}){0,2})"
_UNITS = r"(?![\w]|\.\d|\s*(?:%|px|ms|GB|MB|KB|steps?|files?|lines?|times?|minutes?|seconds?|days?|hours?|bits?|spaces?|characters?|chars?)\b)"
_VERSION = re.compile(
    r"(?<![\w./@\-])(" + "|".join(sorted((re.escape(k) for k in VERSION_VOCAB), key=len, reverse=True)) + r")"
    r"(?:\s+version)?(?P<sep>[*_`]{0,3}\s*[:|]\s*[*_`]{0,3}\s*|[*_`]{1,3}\s+[*_`]{0,3}|\s*)(?P<op>>=|≥|=>|\^|~>?)?\s*" + _VNUM + r"(\+|\.x)?" + _UNITS,
    re.I,
)
# generic form: a capitalised product name or a back-quoted package name followed by a version with at least two components.
# The name is checked against the dependencies the manifests declare; with no such dependency the claim is not checkable.
_DEP_PROSE = re.compile(r"(?<![\w./@\-])([A-Z][A-Za-z0-9]{1,24}(?:[.\-][A-Za-z0-9]{1,16}){0,2})\s+" + r"v?(\d{1,4}\.\d{1,3}(?:\.\d{1,3})?)(\+|\.x)?" + _UNITS)
# grammar 1.1: a requirement written as in a requirements file: "compas>=2.0", "numpy==1.26.4"
_DEP_SPEC = re.compile(r"(?<![\w./@\-])([A-Za-z][\w.\-]{1,40})(?:\[[\w,\-]+\])?(==|>=|~=)v?(\d{1,4}(?:\.\d{1,3}){0,2})(?![\w]|\.\d)")
_DEP_CODE = re.compile(r"`(@?[a-z0-9][a-z0-9._\-]*(?:/[a-z0-9][a-z0-9._\-]*)?)@" + r"v?(\d{1,4}(?:\.\d{1,3}){0,2})`")
_DEP_STOP = frozenset(
    "version versions section step phase chapter table figure level tier stage part rule line page port http https tls ssl tcp udp ipv oauth openapi swagger "
    "json yaml xml html css es ecmascript es6 es2015 unicode utf ascii iso rfc wcag pep opengl vulkan directx bluetooth usb windows macos ios ipados android "
    "ubuntu debian fedora centos alpine linux gpt claude gemini sonnet opus haiku llama mistral qwen deepseek codex copilot cursor option options item items "
    "issue issues bug task tasks ticket test tests case cases example examples note notes appendix release releases milestone sprint week day month year "
    "license core kit record server client q1 q2 q3 q4 v1 v2 v3 v4 api sdk cli ui ux id uuid sha md5 base64 mp3 mp4 h264 h265 ipv4 ipv6 web3 c99 c11 c17 c23 sql".split()
)
# lines that talk about a version other than the one in use
_VERSION_SKIP = re.compile(
    r"\b(upgrad\w*|migrat\w*|will|plan\w*|todo|future|deprecat\w*|instead of|legacy|older|previous\w*|former\w*|no longer|"
    r"until|not|never|don't|do not|avoid|unlike|vs\.?|versus|compatib\w*|support\w*|"
    r"e\.g\.|example|if|CI|workflows?|jobs?|runners?|matrix|pipeline|pre-commit|container|image|tested (on|with|against))\b",
    re.I,
)
_VERSION_PAST = re.compile(r"\b(since|as of|starting (?:with|from|in)|introduced in|added in|new in|prior to|before|after|from|pre|post)[\s\-]+$", re.I)
# grammar 1.1: where something applies ("used on PHP 7.1+", "excluded on JDK 25+") or what a linter is told ("target Ruby 3.3")
_VERSION_WHERE = re.compile(r"\bon\s+$", re.I)
_VERSION_TARGET = re.compile(r"\btarget(?:s|ing)?[:\s]+$", re.I)
_SENTENCE = re.compile(r"(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bvs\.)(?<=[.;!?])\s+")
_CELL_END = re.compile(r"^[*_`]*\s*(?:$|[,;)(|\]—–]|- )")
_VERSION_STYLE = re.compile(r"^[\s\-]*(structure|style|era|syntax|days|shorthand|allows|introduce[sd]?|brought|language mode|语言模式)", re.I)
_RANGE_WORDS_AFTER = re.compile(r"^\s*(?:\(?\s*)?(or (?:later|higher|newer|above|greater|up)|and (?:later|above|up|newer)|or newer|\+)", re.I)
_RANGE_WORDS_BEFORE = re.compile(r"\b(at least|minimum(?: version)?(?: of)?|min\.?|requires?)\s+$", re.I)


def version_claims(line: str) -> list[dict]:
    """Stated versions of tools and dependencies on one line of prose (grammar 1.0, GRAMMAR.md section 4)."""
    if "://" in line:
        return []
    cuts = [0] + [m.end() for m in _SENTENCE.finditer(line)] + [len(line)]

    def skipped(pos: int) -> bool:  # grammar 1.1: the sentence that holds the mention decides, not the whole line
        k = max(i for i, c in enumerate(cuts[:-1]) if c <= pos)
        return bool(_VERSION_SKIP.search(line[cuts[k] : cuts[k + 1]]))

    out: list[dict] = []
    taken: list[tuple[int, int]] = []

    def emit(kind: str, key: str, ver: str, plus: bool, span: str, **more) -> None:
        out.append({"ctype": "version", "target": f"{key}@{ver}{'+' if plus else ''}", "subtype": kind,
                    "attrs": {"tool": key, "version": ver, "plus": plus, "cwd": "", **more}, "_span": span})

    for m in _VERSION.finditer(line):
        name, sep, op, ver, suffix = m.group(1).lower(), m.group("sep"), m.group("op"), m.group(4), m.group(5) or ""
        before, after = line[: m.start()], line[m.end():]
        if skipped(m.start()):
            continue
        if not sep and m.group(1)[0].islower() and not op:  # `python3 -m`, `php8.3-fpm`: a program's name; "Vue3" is a version
            continue
        if "|" in sep and not re.search(r"\|\s*[*_`]*$", before):  # the name must fill its table cell
            continue
        if _VERSION_PAST.search(before) or _VERSION_STYLE.match(after):
            continue  # "since Laravel 11", "Laravel 10 structure": history, not the version in use
        if name == "go" and "." not in ver:  # "go 2 directories up"
            continue
        if name in ("next", "express", "jest", "pest", "flask", "astro", "rust", "swift", "dart", "ruby", "java", "npm") and m.group(1)[0].islower():
            # common words are accepted in lower case only inside a code span
            if not re.search(r"`[^`]*" + re.escape(m.group(0)) + r"[^`]*`", line):
                continue
        kind, key = VERSION_VOCAB[name]
        if ("|" in sep or ":" in sep) and "." not in ver and not (op or suffix):
            # "React: 19", "| React | 19 |": one bare number after a colon or in a table cell must end the item;
            # in a table it must also be a toolchain, whose plausible range is known ("| Jest | 45 |" may be a count)
            if not _CELL_END.match(after) or ("|" in sep and kind not in _SANE_MAJOR):
                continue
        major = int(ver.split(".")[0])
        lo, hi = _SANE_MAJOR.get(kind, (0, 9999))
        if not lo <= major <= hi:
            continue
        plus = op in (">=", "≥", "=>") or suffix == "+" or bool(_RANGE_WORDS_AFTER.match(after)) or bool(_RANGE_WORDS_BEFORE.search(before))
        if _RANGE_WORDS_BEFORE.search(before) and re.search(r"requires?\s+$", before, re.I) and not (op or suffix == "+" or _RANGE_WORDS_AFTER.match(after)):
            plus = False  # "requires Node 20" states the version, not a lower bound
        if plus and _VERSION_WHERE.search(before) or _VERSION_TARGET.search(before) and kind in ("ruby", "php"):
            continue
        taken.append(m.span())
        emit(kind, key, ver, plus, m.group(0))
    for m in _DEP_CODE.finditer(line):
        if not skipped(m.start()):
            emit("dep", m.group(1).lower(), m.group(2), False, m.group(0), pkg=True)
            taken.append(m.span())
    for m in _DEP_SPEC.finditer(line):
        if any(a <= m.start() < b for a, b in taken) or m.group(1).lower() in _DEP_STOP or m.group(1).lower() in VERSION_VOCAB or skipped(m.start()):
            continue
        emit("dep", m.group(1).lower(), m.group(3), m.group(2) == ">=", m.group(0), pkg=True)
        taken.append(m.span())
    for m in _DEP_PROSE.finditer(line):
        if any(a <= m.start() < b for a, b in taken) or skipped(m.start()):
            continue
        name = m.group(1)
        if name.lower() in VERSION_VOCAB or name.lower() in _DEP_STOP or re.fullmatch(r"[A-Z]{1,3}\d*", name):
            continue
        before, after = line[: m.start()], line[m.end():]
        if _VERSION_PAST.search(before) or _VERSION_STYLE.match(after):
            continue
        plus = (m.group(3) or "") == "+" or bool(_RANGE_WORDS_AFTER.match(after))
        emit("dep", name.lower(), m.group(2), plus, m.group(0))
    return out


# --------------------------------------------------------------------------- directory trees drawn in the note (grammar 1.0)

# the indentation is one flat character class: a nested repetition here backtracks exponentially on long runs of spaces
_TREE_BRANCH = re.compile(r"^(?P<pre>[│┃| \t\u00a0]*)(?P<glyph>├──|└──|├─|└─|┣━━|┗━━|\|--|`--|\+--|\\--|├|└)[─━\-]*[ \t]*(?P<rest>\S.*)$")
_TREE_NAME = re.compile(r"^[\w@.\-+\[\]()~]+/?$")
_TREE_CUT = re.compile(r"\s+(?:#|//|<-|<--|←|->|→|=>|—|–|-{1,2}\s|\(|\[|:\s)|\s{2,}|\t")
_TREE_ROOT = re.compile(r"^[`*]*([\w@.\-+~]+)/?[`*]*\s*(?:#.*|//.*|\(.*\))?$")
TREE_TOP_CAP = 16


def is_tree_line(line: str) -> bool:
    m = _TREE_BRANCH.match(line)
    if not m:
        return False
    return not (m.group("glyph") in ("|--", "+--") and ("|" in m.group("rest") or m.group("rest").startswith("-")))  # Markdown table rules


def tree_claims(block: list[tuple[int, str]]) -> list[tuple[int, str, dict]]:
    """Path claims from one directory tree: [(line number, source line, claim dict)].

    Every drawn entry is one claim "this path exists": files and directories alike. The entry's path is
    built from its ancestors in the drawing. A root line directly above the first branch ("myproject/",
    ".") is kept apart in attrs.tree_root, because it is as often the project's own name as a real folder.
    """
    nodes: list[dict] = []
    stack: list[dict] = []
    root: str | None = None
    first = next((k for k, (_, l) in enumerate(block) if is_tree_line(l)), None)
    if first is None:
        return []
    for k in range(first - 1, -1, -1):
        prev = block[k][1].strip()
        if not prev:
            continue
        m = _TREE_ROOT.match(prev)
        if m and m.group(1) not in (".", "..") and " " not in prev.split("#")[0].strip():
            root = m.group(1)
        break
    for ln, line in block[first:]:
        if not is_tree_line(line):
            continue
        m = _TREE_BRANCH.match(line)
        depth = len(m.group("pre").expandtabs(4).replace("\u00a0", " "))
        rest = m.group("rest")
        name = _TREE_CUT.split(rest, 1)[0].strip().strip("`*")
        valid = bool(name) and bool(_TREE_NAME.match(name)) and "..." not in name and name not in (".", "..") and not name.startswith("~")
        while stack and stack[-1]["depth"] >= depth:
            stack.pop()
        node = {"depth": depth, "name": name.rstrip("/"), "valid": valid and all(s["valid"] for s in stack), "line": ln, "src": line,
                "dir": name.endswith("/"), "parents": [s["name"] for s in stack], "hedged": bool(HEDGE.search(rest)) or bool(_TREE_NOTE.search(rest))}
        if stack:
            stack[-1]["dir"] = True
        stack.append(node)
        nodes.append(node)
    good = [n for n in nodes if n["valid"]]
    top = [n["name"] for n in good if not n["parents"]][:TREE_TOP_CAP]
    out = []
    for n in good:
        path = "/".join(n["parents"] + [n["name"]])
        attrs = {"dir_hint": n["dir"], "pre_nc": None, "tree_root": root, "tree_top": top, "tree_n": len(good), "cwd": ""}
        if any(c in path for c in "[]()") or "*" in path:
            attrs["pre_nc"] = "placeholder"
        out.append((n["line"], n["src"], {"ctype": "path", "target": path, "subtype": "tree", "attrs": attrs, "hedged": n["hedged"]}))
    return out


_TREE_NOTE = re.compile(r"\b(generated|git-?ignored|ignored|not committed|untracked|local only|optional|created (?:at|on|by|when)|build output|auto-?created)\b", re.I)


# --------------------------------------------------------------------------- markdown scan

# a line of a plain directory listing: "src/engine/      Core query engine"
_LISTING = re.compile(r"^\s*([\w.@\-]+(?:/[\w.@\-]+)*/?)\s{2,}(?:#|-{1,2}|—|–|<-|//)?\s*[A-Za-z(].*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+\-.#]*)")
_INLINE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_LINK = re.compile(r"!?\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
# grammar 1.1: a path written in running text without code marks. At least one slash and a known file extension,
# or a directory set in bold ("the **docs/** directory"). "README.md/CONTRIBUTING.md" and "Vue.js/Next.js" are lists, not paths.
_PROSE = re.compile(r"(?<![\w/@.:\-~$`\\?=&#%+'\"])(@?(?:\.{0,2}/)?[\w.\-]+(?:/[\w.\-]+)+)(?![\w/\\<{$@])")
_PROSE_BOLD_DIR = re.compile(r"(?<![\w/*])\*\*((?:\./)?[\w.\-]+(?:/[\w.\-]+)*/)\*\*(?![\w/*])")
_IMPORT = re.compile(r"(?<![\w`/@.\-])@((?:\.{1,2}/)?[A-Za-z0-9_.\-/]+\.(?:md|mdc|txt))\b")


def prose_path(raw: str) -> dict | None:
    """A path in running text: known extension on the last segment and on no other (grammar 1.1)."""
    tok = clean_token(raw)
    if tok.startswith("@"):  # "@.github/workflows/ci.yml": the import form for a file that is not Markdown
        tok = tok[1:]
    segs = tok.strip("/").split("/")
    ext = lambda s: s.rsplit(".", 1)[-1].lower() if "." in s.strip(".") else ""
    if len(segs) < 2 or ext(segs[-1]) not in KNOWN_EXT or segs[-1].lower() in LIB_DENY or segs[-1].startswith("."):
        return None
    if any(ext(s) in KNOWN_EXT or s.lower() in LIB_DENY for s in segs[:-1]) and not raw.startswith("."):
        return None
    pt = path_token(tok)
    return pt if pt and not pt["bare"] else None


def extract(text: str, file: str = "") -> list[Claim]:
    """Extract all claims from one instruction file (unique by key, first mention kept)."""
    lines = text.splitlines()
    raw: list[Claim] = []

    def add(line_no: int, span: str, d: dict, hedged: bool) -> None:
        attrs = dict(d["attrs"])
        if hedged:
            attrs["hedged"] = True
        src = lines[line_no - 1] if 0 < line_no <= len(lines) else span
        raw.append(Claim(file, line_no, span, d["ctype"], d["target"], d.get("subtype", ""), attrs, 1, " ".join(src.split())[:400]))

    i, n = 0, len(lines)
    # skip YAML front matter (.mdc rules, some AGENTS.md)
    if lines and lines[0].strip() == "---":
        for j in range(1, min(n, 60)):
            if lines[j].strip() == "---":
                i = j + 1
                break
    prev_text = ""
    while i < n:
        line = lines[i]
        m = _FENCE.match(line)
        if m:
            fence, lang = m.group(1), m.group(2).lower()
            j = i + 1
            block = []
            while j < n and not re.match(r"^\s*" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$", lines[j]):
                block.append((j + 1, lines[j]))
                j += 1
            hedged_block = bool(HEDGE.search(prev_text))
            is_tree = sum(1 for _, bl in block if is_tree_line(bl)) >= 2
            if is_tree:  # grammar 1.0: a drawn directory tree
                for ln, src, d in tree_claims(block):
                    add(ln, src.strip(), d, hedged_block or d.pop("hedged"))
            elif lang in SHELL_LANGS and not any(any(t in bl for t in TREE_CHARS) for _, bl in block):
                cwd: str | None = ""
                for ln, bl in block:
                    lm = _LISTING.match(bl)
                    if lm and (pt := path_token(lm.group(1))) and not pt["bare"]:
                        add(ln, bl.strip(), _c("path", pt["target"], "listing", pre_nc=pt["pre_nc"], dir_hint=pt["dir_hint"]), hedged_block)
                        continue
                    claims, cwd = parse_command(bl, cwd)
                    for d in claims:
                        add(ln, bl.strip(), d, hedged_block or bool(HEDGE.search(bl)))
            i = j + 1
            continue
        if is_tree_line(line) and i + 1 < n and (is_tree_line(lines[i + 1]) or lines[i + 1].lstrip().startswith(("│", "|"))):
            # grammar 1.0: a tree drawn outside a code fence; it runs until the first line that is neither a branch nor a rail
            j = i
            while j < n and (is_tree_line(lines[j]) or (lines[j].strip() and set(lines[j].strip()) <= set("│|┃ "))):
                j += 1
            start = i - 1 if i > 0 and lines[i - 1].strip() else i
            for ln, src, d in tree_claims([(k + 1, lines[k]) for k in range(start, j)]):
                add(ln, src.strip(), d, bool(HEDGE.search(prev_text)) or d.pop("hedged"))
            i = j
            continue
        if line.strip():
            prev_text = line
        hedged = bool(HEDGE.search(line))
        masked = line
        for cm in _INLINE.finditer(line):
            content = cm.group(2).strip()
            masked = masked.replace(cm.group(0), " " * len(cm.group(0)), 1)
            if not content:
                continue
            if re.search(r"\s", content):
                claims, _ = parse_command(content, "")
                for d in claims:
                    add(i + 1, cm.group(0), d, hedged)
            else:
                pt = path_token(content)
                if pt:
                    sub = "bare" if pt["bare"] else "inline"
                    last = pt["target"].rsplit("/", 1)[-1]
                    if content.startswith("./") and not pt["dir_hint"] and pt["pre_nc"] is None and (last in SCRIPT_NAMES or ("." in last and last.rsplit(".", 1)[-1].lower() in SCRIPT_EXT)):
                        add(i + 1, cm.group(0), _c("cmd_script", pt["target"], "explicit", cwd=""), hedged)
                        continue
                    add(i + 1, cm.group(0), _c("path", pt["target"], sub, pre_nc=pt["pre_nc"], dir_hint=pt["dir_hint"], explicit=content.startswith("./")), hedged)
                elif re.match(r"^\./[\w.\-]+$", content):
                    add(i + 1, cm.group(0), _c("cmd_script", content[2:], "explicit", cwd=""), hedged)
        for lm in _LINK.finditer(masked):  # v0.3: link syntax shown inside a code span is not a link
            tgt = lm.group(2)
            mdc = tgt.startswith("mdc:") and not re.match(r"^mdc:/*[a-z]+:", tgt)  # grammar 1.1: Cursor's own link form, relative to the project root
            if mdc:
                tgt = tgt[4:].lstrip("/")
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", tgt) or tgt.startswith(("#", "//", "{", "<")):
                continue
            tgt = unquote(tgt.split("#")[0].split("?")[0])
            if not tgt or any(c in tgt for c in "{}<>*$") or "..." in tgt:
                continue
            root_only = tgt.startswith("/")
            t = normalise_path(tgt.lstrip("/"))
            if not t or t in (".", ".."):
                continue
            add(i + 1, lm.group(0), _c("path", t, "link", root_only=root_only, dir_hint=tgt.endswith("/")), hedged)
        for d in version_claims(line):
            add(i + 1, d.pop("_span"), d, hedged)
        for im in _IMPORT.finditer(masked):
            t = normalise_path(im.group(1))
            add(i + 1, im.group(0), _c("path", t, "import"), hedged)
        if line.lstrip().startswith("//"):  # unfenced source code
            i += 1
            continue
        plain = _IMPORT.sub(lambda x: " " * len(x.group(0)), _LINK.sub(lambda x: " " * len(x.group(0)), masked))
        if "://" in plain:
            plain = re.sub(r"\S*://\S*", lambda x: " " * len(x.group(0)), plain)
        for bm in _PROSE_BOLD_DIR.finditer(plain):
            if (pt := path_token(bm.group(1))) and pt["target"].lower() not in BRANCH_HEADS:
                add(i + 1, bm.group(0), _c("path", pt["target"], "prose", pre_nc=pt["pre_nc"], dir_hint=True), hedged)
        for pm in _PROSE.finditer(plain):
            if pm.group(1).startswith("/") and plain[: pm.start()].endswith("*"):
                continue  # the tail of a glob
            if pt := prose_path(pm.group(1)):
                add(i + 1, pm.group(1), _c("path", pt["target"], "prose", pre_nc=pt["pre_nc"], dir_hint=False), hedged)
        i += 1

    # unique by key, keep first mention, count mentions
    seen: dict[tuple, Claim] = {}
    for c in raw:
        if c.key in seen:
            seen[c.key].n_mentions += 1
            # a later unhedged mention makes the claim unhedged
            if not c.attrs.get("hedged"):
                seen[c.key].attrs.pop("hedged", None)
            # a markdown link or import of the same path is the stronger form of the claim
            if c.ctype == "path" and c.subtype in ("link", "import") and seen[c.key].subtype not in ("link", "import"):
                first = seen[c.key]
                first.subtype, first.span = c.subtype, c.span
                first.attrs = {**c.attrs, **({"hedged": True} if first.attrs.get("hedged") else {})}
                first.line = c.line
        else:
            seen[c.key] = c
    return list(seen.values())
