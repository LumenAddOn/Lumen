# Releasing Lumen

## Before you share with your class

Lumen finds new versions on its GitHub release page, and that address is built into every copy. A copy built before it is set can never check: everyone who has it would have to install each fix by hand. So, before you hand out a file:

1. **Create the repository** on GitHub: *New repository*, a name such as `lumen`, **Public** (Lumen can't see the releases of a private repository). Push this folder to it:
   `git init`, `git add .`, `git commit -m "Lumen 1.1.0"`, `git branch -M main`,
   `git remote add origin https://github.com/OWNER/REPO.git`, `git push -u origin main`.
   (`.gitignore` already leaves out your own settings, `user_files/` and `dist/`.)
2. **Point Lumen at it:** `python3 tools/set_repo.py OWNER/REPO`, with your GitHub name and the repository's name. It fills in updater.py, the homepage in manifest.json, and the links in README.md, docs/ and site/. Running it again is safe. It ends with any placeholder still left: fill it in with `--site https://YOUR-SITE` (once the site is live) or `--ankiweb CODE` (only with an AnkiWeb listing), or delete that row.
3. **Commit and push** what set_repo changed.
4. **Build:** `python3 tools/build.py`. It checks everything first (no keys or settings, every file Lumen needs, no em or en dashes, pyflakes, Python 3.9). It must not show the "can't find updates" warning any more.
5. **Publish a release:** *Releases → Draft a new release*. Tag `v1.1.0` (manifest.json's `human_version` with a `v`), title `Lumen 1.1.0`, the 1.1.0 part of CHANGELOG.md as the notes, and attach `dist/lumen.ankiaddon` and `dist/lumen.ankiaddon.sha256`. Choose **Publish release**: Lumen ignores drafts and pre-releases. The *Release* workflow then builds the same package from the tag and attaches it again; it stops if updater.py names a different repository.
6. **Share** that `lumen.ankiaddon` (by email, the course page or a shared drive; share only `dist/lumen.ankiaddon`, never other files in `dist/`). Tell classmates:
   - They need Anki 23.10.1 or newer (Help → About), the standard download from apps.ankiweb.net, not the Qt5 one.
   - New to Lumen: double-click the file (or *Tools → Add-ons → Install from file…*) and restart Anki.
   - Already on 1.0.0: quit Anki first, then double-click the file: Anki installs it before any add-on starts. Installing into a running 1.0.0 can fail on Windows (early 1.0.0 copies keep their sign-in files open inside Lumen's folder); the fallback is starting Anki with Shift held (add-ons off), then *Tools → Add-ons → Install from file…* (the full guide's *Troubleshooting* has this too). Their settings and keys stay. 1.0.0 can't check on its own, so this one install is by hand. From 1.1.0 on, Lumen checks the release page every Saturday and asks before installing.

## Releasing a new version

1. **Raise the version** in `manifest.json` (`human_version`, for example `1.1.0` → `1.1.1`) and add a section to `CHANGELOG.md`.
2. **Commit and push.** The *Check* workflow runs the tests and builds the package on every push.
3. **Publish a release** on GitHub (*Releases → Draft a new release*):
   - **Tag:** the same version with a `v`, for example `v1.1.1`.
   - **Title:** `Lumen 1.1.1`.
   - **Notes:** what's new, in plain words, most important first. Lumen shows these notes in its update window.
4. The *Release* workflow builds `lumen.ankiaddon` and `lumen.ankiaddon.sha256` and attaches them to the release. It stops if the tag and `manifest.json` disagree, or if updater.py names a different repository.
5. **AnkiWeb (optional):** upload the same `lumen.ankiaddon` on your add-on's AnkiWeb page. Copies installed from AnkiWeb update through AnkiWeb.

Within a week (on Saturday, or the next time Anki is open), every installed copy asks whether to update. Nothing installs on its own.

## First time only

Run this once after creating the repository (see *Before you share with your class*), with your GitHub name and the repository's name. Add `--site https://YOUR-SITE` once the site is live (running it again is safe), and `--ankiweb CODE` only with an AnkiWeb listing.

```bash
python3 tools/set_repo.py OWNER/REPO
```

Then, if you want the official website, set it up by following [`site/README.md`](../site/README.md): in free mode it is just Cloudflare Pages connected to the repository. Donations (a D1 database, Every.org, promo codes) are optional and can be turned on later.

**The repository's About box** (the ⚙ next to *About* on the repo page):
- **Description** (GitHub allows 350 characters; this is 339): Anki, with AI built in. Ask in plain English to find any card, deck or tag and get things done. Explain opens ChatGPT, Claude, Google or OpenEvidence beside your card. A clean redesign, study games like Clozle, Party mode for your class, a phone remote and a Schedule window to postpone, catch up or cram. Free; keys stay on your computer.
- **Website:** your official site's address (the one you gave `--site`), once it's live.
- **Topics:** `anki` `anki-addon` `flashcards` `spaced-repetition` `medical-education` `study-tools` `anking` `ai-assistant` `study-games` `quiz` `multiplayer` `productivity` `python`

## Building by hand

```bash
python3 tools/build.py            # build dist/lumen.ankiaddon and its .sha256
python3 tools/build.py --check    # run every check, write nothing
```

It refuses to build if your settings, keys or test files would be included, a file Lumen needs is missing, a packaged file has an em or en dash, pyflakes finds a problem, or the code needs a Python newer than 3.9. It replaces only `dist/lumen.ankiaddon` and its `.sha256` (the old pair is removed first, so a refused build leaves nothing stale) and names any other package lying in `dist/` without touching it. Until set_repo has run it warns that the copy can't find updates. `--check` also says when the package already in `dist/` is older than your files, so you never share a stale one.
