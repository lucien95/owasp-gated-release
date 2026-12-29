#!/usr/bin/env python3
"""Build a paste-ready Medium article from a page in this repository.

Usage: make medium CH=<page>     (runs: .venv/bin/python scripts/medium_build.py <page>)

<page> is a file name without .md, looked up in docs/medium/ first, then docs/learn/.
Output: build/medium/<page>.html (git-ignored). Open it in a browser, select all, copy,
and paste into a new Medium story. Nobody publishes from here: the maintainer imports and
schedules on Medium by hand (CLAUDE.md).

What it does to the Markdown, because Medium cannot follow it otherwise:
- Relative links -> https://github.com/<repo>/blob/main/<path> (tree/ for folders).
- Images -> https://raw.githubusercontent.com/<repo>/<sha>/<path>, pinned to the current
  origin/main commit, so a published article's images never change afterwards. Every
  image must already exist in that commit, or the build fails.
- Medium never gets an SVG (it does not accept them): <name>.svg -> <name>@2x.png, the
  2x render of the same file, which must sit next to it (CLAUDE.md, Diagrams).
- A <details> block whose summary mentions Mermaid (the collapsed text version of a
  diagram) is dropped: the diagram itself is already in the article as an image. Other
  <details> blocks are unwrapped (Medium cannot collapse anything).
- Mermaid blocks -> the old mermaid-cli PNG in docs/architecture/img/0N-*.png, only if
  the block is identical to the source those PNGs were rendered from (the README as of
  the last commit that changed them), so a corrected diagram never gets a stale picture;
  otherwise dropped, with a visible note pointing to the GitHub page.
- Tables -> short bullet lists (Medium has no tables).
- A first line "Originally published on GitHub: <canonical URL>" and a footer linking
  the repository.

Optional front matter at the top of a docs/medium/ draft:
    ---
    title: The title shown in the browser tab
    canonical: docs/architecture/README.md
    ---
canonical defaults to the source page itself.
"""
from __future__ import annotations

import html
import posixpath
import re
import subprocess
import sys
from pathlib import Path

import markdown

REPO = "lucien95/owasp-gated-release"
BLOB = f"https://github.com/{REPO}/blob/main/"
TREE = f"https://github.com/{REPO}/tree/main/"
RAW = f"https://raw.githubusercontent.com/{REPO}/"
REPO_URL = f"https://github.com/{REPO}"
ARCH_README = "docs/architecture/README.md"
ARCH_IMG_DIR = "docs/architecture/img"

DETAILS = re.compile(r"^\s*<details>\s*$")
FENCE = re.compile(r"^(```|~~~)\s*([\w-]*)\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def exists_in(rev: str, path: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{rev}:{path}"], capture_output=True).returncode == 0


def kind_in(rev: str, path: str) -> str | None:
    r = subprocess.run(["git", "cat-file", "-t", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def find_source(page: str) -> Path:
    for d in ("docs/medium", "docs/learn"):
        p = Path(d) / f"{page}.md"
        if p.is_file():
            return p
    sys.exit(f"medium: no docs/medium/{page}.md or docs/learn/{page}.md")


def split_front_matter(text: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            for line in text[4:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            text = text[end + 5 :]
    return meta, text


def mermaid_blocks(md: str) -> list[str]:
    """Mermaid sources in document order, whitespace-normalised for matching."""
    blocks, cur, inside = [], [], False
    for line in md.splitlines():
        m = FENCE.match(line)
        if m and not inside and m.group(2) == "mermaid":
            inside, cur = True, []
        elif m and inside and not m.group(2):
            blocks.append(normalise(cur))
            inside = False
        elif inside:
            cur.append(line)
    return blocks


def normalise(lines: list[str]) -> str:
    return "\n".join(l.rstrip() for l in lines).strip()


class Report:
    def __init__(self) -> None:
        self.notes: list[str] = []
        self.errors: list[str] = []


def convert_blocks(md: str, canonical_url: str, rep: Report) -> str:
    """Replace mermaid blocks and tables (outside code fences) with Medium-safe Markdown."""
    arch_imgs = sorted(p.name for p in Path(ARCH_IMG_DIR).glob("0[1-9]-*.png"))
    arch_blocks: list[str] = []
    if arch_imgs:  # the README as it was when those PNGs were last rendered
        rendered_at = git("log", "-1", "--format=%H", "--", *(f"{ARCH_IMG_DIR}/{n}" for n in arch_imgs))
        if rendered_at:
            arch_blocks = mermaid_blocks(git("show", f"{rendered_at}:{ARCH_README}"))
    out: list[str] = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if DETAILS.match(line):  # find the matching </details>
            j, depth = i + 1, 1
            while j < len(lines) and depth:
                depth += bool(DETAILS.match(lines[j])) - bool(re.match(r"^\s*</details>\s*$", lines[j]))
                j += 1
            inner = lines[i + 1 : j - 1]
            summary = inner[0] if inner and "<summary>" in inner[0] else ""
            if "mermaid" in summary.lower():
                rep.notes.append(f"dropped collapsed block: {re.sub('<[^>]+>', '', summary).strip()}")
                lines[i:j] = []
            else:
                lines[i:j] = inner[1:] if summary else inner
                rep.notes.append("unwrapped a <details> block (Medium cannot collapse)")
            continue
        m = FENCE.match(line)
        if m:  # a fenced block: copy verbatim, unless it is mermaid
            lang, body, j = m.group(2), [], i + 1
            while j < len(lines) and not (FENCE.match(lines[j]) and not FENCE.match(lines[j]).group(2)):
                body.append(lines[j])
                j += 1
            if lang == "mermaid":
                src = normalise(body)
                if src in arch_blocks and arch_blocks.index(src) < len(arch_imgs):
                    img = arch_imgs[arch_blocks.index(src)]
                    out += ["", f"![Diagram: {img[3:-4].replace('-', ' ')}](/{ARCH_IMG_DIR}/{img})", ""]
                    rep.notes.append(f"mermaid block -> {ARCH_IMG_DIR}/{img}")
                else:
                    out += ["", f"> **Diagram not included here.** It is drawn in Mermaid on the GitHub page: [{canonical_url}]({canonical_url})", ""]
                    rep.notes.append("mermaid block with no matching PNG: dropped, note left in the text")
            else:
                out += [line, *body, lines[j] if j < len(lines) else ""]
            i = j + 1
            continue
        if line.lstrip().startswith("|") and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1]):
            header = cells(line)
            j = i + 2
            bullets = []
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                row = cells(lines[j])
                first, rest = row[0], row[1:]
                parts = [f"{h}: {c}" if h else c for h, c in zip(header[1:], rest) if c]
                bullets.append(f"- **{first}**" + (" — " + "; ".join(parts) if parts else ""))
                j += 1
            out += ["", *bullets, ""]
            rep.notes.append(f"table ({len(bullets)} rows) -> bullet list")
            i = j
            continue
        out.append(line)
        i += 1
    return "\n".join(out) + "\n"


def cells(row: str) -> list[str]:
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [c.strip() for c in row.split("|")]


def rewrite_urls(body: str, src_dir: str, sha: str, canonical_url: str, rep: Report) -> str:
    def resolve(target: str) -> str:
        if target.startswith("/"):
            return posixpath.normpath(target.lstrip("/"))
        return posixpath.normpath(posixpath.join(src_dir, target))

    def sub(m: re.Match) -> str:
        attr, url = m.group(1), html.unescape(m.group(2))
        if re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):  # http(s):, mailto:, ...
            return m.group(0)
        if url.startswith("#"):
            new = canonical_url + url
            rep.notes.append(f"in-page link {url} -> GitHub page (Medium has no anchors)")
            return f'{attr}="{html.escape(new, quote=True)}"'
        path, _, frag = url.partition("#")
        repo_path = resolve(path)
        if attr == "src":
            if repo_path.endswith(".svg"):  # Medium does not accept SVG
                png = repo_path[: -len(".svg")] + "@2x.png"
                rep.notes.append(f"SVG {repo_path} -> {png}")
                repo_path = png
            if not exists_in(sha, repo_path):
                rep.errors.append(f"image not in main@{sha[:7]}: {repo_path} (merge it first; images are pinned)")
            new = f"{RAW}{sha}/{repo_path}"
        else:
            kind = kind_in("origin/main", repo_path)
            if kind is None:
                rep.errors.append(f"link target not on main: {repo_path}")
            new = (TREE if kind == "tree" else BLOB) + repo_path + (f"#{frag}" if frag else "")
        return f'{attr}="{html.escape(new, quote=True)}"'

    return re.sub(r'\b(href|src)="([^"]*)"', sub, body)


def paste_risks(body: str) -> list[str]:
    """Constructs in the built HTML that Medium's editor is known to flatten or drop."""
    risks = []
    if re.search(r"<h[3-6][ >]", body):
        risks.append("headings below level 2 (Medium has two heading sizes; H3+ may flatten)")
    if re.search(r"<(ul|ol)>(?:(?!</\1>).)*<(ul|ol)>", body, re.S):
        risks.append("nested lists (Medium has one list level)")
    if re.search(r'src="[^"]*\.svg"', body):
        risks.append("an SVG image survived conversion (Medium does not accept SVG)")
    if "<table" in body:
        risks.append("a table survived conversion")
    n_img = len(re.findall(r"<img ", body))
    if n_img:
        risks.append(f"{n_img} image(s): check each one arrives; if not, upload the PNG by hand")
    if "<pre>" in body:
        risks.append("code blocks: check language-less monospace survives")
    return risks


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: medium_build.py <page>")
    page = sys.argv[1]
    src = find_source(page)
    meta, text = split_front_matter(src.read_text())
    canonical_path = meta.get("canonical", src.as_posix())
    canonical_url = BLOB + canonical_path
    sha = git("rev-parse", "origin/main")
    rep = Report()
    if git("rev-parse", "main") != sha:
        rep.notes.append("local main differs from origin/main; images are pinned to origin/main")
    if not exists_in("origin/main", canonical_path):
        rep.errors.append(f"canonical page not on main yet: {canonical_path}")

    md_text = convert_blocks(text, canonical_url, rep)
    body = markdown.markdown(md_text, extensions=["fenced_code", "sane_lists"], output_format="html")
    body = rewrite_urls(body, src.parent.as_posix(), sha, canonical_url, rep)

    title = meta.get("title") or (re.search(r"^# (.+)$", text, re.M) or [None, page])[1]
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>body{{max-width:44rem;margin:2rem auto;padding:0 1rem;font:18px/1.6 Georgia,serif}}img{{max-width:100%}}pre{{overflow:auto;background:#f4f4f4;padding:.75rem}}code{{font-size:.9em}}</style>
</head>
<body>
<p><em>Originally published on GitHub: <a href="{html.escape(canonical_url, quote=True)}">{html.escape(canonical_url)}</a></em></p>
{body}
<hr>
<p><em>Code, evidence and every chapter: <a href="{REPO_URL}">{REPO_URL}</a>. Independent lab on a local kind cluster; results are lab measurements.</em></p>
</body>
</html>
"""
    out = Path("build/medium") / f"{page}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc)

    print(f"medium: {src} -> {out}")
    print(f"  canonical: {canonical_url}")
    print(f"  images pinned to origin/main {sha}")
    for n in rep.notes:
        print(f"  note: {n}")
    for r in paste_risks(body):
        print(f"  paste check: {r}")
    for e in rep.errors:
        print(f"  ERROR: {e}")
    if rep.errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
