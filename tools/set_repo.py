"""Point Lumen at your GitHub repository (and, optionally, its website and AnkiWeb code). Run it after creating
the repository and before the build you share:

    python3 tools/set_repo.py OWNER/REPO
    python3 tools/set_repo.py OWNER/REPO --site https://lumen.example --ankiweb 1234567890
    python3 tools/set_repo.py OWNER/REPO --dry-run      (show what would change, change nothing)

It fills in:
  updater.py         GITHUB_REPO, so copies installed from a file find new releases
  manifest.json      homepage (Anki's View Add-on Page): your site, or the repository until you have one
  README.md, docs/   every YOUR-USERNAME/lumen link, the AnkiWeb code, the official site's address
  site/              if the website lives in this repository: its GitHub links and wrangler.toml's GITHUB_REPO

Running it again is safe: with the same arguments nothing changes, a new repository name replaces the old one
everywhere, and a run without --site keeps the site you gave before. At the end it lists any placeholder still
waiting for a value. docs/RELEASING.md is left as it is (its examples are instructions).
"""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_RE = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")
SITE_RE = re.compile(r"^https://[A-Za-z0-9.-]+(/[A-Za-z0-9._~/-]*)?$")
PLACE_REPO = "YOUR-USERNAME/lumen"
PLACE_SITE = "OFFICIAL-SITE-URL"
PLACE_CODE = "ANKIWEB-CODE"
TOP_TEXT = ["README.md", "CHANGELOG.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md"]
WALK = ["docs", "site"]
KEEP = {"docs/RELEASING.md"}
TEXT_SUFFIX = (".md", ".html", ".js", ".mjs", ".cjs", ".css", ".toml", ".txt", ".json")
SKIP_DIRS = {"node_modules", ".wrangler", ".git", "__pycache__", "assets", "media"}


def usage(msg: str = "") -> None:
    print((msg + "\n\n" if msg else "") + __doc__)
    sys.exit(1)


def parse(argv: list[str]) -> dict:
    opts = {"repo": "", "site": "", "code": "", "dry": False}
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--dry-run":
            opts["dry"] = True
        elif a in ("--site", "--ankiweb"):
            if not args:
                usage(f"{a} needs a value.")
            opts["site" if a == "--site" else "code"] = args.pop(0)
        elif a.startswith("-") or opts["repo"]:
            usage(f"Unexpected {a!r}.")
        else:
            opts["repo"] = a.strip().strip("/")
    r = opts["repo"]
    if r.startswith(("https://github.com/", "github.com/")):   # (a pasted address works too)
        r = r.split("github.com/", 1)[1]
        r = opts["repo"] = r[:-4] if r.endswith(".git") else r
    if not REPO_RE.match(r) or r.split("/")[1] in (".", ".."):
        usage("Give the repository as OWNER/REPO, for example jdoe/lumen.")
    if opts["code"] and not opts["code"].isdigit():
        usage("The AnkiWeb code is the number on your add-on's AnkiWeb page.")
    opts["site"] = opts["site"].rstrip("/")
    if opts["site"] and not SITE_RE.match(opts["site"]):
        usage("The site address must start with https://, for example https://lumen.example")
    return opts


def text_files(root: str) -> list[str]:
    out = [n for n in TOP_TEXT if os.path.isfile(os.path.join(root, n))]
    for top in WALK:
        for base, dirs, names in os.walk(os.path.join(root, top)):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for n in sorted(names):
                rel = os.path.relpath(os.path.join(base, n), root).replace(os.sep, "/")
                if n.endswith(TEXT_SUFFIX) and rel not in KEEP and not n.startswith("."):
                    out.append(rel)
    return out


def _read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as f:   # (line endings stay as they are)
        return f.read()


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def _swap(text: str, old: str, new: str) -> str:
    """Replace a repository or address only where it stands alone (alice/lumen, never alice/lumen-extras)."""
    if not old or old == new:
        return text
    return re.sub(r"(?<![A-Za-z0-9-])" + re.escape(old) + r"(?![A-Za-z0-9_-]|\.(?!git\b)[A-Za-z0-9])", lambda _m: new, text)


def main(argv: list[str], root: str = ROOT) -> dict:
    o = parse(argv)
    repo, site, code, dry = o["repo"], o["site"], o["code"], o["dry"]
    changes = {}   # relative path -> new text

    p = os.path.join(root, "updater.py")
    src = _read(p)
    m = re.search(r'^GITHUB_REPO = "([^"\r\n]*)"(?=\r?$)', src, re.M)   # (a Windows checkout ends it with \r\n)
    if not m:
        print("Couldn't find the GITHUB_REPO line in updater.py; nothing was changed.")
        sys.exit(1)
    old_repo = m.group(1).strip()
    new = src[:m.start()] + f'GITHUB_REPO = "{repo}"' + src[m.end():]
    if new != src:
        changes["updater.py"] = new

    p = os.path.join(root, "manifest.json")
    raw = _read(p)
    man = json.loads(raw)
    old_home = str(man.get("homepage") or "")
    old_site = old_home if old_home and not old_home.startswith("https://github.com/") else ""
    man["homepage"] = site or old_site or f"https://github.com/{repo}"
    new = json.dumps(man, indent=2, ensure_ascii=False) + "\n"
    if json.loads(raw) != man:
        changes["manifest.json"] = new

    for rel in text_files(root):
        s = _read(os.path.join(root, rel))
        t = s.replace(PLACE_REPO, repo)
        if old_repo and old_repo != PLACE_REPO:
            t = _swap(t, old_repo, repo)
        if site:
            t = _swap(t.replace(PLACE_SITE, site), old_site, site)
        if code:
            t = t.replace(PLACE_CODE, code)
        if t != s:
            changes[rel] = t

    for rel, text in changes.items():
        if not dry:
            _write(os.path.join(root, rel), text)
        print(("would update " if dry else "updated ") + rel)
    if not changes:
        print("Nothing to change: everything already points at " + repo + ".")

    left = []
    for rel in text_files(root):
        s = changes.get(rel) if rel in changes else _read(os.path.join(root, rel))
        for place, how in ((PLACE_SITE, "run again with --site https://... once the site is live, or remove those rows"),
                           (PLACE_CODE, "run again with --ankiweb CODE if Lumen goes on AnkiWeb, or remove that row"),
                           (PLACE_REPO, "")):
            lines = [str(i) for i, line in enumerate(s.splitlines(), 1) if place in line]
            if lines:
                left.append(f"  {place} in {rel} (line {', '.join(lines)})" + (f": {how}" if how else ""))
    if left:
        print("\nStill to fill in:\n" + "\n".join(left))
    print(f"\n{'Would point' if dry else 'Lumen now points'} at github.com/{repo}" + (f"; official site {site}" if site else "")
          + (f"; AnkiWeb code {code}" if code else "") + ".")
    if not dry:
        print(f"Next: commit and push what set_repo changed, then python3 tools/build.py, then publish a GitHub release tagged "
              f"v{man.get('human_version', '')} with dist/lumen.ankiaddon and its .sha256 attached (docs/RELEASING.md).")
    return changes


if __name__ == "__main__":
    main(sys.argv[1:])
