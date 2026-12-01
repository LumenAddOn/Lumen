"""tools/set_repo.py: fills in the repository everywhere, is safe to run again, and never touches what it shouldn't.
Runs against a copy in a temporary folder, never the real tree."""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("lumen_set_repo", os.path.join(ROOT, "tools", "set_repo.py"))
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)

count = fails = 0


def check(name, got, want=True):
    global count, fails
    count += 1
    if got != want:
        fails += 1
        print("FAIL", name, "got", repr(got)[:400], "want", repr(want)[:200])


def run(argv, root):
    out = io.StringIO()
    code, res = 0, None
    with contextlib.redirect_stdout(out):
        try:
            res = sr.main(argv, root)
        except SystemExit as e:
            code = e.code
    return code, res, out.getvalue()


def read(root, rel, mode="r"):
    with open(os.path.join(root, rel), mode, **({} if "b" in mode else {"encoding": "utf-8", "newline": ""})) as f:
        return f.read()


def write(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def stamp(root):
    return {os.path.relpath(os.path.join(d, n), root): os.stat(os.path.join(d, n)).st_mtime_ns
            for d, _s, ns in os.walk(root) for n in ns}


tmp = tempfile.mkdtemp(prefix="lumen-setrepo-")
root = os.path.join(tmp, "lumen")
os.makedirs(root)
with open(os.path.join(ROOT, "updater.py"), encoding="utf-8") as f:
    real_updater = f.read()
with open(os.path.join(ROOT, "manifest.json"), encoding="utf-8") as f:
    real_manifest = json.load(f)
check("the real updater.py has the line set_repo fills in", 'GITHUB_REPO = "' in real_updater)


def fresh(root):
    """updater.py and manifest.json as they are before set_repo ever ran, whatever the real tree says: once the
    student has run it (RELEASING step 2), the real ones name a repository and a homepage, and CI must still pass."""
    write(root, "updater.py", re.sub(r'(?m)^GITHUB_REPO = ".*"$', 'GITHUB_REPO = ""', real_updater))
    m = dict(real_manifest)
    m.pop("homepage", None)
    write(root, "manifest.json", json.dumps(m, indent=2, ensure_ascii=False) + "\n")


fresh(root)
blank_updater = read(root, "updater.py")
README = ("[**Get Lumen**](OFFICIAL-SITE-URL) · guide\r\n| **AnkiWeb** | code **`ANKIWEB-CODE`** |\r\n"
          "Issues: https://github.com/YOUR-USERNAME/lumen/issues\r\nNot ours: jdoe/lumen-extras and xjdoe/lumen\r\n")
write(root, "README.md", README)
write(root, "docs/GUIDE.md", "Report it at https://github.com/YOUR-USERNAME/lumen/issues.\n")
RELEASING = "python3 tools/set_repo.py YOUR-USERNAME/lumen --ankiweb ANKIWEB-CODE\n(`OFFICIAL-SITE-URL`)\n"
write(root, "docs/RELEASING.md", RELEASING)
write(root, "site/wrangler.toml", 'GITHUB_REPO = "YOUR-USERNAME/lumen"\n')
write(root, "site/public/js/site.js", 'const REPO = "YOUR-USERNAME/lumen";\n')
write(root, "site/functions/_lib/config.js", 'const repo = env.GITHUB_REPO || "YOUR-USERNAME/lumen";\n')
write(root, "site/public/index.html", '<a href="https://github.com/YOUR-USERNAME/lumen.git">clone</a> <a href="OFFICIAL-SITE-URL/thanks">x</a>\n')
write(root, "site/node_modules/pkg/index.js", "// YOUR-USERNAME/lumen\n")
write(root, "site/public/assets/pic.jpg", b"\xff\xd8YOUR-USERNAME/lumen")
write(root, "meta.json", '{"config": {"secret": 1}}')
untouched = {r: read(root, r, "rb") for r in ("site/node_modules/pkg/index.js", "site/public/assets/pic.jpg", "meta.json", "docs/RELEASING.md")}
man0 = json.loads(read(root, "manifest.json"))

# ------------------------------------------------------------------ arguments
for argv, why in (([], "no repository"), (["jdoe"], "no slash"), (["jdoe/.."], "dot-dot name"), (["a/b/c"], "too many parts"),
                  (["jdoe/lumen", "--ankiweb", "abc"], "AnkiWeb code not a number"), (["jdoe/lumen", "--site", "http://x.example"], "not https"),
                  (["jdoe/lumen", "--site"], "--site without a value"), (["jdoe/lumen", "--bogus"], "unknown flag"),
                  (["jdoe/lumen", "other/lumen"], "two repositories")):
    before = stamp(root)
    code, _res, out = run(argv, root)
    check(f"refused: {why}", code, 1)
    check(f"refused, nothing written: {why}", stamp(root), before)

# ------------------------------------------------------------------ dry run
before = stamp(root)
code, res, out = run(["jdoe/lumen", "--dry-run"], root)
check("dry run: exit 0", code, 0)
check("dry run: nothing written", stamp(root), before)
check("dry run: says what it would do", "would update updater.py" in out and "would update site/public/js/site.js" in out)

# ------------------------------------------------------------------ first run
code, res, out = run(["jdoe/lumen"], root)
check("run: exit 0", code, 0)
check("run: updater.py", 'GITHUB_REPO = "jdoe/lumen"' in read(root, "updater.py"))
check("run: only that line of updater.py changed",
      [a for a, b in zip(read(root, "updater.py").splitlines(), blank_updater.splitlines()) if a != b], ['GITHUB_REPO = "jdoe/lumen"'])
man = json.loads(read(root, "manifest.json"))
check("run: manifest homepage", man.get("homepage"), "https://github.com/jdoe/lumen")
check("run: the rest of manifest.json", {k: v for k, v in man.items() if k != "homepage"}, man0)
check("run: manifest.json format", read(root, "manifest.json"), json.dumps(man, indent=2, ensure_ascii=False) + "\n")
check("run: README link", "https://github.com/jdoe/lumen/issues\r\n" in read(root, "README.md"))
check("run: README keeps its line endings", read(root, "README.md").count("\r\n"), 4)
check("run: docs/GUIDE.md", "https://github.com/jdoe/lumen/issues." in read(root, "docs/GUIDE.md"))
check("run: wrangler.toml", read(root, "site/wrangler.toml"), 'GITHUB_REPO = "jdoe/lumen"\n')
check("run: the website's script", 'const REPO = "jdoe/lumen";' in read(root, "site/public/js/site.js"))
check("run: the website's functions", '"jdoe/lumen"' in read(root, "site/functions/_lib/config.js"))
check("run: RELEASING, node_modules, images and meta.json untouched", {r: read(root, r, "rb") for r in untouched}, untouched)
check("run: reports the placeholders still waiting", "OFFICIAL-SITE-URL in README.md (line 1)" in out and "ANKIWEB-CODE in README.md (line 2)" in out)
check("run: the next step names the release tag", "tagged v" + man0["human_version"] in out)
check("run: the next step commits and pushes before the build and the release (RELEASING step 3)",
      "Next: commit and push what set_repo changed, then python3 tools/build.py, then publish" in out)

# ------------------------------------------------------------------ again: nothing changes
before = stamp(root)
code, res, out = run(["jdoe/lumen"], root)
check("again: exit 0", code, 0)
check("again: no changes", res, {})
check("again: no file rewritten", stamp(root), before)
check("again: says so", "Nothing to change" in out)
code, res, out = run(["https://github.com/jdoe/lumen.git"], root)
check("a pasted address is the same repository", (code, res), (0, {}))

# ------------------------------------------------------------------ the site, then a run without --site keeps it
code, res, out = run(["jdoe/lumen", "--site", "https://lumen.example/"], root)
check("site: homepage", json.loads(read(root, "manifest.json"))["homepage"], "https://lumen.example")
check("site: README", read(root, "README.md").startswith("[**Get Lumen**](https://lumen.example) "))
check("site: index.html", '<a href="https://lumen.example/thanks">' in read(root, "site/public/index.html"))
check("site: no site placeholder left", "OFFICIAL-SITE-URL in README.md" in out, False)
code, res, out = run(["jdoe/lumen", "--ankiweb", "1234567890"], root)
check("code: README", "**`1234567890`**" in read(root, "README.md"))
check("code: the site homepage is kept", json.loads(read(root, "manifest.json"))["homepage"], "https://lumen.example")
check("code: nothing left to fill in", "Still to fill in" in out, False)
code, res, out = run(["jdoe/lumen", "--site", "https://study.example"], root)
check("a new site replaces the old one", "https://study.example/thanks" in read(root, "site/public/index.html")
      and "lumen.example" not in read(root, "README.md"))

# ------------------------------------------------------------------ a new repository name replaces the old one
code, res, out = run(["jdoe/lumen-anki"], root)
r = read(root, "README.md")
check("rename: updater.py", 'GITHUB_REPO = "jdoe/lumen-anki"' in read(root, "updater.py"))
check("rename: README", "https://github.com/jdoe/lumen-anki/issues" in r)
check("rename: someone else's repository is left alone", "Not ours: jdoe/lumen-extras and xjdoe/lumen\r\n" in r)
check("rename: a .git address", "github.com/jdoe/lumen-anki.git" in read(root, "site/public/index.html"))
check("rename: the site homepage stays", json.loads(read(root, "manifest.json"))["homepage"], "https://study.example")
check("rename: wrangler.toml", read(root, "site/wrangler.toml"), 'GITHUB_REPO = "jdoe/lumen-anki"\n')
check("rename: RELEASING, node_modules, images and meta.json still untouched", {r: read(root, r, "rb") for r in untouched}, untouched)

# ------------------------------------------------------------------ a Windows checkout (Git's core.autocrlf: every line ends \r\n)
crlf = os.path.join(tmp, "crlf")
fresh(crlf)
write(crlf, "updater.py", blank_updater.replace("\n", "\r\n"))
code, res, out = run(["jdoe/lumen"], crlf)
check("CRLF: updater.py's line is found", (code, "Couldn't find" in out), (0, False))
check("CRLF: only that line changed, its line ending kept", read(crlf, "updater.py"),
      blank_updater.replace('GITHUB_REPO = ""', 'GITHUB_REPO = "jdoe/lumen"').replace("\n", "\r\n"))
code, res, out = run(["jdoe/lumen-anki"], crlf)
check("CRLF: and renamed again", 'GITHUB_REPO = "jdoe/lumen-anki"\r\n' in read(crlf, "updater.py") and read(crlf, "updater.py").count("\n") == read(crlf, "updater.py").count("\r\n"))

# ------------------------------------------------------------------ this test, in a tree where set_repo already ran
# (RELEASING: set_repo, commit, publish; then CI and the Release workflow run the tests on that tree)
if not os.environ.get("LUMEN_SET_REPO_NESTED"):
    import subprocess

    for argv in (["JaneDoe/lumen"], ["JaneDoe/lumen", "--site", "https://lumen-study.example"]):
        done = os.path.join(tmp, "after-" + str(len(argv)))
        for rel in ("tools/set_repo.py", "tests/test_set_repo.py"):
            write(done, rel, read(ROOT, rel, "rb"))
        fresh(done)
        code, _res, _out = run(argv, done)
        r = subprocess.run([sys.executable, os.path.join(done, "tests", "test_set_repo.py")], capture_output=True, text=True,
                           timeout=120, env=dict(os.environ, LUMEN_SET_REPO_NESTED="1"))
        check(f"still passes after set_repo {' '.join(argv)}", (code, r.returncode, r.stdout[-600:]),
              (0, 0, r.stdout[-600:] if r.returncode == 0 else ""))

shutil.rmtree(tmp, ignore_errors=True)
print(f"{count - fails}/{count} passed")
sys.exit(1 if fails else 0)
