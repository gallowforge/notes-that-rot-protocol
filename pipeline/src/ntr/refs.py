"""Write the reference list of a Markdown document from references.bib.

  python -m ntr.refs FILE.md

Every `[@key]` citation in the file must have an entry in references.bib; the list replaces everything after the
"## References" heading. Entries are formatted from the bibliography's own fields, so nothing is retyped by hand.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from .paths import ROOT


def entries() -> dict[str, dict]:
    text = (ROOT / "references.bib").read_text()
    out = {}
    for m in re.finditer(r"@(\w+)\{([^,\s]+),(.*?)\n\}", text, re.S):
        fields = {k.lower(): re.sub(r"\s+", " ", v).strip() for k, v in re.findall(r"\n\s*(\w+)\s*=\s*\{(.*?)\}\s*,?\s*(?=\n)", m.group(3) + "\n", re.S)}
        fields["_type"] = m.group(1).lower()
        out[m.group(2)] = fields
    return out


def clean(s: str) -> str:
    s = s.replace("{", "").replace("}", "").replace("\\&", "&").replace("--", "–")
    return re.sub(r"\s+", " ", s).strip()


def authors(s: str) -> str:
    names = []
    for a in s.split(" and "):
        a = clean(a)
        if "," in a:
            last, first = [x.strip() for x in a.split(",", 1)]
        else:
            first, _, last = a.rpartition(" ")
        if last.isupper():
            last, first = last.title(), first.title()
        names.append(f"{first} {last}".strip())
    if len(names) > 6:
        names = names[:6] + ["et al."]
    return ", ".join(names[:-1]) + (" and " if len(names) > 1 and names[-1] != "et al." else (", " if len(names) > 1 else "")) + names[-1]


def fmt(key: str, f: dict) -> str:
    venue = clean(f.get("journal") or f.get("booktitle") or f.get("howpublished") or "")
    bits = [f"{authors(f.get('author', ''))} ({f.get('year', 'n.d.')}). {clean(f.get('title', ''))}."]
    if venue:
        v = f"*{venue}*"
        if f.get("volume"):
            v += f" {f['volume']}" + (f"({f['number']})" if f.get("number") else "")
        if f.get("pages"):
            v += f", {clean(f['pages'])}"
        bits.append(v + ".")
    if f.get("eprint") and "arxiv" in (f.get("archiveprefix", "arxiv") + venue).lower() or (f.get("eprint") and not f.get("doi")):
        bits.append(f"arXiv:{f['eprint']}.")
    if f.get("doi"):
        bits.append(f"https://doi.org/{f['doi']}")
    elif f.get("url") and not f.get("eprint"):
        bits.append(f["url"])
    return " ".join(bits)


def main(argv: list[str]) -> None:
    path = Path(argv[0])
    text = path.read_text()
    head, sep, _ = text.partition("\n## References\n")
    if not sep:
        raise SystemExit("no '## References' heading")
    keys = sorted(set(re.findall(r"@([a-z][a-z0-9]+)", " ".join(re.findall(r"\[(@[^\]]+)\]", head)))))
    bib = entries()
    missing = [k for k in keys if k not in bib]
    if missing:
        raise SystemExit(f"cited but not in references.bib: {missing}")
    def first_last(f: dict) -> str:
        a = clean(f.get("author", "").split(" and ")[0])
        return (a.split(",")[0] if "," in a else a.rpartition(" ")[2]).lower()

    rows = sorted((first_last(bib[k]), bib[k].get("year", ""), k) for k in keys)
    lines = [f"- <a id=\"{k}\"></a>[{k}] {fmt(k, bib[k])}" for _, _, k in rows]
    path.write_text(head + "\n## References\n\nCitation keys in the text (`[@key]`) refer to these entries, which are generated from `references.bib`.\n\n" + "\n".join(lines) + "\n")
    print(len(keys), "references written")


if __name__ == "__main__":
    main(sys.argv[1:])
