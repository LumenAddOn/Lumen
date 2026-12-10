<div align="center">

# Lumen for Anki

**Anki, with AI built in.**

Find anything, get answers and get things done in plain English, in a clean, refreshing interface. One add-on that does it all.

[**Get Lumen**](https://lumen-site.lucksiri9.workers.dev) · [Full guide](docs/GUIDE.md) · [What's new](CHANGELOG.md)

<img src="docs/assets/home.jpg" alt="Lumen's home screen over the Misty pines background: decks, today's goal, streak, retention and what's due" width="900">

</div>

Lumen puts AI right inside Anki. Ask in plain English to find and open any card, deck or tag, get around Anki, and get things done: build decks, move and tag cards, unsuspend a list of question IDs, or ask "what am I weak at?". Have a question about a card? **Explain** opens ChatGPT, Claude, Google or OpenEvidence right beside it, signed in with your own account, so you can search up the answer without leaving Anki.

It also gives every screen a clean, refreshing redesign, and packs in what usually takes a pile of add-ons: study games like Clozle, Party mode for your class, a phone remote, a Schedule window (postpone, catch up or cram for an exam), Focus, insights and a heatmap, a study timer, a progress bar, a high-yield badge and update checks. One add-on that does it all.

## Download

| | |
|---|---|
| **Download** | From the [**Lumen website**](https://lumen-site.lucksiri9.workers.dev), or [**lumen.ankiaddon**](https://github.com/LumenAddOn/lumen/releases/latest) on the release page (the same file) |
| **From source** | Lumen is open source (MIT): build it yourself with `python3 tools/build.py` |
| **Needs** | Anki **23.10.1 or newer**, the standard download from apps.ankiweb.net (tested on 23.10.1 and 26.09.4), on Windows, macOS or Linux. Anki's older Qt5 download isn't supported: Lumen shows a note and stays off. Cram needs 23.12 or newer |

### Install in three steps

1. Get **`lumen.ankiaddon`** from the [Lumen website](https://lumen-site.lucksiri9.workers.dev) or the [release page](https://github.com/LumenAddOn/lumen/releases/latest).
2. Double-click it, or in Anki choose *Tools → Add-ons → Install from file…* and pick it.
3. Restart Anki. The welcome tour asks five quick things (how your assistant looks, a theme, AI if you want it, your Explain sites, your name), then your assistant shows you around, if you'd like.

Already have 1.0.0? Quit Anki first, then double-click the new file: Anki installs it before the old version starts (on Windows, installing while 1.0.0 runs can fail). Your settings and keys stay. From 1.1.0 on, Lumen checks its release page for a new version every Saturday and **asks before installing anything**. If Profile → Updates says "Installed from a file", install each newer file the same way.

## What you get

### AI built into Anki

- **Ask Anki in plain English.** Your study assistant finds and opens any card, deck or tag, takes you to any screen, and gets things done for you: "unsuspend UWorld 957 1043", "push my overdue cardio stuff to next week", "make a filtered deck of my leeches", "what am I weak at this week?". Everyday requests work with no AI service at all. Every change asks first, and Ctrl+Z undoes it.
- **Search up answers without leaving Anki.** **Explain** opens ChatGPT, Claude, Google or OpenEvidence beside your card, with the question already written. Select a few words on a card and right-click to explain just those. Ask your assistant a knowledge question and it sends it there too. These are the real websites with your own account, so no API key is needed.
- **⌘K / Ctrl+K finds anything instantly**, even with no AI: decks, tags, cards and actions as you type, or press Tab to ask your assistant right there.
- **Use Anki from Claude and other AI apps.** Claude's desktop app, Claude Code, and any AI app on your computer that can run commands or make web requests (like Cursor) can use your Anki through Lumen. Turn on **Connect AI apps** in Profile, then press **Add to Claude** (Claude asks to install Lumen; press Install), copy the one-line command for Claude Code, or copy the message for any other app. It can find your cards, check your stats and weak spots, and (if you allow it) build decks, tag and unsuspend. Lumen asks in Anki before each change, and Ctrl+Z undoes it.

### A clean, refreshing interface, and everything in one add-on

<table>
<tr>
<td width="50%"><img src="docs/assets/search.jpg" alt="The Ctrl+K search bar"><br><b>Find anything.</b> Decks, tags, cards and actions as you type, or ask your assistant to find it, open it or change it for you.</td>
<td width="50%"><img src="docs/assets/study.jpg" alt="The study page for a deck"><br><b>A clean study page.</b> Every deck opens to a simple page with what's due and about how long it will take. Press Space to start.</td>
</tr>
<tr>
<td><img src="docs/assets/tour-look.jpg" alt="Picking a theme in the welcome tour"><br><b>Every screen redesigned.</b> Misty pines, seven themes or your own photo, with frosted glass throughout. Lumen matches its colours and keeps text readable.</td>
<td><img src="docs/assets/review.jpg" alt="Reviewing a card with a small progress bar at the bottom"><br><b>Focused reviews.</b> A small progress bar (blue new, red learning, green reviews), a high-yield badge read from your tags (AnKing's or your own), and cards that follow your theme.</td>
</tr>
<tr>
<td><img src="docs/assets/tutorial.jpg" alt="The study assistant showing the home screen with a spotlight"><br><b>Your study assistant shows you around.</b> A one-minute spotlight tour of search, Explain, Remote and Focus, your decks, Games and Party mode. Pick one of eleven looks for your assistant and give it a name.</td>
<td><img src="docs/assets/take-a-break.jpg" alt="The Schedule window with a before and after forecast" height="260"><br><b>Schedule.</b> Going away? Postpone your reviews. Behind? Catch up over a few days, most urgent first. Exam coming? Cram the decks you choose more often (Cram is new and still in development), and your schedule stays as it is until the exam is over. One undo restores everything.</td>
</tr>
</table>

- **A home screen for your day.** Your goal ring, streak, retention (today, 7 or 30 days), what's due tomorrow, a heatmap and a study timer.
- **Study games.** Finish a deck and play Clozle (guess the missing word from your own cards, letter by letter), Glide, Match, Snake or Breakout, any time from **Games** on the home screen. Plus study moments and a session summary.
- **Focus.** One click on **Focus** in the top bar and your assistant goes quiet: no chatter, no games when you finish a deck, and a softer background.
- **Party mode.** Study games with your class: Anki shows the game on the big screen and everyone plays on their own phone's browser. Pick a **Quiz**, a **Clozle race**, a **Match race**, an **Arcade battle** or a **Snake arena**, with points for being right and quick, **Contest my answer** votes and a podium at the end. Same Wi-Fi only, no app or account, and nobody's cards or schedule change. Start it with **Start a party** in Games, *Tools → Lumen → Party mode…* or ⌘K.
- **Phone remote.** Scan a QR code and your phone's browser becomes a remote: swipe the card to answer, or use big Again, Hard, Good and Easy buttons. Same Wi-Fi only: no app, no account, nothing leaves your network. Off until you turn it on with the **Remote** button at the top left.
- **Review with a remote.** Bluetooth remotes (like the Anki remotes sold online), clickers and page turners, game controllers and the mouse wheel. Set one up in the **Physical remote** window (the **Remote** button at the top left): press each button once. Off until you turn it on, and your keyboard keeps working as before.

Lumen replaces a pile of separate add-ons with one, and checks for its own updates.

### Two kinds of AI help (both optional)

- **Your assistant works in Anki for you.** It finds, opens and changes things in your collection in plain English, and answers questions about your progress. Everyday requests need no AI; for anything else it works with free services (Groq, Gemini, OpenRouter), your ChatGPT plan, an API key, or a model that runs on your own computer (Ollama, LM Studio).
- **Explain answers your questions about a card.** It opens Google, ChatGPT, Claude or OpenEvidence beside your cards, using the real websites and your own account. No API key needed.

Everything else in Lumen, including ⌘K search, works with no AI at all.

## Privacy

- **Keys and sign-ins stay on your computer**, in a private, owner-only file (encrypted for your account on Windows). They are never in Anki's add-on settings, never synced, and never sent anywhere except the service they belong to.
- **Your assistant only sends what a request needs** (what you typed, the card or deck names involved) to the one service you chose, and nothing at all without one. Free services may learn from what you send, so leave out patient details.
- **Only you confirm changes.** In the main window a change goes ahead only after your own click on **Do it** or your own typed "yes", so a script in a shared deck's card can't confirm one for you.
- **The phone remote is off until you turn it on**, works only on your own Wi-Fi for phones that scanned its code, turns itself off when you stop using it, and has no analytics.
- **Party mode only runs while its window is open**, and only on your own Wi-Fi. Players' nicknames and answers stay on your network and are forgotten when the party ends, phones only ever get the current question, and it has no analytics.
- **Connect AI apps is off until you turn it on.** It only works on your own computer, needs the key in the message or command you give an app (Make New Key stops everyone who has it; Claude's extension uses a token Lumen makes fresh each start, in a file only you can read), and an app you connect sees only what it asks for (card text, tags, deck names and stats), which it sends to its own AI service.
- **Update checks send nothing about you.** Lumen downloads an update only after you press **Update**, and only if it's a genuine Lumen package newer than yours.

More in the [full guide](docs/GUIDE.md#privacy).

## Frequently asked

<details><summary><b>Does it change my cards or scheduling?</b></summary>

No. Lumen only changes how Anki looks. Your assistant and the Schedule window change cards only when you ask and confirm, and Ctrl+Z undoes them. Cram never changes your schedule while you cram; the day after your exam it can let FSRS learn from what you knew, which you can undo until Anki syncs. Your collection syncs to AnkiWeb and your phone as usual.
</details>

<details><summary><b>Will it slow Anki down?</b></summary>

Lumen is built to be fast and light: your assistant rests when you're idle, glass effects only appear where they're seen, and big decks load lazily. Turn on **Focus** to keep your assistant quiet and still. Turn off the startup animation in Customize, or hide your assistant in Profile, if you like it even simpler.
</details>

<details><summary><b>Can I go back to Anki's normal look?</b></summary>

Yes. *Tools → Lumen → Look* has **Anki's own look, with Lumen's tools**: Anki's screens exactly as Anki draws them, and you keep ⌘K, your assistant, Explain, Remote and Focus. **Anki's own look only** leaves Anki's screens as Anki has them. Removing Lumen in *Tools → Add-ons* puts everything back.
</details>

<details><summary><b>Can I use my Claude Pro or Max plan?</b></summary>

Not to run your assistant inside Anki: Anthropic only lets apps use Claude through a developer key, which is the **Claude (Anthropic)** option in Profile. But Claude's desktop app can use Anki through Lumen: turn on **Connect AI apps** in Profile and press **Add to Claude**. See [Connect AI apps](docs/GUIDE.md#connect-ai-apps-claude-and-others).
</details>

<details><summary><b>Do I need to pay for anything?</b></summary>

No. Lumen is free. AI is optional: free services work, and Explain uses your own free or paid ChatGPT, Claude or Google account (OpenEvidence is free for verified healthcare professionals).
</details>

## For developers

The repository is the add-on itself: the files at the top level are what Anki loads.

```
__init__.py, *.py   the add-on (Python, PyQt6)
web/                pages, styles and scripts shown inside Anki
config.json/.md     default settings and their documentation
docs/               the full guide and screenshots
tools/              build and release helpers
tests/              unit tests that run without Anki
```

**Try it from source:** link this folder into Anki's add-ons folder as `lumen` (on macOS or Linux: `ln -s "$PWD" ~/.local/share/Anki2/addons21/lumen`; on Windows: `mklink /J`). Lumen never updates a linked folder.

**Build the package:**

```bash
python3 tools/build.py
```

It writes `dist/lumen.ankiaddon` and its `.sha256`, and refuses to build if anything private would ship (settings, keys, test state), a file Lumen needs is missing, or the code wouldn't run on Python 3.9. `python3 tools/build.py --check` runs every check and writes nothing.

**Release:** the first time, point Lumen at the repository with `python3 tools/set_repo.py OWNER/REPO` before you build (copies built without it can't check for updates). Then raise `human_version` in `manifest.json` and publish a GitHub release tagged with the same version (for example `v1.1.1`). The release workflow builds the package and attaches it, and every installed copy offers the update on its next Saturday check. See [docs/RELEASING.md](docs/RELEASING.md).

**Tests:**

```bash
python3 tests/run.py
```

## Credits and license

Made with care for students who live in Anki.

- Released under the [MIT License](LICENSE). Lumen bundles no third-party code; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for what it uses from Anki at runtime, image credits and trademarks.
- Misty pines background photo by Kyle Glenn on [Unsplash](https://unsplash.com/photos/green-leafed-pine-trees-SrASYZZpyjw), used under the [Unsplash License](https://unsplash.com/license).
- *Postpone* (now the Postpone tab of the Schedule window) was inspired by Arthur Milchior's "Postpone card's review" add-on; Lumen's version is an independent implementation.
- *Remote* took ideas from Contanki, Review Hotmouse, AnJoy and others, the *Phone remote* from Ankimote, Anki Clicker and Notosaurus, and *Party mode* from classroom quiz games such as Kahoot!, Quizizz and Blooket and from Jackbox Games' phone party games. Lumen shares no code with any of them; see the [guide's Credits](docs/GUIDE.md#credits).
- Lumen is an independent project, not affiliated with or endorsed by Anki, AnkiWeb, or any AI provider or study resource it mentions. Their names belong to their owners.
