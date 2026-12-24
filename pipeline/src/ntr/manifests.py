"""Static parsers for build manifests. Nothing is executed; all parsing is textual."""

from __future__ import annotations

import fnmatch
import json
import re
import tomllib
from dataclasses import dataclass, field

import yaml

MAKEFILE_NAMES = ("GNUmakefile", "makefile", "Makefile")
JUSTFILE_NAMES = ("justfile", "Justfile", ".justfile", "JUSTFILE")
TASKFILE_NAMES = ("Taskfile.yml", "Taskfile.yaml", "taskfile.yml", "taskfile.yaml", "Taskfile.dist.yml", "Taskfile.dist.yaml")
# files whose presence means a Makefile is generated at build time
MAKE_GENERATORS = ("CMakeLists.txt", "configure", "configure.ac", "configure.in", "Makefile.am", "Makefile.in", "meson.build", "Makefile.PL", "autogen.sh", "bootstrap.sh", "premake5.lua")


@dataclass
class MakeInfo:
    targets: set[str] = field(default_factory=set)
    patterns: list[str] = field(default_factory=list)
    includes: list[str] = field(default_factory=list)
    dynamic: bool = False  # computed targets / includes: absence of a target proves nothing

    def has(self, target: str) -> bool:
        if target in self.targets:
            return True
        return any(fnmatch.fnmatchcase(target, p.replace("%", "*")) for p in self.patterns)


_MAKE_ASSIGN = re.compile(r"^\s*(?:export\s+|override\s+|private\s+)*[\w.\-$(){}/]+\s*(?::{0,3}|\?|\+|!)=")
_MAKE_RULE = re.compile(r"^([^\s#:=][^#:=]*?)\s*(?:::?)(?!=)(.*)$")


# v0.3: $(eval NAME := value) only sets a variable; any other $(eval ...) may define rules
_MAKE_EVAL_RULE = re.compile(r"\$\(eval\s+(?![\w.\-]+\s*(?::{0,3}|\?|\+)=)")


def parse_makefile(text: str) -> MakeInfo:
    info = MakeInfo()
    text = re.sub(r"\\\r?\n", " ", text)
    in_define = False
    for line in text.splitlines():
        if line.startswith("\t"):
            if _MAKE_EVAL_RULE.search(line):
                info.dynamic = True
            continue
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if in_define:
            if s.startswith("endef"):
                in_define = False
            continue
        if re.match(r"^(define)\b", s):
            in_define, info.dynamic = True, True
            continue
        if _MAKE_EVAL_RULE.search(s) or "$(foreach" in s and ":" in s:
            info.dynamic = True
        m = re.match(r"^(?:-include|sinclude|include)\s+(.*)$", s)
        if m:
            for inc in m.group(1).split("#")[0].split():
                if "$" in inc:
                    info.dynamic = True
                else:
                    info.includes.append(inc)
            continue
        if _MAKE_ASSIGN.match(line):
            continue
        m = _MAKE_RULE.match(line)
        if not m:
            continue
        lhs = m.group(1)
        if "$" in lhs:
            info.dynamic = True
            continue
        names = lhs.split()
        if names and names[0] == ".PHONY":
            for t in m.group(2).split("#")[0].split():
                if "$" in t:
                    info.dynamic = True
                else:
                    info.targets.add(t)
            continue
        for t in names:
            if t.startswith("."):
                if t in (".DEFAULT", ".SUFFIXES", ".PRECIOUS", ".SECONDARY", ".ONESHELL", ".DELETE_ON_ERROR", ".NOTPARALLEL", ".SILENT", ".EXPORT_ALL_VARIABLES", ".INTERMEDIATE", ".POSIX"):
                    continue
            if "%" in t:
                info.patterns.append(t)
            else:
                info.targets.add(t)
    return info


def parse_package_json(text: str) -> dict | None:
    """{name, scripts:set, workspaces:bool} or None when the file is not plain JSON."""
    try:
        d = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        return None
    if not isinstance(d, dict):
        return None
    scripts = d.get("scripts")
    return {
        "name": d.get("name") if isinstance(d.get("name"), str) else None,
        "scripts": set(scripts) if isinstance(scripts, dict) else set(),
        "workspaces": bool(d.get("workspaces")),
        "deps": {k: v for sec in ("dependencies", "devDependencies", "peerDependencies") if isinstance(d.get(sec), dict) for k, v in d[sec].items() if isinstance(v, str)},
        "packageManager": d.get("packageManager") if isinstance(d.get("packageManager"), str) else None,
        "engines": d.get("engines") if isinstance(d.get("engines"), dict) else {},
    }


@dataclass
class JustInfo:
    recipes: set[str] = field(default_factory=set)
    imports: list[str] = field(default_factory=list)
    dynamic: bool = False


_JUST_RECIPE = re.compile(r"^@?([A-Za-z_][A-Za-z0-9_\-]*)(?:\s+(?:[^:\"']|\"[^\"]*\"|'[^']*')*)?:(?!=)")  # v0.3: parameters may have default values


def parse_justfile(text: str) -> JustInfo:
    info = JustInfo()
    for line in text.splitlines():
        if not line or line[0] in " \t#[":
            continue
        m = re.match(r"^alias\s+([A-Za-z_][\w\-]*)\s*:=", line)
        if m:
            info.recipes.add(m.group(1))
            continue
        m = re.match(r"^import\??\s+['\"]([^'\"]+)['\"]", line)
        if m:
            info.imports.append(m.group(1))
            continue
        if re.match(r"^mod\??\s+", line):
            info.dynamic = True
            continue
        if re.match(r"^(set|export|unexport)\s", line) or ":=" in line.split("#")[0] and not _JUST_RECIPE.match(line):
            continue
        m = _JUST_RECIPE.match(line)
        if m:
            info.recipes.add(m.group(1))
    return info


@dataclass
class TaskInfo:
    tasks: set[str] = field(default_factory=set)
    includes: dict[str, str | None] = field(default_factory=dict)  # namespace -> path or None (unresolvable)
    ok: bool = True


def parse_taskfile(text: str) -> TaskInfo:
    info = TaskInfo()
    try:
        d = yaml.safe_load(text)
    except yaml.YAMLError:
        info.ok = False
        return info
    if not isinstance(d, dict):
        info.ok = False
        return info
    tasks = d.get("tasks")
    if isinstance(tasks, dict):
        for name, body in tasks.items():
            info.tasks.add(str(name))
            if isinstance(body, dict) and isinstance(body.get("aliases"), list):
                info.tasks.update(str(a) for a in body["aliases"])
    inc = d.get("includes")
    if isinstance(inc, dict):
        for ns, v in inc.items():
            p = v if isinstance(v, str) else (v.get("taskfile") if isinstance(v, dict) else None)
            info.includes[str(ns)] = p if isinstance(p, str) and "{{" not in p and not p.startswith(("http", "git", "~", "/")) else None
    return info


def parse_cargo_aliases(text: str) -> set[str] | None:
    try:
        d = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return None
    a = d.get("alias")
    return set(a) if isinstance(a, dict) else set()


def parse_cargo_package(text: str) -> dict | None:
    """{name, members:bool} of a Cargo.toml, or None when unparseable."""
    try:
        d = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return None
    pkg = d.get("package")
    name = pkg.get("name") if isinstance(pkg, dict) and isinstance(pkg.get("name"), str) else None
    return {"name": name, "workspace": isinstance(d.get("workspace"), dict)}


_XML_LEAF = re.compile(r"<([\w.\-]+)>([^<>]*)</\1>")
_JAVA_TAG = re.compile(r"^(?:.*[.\-])?(?:java|jdk)[.\-]version$|^maven\.compiler\.(?:release|source|target)$|^(?:release|source|target)$")


def maven_java(poms: dict[str, str]) -> list[tuple[str, str]]:
    """The Java level each pom.xml compiles for, with `${property}` references followed through all given poms (grammar 1.1).

    Returns (path, version text); an unresolved reference is returned as "?" so that the caller cannot call a claim false.
    """
    props: dict[str, str] = {}
    leaves = {p: _XML_LEAF.findall(re.sub(r"<!--.*?-->", "", t, flags=re.S)) for p, t in poms.items()}
    for p in sorted(poms, key=lambda x: -x.count("/")):  # the shallowest pom wins
        props.update({k: v.strip() for k, v in leaves[p]})
    out = []
    for p, kv in leaves.items():
        for k, v in kv:
            v = v.strip()
            if not _JAVA_TAG.match(k) or k.startswith(("rx.", "min", "max")):
                continue
            for _ in range(5):
                m = re.fullmatch(r"\$\{([\w.\-]+)\}", v)
                if not m or m.group(1) not in props:
                    break
                v = props[m.group(1)]
            m = re.fullmatch(r"(?:1\.)?(\d{1,2})(?:\.0)*", v)
            if m:
                out.append((p, m.group(1)))
            elif "$" in v:
                out.append((p, "?"))
    return list(dict.fromkeys(out))


_GRADLE_TOOLCHAIN = re.compile(r"(?:JavaLanguageVersion\.of|jvmToolchain)\(\s*([^)\n]*)\)")
_GRADLE_TARGET = re.compile(r"(?:\b(?:source|target)Compatibility\s*(?:=|\s)|jvmTarget\s*=|jvmTarget\.set\(|(?:options\.)?release\s*=|(?:options\.)?release\.set\(|(?<!\w)--release['\",\s]+)\s*([^\n)]*)")


def gradle_java(text: str) -> list[tuple[str, str]]:
    """(version text, style) of a Gradle build file: the toolchain ("pin") and the compilation target ("target")."""
    out = []
    text = re.sub(r"(?m)^\s*//.*$", "", text)
    for rx, style in ((_GRADLE_TOOLCHAIN, "pin"), (_GRADLE_TARGET, "target")):
        for m in rx.finditer(text):
            v = re.match(r"[\"']?(?:JavaVersion\.VERSION_|JvmTarget\.JVM_|JavaLanguageVersion\.of\()?[\"']?(?:1[._])?(\d{1,2})\b", m.group(1).strip())
            out.append((v.group(1), style) if v else ("?", style))
    return list(dict.fromkeys(out))
