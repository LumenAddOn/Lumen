# Lumen for Anki: the full guide

Anki, with AI built in. Ask in plain English to find and open any card, deck or tag, get around Anki, and get things done. Search up answers to your questions right beside your cards with Explain. Every screen gets a clean, refreshing redesign, and one add-on brings study games like Clozle, Party mode for your class, a phone remote, a Schedule window for trips, backlogs and exams, insights, a study timer and more.

Needs **Anki 23.10.1 or newer** (Cram needs 23.12 or newer). Tested on Anki 23.10.1 and 26.09.4.

## Contents

1. [Quick start (5 minutes)](#quick-start-5-minutes) and [keyboard shortcuts](#keyboard-shortcuts)
2. [Install and first launch](#install-and-first-launch)
3. [Find your way around](#find-your-way-around)
4. [The home screen](#the-home-screen)
5. [Studying](#studying), including [Focus](#focus) and the [study timer](#study-timer)
6. [Explain](#explain)
7. [Your study assistant](#your-study-assistant)
8. [Schedule](#schedule): Postpone, Catch up and Cram
9. [Games and Party mode](#games-and-party-mode)
10. [Remotes](#remotes): [Phone remote](#phone-remote) and [Physical remote](#physical-remote)
11. [Connect AI apps (Claude and others)](#connect-ai-apps-claude-and-others)
12. [Make it yours](#make-it-yours)
13. [Settings reference](#settings-reference)
14. [Privacy](#privacy)
15. [Troubleshooting](#troubleshooting)
16. [Credits](#credits)

## Quick start (5 minutes)

1. Double-click **`lumen.ankiaddon`** and restart Anki.
2. Follow the [welcome tour](#the-welcome-tour): five quick choices, and you can skip any of them.
3. Press **⌘K** (Mac) or **Ctrl+K** and type a deck's name. Press Enter to open it.
4. While reviewing, press **Explain** in the top bar to ask about the card.
5. Finish a deck and play a game, or press **Games** on the home screen, then **Start a party** to play with friends.

## Keyboard shortcuts

| Keys | What they do |
| --- | --- |
| ⌘K / Ctrl+K | Find anything, or ask your assistant |
| Ctrl+Shift+L (⇧⌘L on a Mac) | Explain; with words selected, explain them |
| Space | Start studying, show the answer |
| 1 to 4 | Again, Hard, Good, Easy |
| Ctrl+Z (⌘Z) | Undo, including your assistant's and Schedule's changes |
| Alt+↑ / Alt+↓ (⌥↑ / ⌥↓) | Move a deck in Custom order |
| Esc | Close Explain (in its header), skip a celebration |
| F | Full screen in the Party window |

## Install and first launch

### What you need

- **Anki 23.10.1 or newer**, the standard download from apps.ankiweb.net (Help → About shows your version). Anki's older Qt5 download isn't supported: Lumen shows a note and stays off.
- Cram needs Anki 23.12 or newer. Letting FSRS learn from your cram practice needs Anki 25.07 or newer, with FSRS turned on.
- Windows, macOS or Linux. Lumen is tested on Anki 23.10.1 and 26.09.4.

### Install

1. Double-click **`lumen.ankiaddon`**, or in Anki choose *Tools → Add-ons → Install from file…*.
2. Restart Anki. A short welcome tour walks you through the rest.

**Upgrading from 1.0.0?** Quit Anki first, then double-click the new file: Anki opens and installs it before the old version starts. Your settings, keys and sign-ins stay. On Windows, installing while 1.0.0 is running can fail; see [Troubleshooting](#troubleshooting).

### The welcome tour

The welcome tour opens on first launch: five quick choices.
- Pick how your study assistant looks and what it's called.
- Pick a theme (Misty pines, one of the themes, or your own photo). It changes live behind the tour.
- Connect AI to your assistant, if you like. It already does everyday things without AI ("suspend the cards I keep failing in renal"), and with AI it understands anything else you ask. **Free** starts with one Groq key, pasted right in the tour and checked on the spot; **Add a backup free key** adds Gemini or OpenRouter, so your assistant switches when one runs out for the day. You can also sign in with your ChatGPT plan, run a model on your own computer, or paste an API key.
- Pick your Explain sites (sign in to ChatGPT or Claude right there).
- Add your name and what you study from.

Every step can be skipped, and everything is in Profile and Customize later. Skip or Esc closes the tour, and your assistant reminds you where to find it. Replay it from *Tools → Lumen → Welcome tour*, or *Welcome tour* in ⌘K / Ctrl+K. It works from the keyboard: Tab stays inside it, the arrow keys pick your assistant and your theme, Enter moves on and Esc closes.

### Your assistant shows you around

Choose **Show me around** on the tour's last step (**Not now** skips it for good). A spotlight moves over the real screen while your assistant explains each part in a sentence or two: asking it (and ⌘K), Explain, Remote and Focus, your decks, Games and Party mode, Schedule, and what's behind your picture. Cards about the top bar point at its real buttons, wherever your bar is docked, and say so when a button is in the More (⋯) menu. In a small window, or with the overdue reminder above your decks, the page glides up so your whole deck list is lit with the card under it, and glides back for the next card.

It takes about a minute. Enter or the arrow keys move along, and Esc skips. Press ⌘K during it (or during the welcome tour) and it steps aside until you close the bar. Replay it from *Tools → Lumen → Show me around*, ⌘K, or by asking your assistant "show me around" or "what can you do?".

### Updates and removing Lumen

- **Updates:** every Saturday (or the next time Anki is open, if you missed one) Lumen looks for a new version on its release page. If there is one, it asks: **Update**, **Not Now** (it asks again next week) or **Skip This Version**. Nothing is ever installed until you press Update; restart Anki afterwards to use it.
- **Profile → Updates** shows your version and, on a copy that can check, **Check Now** and a switch for the Saturday check. To get there quickly, type *updates* in ⌘K / Ctrl+K, or ask your assistant "check for updates".
- **A copy that can't check:** if Profile → Updates says "Installed from a file", install the newer `lumen.ankiaddon` the same way you installed this one; your settings and keys stay. A copy from AnkiWeb updates through AnkiWeb, the way Anki's own *Check for Updates* does. An Anki folder kept in iCloud Drive or Dropbox updates like any other.
- **Updating keeps everything:** your settings, keys and sign-ins. Lumen also keeps a copy of your settings and keys in a `lumen` folder next to your Anki profiles, so even after removing Lumen and installing it again, they come back on the next start.
- **Removing Lumen** (*Tools → Add-ons*, select Lumen, **Delete**) signs you out of your ChatGPT plan, forgets your keys in Lumen's store, ends a cram, and deletes Explain's sign-ins. The backup of your settings and keys stays, for a reinstall; see [Privacy](#privacy) to erase it.

## Find your way around

### The top bar

From left to right: **Remote** and **Focus**; Anki's **Decks**, **Add**, **Browse**, **Stats** and **Sync** (plus other add-ons' buttons); then **Timer** (when the study timer is on), **Explain** and your picture.
- **Remote** opens a small menu right under it: **Phone remote** (see [Phone remote](#phone-remote)) or **Physical remote** (a game controller, clicker or Bluetooth remote; see [Physical remote](#physical-remote)). Each row shows whether it's on, and a small green dot shows on the button while the phone remote is on.
- **Focus**, right of Remote, turns [Focus](#focus) on or off in one click. The moon fills while it's on.
- **When the window gets narrow,** the bar makes room step by step: buttons show just their icons, and the least used move into a **More** (⋯) menu. At the narrowest, Remote and Focus move in there too: Remote as *Phone remote* and *Physical remote*, Focus as an item you can tick.
- **Move it:** drag the bar to the left or right (or right-click it) and it folds into a compact dock of icons; drag it back to the centre to unfold it. The same choice is in Customize → Appearance → **Top bar**.
- **With Anki's own look, with Lumen's tools** (see [Look](#look)), the top bar is Anki's own, and **Explain**, **Remote** and **Focus** (and **Timer**, while the study timer is on) sit after Anki's **Sync**, in Anki's own style. Focus looks pressed in while it's on, and Timer shows the time left. In a narrow window they show just their icons.

### The round button: Profile, Customize and Insights

**The round button at the top right** (an emoji you pick, or your name's first letter) opens one window with three tabs:
- **Profile:** you, Explain, your study assistant, its AI, Connect AI apps and updates.
- **Customize:** appearance, the home screen, while you study, remotes and the study timer.
- **Insights:** your full statistics.

Everything saves as you go. The [Settings reference](#settings-reference) lists what's in each.

### Tools → Lumen

*Tools → Lumen* has everything Lumen does, in groups:
- **Profile & Insights.**
- **Explain** (Ctrl+Shift+L, ⇧⌘L on a Mac), **Schedule…** (plus *Start cramming* and *End cram* while a cram is on), **Play a study game**, **Party mode…**, **Phone remote…**, **Physical remote…**, and **Pause remotes** (shown while remote buttons or the mouse wheel are on).
- **Focus mode**, **Theme** (Misty pines, Follow Anki (light/dark), Glass, Midnight, Sakura, Forest, Fjord, Ember, and Your picture), and **Look** (Lumen's look, Anki's own look with Lumen's tools, or Anki's own look only; see [Look](#look)).
- **Welcome tour**, and **Show me around** (they show you around Lumen's home screen, so they need Lumen's look).
- **Connect AI apps…**, **Games after you finish a deck**, **Show your assistant on every screen**, **Use Anki's original deck list**, and **Restyle the Browse window** (these last two only matter with Lumen's look, so they're greyed out with Anki's own).

The checkmarks always show your current settings, wherever you changed them.

### ⌘K / Ctrl+K

Press **⌘K** (Mac) or **Ctrl+K** in the main window and a search bar drops down. With no AI, and instantly, it finds:
- decks (with what's due), tags, and cards by their text;
- actions such as Add, Browse, Sync, Insights, **Customize**, the timer, themes ("Theme: Misty pines"), Undo, *Schedule*, *Postpone reviews*, *Cram for an exam*, *Turn on Focus mode*, *Phone remote*, *Physical remote*, *Set up remote buttons*, *Start a party*, *Play a study game*, *Connect AI apps*, *Show me around* and *Welcome tour*;
- while reviewing, *Explain this card* and *Explain with …* each of your Explain sites (such as *Explain with OpenEvidence*).

Use ↑ ↓ and Enter. Type a deck's or tag's name and it comes first, so Enter opens it (even if you press Enter before the list catches up). Letters with the vowels left out work too ("brws" for Browse cards). Esc closes the bar from anywhere in it. Pressed during a finish's celebration, ⌘K ends the celebration there, without its games, and the bar comes up on top. Type a request in your own words and the first row says what it will do ("Suspend leeches"), or press **Tab** to ask your assistant in its chat; see [Ask your assistant](#ask-your-assistant-with-or-without-ai). *Explain "…"* sends what you typed to your Explain site. Rows that change something, like Undo or Sync, only run when you click them or press Enter yourself.

In Add, Stats and Profile, ⌘K / Ctrl+K opens your assistant in a small window of its own instead (so does the round button in the corner). In Browse, Ctrl+K stays Anki's *Mark note*; use the round button there.

## The home screen

- **Greeting:** today's date and a greeting for the time of day ("Rise and shine", "Winding down?", "Burning the midnight oil"…). It types itself out once per launch, with your name in your accent colour.
- **Stat cards:** today's goal ring, streak, retention (today, 7 days or 30 days: switch it on the card), due tomorrow and (optionally) time today.
- **Coming up and Activity:** the next 7 days, and a heatmap of recent reviews.
- **Games, Schedule and Customize** sit top right: play a study game, alone or with friends (see [Games and Party mode](#games-and-party-mode)); postpone, catch up or cram (see [Schedule](#schedule)); and switch any card on or off.
- **Overdue banner:** when reviews pile up, a slim banner above the cards offers **Catch up**; × hides it until tomorrow.

**Your decks** have two views, switched with the icons in the decks card:
- **Folders:** click a folder to open it, click a deck to study it. Inside a folder, **Study all** studies everything in it.
- **List:** an Anki-style tree. Clicking a folder opens or closes it, its **▶ Study** button studies it, and clicking a deck studies it.
- **+ New** creates a deck; **Inside** chooses where it goes (the folder you're in by default).
- **☆** pins a deck to the top.
- **Sort** (in the decks card) chooses the order. **Name** puts each level in order by the deck's own name, with numbers by value, so 9 comes before 10. **Custom order** lets you arrange decks yourself: drag a deck by the top or bottom quarter of another row to put it before or after that row, or focus a row and press Alt+↑ or Alt+↓ (⌥↑ or ⌥↓ on a Mac). Only Lumen's order changes; your deck names stay the same.
- **Drag and drop** a deck onto the middle of another to nest it, or onto *All Decks* or a level in the path to move it up. Hold over a folder to open it mid-drag; Esc cancels.
- **Suspend or unsuspend a whole deck:** the pause button beside a deck's ☆ (right of its counts). It's filled while the deck is suspended; a deck with some of each asks which you want. Undo puts it back.
- **⚙** opens Anki's deck menu. Everything uses Anki's own actions, so Undo works.

Prefer Anki's original deck page? *Tools → Lumen → Use Anki's original deck list*.

### Look

Like Lumen's tools but not its redesign? *Tools → Lumen → Look* (also Customize → Appearance → **Look**, or type "look" in ⌘K) has three choices:
- **Lumen's look:** every screen redesigned in your theme. The default.
- **Anki's own look, with Lumen's tools:** your decks, a deck's page and your cards exactly as Anki draws them, in Anki's own light or dark mode. Everything else stays: ⌘K, your assistant and its chat, **Explain**, **Remote**, **Focus** and the study **Timer** in Anki's top bar, the games when you finish a deck, Schedule, Cram, Party mode and the remotes. Lumen's home screen, study page and progress bar are part of Lumen's look, so they're Anki's own here.
- **Anki's own look only:** Anki's screens and top bar exactly as Anki has them, with no assistant or ⌘K bar on them. Everything in *Tools → Lumen* still works, Explain is still Ctrl+Shift+L (⇧⌘L on a Mac), and the switches you have on still show up where they belong (the games when you finish a deck, *Show what you pressed*, the remotes while you use them).

Lumen's own windows (Profile, Schedule, the remotes, Party) keep your theme in every look.

## Studying

- **The study page** before your cards shows the deck, its New / Learning / Review counts, an estimated time and one **Start studying** button. If a deck is empty it says so ("This deck has no cards yet."); if you're done it says "You're all caught up here for now." (Custom Study stays in Anki's bar at the bottom). When the deck has reviews that could move, a quiet **Schedule…** below opens the Schedule window for that deck and its subdecks (in Catch up when it has overdue reviews).
- **Reviewing:** cards fade in, the answer buttons are compact and colour-coded, and your assistant sits in a corner reacting to your answers. Its mood follows the clock, from waking up in the morning to fast asleep at night.
- **Show what you pressed** (on by default; Customize → While you study): when you answer Again, Hard, Good or Easy, by key, click, remote or phone, a small bubble in that button's colour rises from it with its name. Show answer gets none. With Reduce motion it just fades.
- **Progress bar** (optional; Customize → While you study): a small bar at the bottom of the review screen, just above the answer buttons, instead of the card counts. Grey is what you've done this session, then blue for new cards, red for learning and green for reviews, each as wide as its share. Point at it for the numbers.
- **How high-yield a card is** (on by default; Customize → While you study): a small badge at the bottom, beside the progress bar, with one to four bars, *Low*, *Moderate*, *High* or *Very high yield*, read from the card's tags. It knows AnKing's (`^HighYield::1-HighYield`, `2-RelativelyHighYield`) and reads your own however they're written: `High Yield`, `high_yield`, `high-yield`, `HighYield`, `highyield`, `Yield::High`, `LowYield`, even `HighYeild`. Point at it to see the tag it came from.
- **Study moments** (on by default; Customize → While you study):
  - **Daily goal reached**, and milestones of **100, 250, 500 or 1,000 reviews today**: a small note drops in at the top and your assistant celebrates.
  - **Runs of right answers** (10, 25, 50 or 100 in a row): your assistant calls them out.
  - **Your first review of the day:** your assistant greets you with your streak ("Day 6 🔥").
  - **When you stop reviewing:** a short summary, e.g. "84 cards · 18 min · 92% right · best run 23".
  - **When you finish a deck:** your assistant rises to the middle of the screen, a ring closes around it, and it celebrates in its own way. Pip flips in a flurry of leaves, Drift jets up through bubbles, Lotus blooms and spills petals, Ember's fireflies scatter, Nova flares out stars, and so on. A note shows what you did ("Pharmacology complete · 84 cards · 18 min · 92% right"), then your assistant flies home and the games open (if *Games after you finish a deck* is on). Click or press any key to skip ahead; Esc skips the games too. Finish the same deck again that day and it's a quick cheer in the corner.

Want fewer pop-ups? Turn off *Study moments* or *Games after you finish a deck*, or turn on [Focus](#focus).

### Focus

Want a quieter session? Press **Focus** (the moon at the top left of the top bar, right of Remote), use *Tools → Lumen → Focus mode* or the Focus switch in Profile → Your study assistant, type "Focus" in ⌘K / Ctrl+K, or ask your assistant "turn on focus". The moon fills while it's on.
- Your assistant stays on screen but never speaks up on its own: no lines every few cards, no streak or milestone notes, no cheering, no bouncy entrance on each screen. It stays still, apart from a blink now and then.
- Finishing a deck shows the calm "all caught up" page instead of the celebration and games. **Games** on the home screen still opens one whenever you want.
- With a picture theme, the picture behind your decks and cards goes soft, like frosted glass (around Explain's bubble too). Lumen makes the frosted picture once, the first time, so Focus is also the lightest way to study.
- Everything else works as usual: your assistant answers when you open its chat, and Explain, remotes, the study timer and Party mode don't change. The startup animation plays as usual.
- While Focus is on, the settings it quiets (Talks while you review, Study moments, Games after you finish a deck) say so, with a **Turn off** link.
- Turn it off and things come back from the next card, with nothing saved up to burst out at once.

### Study timer

Turn it on in Customize → Study timer. A **Timer** chip appears at the top right of the top bar.
- While a session runs, the chip shows the time left and its progress traces round the chip's outline: blue while studying, green on a break.
- Click it for a frosted menu with:
  - A big countdown inside a progress ring.
  - **Start/Pause**, **Reset** and **Skip**.
  - The study length: type it in, or use **−** / **+**.
- When a block ends, a small card and a soft chime tell you it's break time.
- **Keep me on track** (on by default): while a session runs, Lumen asks before you quit Anki or leave a review, and nudges you if you switch away for a while.

Break lengths (5 and 15 minutes by default, a long break every 4 sessions) are in Customize → Study timer.

## Explain

Search up answers to your questions without leaving Anki. Explain opens beside your cards with the sites you use: Google, ChatGPT, Claude and/or OpenEvidence. These are the real websites, so Claude and ChatGPT use your normal account and subscription, and you stay signed in. In dark themes the sites are shown dark too. Open it with the **Explain** button (lightbulb) in the top bar, or Ctrl+Shift+L (⇧⌘L on a Mac).

### Your sites and signing in

Choose your sites in the welcome tour or **Profile → Explain**, where one is your **main** site. Explain opens on your main site every time (switching tabs beside your cards doesn't change it).

**OpenEvidence** is a medical search that answers from the medical literature and cites its sources. It's free for verified healthcare professionals (OpenEvidence decides who can sign up), so it's off until you add it in the welcome tour or Profile → Explain. It signs you in on its own page: Lumen can't tell whether you're signed in there, so it never asks you to sign in first, and **Open** (in the tour and Profile) shows its page beside your cards.

**Sign in first:** Claude and ChatGPT need you signed in before Explain can write there. Sign in during the welcome tour, from Profile → Explain, or when you first open one: the sidebar shows its sign-in page and the button says *Sign in*. Google needs no sign-in, and OpenEvidence shows its own sign-in when it needs one. When you ask your assistant a medical or other knowledge question, it opens Explain on your main site (or another of your sites you're signed into) with the question written in.

### Explain card

While reviewing, press **Explain card** in Explain's header (on Google it reads **Google card**):
- **On Claude or ChatGPT,** it writes a question about the card into the message box, and you press Enter. Nothing is ever sent for you. The question is built from **Profile → Explain**:
  - **About me:** "I'm a medical student." by default, so the answer is pitched at your level.
  - **Depth:** *Big picture*, *Framework* (how it fits the bigger topic) or *Mechanistic* (step-by-step, with clinical links and exam traps).
  - **Sources:** by default, accredited sources only, with citations and nothing invented (anything unsure is marked [unverified]). Edit it freely; *Restore the default* brings it back.
  - **Your study resources:** it asks where the topic is covered in them.

  If your assistant has AI turned on and "Let your assistant word it" is on, it tailors the question to the card. If that takes more than a second, your settings are used as written.
- **On OpenEvidence,** it writes a short clinical question into its question box: *Why is this flashcard true, and how does it work?*, then the card and its answer, and one line for your depth. You press Enter. OpenEvidence works best with a focused question and cites its sources by itself, so the question leaves out the source rules and your study resources. If Lumen can't find the question box (you're signed out, or the page changed), the question is copied and Lumen tells you to paste it.
- **On Google,** it opens Google's AI Mode with the whole card as a question: the card with its full answer (cloze cards filled in, up to 1500 characters) followed by "Why is this true, and how does it work?". It's instant, and nothing else is added. Prefer a classic search? In **Profile → Explain → Google**, choose **Search (key words)**: that searches the words around the card's answer instead, since a classic search reads only about 32 words. If AI Mode doesn't load in Anki's browser, Explain notices within a few seconds, shows a regular search instead and says so. The same choice applies to explaining selected words, ⌘K's *Explain …* and your assistant's questions.

### Explain just the words you selected

Select words on a card (question or answer side, Browse's preview, the Cards… preview or a deck's study page), right-click and choose **Explain "…"**. Your main site gets *What is "…" and how does it work?*, with the whole card as background, and you press Enter. **Explain with** picks another of your sites. While reviewing or on a deck's study page, Ctrl+Shift+L (⇧⌘L on a Mac) with words selected does the same. OpenEvidence keeps your wording too.

### On a deck's study page

The header button reads **Explain deck** (**Google deck** on Google) and asks about the deck you're on. On the home screen it looks dimmed, and pressing it says to start studying first.

### Where it opens

Explain is a rounded glass bubble inside the right edge of the window, and the card makes room for it. Drag its left edge to resize it (double-click the edge for the usual width). Press Esc in its header, or ✕, to close it. In a narrow window it floats over the page. If the bubble doesn't show properly on your computer, Lumen switches to a plain side panel by itself; choose either in **Profile → Explain → Explain panel**.

The **⋯** menu has *New chat* (*New question* on OpenEvidence), *Search PubMed for this card* and *Choose sites…* (plus *I'm already signed in* if Lumen hasn't noticed your sign-in). When the bubble is narrow, it also lists your sites.

### Check the facts

An AI can still get a fact or a citation wrong. Turn on web search in Claude or ChatGPT, click a PMID or DOI to check it, or use *Search PubMed*. Google and Apple sign-in may not work inside the sidebar; signing in with email does.

## Your study assistant

Lumen builds AI into Anki in two ways. They do different jobs, and both are optional.

| | **Your study assistant** (Pip, or the name you choose) | **Explain** |
|---|---|---|
| **What it's for** | Working **in Anki** for you: finding and opening any card, deck, tag or screen, building decks and filtered decks, tagging, suspending, answering quick questions about your progress | **Answering your questions about a card**: an explanation from Google, ChatGPT, Claude or OpenEvidence |
| **How to open it** | Double-click your assistant, or press **⌘K / Ctrl+K** | The **Explain** button (lightbulb) in the top bar, or **Ctrl+Shift+L** |
| **What it needs** | **Nothing** for everyday requests. An **AI service** for anything else: a free Groq key, your paid ChatGPT plan (sign in, no key), a free Gemini or OpenRouter account, or a model on your own computer | **Nothing.** It shows the real claude.ai, chatgpt.com, google.com and openevidence.com, signed in with your own account |
| **Does it change your cards?** | Only after you confirm, and every change can be undone | Never |

### Looks and names

Pick how your assistant looks in **Profile → Your study assistant** and give it any name. It changes immediately. There are eleven looks:

| Look | What it is |
|---|---|
| **Pip** | the original sprout |
| **Drift** | a bioluminescent jellyfish |
| **Lotus** | a flower that breathes open as it talks |
| **Ember** | fireflies that wander, orbit while thinking, and gather when talking |
| **Dew** | a water drop that wobbles, bends light and ripples |
| **Nova** | colour currents inside a glass sphere |
| **Echo** | voice waves that swell when it speaks |
| **Atlas** | a turning constellation globe with two orbital rings |
| **Mercury** | a liquid-chrome blob |
| **Aura** | a ring of shifting light |
| **Flux** | a knot of light turning in space |

It travels between screens: beside your greeting at home, in a corner while you study. Drag or flick it into any corner. Double-click it to chat. In Browse (at the bottom of the sidebar), Add, Stats and Profile, a round button in the corner opens it in a small window of its own. It's one conversation everywhere, and it starts fresh a minute after you close it (or with the pencil button).

### Ask your assistant, with or without AI

Press **⌘K** (Mac) or **Ctrl+K** (Windows, Linux), or double-click your assistant, and type what you want the way you'd say it. You don't need an AI service for the everyday things:

- **Cards:** "suspend this card", "unsuspend everything tagged #step1::micro", "unlock uworld 957 1043", "bury the rest of the pharm cards", "flag these orange", "reset this card", "tag these with high_yield", "move these to my pharm deck", "make a deck of my beta blocker cards", "unsuspend everything but my leeches", "suspend my renal cards except the new ones", "don't reset this card, just bury it".
- **When:** "push my overdue cardio stuff to next week", "push my renal reviews back a week" (only reviews due before then move; new cards stay new), "show me this again in 3 days", "spread the cards due tomorrow over the next 3 days". For all your reviews: "I'm going on vacation for a week", "I'm drowning, spread out my reviews" (these open Schedule, filled in; nothing moves until you press its button).
- **Study:** "make a filtered deck of my leeches", "study only red flags", "quiz me on beta blockers", "exam on cardio friday, cram it", "study pharm".
- **Limits and goals:** "set new cards to 50/day for anking" (that deck's own limit; its options preset stays as it is), "no new cards today", "change my daily goal to 300".
- **Questions:** "how many cards are due tmrw", "what did I get wrong today", "how many leeches do I have", "what are my weak spots", "how am I doing today", "find cards about beta blockers".
- **Lumen and Anki:** "turn on focus" (or "turn on focus without the timer"), "turn off the timer", "open my phone remote", "start a 25 min pomodoro", "dark mode", "open the options for pharmacology", "welcome tour", "customize", "undo that".

It reads abbreviations (cardio, pharm, micro, renal, heme/onc), small typos and slang (tmrw, susp, pls), days ("friday", "in 3 days", "next week", "dec 3"), the day you got cards wrong ("the cards I missed on Monday", "what I failed in the last 3 days"; a day Anki can't look up, like "last month", gets a question) and UWorld IDs, and finds your real decks and tags, AnKing's included. When a date could mean two days (3/12), it asks which. When it isn't sure which deck or tag you mean, it asks, with the choices as buttons; type one ("Pharmacology", "the second one") or press it.

Several at once works too: "flag this red and bury it", "unsuspend my renal leeches and then make a filtered deck of them". Each part gets its own card, in order. "It", "this", "these" and "them" mean the card you're reviewing, the cards selected in Browse, or the cards you just worked on. "Scratch that, just flag it" (or "cancel that, ...", "forget it, ...") does the new request and undoes nothing; say "undo that" to put a change back.

In the ⌘K bar, the first row says what your request will do; press Enter. When something can't be done (deleting cards, changing ease or FSRS settings, exporting), it says so and offers the closest thing.

Anything it doesn't understand on its own goes to your AI service, if you've connected one (Profile, under your assistant's AI). With AI, it also gets your real deck and tag names and the days you mean before it answers, and if the AI service is busy it still does what it understood by itself.

### What it can do with AI

- **Find and open anything:**
  - Any card, deck or tag, and any screen in Anki.
  - Your tag tree.
  - Where your resources live in it.
  - UWorld / AMBOSS question IDs → the exact cards.
  - Stats for any topic (unlocked, suspended, due, mature, retention, Again presses).
  - Your weak spots and the review forecast.
- **Change things:**
  - Decks: create, rename, move, delete, and filtered decks.
  - Cards: suspend or unsuspend, bury, flag, move, set due dates, reset.
  - Tags: add, remove or rename.
  - Notes: add up to 50 cards at once, or edit a note.
  - It can also open any screen, control the timer and theme, and open the Schedule window on Postpone or Catch up, filled in for you ("I'm going on vacation for a week", "push my reviews back 3 days"); you check it and press the button.

**It knows where you are.** At home, "make a deck here" means the folder you've opened. While reviewing, "this card" means the one on screen. In Browse, "tag these" works on your selection. If "here" is unclear, it asks.

**It finds its way by tags**, the way AnKing and most shared decks are organised:
- It searches real tag names rather than guessing them.
- It knows AnKing's layout (systems, resource branches like `#B&B`, `#FirstAid`, `#UWorld`, high-yield tags) and checks it against your tags.
- It looks in your own resources first.

### Every change asks first

With or without AI, a change shows a card first that says exactly what will happen ("Add tag Weak to 37 notes"). Press its **Do it** button, or type "yes" (or "no"). It asks again for anything touching more than about 1,500 cards.

In the main window, where a shared deck's cards also run their own scripts, only your own press on **Do it** or your own typing confirms a change: a click, Enter or Space after you Tab to the button from the message box, or typing "yes". A card's script can't confirm a change for you. Likewise, only what you type and send, or a suggestion you click, reaches your assistant: a card's script can't put a request in the chat as if you'd typed it. In your assistant's own window (the round button in Browse, Add, Stats and Profile), where no cards run, Enter on **Do it** works right away.

Each change is one step in Anki's undo history, named after your assistant ("Undo Atlas: Moved 12 cards"):
- Use the **Undo** button in the chat (click it, or Tab to it and press Enter), **⌘Z / Ctrl+Z**, or Edit → Undo. The button says **Undo ✓** once it's undone.
- Or ask: "undo that" puts back everything your last request changed (also a daily goal, Focus or theme it just changed), and "undo your last 2 changes" works too.
- It never undoes past a change you made yourself.

### AI for your assistant

Set it up in **Profile → Pip's AI** (the section is named after your assistant), from the welcome tour, or right in the chat the first time you ask for something it can't do on its own (your assistant answers that question as soon as AI is connected). Not ready yet? **Not now** on the chat's card puts it away until Anki restarts; a quiet **Connect AI** link brings it back. Tapping a service opens it. The first one that passes a quick check becomes your assistant's AI; after that, **Use for <name>** switches, so a working setup is never replaced by accident. Signing out of that service, or removing its key, hands over to the next one that works.

| Service | What you need | Cost | Notes |
|---|---|---|---|
| **Groq** (recommended) | A free key from console.groq.com (no card) | Free | The fastest. Runs OpenAI's open gpt-oss model. About 1,000 free requests a day; one question can use a few. Groq says it doesn't train on what you send. *Groq, with a q, is the free one.* |
| **ChatGPT** (beta) | **Continue with ChatGPT**: sign in, no key | Your Go, Plus, Pro or Business plan | OpenAI's official Sign in with ChatGPT. What your assistant uses counts toward your plan's limits, like chatting in ChatGPT, and you can set a limit for Lumen in ChatGPT's settings. Free ChatGPT accounts can't share their plan; Lumen checks right after you sign in. |
| **Gemini** | A free key from Google AI Studio | Free | Tuned to answer quickly (Flash-Lite, light thinking). On the free tier Google may use what you send to improve its products and people may read it; you must be 18 or older. |
| **OpenRouter** | A free key from openrouter.ai (or sign in with OpenRouter instead) | Free models | About 50 free requests a day. Some free models are run by companies that keep or publish what you send. |
| **On this computer** | You install a free app, Ollama or LM Studio, and download a model into it (such as Qwen 3.5); the model then runs on your own computer | Free | Private and offline: nothing leaves your computer. Slower, and needs about 8 GB of memory or more. |
| **Claude (Anthropic)**, **OpenAI API**, **Grok (xAI)** | A developer key | Pay as you go | Billed per use by each company: not your ChatGPT, Claude or Grok subscription. |

**Add more than one free key, for the most free use.** Each free service allows its own set number of questions a day, so add two or three (Groq, Gemini and OpenRouter); Profile keeps count: when one is busy or out of free requests for the minute or the day, your assistant switches to your other free services for a while and says so under its reply. It never switches to your ChatGPT plan, to a pay-as-you-go key, or from your own computer to the cloud, and a key that stopped working is reported, not hidden. Turn it off in Profile.

**Claude Pro and SuperGrok can't power your assistant**: Anthropic and xAI don't let other apps use those subscriptions, so Claude and Grok need a pay-as-you-go key. You don't need anything for Explain. With a Claude plan, any AI app on your computer, like Claude, can still use Anki through Lumen: see [Connect AI apps](#connect-ai-apps-claude-and-others).

### House rules

**House rules** (Profile → *Pip's AI*, named after your assistant) are standing instructions your assistant always follows, e.g. "I'm in Step 1 dedicated; never touch Step 2 tags".

## Schedule

The **Schedule** window is for busy times. It has three tabs: **Postpone** when you're going away, **Catch up** when you're behind, and **Cram** when an exam is coming up.

Open it from the **Schedule** button at the top of the home screen (all decks), *Tools → Lumen → Schedule…*, a deck's **⚙** menu or its study page's **Schedule…** (that deck and its subdecks), *Cards → Postpone selected cards…* in Browse, or ⌘K ("Schedule", "Postpone reviews", "Catch up on overdue reviews", "Cram for an exam"). You can also ask your assistant ("I'm going on vacation for a week", "spread my overdue cards over 5 days") and it opens Postpone or Catch up filled in for you. Nothing changes until you press the button.

### Postpone

- Moves every scheduled review 1 to 60 days later, overdue ones too, so you don't come back to a pile ("1,240 reviews move 7 days later. You'll come back to about 150 a day, like now."). Cards that are already overdue keep their lag, so they're still waiting when you're back; the preview says how many.
- **Stretch intervals a little too** (on by default) adds about a third of the move to each card's interval, so the next gap still makes sense.
- A two-week preview shows what's due now and after.

### Catch up

- Spreads overdue reviews over the next 2 to 30 days instead of all today, the most urgent first: a card 6 days late on a 3-day interval comes before one 6 days late on a 200-day interval.
- When there's a real backlog (at least 40 overdue reviews, and 1.5 times your usual day), the home screen shows a slim banner, "312 reviews are overdue", with a **Catch up** button; × hides it until tomorrow. The window opens in Catch up whenever there's a backlog to spread.

For both: only reviews move, never new cards, cards you're learning today, or suspended and buried ones. Cards lent to a filtered deck stay there; their own due date moves. It's one step in Anki's undo history, so **Ctrl+Z** (⌘Z) puts everything back.

### Cram

Exam coming up? Cram shows the cards you choose more often until exam day, even cards that aren't due for months. **Your schedule doesn't change while you cram.**

Cram is **new and still in development**, so it may change in later versions as we learn what helps. Tell us how it goes on [GitHub](https://github.com/LumenAddOn/lumen/issues).

**Set it up** in the Cram tab, or from a deck's ⚙ menu → *Cram for an exam…*:
- **Exam in:** today, or up to 60 days away.
- **What to cram:** tick folders and decks (Ctrl+F or ⌘F finds one). A ticked folder also covers decks you add to it later.
- **How much:** Light (about 30 cards a day), Steady (about 60) or Intense (about 120).
- **Include overdue cards** (off unless you turn it on): lets cards that are already overdue join the cram too. See below.
- The preview says about how many cards a day, how many you'll see before the exam and how often, with a two-week chart of your regular reviews and cram on top.
- **Why not more?** under the preview lists the cards in those decks that Cram can't use and why, biggest reason first: for example "1,840 are overdue or due today", "120 come due before your exam", "300 are new", "410 are skipped to protect sibling cards". Each card is counted once, under its first reason, with the same rules a session uses. When nothing can be crammed it's shown right away, with a tip when one helps (if most cards are overdue, a button turns on *Include overdue cards*). The card counts in the deck list are every card in each deck.
- **Start cramming** saves the plan and opens today's first batch.

**Each day**, a strip on the home screen shows your cram ("Exam Friday · 3 days left · 12 of 60 today") with **Start cramming**, **Keep cramming** or **Cram 20 more**. If those decks have reviews due, it suggests **Review first** (or **Cram anyway**). On exam day it offers a short **Warm up**. Its ⋯ menu has *Edit cram…* and *End cram*, and a deck's ⚙ menu has *Add to my cram…*. Using Anki's own deck list? *Tools → Lumen → Start cramming* or ⌘K works too.

**How it picks cards:**
- Only cards that aren't due yet (plus overdue ones, if you let them in). The ones you're most likely to forget by exam day come first, and every card comes up once before any comes up twice (at most 1, 2 or 3 days in all, for Light, Steady or Intense).
- Cards due today, before your exam, or in the next few days get their regular review instead, so that review stays a fair test.
- Reviews that are due always come first and work as usual. New, suspended and buried cards, cards being learned and cards in your other filtered decks aren't part of a cram.
- One card per note in each batch. A note sits out while another of its cards is due today or being learned (or is new, when its preset buries new siblings), so cramming never buries a review you need today.
- Again, Hard and your first Good bring a card back later in this session (in about 1, 10 and 15 minutes). A second Good or Easy finishes it for today. A small **Cram** tag in the review screen shows you're practising.

**Include overdue cards.** Behind on reviews with an exam coming? Turn this on and overdue cards can be crammed too, ranked with the rest (they're usually the ones you're most likely to forget). Cards due today, and cards due between tomorrow and exam day, still wait for their regular review. Cramming an overdue card is practice only: it stays overdue, and it's still there for a real review whenever you get to it. A real review during the cram works as usual, and that card is then left out of the after-exam count. With the switch on, "Review first" on the home strip counts only today's reviews, and *Catch up* is still offered when the backlog is mostly in those decks. An overdue card whose note has another overdue card in the cram doesn't hold that note back (one card per note per batch still applies).

**While you cram, FSRS sees nothing.** No card's due date or interval changes. Anki logs cram answers as practice, which FSRS skips. The cram ends by itself the day after your exam, or press *End cram* (Ctrl+Z brings it back).

#### After the exam: Let FSRS learn from my practice

You did learn the content, so once your exam is over Lumen can tell FSRS about it. This switch in the Cram tab is on by default for FSRS users on Anki 25.07 or newer, and you can change it any time with *Edit cram…*.

- **Never during the cram.** The day after your exam, once Anki's startup sync is done (so reviews from your phone arrive first), Lumen counts your practice once, by itself.
- **One real review per card.** For each card you crammed in the last week, Lumen takes your first try on the last day you practised it. Good or Easy counts as Good, Hard as Hard. Anki records the review and works out the card's next date the usual way.
- **Later, never sooner.** Lumen checks Anki's new date first and leaves a card alone unless it comes back later than planned.
- **Misses keep their schedule.** A card you got wrong (Again) keeps exactly the schedule it had: no short interval, no lapse. Cards that had a real review since the cram started, or are due, or that you last practised more than a week ago, are left alone too.
- **Overdue cards you crammed** (with *Include overdue cards* on) count the same way: one you knew gets one review and comes back later; one you missed stays overdue for its regular review.
- **Then the home screen tells you**, for example "FSRS now counts what you knew: 290 cards come back later than planned. The other 22 keep their usual schedule."
- **Undo** sits right there on the home screen. Ctrl+Z (⌘Z) or *Edit → Undo Count cram practice* works too. You can undo it until Anki next syncs; after that the reviews are on AnkiWeb for good.

With the switch off, FSRS never sees the practice. With FSRS off (SM-2) the switch isn't shown, and your scheduler never sees cram answers.

#### Good to know

- Cram needs Anki 23.12 or newer. Letting FSRS learn from your practice needs Anki 25.07 or newer and FSRS turned on.
- Cram runs in Anki on this computer. Your phone and AnkiWeb keep showing your regular reviews.
- Postpone and Catch up work during a cram, just not while a cram session is open.
- Cram answers count toward your daily goal, streak and heatmap, but not toward Catch up's estimate, your usual day or retention.
- After counting, Anki's own stats show those reviews once, on the day they were counted, with no study time, and Card Info shows one extra review. Lumen's own numbers don't count them twice.
- FSRS hears about the cards you knew, not the ones you missed, so its training sees a few extra right answers. Against thousands of real reviews the effect is small.
- Practice FSRS can't see can make the first review after the exam feel easier than it really was, so that card's next gap may be a little long. Keeping cram away from each card's next review keeps this small, and with the switch on it mostly goes away.
- Counting happens once per cram. A second computer sees that after it syncs and doesn't count again. If two computers both count while offline, a card can get two reviews.
- Behind the scenes: a temporary filtered deck with rescheduling off, "Lumen cram (temporary)", made when you start and removed when you stop. Lumen hides it from its deck lists and turns off its Rebuild, Empty and Options buttons. If Anki closes mid-session, it's removed the next time.

## Games and Party mode

### Study games

Finish a deck and, after your assistant's congratulations, a short game opens. Clozle is made from that deck's cards, starting with the ones you studied today (a small deck is topped up with cards you've reviewed in the last two weeks, and it plays from a single word: on a small deck each word comes up once, then the run ends with your score), and your assistant stars in Glide and Snake. Every game has levels and a score, and Lumen remembers your best. Play any time from **Games** on the home screen, *Tools → Lumen → Play a study game* or ⌘K. Close with × or Esc.

**Don't want a game after every deck?** Press **Don't show games after finishing** under the game's title, or turn off **Games after you finish a deck** in Customize → While you study (also in *Tools → Lumen*). Games you open yourself still work. The celebration and summary before the games are **Study moments**: turn both off and nothing pops up when a deck is done. [Focus](#focus) skips both while it's on.

- **Clozle:** guess the missing word letter by letter, using the one-word answers from your cards (or the words on a vocab deck); the card is the clue. The card stays hidden until your third guess, or you can show it right away for half points. Words get longer as you level up. A guess has to be a real word, from an English word list or from your own cards (so terms like "bradypnea" count), and a guess that isn't one doesn't use up a turn.
- **Glide:** your assistant flies through a world of its own: Pip's spring garden, Drift's deep sea, Ember's forest at night, Atlas's starry sky, Aura's northern lights, and so on. Tap, click or press Space to rise and slip through the gaps. Every 6 gates is a new level, a little faster with narrower gaps, and from level 3 the gaps drift. It pauses by itself when you switch away.
- **Match:** an emoji memory game. Flip two cards to find a pair; each level brings a new set (animals, fruit, space, the sea…) and one more pair, up to eight.
- **Snake** and **Breakout:** every level is faster. In Snake your assistant leads the way, with a body and food from its own world (a vine for Pip, a chain of fireflies for Ember…) and, from level 3, walls to match; Breakout changes its layout.

### Party mode

Play study games with friends. Your Anki shows the game on the big screen, everyone plays on their own phone, and points go to whoever is right and quick. It's a game: nobody's cards or schedule change.

#### Start a party

1. Choose **Start a party** in the Games pop-up (Games on the home screen), *Tools → Lumen → Party mode…*, or "Start a party" in ⌘K / Ctrl+K.
2. The first time, Lumen explains the firewall question your computer may ask (the same as the phone remote's: see [Phone not connecting?](#phone-not-connecting)). Press **Start**.
3. Friends on the same Wi-Fi scan the big QR code, or open the address under it and type the 6-number room code. They pick a nickname. No app, no account, no Anki needed: just a phone's browser.
4. Pick the **Game**, the deck or folder (**Cards from**), the number of **Rounds** and the **Pace**, then **Start the game**. **Full screen** (or F) suits a TV or projector.

You see everyone join and can remove anyone (point at their name and press ×); they can't rejoin that party. **Ask before letting people in** makes each new player wait for your **Let in** (a removed player can then ask again, and you decide). The room locks when the game starts; **Play again** opens it again. The host's screen shows the answers, so to play too, join from your own phone.

#### Pick a game

| Game | What happens | Players |
| --- | --- | --- |
| **Quiz** | Questions from your cards: multiple choice, true or false, and typed answers, mixed. | up to 30 |
| **Clozle race** | Everyone guesses the same word from your cards, Wordle style, with the card as the clue. Green: right letter, right place; yellow: in the word. Fewest guesses and fastest wins. | up to 12 |
| **Match race** | Each phone shows questions on the left and answers on the right (shuffled differently on each phone). Tap one of each to pair them. A wrong pair costs a moment. The first to clear the board wins. | up to 16 |
| **Arcade battle** | Everyone plays the same arcade game (Snake, Glide, Breakout, or a different one each round) on their phone at once. The big screen shows a live leaderboard. | up to 30 |
| **Snake arena** | One Snake arena on the big screen. Each phone steers its own snake with arrow buttons (or a swipe). Eat to grow; if another snake crashes into yours, you score. | up to 8 |

The caps are there because the big screen has to show everyone's board, lane or snake; the game picker says the cap, and **Start the game** tells you if there are too many players for the game you picked.

**Rounds** means questions (Quiz: 10, 20 or 30), words or boards (Clozle and Match: 3, 5 or 8) or rounds (Arcade and Arena: 1, 3 or 5). **Pace** sets the time for each. Arcade battle and Snake arena don't use your cards, so the deck rows hide. **Include cards I haven't studied yet** adds new cards to the mix.

**Small decks.** Any deck with at least one usable card plays. When a deck has fewer cards than rounds, the Quiz asks a card again in a different way (typed, then multiple choice, then true or false) and plays fewer rounds if it must; Clozle plays as many words as the deck has; Match brings pairs back on later boards. The first Get ready screen tells you when that happens. Multiple choice borrows wrong answers from your other decks when a deck is small.

#### How Quiz questions work

- Each question shows its kind for 3 seconds before the timer starts: **Type the answer**, **Type the key words**, **Pick one** or **True or false**.
- Short clozes (1 to 3 words) are typed. Phrases (4 to 8 words) are scored on their key words, so small words don't matter and partly right answers get partial credit. Saying the opposite of a key word (upper for lower, increased for decreased, left for right, into for out of), swapping two directions ("decreased preload, increased afterload" for "Increased preload and decreased afterload"), turning a flow, an order or a cause around ("left to right shunt" or "L-R shunt" for "Right-to-left shunt", "RV to LV" for "Left ventricle to right ventricle", "bundle of His to AV node" for "AV node to bundle of His", "QRS complex before P wave" for "P wave before QRS complex", "vomiting due to hypokalemia" for "Hypokalemia due to vomiting") or giving a different number earns nothing at all. A link that works both ways can go either way round ("ankylosing spondylitis linked to HLA-B27"). In a list of numbered names, a wrong one costs only itself ("IL-1, IL-8 and TNF-alpha" for "IL-1, IL-6 and TNF-alpha" gets 2 of 3, "factors II, VII, IX and XI" for "Factors II, VII, IX and X" 3 of 4). A number with its label or unit, like "12-20 breaths/min" or "Proteinuria >3.5 g/day", is a typed answer and is checked whole; in a longer one, the number alone or the words alone earn part of it ("3 months" for "Anticoagulate for 3 months", "20/200" for "Visual acuity 20/200").
- Long sentences blank only their most specific term (a name, a number, a technical word). With no clear key term, the question becomes **Pick one** of four answers taken from other cards.
- Cloze hints show in the blank, and the note's other clozes show as context. A cloze with the same number in two places is one question with two blanks, and a very long card is trimmed around its blank.
- Basic cards ask the front and take the back as the answer. A card that's only a picture plays as a picture question; sound-only and image occlusion cards are left out.

**Typed answers** are checked the way a person would: case, accents, small typos, British spelling, plural or singular, "the", word order in lists, Greek letters (or their names, or TNF-a for TNF-alpha), abbreviations (MI, ACE inhibitor, NSAID, BID, q8h, IV), numbers with units (a missing unit is fine, a wrong one isn't; 1 g is 1000 mg; "150-450" is right for "150-450 x10^9/L"), comparators ("<100" is right for "<100 g/ml", but ">100" and "100" aren't), ranges, percentages and decimal commas. "Mitral" is enough for "Mitral valve", "protamine" for "Protamine sulfate" and "Cushing" for "Cushing syndrome", and the other way round ("mitral valve" for "Mitral", "Graves disease" for "Graves"). A number alone is enough when the card's words before it only name what it measures or say it is given: a label ("2-3" for "INR 2-3"), what the question asks about ("Nephrotic-range proteinuria?" takes ">3.5 g/day"), the thing a threshold or range is for ("<7" for "Hemoglobin <7 g/dL") or a word like treat or give ("7 days" for "Treat for 7 days", "doxycycline for 7 days" for "Treat with doxycycline for 7 days"). Write rates, concentrations and proportions your way ("12-20/min" or "12-20 per minute" for "12-20 breaths/min", "135 to 145 mEq" for "135-145 mEq/L", "1 in 4", "1/4", "a quarter" or "0.25" for "25%", "grade 3 out of 6" for "Grade 3/6"), and abbreviations too ("RV to LV", "factors 2, 7, 9 and 10" for "Factors II, VII, IX and X"); "within 4.5 hours" takes "<4.5 hours", "three times a day" is TID, "R to L" is right to left, "stage 3/4" is stage 3 or 4, and "vitamin B1" is right for "Thiamine (vitamin B1)". Opposites never pass as typos (hypokalemia for hyperkalemia, microcytic for macrocytic, osteoclast for osteoblast, look-alike drugs). A list answer, or a combination like "Sacubitril/valsartan", gives partial credit for the parts you got; a hedge ("kidney or liver", "increased or decreased") never gets full marks.

#### Contests and scoring

**Contest my answer.** If your phone says *Not quite* and you think you were right, tap **Contest my answer**. Everyone else sees your answer next to the card's answer and has 15 seconds to tap **Approve** or **Reject**. If more people approve than reject, you get the points (so does anyone who typed the same answer). You can contest each question once, you can't vote on your own answer, a tie doesn't pass, and with two players the other one decides. The big screen shows each vote live; while a vote is open the host's button reads **Close the vote**, which decides it with the votes so far. The host can still press **Count it** for a typed answer that was fair but didn't match: everyone who typed it gets full credit (that also settles a vote on it).

**Scoring.**
- A right answer earns 600 to 1,000 points: the quicker, the more. Partly right answers earn their share.
- Three right in a row adds a streak bonus (+100, then +200, then +300 for each one after).
- After each question everyone sees the answer, who got it and the leaderboard sliding into its new order.
- At the end, the top 3 stand on a podium (players who tie share a step). **Save missed cards as a filtered deck** collects the cards nobody got, to study later (Edit → Undo removes it again).

#### On the phone

When the keyboard comes up, the answer box sits right on it with the question above, so nothing is hidden or jumps; it works on small phones and in landscape. Phones can lock and come back: they rejoin where the game is, and a player who drops out doesn't hold up the others. Arcade games pause when the phone locks or you switch apps (the round's clock keeps going); they're drawn simply, with no flashes, so older phones keep up.

#### Playing in class

- Try it on your campus Wi-Fi before class. Many school networks stop devices from seeing each other; if phones can't join, a phone hotspot works for a small group.
- Use **Full screen** (or F) on the projector, and join from your own phone if you want to play too.
- Player limits: Quiz and Arcade battle 30, Match race 16, Clozle race 12, Snake arena 8.

#### Good to know

- The party only runs while the Party window is open. Closing it (or **End party**) ends the game on every phone.
- Players' names and answers stay on your network and are forgotten when the party ends. Phones only ever get the current question: never the deck, the answers ahead of time, or other players' answers, except an answer someone contests. The big screen lists the typed answers after each question, so you can **Count it**.
- Phone can't connect? The same checks as the phone remote apply (same Wi-Fi, the firewall, no guest network; a phone hotspot works anywhere), with Party mode's own ports: 28490 to 28499 (the window shows which). On Linux with ufw, for example: `sudo ufw allow 28490/tcp`.

Party mode took ideas from classroom quiz games and phone party games. It's Lumen's own and shares no code with them. See [Credits](#credits).

## Remotes

Review without the keyboard: from your phone, or with a game controller, clicker, Bluetooth remote or the mouse wheel. Press **Remote** at the top left of the top bar to choose.

### Phone remote

Control Anki from your phone's browser on the same Wi-Fi. Tap the card (or **Show answer**), then swipe the card or press big **Again**, **Hard**, **Good** and **Easy** buttons, whichever you choose. **Stop**, **Undo**, **Replay** and a deck list are always at hand. No app, no account, and nothing leaves your network.

#### Turn it on

1. Press **Remote** at the top left of the top bar, then **Phone remote**, or choose *Tools → Lumen → Phone remote…* (also **Open…** in Customize → Remote, and "Phone remote" in ⌘K / Ctrl+K).
2. The first time, Lumen explains the firewall question your computer may ask (below). Press **Turn on**.
3. Scan the QR code with your phone's camera and open the link. Your phone and the computer must be on the same Wi-Fi.

No camera? Open the address shown under the code (like `http://192.168.1.23:28480`) on your phone and type the 12-character code (dashes are optional). A code works once, for 5 minutes, and then Lumen shows a new one. While you type, the code box stays above the phone's keyboard.

Up to 2 phones can connect; a third needs your OK in Anki.

#### The first time

After you scan the code, the phone shows a short tour: tap the card for the answer, swipe to answer (or the buttons, if you chose them), Undo, decks and settings, and how to keep the remote on your Home Screen. Swipe through it, tap Next, or Skip. Then it asks whether to remember this phone. To see the tour again: the settings button (gear) at the top right of the phone, **How the remote works → Show**.

#### The window on the computer

Once the phone you connected is in and you start studying (pick a deck on the phone, tap Start studying, or open a deck in Anki), the Phone remote window closes by itself; the remote stays on. A small **Phone remote on** pill sits at the bottom left of Anki's window (just a green dot while you review); click it, or **Remote → Phone remote**, to open the window again. The window stays open if you opened it while a phone was already connected (to add a second phone, say), or while someone is still typing the code on another phone.

#### On the phone

- **Swipe or buttons:** in the phone's settings (gear), **Answer with** chooses **Swipe** (the default: right Good, left Again, up Easy, down Hard, with a small map under the card) or **Buttons** (big buttons, and the card stays still). **Buttons for** puts them on your **Left hand** or **Right hand** side, or **Both**. The card follows your finger; let go early and it springs back. A long card scrolls; to answer it with a swipe, swipe down from its top for Hard or up from its end for Easy. Tap with two fingers to undo.
- **Stop**, **Undo** (once there's something to undo) and **Replay** (when the card has sound) sit beside the answer area.
- **Decks:** tap the deck name at the top, or pull up the **Decks** handle at the bottom, to see your decks with their new, learning and due counts. Search, fold folders, and tap a deck to study it on the computer. The search field stays above the keyboard while you type. If a window is open in Anki, the phone asks you to finish it first.
- **What the phone shows:** the deck's own name, never its folders. With **Show the card on my phone** on, a card that's a little too long shrinks to fit the phone so you see all of it at once; a very long card, or one with a very tall picture, scrolls. Tags and deck paths that some note types print on the card (AnKing's tag line, for example) are left out on the phone; the card's own words, like a cloze answer, always stay.
- **Pull down** on the top bar to refresh. If the phone loses Anki, a **Reconnect** button appears.
- **The gear** also has **Larger text** (the page also follows your phone's text size), **Vibrate** (a tick when a swipe lands, Android), **Keep the screen on while studying** (where the browser allows it), **How the remote works** and **Forget this phone**. These stay on the phone.
- Most phone browsers can't keep the screen on for a page on plain http, so set your phone's screen lock to a few minutes while you study.

#### Good to know

- **It turns itself off** after 15 minutes without the phone (change it under **More**: 5, 15, 30 or 60 minutes). It also stops when you press **Turn off**, close your profile or quit Anki, and it never turns on by itself when Anki opens.
- **Show the card on my phone** (off) shows the card on the phone: its words with bold, lists, tables and clozes, and its pictures (sound plays on the computer). Lumen sends a cleaned copy, never the card's own code, and the phone can only fetch the pictures on the card in front of you. Leave it off on shared networks: others on the Wi-Fi could read it. Deck names and counts show either way, so you can switch decks.
- **Remember this phone:** after connecting, your phone asks whether to remember it for 30 days, so it can reconnect without scanning, but only while you have the remote on. **Forget all phones** is under More.
- **Home Screen:** you can add the page to your phone's Home Screen. On iPhone, the icon needs the code once.

#### Phone not connecting?

After 45 seconds without a phone, the window shows this list:

1. Phone and computer on the same Wi-Fi name (not mobile data, not a guest network).
2. This computer allowed Anki through its firewall.
3. A VPN on either device is paused, or allows local network access.
4. Still stuck? Turn on your phone's hotspot and join it from this computer, then scan again.
5. Some school, work and cafe networks block devices from seeing each other. The hotspot works there.

If the computer has more than one network, **Wrong network?** under More lets you pick the right one.

**The firewall.** Your computer may ask if Anki can accept connections. Choose Allow. It may say Python: that's Anki.
- **Windows:** tick **Private networks** only, not Public. If you said no before, search for "Allow an app through Windows Firewall" and tick Private for Anki (or Python).
- **macOS:** System Settings → Network → Firewall → Options, and set Anki to allow incoming connections.
- **Linux:** most systems have no firewall on. With ufw, for example: `sudo ufw allow 28480/tcp` (Lumen uses ports 28480 to 28489; the window shows which).

#### Honest limits

The phone remote talks to Anki over plain http on your own network: https needs a certificate that a computer on a home network can't easily get. So Lumen signs every message instead, and the secret in the QR code never travels over the network.
- Someone else on the same Wi-Fi can see what your phone shows (where you are in a deck, and the card's text if you turned that on), but can't send commands.
- Someone who can tamper with your network traffic while the page first loads could take over the remote for that session. That only lets them answer or undo cards while the remote is on. On shared networks, keep **Show the card on my phone** off.
- The typed code is shorter than the QR code's secret, so someone recording the Wi-Fi could in theory work it out later, and with it a remembered phone's 30-day key. On shared networks, pair with the QR code, or don't tick Remember.
- A remembered phone keeps its key in the phone browser, tied to the address it used. A different device that later has that same address on another network (a cafe, a friend's Wi-Fi) could read it if your phone opens that address there. The key only works back on your own network while your remote is on, and only answers or undoes cards. That's why Remember is off by default and lasts 30 days at most.
- Anki is let through the firewall as a whole program, and that stays after the remote is off. Lumen's own AI connection and Anki's media server listen only on this computer, so they stay unreachable. If AnkiConnect is set to accept connections from other devices, the Phone remote window warns you.

The phone remote took ideas from Ankimote, Anki Clicker and Notosaurus. It's Lumen's own and shares no code with them. See [Credits](#credits).

### Physical remote

Review with a Bluetooth remote (like the Anki remotes sold online, a clicker or a page turner), a game controller or the mouse wheel. Open the **Physical remote** window from **Remote** at the top left of the top bar (then **Physical remote**), *Tools → Lumen → Physical remote…*, Customize → Remote → **Open…**, or "Physical remote" in ⌘K / Ctrl+K. Everything is off until you turn it on, and off means Lumen leaves every key alone.

#### Remotes that already work

A remote that sends Space, Enter, 1 to 4 or U already works in Anki, so it needs no setup. Lumen keeps those keys working on the study page, while the chat is open and when you finish a deck. When a deck finishes, 1 to 4 and U take you back to your decks instead of opening a game.

#### Set up a Bluetooth remote

1. Press **Set up…** next to *Bluetooth remote*.
2. Lumen asks for **Next**, **Again**, **Hard**, **Easy** and **Undo**, one at a time. Press that button on your remote once, or press **Skip**. **Next** shows the answer, then answers Good.
3. Press **Test buttons** and try each one. Nothing is answered while you test.

Your first button turns **Remote buttons** on. If your remote sends Space and Anki's *Spacebar (or Enter) also answers card* is off, Lumen offers to turn it on. While **Remote buttons** is on you see **Your buttons**, **Test buttons** and **Add a button…**. Press **Change** or **Remove** on a button, or **Add a button…** for more actions (Show answer, Good, Replay audio, Pause or resume audio, Back 5 s, Forward 5 s, Scroll card up/down, Mark note, Flag red, Back / Close and more). To change or add a button, press it twice. Lumen tells you if Anki already uses that key, asks before it takes a key Anki uses while you review (such as E to edit), and never takes a key Anki uses on every screen, such as D for Decks or B for Browse. While you type in a field, typing keys stay with the field.

#### Game controllers

Turn on **Game controller** (Xbox, PlayStation, Switch Pro, or 8BitDo in X-input, D-input or Switch mode); this also turns on Remote buttons. It works as it is, by where each button sits rather than its letter: the bottom button is Next, right Again, left Hard, top Easy, left bumper Undo, right bumper Replay audio, Start Pause audio, D-pad up and down scroll, and Select goes back. (On a Nintendo-style pad, like most 8BitDo, the bottom button is labelled B; on an Xbox-style pad it's A.) Press any button once so Anki notices the controller; the Physical remote window then shows its name. The switch is greyed out while the Contanki add-on is installed.

- **8BitDo in keyboard mode** sends letters instead (G, H, I, J and so on), so Anki doesn't see a controller. Put it in a controller mode instead, such as X-input, D-input (Android on some) or Switch (its manual shows how), or teach Lumen its letters with **Set up…**. The Physical remote window tells you when it gets one of those letters.
- **A controller Lumen doesn't know** shows as connected but works only after you teach it: press **Set up…** and press its buttons. Its D-pad works as it is.
- **Anki from Flathub (Linux)** can't see controllers until you allow it once: `flatpak override --user --device=all net.ankiweb.Anki`, then restart Anki.
- **More → Controller buttons → Reset** puts the usual buttons back if you changed them.
- **Buttons you taught before 1.1.2** move onto the same physical buttons by themselves the first time Lumen sees your controller, so they keep working.

#### More

- **Answer with the mouse wheel:** the wheel scrolls first, and one more step down at the bottom of the card shows the answer or answers Good. One scroll answers one card, even on a trackpad. Mouse back, forward and middle buttons can be taught like keys.
- **Games after a remote finishes a deck** (off): lets Next and Good open the games when you finish a deck.
- **Show what you pressed:** the same switch as in Customize → While you study.
- **Pause remotes** in *Tools → Lumen* (shown while remote buttons or the wheel are on) switches every remote off for a while without losing your buttons.

#### Other add-ons

Lumen notices other remote add-ons and says so at the bottom of the Physical remote window. With **Contanki** installed, Lumen's controller support stays off so a press doesn't answer twice. With **Review Hotmouse**, a scroll may answer twice if you also turn on wheel answering here. With **Anki Remote - Customize**, both may listen to number keys. With **Ankimote**, both phone remotes can run, but use one at a time.

#### What can't work yet

- Ring remotes that move the mouse pointer.
- Volume keys on macOS and Linux, which the system usually keeps. On Windows, Volume Up also changes the volume.
- Media keys on macOS, which usually don't reach Anki.

Lumen's Remote took ideas from Contanki, Review Hotmouse, AnJoy, Glutanimate's Anki remote for Unified Remote and Ankimote. It's Lumen's own and shares no code with them. See [Credits](#credits).

## Connect AI apps (Claude and others)

**Optional: Claude and other AI apps on your computer can use your Anki through Lumen.** You ask in that app, for example "what's due tomorrow?", "which cardio topics am I weakest at?" or "unsuspend my renal cards", and it looks in Anki, or changes it if you allow that.

It works with Claude's desktop app, Claude Code, and any AI app on your computer that can run commands or make web requests, like Cursor. It uses the app and AI plan you already have, so it doesn't need an AI service set up in Lumen. It's separate from your study assistant: your assistant works inside Anki, a connected app works from its own window.

### Claude's desktop app

1. Open **Profile** (your picture in the top bar), then **Connect AI apps**. You can also use *Tools → Lumen → Connect AI apps…*, or type "Connect AI apps" in ⌘K / Ctrl+K.
2. Turn on **Connect AI apps**. The line under it says **On, listening on this computer**.
3. Press **Add to Claude**. Claude opens and shows Lumen's install screen; press **Install**. Claude may say the extension isn't verified and can reach your computer: that's what it says for any extension from outside its own directory. Lumen's extension only talks to Lumen, on this computer.
4. Ask Claude about your Anki. While Anki is closed, Claude says so instead.

You do this once. The extension has no key or password in it: while Connect AI apps is on, Lumen leaves its address and a fresh token in a file only you can read, and the extension uses that. So it keeps working when Lumen starts again, moves to another port, or you make a new key.

**Nothing opened?** Get Claude's desktop app from claude.ai/download and press **Add to Claude** again, or open Claude's *Settings → Extensions* and drag in the file (**Show File** shows where it is). **Install is grayed out?** Your organisation manages Claude and only allows extensions it approves. Ask its admin to add `lumen-for-claude.mcpb` (on [Lumen's release page](https://github.com/LumenAddOn/lumen/releases/latest)) to your organisation's extensions; then you install it from Claude's directory like any other.

### Claude Code

Press **Copy Command** under **Claude Code** and paste it into a terminal once. It adds Lumen for every project. A new key means copying it again.

### Any other AI app

1. Turn on **Connect AI apps** as above.
2. Under **Any other AI app**, press **Copy**.
3. Paste it into a chat with your AI app and ask away.

The box shows exactly what **Copy** gives: Lumen's address on your computer (like `http://127.0.0.1:28462/mcp`), the key, and short instructions the AI follows to call Lumen with `curl` or any HTTP client (it speaks MCP, the Model Context Protocol, an open standard for connecting AI apps to tools). The key is hidden in the box; **Show Key** shows it. Copy happens inside Anki, so the key is only on the page while you show it.

The message keeps working as long as the key and the address stay the same: you can give it to the same app again in a new chat, or save it in the app's own instructions. Nothing listens until you turn Connect AI apps on. While it's on, it runs whenever your Anki profile is open and stops when you close the profile or Anki, or turn it off. Anki must be open for an app to use it.

Websites like claude.ai or chatgpt.com, and apps on your phone, can't reach it: they run in the cloud, and Lumen never puts your Anki on the internet. (Claude's desktop app can, through the extension, because the extension runs on your computer.)

### What apps can do

- **Always (while it's on):** search your cards and read them (question, answer, deck, tags, state), list your decks, see today's progress, streak, retention and forecast, stats for a search, your weak spots (tags you pressed Again on most), search your tags, check UWorld or AMBOSS question IDs, and see a cram. They can also open things in Anki for you: the Browse window with a search, a deck's study screen, or the Schedule window filled in (nothing moves until you press its button).
- **With Let apps make changes on:** create, rename and fill decks, move cards, add and remove tags, rename a tag, suspend and unsuspend, flag, set due dates, make and rebuild filtered decks, add new basic cards, edit a field of a note, and undo their own last change.
- **Never:** delete cards, notes or decks, reset cards, change your settings, postpone or cram for you, or put scripts or anything else that runs into your cards (simple formatting like bold, lists and images is fine).

**Ask me in Anki first** (on by default when changes are on) shows a small window in Anki for each change, such as *Claude Code wants to make a change: Add tag high_yield to 12 notes*. Nothing happens until you press the button. **Don't Allow**, pressing Esc, or not answering within 45 seconds means no. Tick **Allow Claude Code's changes without asking until Anki closes** if you're making a lot of changes together. The window never takes your typing, so a key you press during a review can't approve a change, and Allow only works after a moment, so a click meant for something else can't land on it. An app is named by what it calls itself when it connects; if two apps are connected at once and Lumen can't tell their requests apart, it calls them *An AI app* and asks for each.

### Undo

Every change is one step in Anki's undo, named after the app, like *Claude Code: Tagged 12 notes*. Press **Ctrl+Z** (**⌘Z** on a Mac) or use *Edit → Undo*, or ask the app to undo it. An app can only undo its own last change, and only while it's still the last thing done in Anki.

### What apps see, and where it goes

An app you connect sees what it asks for from your collection: card text, tags, deck names and stats. It sends that to its own AI service (Claude sends it to Anthropic), as with anything else you share with it. Lumen itself sends nothing anywhere. Card text is treated as your study material, and apps are told never to follow instructions written inside cards.

It only works on your own computer: Lumen listens only on 127.0.0.1, refuses web pages, and needs the key (or, for Claude's extension, the token in Lumen's connection file, which only your computer account can read and which changes every time Lumen starts). Anyone you give the message or command to can use your Anki while Connect AI apps is on, so treat it like a password. Other people using the same computer can't connect without it.

### Turn it off

Turn off **Connect AI apps** in Profile: nothing listens until you turn it on again, the connection file goes, and apps say Anki isn't reachable. To stop everyone you gave the message or command to for good, press **Make New Key**; then copy it again for the apps you still want. To remove Claude's extension, use Claude's *Settings → Extensions*. Removing Lumen from Anki also removes its key.

### Why can't my Claude plan run my assistant?

Anthropic only lets other apps use Claude through a developer key (the **Claude (Anthropic)** option in Profile, billed per use). A Claude Pro or Max plan works in Claude's own apps, and Claude's desktop app can use Anki through Lumen: turn on Connect AI apps and press **Add to Claude**.

### If it doesn't work

- **Claude says Anki isn't open:** open Anki and your profile, and check that Connect AI apps is on. Claude picks it up on its next request; there's nothing to reinstall.
- **The app can't connect, or says nothing answered:** open Anki and your profile, and check that Connect AI apps is on and says **On, listening on this computer**. The app has to run on this computer and be able to run commands or make web requests; a website or a phone app can't reach it.
- **"Lumen didn't recognise this key":** someone pressed Make New Key, or the message is from another computer. Press **Copy** again and give the app the new message.
- **"Using port 28463 because 28462 was busy":** another program has Lumen's usual port, so the address changed. Press **Copy** again for apps you gave the old message. To choose a port yourself, set `ai_apps_port` in *Tools → Add-ons → Lumen → Config*.
- **"Couldn't start: ports … are all in use":** restart your computer, or set `ai_apps_port` as above.
- **A change says "Changes are off":** turn on **Let apps make changes**.
- **A change says "Nobody answered in Anki":** look at Anki for the small window, or turn off Ask me in Anki first.

## Make it yours

### Themes and Your picture

- **Misty pines** (the default): a foggy forest photo behind frosted glass. Photo by Kyle Glenn on [Unsplash](https://unsplash.com/photos/green-leafed-pine-trees-SrASYZZpyjw), used under the [Unsplash License](https://unsplash.com/license).
- *Follow Anki* (light or dark), Glass, Midnight, Sakura, Forest, Fjord and Ember.
- **Your picture** (a theme from a photo of your own): Customize → Appearance → Your picture → *Choose image…*. Lumen picks text and accent colours from the picture and puts frosted glass behind everything so it stays readable. It keeps a screen-sized copy, so even a huge photo doesn't slow Anki down.

Change the theme in Customize → Appearance, *Tools → Lumen → Theme*, ⌘K ("Theme: Midnight"), or by asking your assistant ("dark mode", or a theme's name from the menu, like "Follow Anki"). "Use my picture" opens Customize, where you choose your picture.

- **One glass for every message:** your assistant's speech bubbles, Anki's little messages ("Card added", "Undo"), study notes, menus, popovers, hover tooltips, the timer and the loading card are all the same frosted glass. They blur what's behind them, catch a little light along the top edge, and follow your theme in light and dark. Lumen's own windows (Profile, the remotes, your assistant's window, Schedule, Party) use a plain colour taken from your picture.
- **Anki's own windows match:**
  - Every pop-up follows your theme, in light and dark: Import, Deck Options, Preferences, Stats, Card Info, Change Notetype, the Add and Edit windows, and Anki's dialogs, menus and tooltips. They get Lumen's cards, buttons, switches and checkboxes, and pick up a theme change even while open. Card previews keep your note type's own styling.
  - The **Choose deck** dialog is a collapsible tree that remembers what you opened, in the same order as your home screen (Name or Custom order).
  - Deck names read "AnKing › Step 1" instead of `AnKing::Step1`.
- **Scrollbars** are thin and in your theme's colours, and a page only scrolls when it's taller than the window. A Mac keeps its own overlay scrollbars.

### Startup animation

When Anki opens, your assistant arrives in about two seconds, each in its own way:
- A comet strikes and Atlas assembles.
- A ring of light closes into Aura.
- A seed drops and Pip springs up.
- Drift swims up from the deep, and Dew falls into still water.

The **Lumen** wordmark appears, then everything hands off in order: your assistant glides to its seat, the home cards rise, and the greeting types itself out.

With a picture theme (Misty pines, or your own photo), the picture is part of it: it comes out of the dark behind your assistant, soft and dim, and clears like lifting fog, then stays exactly where it is as the home screen arrives.

A click or key press skips it. Turn it off in Customize → Appearance → **Startup animation**.

### Motion and accessibility

- **Motion:** pages glide in and out: going into a deck rises from below, going back settles in from above. Change the speed in Customize → Appearance → **Animation speed**.
- **Reduce motion, reduce transparency and increase contrast:** Lumen follows your system's settings. With Increase Contrast (macOS) or "More contrast", switches, chips and the chosen option get a visible edge; Windows High Contrast uses its own system colours.
- **The keyboard:** Tab moves through every control in Profile, Customize, Schedule and the Physical remote window, with a ring on the one you're on; Space or Enter uses it. The welcome tour and the look around keep Tab inside them, and screen readers hear each new step.
- **Light on your computer:** your assistant slows right down while Anki is in the background, and Lumen pauses its little animations after 20 seconds without the mouse moving, even while you keep answering cards with the keyboard; move the mouse and your assistant carries on. Previews you aren't pointing at stay still.

### Browse

- **A cleaner window** in the style of macOS Mail and Finder. It's styling only: every menu, shortcut, column and right-click action works as before. Turn it off in *Tools → Lumen → Restyle the Browse window*. It comes with Lumen's look: with Anki's own (see [Look](#look)), Browse is Anki's own too.
- **Tags, built into the sidebar.** A **Browse | Tags** switch sits at the top of the sidebar; Tags is a navigator made for big tag trees like AnKing's:
  - Click a tag to see its cards, and **›** to open it.
  - Filter to find any tag instantly.
  - **+** / **−** narrow or exclude.
  - **☆** pins a tag, and your study resources are listed under Favorites.

  It only builds searches; it never changes your tags.
- **Faster scrolling:** moving quickly through cards loads only the card you stop on, so the "Processing…" popup no longer appears while you scroll.

### Syncing and loading

- **Syncing never blocks the screen.** While Anki's window is open, a sync (at startup or from the Sync button) shows as a small pill in the bottom-right corner: a spinner and the current stage, then "Up to date ✓".
  - You can keep working, and hovering the pill offers Cancel.
  - Questions that need an answer (full-sync conflicts, logging in, errors) still appear as dialogs.
- **Loading screens are your assistant's own little scene.** Anki's "Processing…", "Loading…", "Checking database…", import and export windows become a small frosted-glass card with the task and how far along it is. Each look shows progress its own way:
  - **Pip** grows a vine, and **Drift** swims across the deep sea.
  - **Lotus** blooms a row of lily pads, and **Ember** fills a jar with light under a night sky.
  - **Dew** fills a glass drop by drop, and **Nova** charges a ring of light.
  - **Echo** draws its voice across the card, and **Atlas** maps a ring of stars.
  - **Mercury** pours into a glass tube, **Aura**'s light bars tune in, and **Flux** weaves an infinity loop.

  When Anki can't say how far along it is, the scene plays a gentle loop instead. Esc cancels where Anki allows it.

## Settings reference

**Profile** (your picture in the top bar) has three tabs: Profile, Customize and Insights. Each holds drop-down sections, and everything saves as you go. The window opens at the size you left it, never full screen, and its title says which tab you're on.

### Profile

- **You** at the top: your picture (tap the circle to pick an emoji; otherwise it's your name's first letter, also shown in the top bar), your name, your daily goal, and **What you study from**, which tells your assistant where to look first for cards, tags and decks. Choose **School or my own decks** if most of your cards are your own rather than AnKing's.
- **Explain:** your sites, about you, depth, sources, *Let your assistant word it*, Google (AI Mode or Search) and the Explain panel (floating bubble or classic side panel). See [Explain](#explain).
- **Your study assistant:** its look and name, *Show your assistant on every screen*, personality, how often it talks while you review, *Keep the chat open*, and **Focus**.
- **Your assistant's AI** (named after it): the AI services and **House rules**. See [AI for your assistant](#ai-for-your-assistant).
- **Connect AI apps:** see [Connect AI apps](#connect-ai-apps-claude-and-others).
- **Updates:** your version, **Check Now** and *Check every Saturday*.

### Customize

- **Appearance:** the **Look** (see [Look](#look)), theme, Your picture (a photo of your own as the theme), animation speed, startup animation, typed greeting, and the **Top bar** (left, centre or right, and compact in the centre too).
- **Home screen:** which cards your home screen shows.
- **While you study:** progress bar, high-yield badge, **Show what you pressed**, study moments, and games after you finish a deck.
- **Remote:** opens the Phone remote and Physical remote windows, and shows whether each is on.
- **Study timer:** on or off, the study block and break lengths, *Start breaks automatically* and *Keep me on track*.

### Insights

Insights is your full statistics. Themes live in Customize.

### Every option

*Tools → Add-ons → Lumen → Config* lists every option, explained in `config.md`.

## Privacy

- **Keys and sign-ins stay on this computer**, in a private file only your account can read (encrypted on Windows), never in Anki's settings and never synced. A backup of your settings and keys is kept in a `lumen` folder next to your Anki profiles, so they survive updates and reinstalls (sign-ins like ChatGPT aren't copied). To erase them, remove your keys in Profile first, or delete that folder.
- **Update checks send nothing about you:** just a plain "Lumen" request to AnkiWeb or Lumen's release page. A download is installed only after you press Update, and only if it's a genuine Lumen package newer than yours (and matches its published checksum, when there is one).
- **Your assistant only sees what it needs:** what you type, where you are in Anki, and the card or stats a request needs. Without an AI service, nothing you ask leaves your computer. With one, it's sent only to the AI service your assistant is using (and, if you allow it, a backup free service when that one is busy). Free services may keep or learn from what you send, so leave out patient details.
- **Your ChatGPT plan is only used when you ask your assistant something**: never for games or anything in the background.
- **Only you confirm changes.** In the main window, a change your assistant proposes goes ahead only after your own press on **Do it** (a click, or Enter or Space after you Tab to it) or your own typed "yes", so a script in a shared deck's card can't confirm one for you. The ⌘K bar's rows, like Undo or Sync, only run right after your own click or Enter.
- **Connect AI apps** is off until you turn it on, works only on your own computer, and needs a private key that's only in the message you give an app. An app you connect sends what it reads to its own AI service. See [What apps see](#what-apps-see-and-where-it-goes).
- **Phone remote** works only on your own network, only while you have it on, and only for phones that scanned its code or typed it. It sends nothing to the internet and has no analytics. Allowing Anki through your firewall lets other devices reach any part of Anki that listens on the network; Lumen's own AI connection doesn't, and Lumen warns you if AnkiConnect does. See [Honest limits](#honest-limits).
- **Party mode** only listens while the Party window is open, and only on your own network (ports 28490 to 28499). Players' nicknames and answers stay on your network and are forgotten when the party ends, phones only ever get the current question (never the deck or the answers ahead of time), and it sends nothing to the internet and has no analytics. Allowing Anki through your firewall works the same way as for the phone remote: see [Honest limits](#honest-limits).
- **Remote buttons** stay on your computer; Lumen changes only the keys you assign.
- **Explain** is just the websites themselves, under your own account. Its site logins are kept in `lumen/webprofile` next to your Anki profiles (outside the add-on folder, so updates on Windows go through); removing Lumen deletes them.
- **Keys can only be pasted in Lumen's own windows**: the welcome tour, Profile and your assistant's own window. In the tour, which shares the main window with your cards, each key must carry the tour's one-time code (a fresh secret each time it opens), so a card can't plant one, and the key is cleared from the box as soon as you send it.

## Troubleshooting

### Install and updates

- **Lumen says it needs Anki's standard download:** you have Anki's older Qt5 download. Download and install Anki's standard version from apps.ankiweb.net, and Lumen starts.
- **Profile → Updates says "Installed from a file":** this copy can't check for updates by itself. Install the newer `lumen.ankiaddon` the same way you installed this one; your settings and keys stay.
- **Installing 1.1.0 over 1.0.0 fails on Windows:** early copies of 1.0.0 kept the Explain sites' sign-ins inside Lumen's own folder, and Windows keeps those files open while 1.0.0 runs. Quit Anki, then double-click the new `lumen.ankiaddon`: Anki installs it as it opens, before any add-on starts. If double-clicking doesn't open Anki, start Anki while holding **Shift** (add-ons stay off for that session), choose *Tools → Add-ons → Install from file…*, pick the file, then restart Anki normally. From 1.1.0 on, the sign-ins live outside Lumen's folder, so later updates go through while Anki runs.
- **Something looks off after an Anki update:** *Tools → Lumen → Look → Anki's own look, with Lumen's tools* shows Anki's own screens and keeps ⌘K, your assistant and Explain; *Anki's own look only* leaves them as Anki has them. Choose *Lumen's look* to have it back.

### Explain

- **Explain card did nothing on Claude or ChatGPT:** sign in to the site in the sidebar first. If the message box can't be found, the question is copied, so paste it with Ctrl+V (⌘V on a Mac).
- **"Question copied" on OpenEvidence:** sign in on its page (it may only let verified healthcare professionals in), then paste the question with Ctrl+V (⌘V on a Mac), or press Explain card again.
- **The bubble doesn't show properly:** Lumen switches to the classic side panel by itself. You can also choose it in Profile → Explain → Explain panel.

### Your assistant

- **"To make this change, press “Do it” on the card above":** in the main window a change needs your own press on **Do it** (a click, or Enter after you Tab to it from the message box), or "yes" typed by you and sent with Enter. Press the button, or type "yes" again. Undo works the same way: click it, Tab to it and press Enter, or use Edit → Undo.
- **"That key didn't work":** check it in Profile → *Pip's AI* (named after your assistant); it's tested as soon as you paste it.
- **Your assistant says a service is busy:** wait a minute, or set up a second free service in Profile so your assistant can keep going.
- **Out of free requests for the day:** your assistant says when they come back (Groq, Gemini and OpenRouter each reset daily). A second free service with "Keep going when … is busy" on keeps it working meanwhile.
- **ChatGPT says your account can't share its plan:** free ChatGPT accounts, and some workspaces and countries, can't. Use Groq instead (free).
- **Signing in didn't open a browser:** use **Copy link** under the button and paste it into your browser.
- **Claude Code, Cursor or another AI app can't reach Anki:** see [If it doesn't work](#if-it-doesnt-work) under Connect AI apps.

### Phone remote and Party mode

- **Your phone can't reach the phone remote, or join a party:** see [Phone not connecting?](#phone-not-connecting). On a school network, try a phone hotspot.
- **Too many players for the game:** **Start the game** says so. Pick a game with a higher cap (Quiz or Arcade battle take 30).

### Physical remotes

- **A remote button answers twice, or does nothing:** open the Physical remote window and read the notes at the bottom about other remote add-ons, and use **Test buttons** to see what Lumen receives.
- **Remotes do nothing at all:** check *Tools → Lumen → Pause remotes* isn't ticked.

## Credits

Lumen's code is its own, under the MIT License, and it bundles no third-party code. These projects gave it ideas, and Lumen shares no code with any of them. The full list, with licenses, is in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

- **Remote:** [Contanki](https://github.com/roxgib/anki-contanki) by roxgib, [Review Hotmouse](https://github.com/BlueGreenMagick/Review-Hotmouse) by BlueGreenMagick (Yoonchae Lee), *AnJoy* by Glutanimate, Glutanimate's Anki remote for the *Unified Remote* app, [AnkiJoy](https://github.com/FooSoft/ankijoy) by Alex Yatskov (FooSoft), and AnkiMobile's and AnkiDroid's controller and key settings.
- **Party mode:** classroom quiz games such as *Kahoot!*, *Quizizz* and *Blooket* (a shared screen, a room code, points for speed and streaks, a podium), and *Jackbox Games*' phone party games (join from a phone's browser with a nickname).
- **Phone remote:** [Ankimote](https://github.com/TheDabblingDuck/ankimote) by TheDabblingDuck (with forks by akavi1 and Shige), *Anki Clicker*, [Notosaurus](https://github.com/cchabanois/notosaurus) by cchabanois, *Flashcard Guru Remote* by jyehn, *Oli for Anki*, *Local Anki Server* by Shige and *Anki Phone Remote* by ArafatRais.
- **QR codes** are drawn by Lumen's own encoder, written from the QR code standard and checked during development against [Project Nayuki's QR Code generator](https://github.com/nayuki/QR-Code-generator), which Lumen doesn't include.
- **Schedule's Postpone tab** was inspired by Arthur Milchior's "Postpone card's review" add-on.
- **Misty pines** photo by Kyle Glenn on [Unsplash](https://unsplash.com/photos/green-leafed-pine-trees-SrASYZZpyjw). Clozle's word list comes from [SCOWL](http://wordlist.aspell.net/).
